#!/usr/bin/env Rscript
# Export, compile, and statically audit all 57 unique PhenotypeLibrary cohorts
# for the 44 BOTH_IN_PL tasks in data/us_big6_catalogue/us_big6_prediction_task_catalogue.json.

suppressPackageStartupMessages({
  library(PhenotypeLibrary)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
  library(duckdb)
  library(DBI)
})

cat_path <- file.path(Sys.getenv("PTC_ROOT", "."), "data/us_big6_catalogue/us_big6_prediction_task_catalogue.json")
out_dir  <- file.path(Sys.getenv("PTC_ROOT", "."), "data/us_big6_catalogue/wave1_pl44")
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

all_tasks <- fromJSON(cat_path, simplifyVector = FALSE)
pl44 <- Filter(function(t) identical(t$pl_readiness, "BOTH_IN_PL"), all_tasks)
cat(sprintf("Loaded %d BOTH_IN_PL tasks.\n", length(pl44)))

cids <- sort(unique(c(
  sapply(pl44, function(t) as.integer(t$pl_target_id)),
  sapply(pl44, function(t) as.integer(t$pl_outcome_id))
)))
cat(sprintf("Fetching %d unique PhenotypeLibrary cohorts (v%s)...\n", length(cids), as.character(packageVersion("PhenotypeLibrary"))))

cds <- PhenotypeLibrary::getPlCohortDefinitionSet(cids)
stopifnot(nrow(cds) == length(cids))

opts <- CirceR::createGenerateOptions(generateStats = FALSE)

# Connect READ_ONLY to IPCI version S ($IPCI_DUCKDB) to check Athena vocabulary + drug forms
con <- dbConnect(duckdb(), dbdir = ":memory:")
on.exit(dbDisconnect(con, shutdown = TRUE), add = TRUE)
dbExecute(con, "SET memory_limit='2200MB'; SET threads=2; SET preserve_insertion_order=false;")
dbExecute(con, sprintf("ATTACH '%s' AS ipci (READ_ONLY);", Sys.getenv("IPCI_DUCKDB")))

# Helper: recursively scan Circe JSON for positive future look-ahead windows (End.Coeff == 1 & End.Days > 0)
find_lookaheads <- function(obj, path = "") {
  hits <- character(0)
  if (!is.list(obj)) return(hits)
  if ("StartWindow" %in% names(obj)) {
    sw <- obj$StartWindow
    if (is.list(sw) && is.list(sw$End)) {
      coeff <- sw$End$Coeff
      days  <- sw$End$Days
      if (!is.null(coeff) && as.numeric(coeff) == 1 && !is.null(days) && as.numeric(days) > 0) {
        hits <- c(hits, sprintf("+%dd(%s)", as.integer(days), path))
      } else if (!is.null(coeff) && as.numeric(coeff) == 1 && is.null(days)) {
        hits <- c(hits, sprintf("+Inf(%s)", path))
      }
    }
  }
  for (nm in names(obj)) {
    if (is.list(obj[[nm]])) {
      subp <- if (nzchar(path)) paste0(path, ".", nm) else nm
      hits <- c(hits, find_lookaheads(obj[[nm]], subp))
    }
  }
  if (is.null(names(obj))) {
    for (k in seq_along(obj)) {
      if (is.list(obj[[k]])) hits <- c(hits, find_lookaheads(obj[[k]], path))
    }
  }
  unique(hits)
}

# Audit every unique PL cohort
cohort_meta <- list()
cohort_audit <- list()
all_concept_ids <- c()

# First pass: parse JSONs & collect concept IDs
parsed_jsons <- list()
for (i in seq_len(nrow(cds))) {
  cid <- as.integer(cds$cohortId[i])
  j <- fromJSON(cds$json[i], simplifyVector = FALSE)
  parsed_jsons[[as.character(cid)]] <- j
  for (cs in j$ConceptSets) {
    for (it in cs$expression$items) {
      all_concept_ids <- c(all_concept_ids, as.numeric(it$concept$CONCEPT_ID))
    }
  }
}
all_concept_ids <- sort(unique(all_concept_ids))
cmap <- dbGetQuery(con, sprintf(
  "SELECT concept_id, concept_name, domain_id, vocabulary_id, concept_class_id, standard_concept, invalid_reason FROM ipci.main.concept WHERE concept_id IN (%s)",
  paste(all_concept_ids, collapse = ",")
))
rownames(cmap) <- as.character(cmap$concept_id)

compile_errors <- 0L
for (i in seq_len(nrow(cds))) {
  cid <- as.integer(cds$cohortId[i])
  cid_s <- as.character(cid)
  nm <- cds$cohortName[i]
  js <- cds$json[i]
  j  <- parsed_jsons[[cid_s]]

  # Compile OHDSI SQL + DuckDB SQL
  sql_ohdsi <- tryCatch(
    CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(js), options = opts),
    error = function(e) { compile_errors <<- compile_errors + 1L; paste("ERR:", conditionMessage(e)) }
  )
  sql_duck <- if (!startsWith(sql_ohdsi, "ERR:")) {
    tryCatch(SqlRender::translate(sql_ohdsi, targetDialect = "duckdb"), error = function(e) paste("ERR_TR:", conditionMessage(e)))
  } else sql_ohdsi

  pc <- j$PrimaryCriteria
  pc_types <- unique(unlist(lapply(pc$CriteriaList, function(x) names(x))))
  pc_limit <- if (!is.null(pc$PrimaryCriteriaLimit$Type)) pc$PrimaryCriteriaLimit$Type else "Unknown"
  qual_lim <- if (!is.null(j$QualifiedLimit$Type)) j$QualifiedLimit$Type else "Unknown"
  expr_lim <- if (!is.null(j$ExpressionLimit$Type)) j$ExpressionLimit$Type else "Unknown"
  has_end  <- !is.null(j$EndStrategy) && length(j$EndStrategy) > 0
  has_date_adj <- !is.null(pc$DateAdjustment) || grepl("DateAdjustment", js, fixed = TRUE)
  has_visit_filter <- any(grepl("9201|9203|262|Inpatient|Emergency", js))
  n_inc_rules <- length(j$InclusionRules)

  # Primary criteria concept sets
  pc_cs_ids <- unique(unlist(lapply(pc$CriteriaList, function(crit) lapply(crit, function(x) x$CodesetId))))
  n_nonstd <- 0L; n_invalid <- 0L; n_missing <- 0L; n_nodesc <- 0L; n_total_inc <- 0L
  has_drug_cs <- FALSE; has_meas_cs <- FALSE
  drug_seeds <- c()
  concept_items <- list()

  for (cs in j$ConceptSets) {
    is_pc <- cs$id %in% pc_cs_ids
    for (it in cs$expression$items) {
      num <- as.numeric(it$concept$CONCEPT_ID)
      id_k <- as.character(num)
      excl <- isTRUE(it$isExcluded)
      incd <- isTRUE(it$includeDescendants)
      if (is_pc) {
        concept_items[[length(concept_items) + 1L]] <- list(
          concept_id = num,
          concept_name = ifelse(is.null(it$concept$CONCEPT_NAME), "", as.character(it$concept$CONCEPT_NAME)),
          include_descendants = as.integer(incd),
          is_excluded = as.integer(excl)
        )
      }
      if (!excl) {
        if (is_pc) {
          n_total_inc <- n_total_inc + 1L
          if (!incd) n_nodesc <- n_nodesc + 1L
        }
        if (!id_k %in% rownames(cmap)) {
          n_missing <- n_missing + 1L
        } else {
          r <- cmap[id_k, ]
          if (is.na(r$standard_concept) || !r$standard_concept %in% c("S", "C")) n_nonstd <- n_nonstd + 1L
          if (!is.na(r$invalid_reason) && nzchar(r$invalid_reason)) n_invalid <- n_invalid + 1L
          if (is_pc && identical(r$domain_id, "Drug")) { has_drug_cs <- TRUE; drug_seeds <- c(drug_seeds, num) }
          if (is_pc && identical(r$domain_id, "Measurement")) has_meas_cs <- TRUE
        }
      }
    }
  }

  # Look-ahead windows across PrimaryCriteria, AdditionalCriteria, InclusionRules
  la_pc <- find_lookaheads(pc, "PrimCrit")
  la_ac <- if (!is.null(j$AdditionalCriteria)) find_lookaheads(j$AdditionalCriteria, "AddCrit") else character(0)
  la_ir <- if (length(j$InclusionRules) > 0) find_lookaheads(j$InclusionRules, "IncRule") else character(0)
  # Filter out +1d visit-overlap windows (standard Circe inpatient overlap pattern: Start[-Inf..+1d] + End[0..+Inf])
  la_all <- c(la_pc, la_ac, la_ir)
  la_real <- la_all[!grepl("^\\+1d\\(|^\\+Inf\\(", la_all)]

  # Check drug routes if Drug in PrimaryCriteria
  bad_routes <- ""
  if (length(drug_seeds) > 0) {
    br <- dbGetQuery(con, sprintf("
      WITH cs AS (SELECT DISTINCT descendant_concept_id AS concept_id FROM ipci.main.concept_ancestor WHERE ancestor_concept_id IN (%s))
      SELECT fc.concept_name AS form, COUNT(DISTINCT d.person_id) AS n_p
      FROM ipci.main.drug_exposure d
      INNER JOIN cs ON cs.concept_id = d.drug_concept_id
      INNER JOIN ipci.main.concept_ancestor ca ON ca.descendant_concept_id = d.drug_concept_id
      INNER JOIN ipci.main.concept fc ON fc.concept_id = ca.ancestor_concept_id
        AND fc.concept_class_id = 'Clinical Drug Form' AND fc.standard_concept = 'S'
      WHERE regexp_matches(LOWER(fc.concept_name), 'topical|cream|ointment|ophthalmic|eye|otic|ear|nasal|inhal|spray|shampoo|foam|lotion|gel|suppository|rectal|vaginal')
      GROUP BY fc.concept_name HAVING COUNT(DISTINCT d.person_id) >= 5
      ORDER BY n_p DESC LIMIT 4", paste(unique(drug_seeds), collapse = ",")))
    if (nrow(br) > 0) {
      bad_routes <- paste(sprintf("%s(%d)", substr(br$form, 1, 30), br$n_p), collapse = "; ")
    }
  }

  cohort_audit[[cid_s]] <- list(
    cid = cid, name = nm,
    pc_types = paste(pc_types, collapse = "+"),
    pc_limit = pc_limit, expr_lim = expr_lim,
    has_end = has_end, has_date_adj = has_date_adj,
    has_visit_filter = has_visit_filter, n_inc_rules = n_inc_rules,
    n_total_inc = n_total_inc, n_nodesc = n_nodesc,
    n_nonstd = n_nonstd, n_invalid = n_invalid, n_missing = n_missing,
    has_meas_pc = has_meas_cs || ("Measurement" %in% pc_types),
    has_drug_pc = has_drug_cs,
    bad_routes = bad_routes,
    lookaheads = paste(la_real, collapse = "; "),
    compile_err = startsWith(sql_ohdsi, "ERR:") || startsWith(sql_duck, "ERR")
  )

  cohort_meta[[cid_s]] <- list(
    cid = cid, name = nm, json = js,
    sql_ohdsi = sql_ohdsi, sql_duckdb = sql_duck,
    concept_items = concept_items
  )
}

cat(sprintf("Compiled %d/%d PL cohorts cleanly (compile_errors=%d).\n", length(cids) - compile_errors, length(cids), compile_errors))

# Now build per-task static audit table across all 44 BOTH_IN_PL tasks
rows <- list()
for (t in pl44) {
  tid <- t$task_id
  tc <- cohort_audit[[as.character(t$pl_target_id)]]
  oc <- cohort_audit[[as.character(t$pl_outcome_id)]]
  flags <- c()
  # Target checks
  if (nzchar(tc$lookaheads)) flags <- c(flags, paste0("T:LOOKAHEAD(", tc$lookaheads, ")"))
  if (tc$has_meas_pc) flags <- c(flags, "T:USES_MEASUREMENT_CLAIMS_RISK")
  if (tc$n_invalid > 0 || tc$n_missing > 0) flags <- c(flags, sprintf("T:invalid/missing(%d/%d)", tc$n_invalid, tc$n_missing))
  if (tc$n_nonstd > 0) flags <- c(flags, sprintf("T:non-standard(%d)", tc$n_nonstd))
  if (tc$n_nodesc > 0 && tc$n_total_inc > 0 && (tc$n_nodesc / tc$n_total_inc >= 0.25)) flags <- c(flags, sprintf("T:missing-descendants(%d/%d)", tc$n_nodesc, tc$n_total_inc))
  if (!tc$has_end && tc$pc_limit == "All") flags <- c(flags, "T:missing-EndStrategy(All)")
  if (nzchar(tc$bad_routes)) flags <- c(flags, paste0("T:non-systemic-route(", tc$bad_routes, ")"))
  if (grepl("discharge|discharged", tolower(t$prediction_moment)) && !tc$has_date_adj) flags <- c(flags, "T:CHECK_DISCHARGE_VS_ADMIT_ANCHOR")
  if (grepl("starting|initiat|new user|on art|on dmt|on lithium|antidepressant", tolower(t$target_desc)) && !tc$has_drug_pc && !grepl("DrugExposure", tc$pc_types) && !grepl("DrugExposure", cohort_meta[[as.character(t$pl_target_id)]]$json)) {
    flags <- c(flags, "T:PL_MISSING_DRUG_START_CRITERION")
  }
  # Outcome checks
  if (oc$has_meas_pc) flags <- c(flags, "O:USES_MEASUREMENT_CLAIMS_RISK")
  if (oc$n_invalid > 0 || oc$n_missing > 0) flags <- c(flags, sprintf("O:invalid/missing(%d/%d)", oc$n_invalid, oc$n_missing))
  if (oc$n_nonstd > 0) flags <- c(flags, sprintf("O:non-standard(%d)", oc$n_nonstd))
  if (oc$n_nodesc > 0 && oc$n_total_inc > 0 && (oc$n_nodesc / oc$n_total_inc >= 0.25)) flags <- c(flags, sprintf("O:missing-descendants(%d/%d)", oc$n_nodesc, oc$n_total_inc))
  if (!oc$has_end && oc$pc_limit == "All") flags <- c(flags, "O:missing-EndStrategy(All)")
  if (grepl("hospitaliz|inpatient|ed visit|emergency", tolower(t$outcome_desc)) && !oc$has_visit_filter && !grepl("VisitOccurrence", oc$pc_types)) {
    flags <- c(flags, "O:MISSING_HOSPITAL_ED_RESTRICTION")
  }

  sev <- if (any(grepl("T:LOOKAHEAD|T:USES_MEASUREMENT|O:USES_MEASUREMENT|T:CHECK_DISCHARGE|T:PL_MISSING_DRUG|O:MISSING_HOSPITAL", flags))) {
    "HIGH_STRUCTURAL"
  } else if (any(grepl("invalid/missing|non-standard|missing-descendants|non-systemic-route|missing-EndStrategy", flags))) {
    "MODERATE_HYGIENE"
  } else {
    "CLEAN_STATIC"
  }

  rows[[length(rows) + 1L]] <- data.frame(
    task_id = tid, big6_tier = t$big6_tier, domain = t$domain, grade = t$evidence_grade,
    tar = sprintf("%d..%d", as.integer(t$tar_start_days), as.integer(t$tar_end_days)),
    outcome_kind = t$outcome_kind, remove_prior = isTRUE(t$remove_prior_outcome),
    pl_target_id = as.integer(t$pl_target_id), pl_target_name = tc$name,
    pl_outcome_id = as.integer(t$pl_outcome_id), pl_outcome_name = oc$name,
    t_struct = sprintf("%s|Lim=%s|End=%d|Inc=%d", tc$pc_types, tc$pc_limit, as.integer(tc$has_end), tc$n_inc_rules),
    o_struct = sprintf("%s|Lim=%s|End=%d|Inc=%d", oc$pc_types, oc$pc_limit, as.integer(oc$has_end), oc$n_inc_rules),
    static_severity = sev, n_flags = length(flags),
    static_flags = paste(flags, collapse = "; "),
    stringsAsFactors = FALSE
  )
}

audit_df <- do.call(rbind, rows)
write.csv(audit_df, file.path(out_dir, "wave1_pl44_static_audit.csv"), row.names = FALSE)
print(table(audit_df$static_severity))
cat("\n=== HIGH_STRUCTURAL & MODERATE_HYGIENE STATIC FLAGS ===\n")
for (k in seq_len(nrow(audit_df))) {
  r <- audit_df[k, ]
  if (r$n_flags > 0) {
    cat(sprintf("  %-48s | %-16s | T=%4d O=%4d | %s\n", r$task_id, r$static_severity, r$pl_target_id, r$pl_outcome_id, r$static_flags))
  }
}

# Export bundle JSON for IPCI + MIMIC-IV live V3 scripts
bundle <- list(tasks = pl44, cohorts = cohort_meta)
write_json(bundle, "/tmp/wave1_pl44_bundle.json", auto_unbox = TRUE)
cat(sprintf("\nExported /tmp/wave1_pl44_bundle.json (%d tasks, %d cohorts) and %s\n",
            length(pl44), length(cohort_meta), file.path(out_dir, "wave1_pl44_static_audit.csv")))
