#!/usr/bin/env Rscript
# Bundles all 35 PASS_V3 IPCI (Dutch GP) confirmatory prediction tasks into
# pkg/inst/ as wave = "ipci" (v0.5.0), preserving exact Stock PhenotypeLibrary
# cohort IDs where identical, fixing the 1 look-ahead inclusion rule caught in
# t2dm_metformin_to_glycemic_failure_1y (End +365d -> 0d), compiling all Circe
# JSONs to OHDSI SQL (generateStats = TRUE), verifying 0 look-ahead targets and
# 8-dialect SqlRender translation, and ranking tasks #1..#35 by plug-and-play quality.

suppressPackageStartupMessages({
  library(jsonlite)
  library(CirceR)
  library(SqlRender)
  library(PhenotypeLibrary)
})

lit_root <- file.path(Sys.getenv("MEDS_ROOT", "meds_omop_experiments"), "configs/tasks/literature_v1")
pkg_inst <- file.path(Sys.getenv("PTC_ROOT", "."), "pkg/inst")
ipci_csv <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/ipci_gp_tasks_only.csv")

man <- read.csv(file.path(lit_root, "manifest.csv"), stringsAsFactors = FALSE)
man <- man[man$database == "ipci", ]
meta_ipci <- read.csv(ipci_csv, stringsAsFactors = FALSE)
meta_ipci <- meta_ipci[meta_ipci$recommended_action == "primary_recommend", ]
stopifnot(nrow(man) == 35L, nrow(meta_ipci) == 35L)

# Helper: structural hash for deduplication & stock PL matching
struct_hash <- function(obj) {
  sub <- list(
    pc = obj$PrimaryCriteria,
    ar = obj$AdditionalCriteria,
    ir = obj$InclusionRules,
    es = obj$EndStrategy,
    cs = obj$ConceptSets
  )
  s <- as.character(toJSON(sub, auto_unbox = TRUE))
  tf <- tempfile(); on.exit(unlink(tf))
  writeBin(charToRaw(s), tf)
  unname(tools::md5sum(tf))
}

# Exact Stock PhenotypeLibrary matches verified against PhenotypeLibrary v3.37
stock_pl_ids <- c(25L, 405L, 410L, 417L, 710L, 864L, 990L, 991L, 1009L, 1020L, 1030L, 1071L)
pl_cds <- PhenotypeLibrary::getPlCohortDefinitionSet(stock_pl_ids)
pl_hash_to_id <- setNames(pl_cds$cohortId, vapply(pl_cds$json, function(j) struct_hash(fromJSON(j, simplifyVector = FALSE)), character(1)))
pl_id_to_name <- setNames(pl_cds$cohortName, as.character(pl_cds$cohortId))

# Hash local Erasmus MC repos (read-only) solely for clean provenance labeling
hash_dir <- function(base, tag) {
  files <- list.files(base, pattern = "\\.json$", recursive = TRUE, full.names = TRUE)
  out <- character(0)
  for (f in files) {
    obj <- tryCatch(fromJSON(f, simplifyVector = FALSE), error = function(e) NULL)
    if (!is.null(obj) && !is.null(obj$PrimaryCriteria)) {
      h <- struct_hash(obj)
      if (!(h %in% names(out))) out[[h]] <- paste0(tag, ": ", basename(f))
    }
  }
  out
}
local_prov <- c(
  hash_dir(file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts"), "Erasmus MC OHDSI study JSON (SAS)"),
  hash_dir(file.path(Sys.getenv("IPB_DIR", "IpciBenchmark"), "cohorts"), "Erasmus MC GP study JSON (IpciBenchmark)")
)

# Zero look-ahead audit helper
find_lookahead <- function(obj) {
  found <- character(0)
  walk <- function(x, path = "") {
    if (!is.list(x)) return()
    if (!is.null(x$StartWindow) && is.list(x$StartWindow)) {
      en <- x$StartWindow$End
      if (is.list(en)) {
        coeff <- if (is.null(en$Coeff)) 1 else as.numeric(en$Coeff)
        days  <- if (is.null(en$Days)) Inf else as.numeric(en$Days)
        if ((is.infinite(days) && coeff > 0) || (!is.infinite(days) && days * coeff > 0)) {
          found <<- c(found, sprintf("%s:+%s", path, ifelse(is.infinite(days), "Inf", days * coeff)))
        }
      }
    }
    nms <- names(x)
    for (i in seq_along(x)) walk(x[[i]], paste0(path, "/", ifelse(is.null(nms), i, nms[i])))
  }
  walk(obj)
  found
}

# Load existing pkg CohortsToCreate.csv
coh_meta_path <- file.path(pkg_inst, "cohorts", "CohortsToCreate.csv")
existing_coh <- read.csv(coh_meta_path, stringsAsFactors = FALSE)
# Drop any prior 94xxx IPCI cohorts if re-running idempotently
existing_coh <- existing_coh[!(existing_coh$cohortId >= 94000L & existing_coh$cohortId < 95000L), , drop = FALSE]
existing_ids <- existing_coh$cohortId

# Deduplicate all 70 IPCI cohort slots
assigned_by_key <- list()  # key -> list(cohortId, cohortName, provenance, json, sql, is_new)
next_ipci_cid <- 94001L

clean_label <- function(tid, role, desc) {
  d <- gsub("\\s+", " ", trimws(desc))
  if (nchar(d) > 80) d <- paste0(substr(d, 1, 77), "...")
  sprintf("[IPCI] %s (%s)", d, role)
}

task_records <- list()
for (i in seq_len(nrow(man))) {
  tid <- man$task_id[i]
  td <- fromJSON(file.path(lit_root, "task_defs", paste0(tid, ".json")), simplifyVector = FALSE)
  mr <- meta_ipci[meta_ipci$task_id == tid, ][1, ]
  st <- td$settings

  role_info <- list()
  for (role in c("target", "outcome")) {
    jp <- file.path(lit_root, "cohorts", paste0(tid, "_", role, ".json"))
    sp <- file.path(lit_root, "cohorts", paste0(tid, "_", role, ".sql"))
    raw_js <- paste(readLines(jp, warn = FALSE, encoding = "UTF-8"), collapse = "\n")

    # Fix look-ahead caught in t2dm_metformin_to_glycemic_failure_1y target (+365d -> 0d)
    if (tid == "t2dm_metformin_to_glycemic_failure_1y" && role == "target") {
      raw_js <- sub(
        "Has T2DM diagnosis \\(any time prior or up to 365d after metformin start\\)",
        "Has T2DM diagnosis on or prior to metformin start (causal, 0 look-ahead)",
        raw_js
      )
      raw_js <- sub('"Days":\\s*365,\\s*\n\\s*"Coeff":\\s*1', '"Days": 0,\n              "Coeff": 1', raw_js)
    }
    obj <- fromJSON(raw_js, simplifyVector = FALSE)

    if (role == "target") {
      la <- find_lookahead(obj)
      if (length(la) > 0L) stop(sprintf("LOOKAHEAD FOUND in IPCI target %s: %s", tid, paste(la, collapse = ", ")))
    }

    h <- struct_hash(obj)
    has_sql_sidecar <- file.exists(sp)
    key <- if (has_sql_sidecar) paste0(h, "::SQL::", tid, "_", role) else h

    if (is.null(assigned_by_key[[key]])) {
      if (!has_sql_sidecar && h %in% names(pl_hash_to_id)) {
        cid <- as.integer(pl_hash_to_id[[h]])
        cname <- pl_id_to_name[[as.character(cid)]]
        prov <- sprintf("Stock PhenotypeLibrary #%d", cid)
        js_str <- raw_js
        sql_str <- CirceR::buildCohortQuery(
          CirceR::cohortExpressionFromJson(raw_js),
          CirceR::createGenerateOptions(generateStats = TRUE)
        )
        is_new <- !(cid %in% existing_ids)
      } else {
        cid <- next_ipci_cid
        next_ipci_cid <- next_ipci_cid + 1L
        desc <- if (role == "target") man$target_desc[i] else man$outcome_desc[i]
        cname <- clean_label(tid, role, desc)
        if (has_sql_sidecar) {
          prov <- "Custom multi-dialect OHDSI SQL (relative eGFR >=40% decline / ESRD)"
          js_str <- raw_js
          sql_str <- paste(readLines(sp, warn = FALSE, encoding = "UTF-8"), collapse = "\n")
        } else if (h %in% names(local_prov)) {
          prov <- local_prov[[h]]
          js_str <- raw_js
          sql_str <- CirceR::buildCohortQuery(
            CirceR::cohortExpressionFromJson(raw_js),
            CirceR::createGenerateOptions(generateStats = TRUE)
          )
        } else {
          prov <- if (mr$phenotype_availability == "lab_or_custom_rule") {
            "Custom lab-rule Circe JSON (IPCI GP)"
          } else {
            "GP-adapted / modified Circe JSON"
          }
          js_str <- raw_js
          sql_str <- CirceR::buildCohortQuery(
            CirceR::cohortExpressionFromJson(raw_js),
            CirceR::createGenerateOptions(generateStats = TRUE)
          )
        }
        is_new <- TRUE
      }

      # Verify 8-dialect SqlRender translation right here
      dialects <- c("spark", "postgresql", "redshift", "snowflake", "bigquery", "sql server", "oracle", "duckdb")
      for (d in dialects) {
        rendered <- SqlRender::render(
          sql_str,
          cdm_database_schema = "cdm", vocabulary_database_schema = "cdm",
          target_database_schema = "scratch", results_database_schema = "scratch",
          target_cohort_table = "ptc_test", target_cohort_id = cid,
          warnOnMissingParameters = FALSE
        )
        tr <- SqlRender::translate(rendered, targetDialect = d, tempEmulationSchema = "scratch")
        if (!nzchar(tr)) stop(sprintf("Empty translation for cohort %d in dialect %s", cid, d))
      }

      assigned_by_key[[key]] <- list(
        cohortId = cid, cohortName = cname, provenance = prov,
        json = js_str, sql = sql_str, is_new = is_new, has_sql_sidecar = has_sql_sidecar
      )
    }
    role_info[[role]] <- assigned_by_key[[key]]
  }

  # Compute transparent quality tier & score for colleague-friendly ordering (#1 = best start)
  ev <- as.numeric(mr$ipci_events)
  syauc <- as.numeric(mr$ipci_sy_auroc)
  er <- suppressWarnings(as.numeric(mr$ipci_early_ratio))
  if (is.na(er)) er <- 1.0
  zsite <- as.numeric(mr$ipci_pct_zero_sites)
  both_stock <- grepl("^Stock PhenotypeLibrary", role_info$target$provenance) &&
                grepl("^Stock PhenotypeLibrary", role_info$outcome$provenance)
  is_lab <- mr$phenotype_availability == "lab_or_custom_rule"
  grade <- mr$precedent_grade

  tier_num <- if (grade == "A" && !is_lab && ev >= 2400 && syauc < 0.64 && er <= 2.5 && zsite < 5.0) {
    1L  # Tier 1: Flagship Plug-and-Play GP Tasks
  } else if (grade == "A" && !is_lab) {
    2L  # Tier 2: Strong Core GP Tasks
  } else if (grade == "A" && is_lab) {
    3L  # Tier 3: Lab-Defined GP Tasks
  } else {
    4L  # Tier 4: Grade-B Real-World GP Benchmarks
  }
  # Within each tier, favor: both-stock PL bonus, low syAUC, low zero-sites, clean ER near 1, high log(events)
  # Lower sort_key = higher rank
  sort_key <- tier_num * 1000 +
    (if (role_info$outcome$has_sql_sidecar) 50 else 0) +
    (if (both_stock) -12 else 0) +
    (syauc - 0.50) * 120 +
    zsite * 0.6 +
    max(0, er - 1.5) * 4 -
    log10(max(100, ev)) * 6

  tier_label <- c(
    "Tier 1: Flagship Start-Here",
    "Tier 2: Strong Core GP",
    "Tier 3: Lab-Defined GP",
    "Tier 4: Grade-B Real-World GP"
  )[tier_num]

  task_records[[tid]] <- data.frame(
    taskId = tid,
    qualityTier = tier_label,
    precedentGrade = grade,
    validationLevel = mr$validation_level,
    domain = mr$domain,
    infoRegime = mr$info_regime,
    targetId = as.integer(role_info$target$cohortId),
    outcomeId = as.integer(role_info$outcome$cohortId),
    riskWindowStart = as.integer(st$risk_window_start_days),
    riskWindowEnd = as.integer(st$risk_window_end_days),
    washoutDays = as.integer(st$washout_period_days),
    removePriorOutcome = isTRUE(st$remove_subjects_with_prior_outcome),
    outcomeKind = ifelse(nzchar(mr$outcome_kind), mr$outcome_kind, "condition"),
    targetProvenance = role_info$target$provenance,
    outcomeProvenance = role_info$outcome$provenance,
    cohortMode = ifelse(role_info$outcome$has_sql_sidecar, "Circe JSON + Custom OHDSI SQL", "Pure Circe JSON"),
    targetDesc = man$target_desc[i],
    outcomeDesc = man$outcome_desc[i],
    namedScore = mr$named_score_or_study,
    primaryPmid = as.character(mr$primary_pmid),
    ipciVersionSPop = as.integer(round(as.numeric(mr$ipci_population))),
    ipciVersionSEvents = as.integer(round(ev)),
    ipciVersionSRatePct = round(as.numeric(mr$ipci_event_rate_pct), 2),
    ipciVersionSEarlyRatio = suppressWarnings(round(as.numeric(mr$ipci_early_ratio), 2)),
    ipciVersionSSiteYearAuroc = round(syauc, 3),
    ipciVersionSZeroSitesPct = round(zsite, 1),
    sortKey = sort_key,
    stringsAsFactors = FALSE
  )
}

tasks_df <- do.call(rbind, task_records)
tasks_df <- tasks_df[order(tasks_df$sortKey, tasks_df$taskId), ]
rownames(tasks_df) <- NULL
tasks_df$recommendedRank <- seq_len(nrow(tasks_df))
# Put recommendedRank right after taskId and drop sortKey
cols <- c("recommendedRank", "taskId", "qualityTier", "precedentGrade", "validationLevel",
          "domain", "infoRegime", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd",
          "washoutDays", "removePriorOutcome", "outcomeKind", "cohortMode",
          "targetProvenance", "outcomeProvenance", "targetDesc", "outcomeDesc",
          "namedScore", "primaryPmid",
          "ipciVersionSPop", "ipciVersionSEvents", "ipciVersionSRatePct",
          "ipciVersionSEarlyRatio", "ipciVersionSSiteYearAuroc", "ipciVersionSZeroSitesPct")
tasks_df <- tasks_df[, cols]

# Write all new cohorts into pkg/inst/cohorts/json/ and pkg/inst/cohorts/sql/
ipci_cids <- sort(unique(c(tasks_df$targetId, tasks_df$outcomeId)))
# Append ";ipci" to wave column for reused existing cohorts (idempotently)
existing_coh$wave <- gsub("(^|;)ipci(;|$)", "\\1", existing_coh$wave)
existing_coh$wave <- gsub("^;|;$", "", existing_coh$wave)
existing_coh$wave <- gsub(";;+", ";", existing_coh$wave)
reused_idx <- existing_coh$cohortId %in% ipci_cids
existing_coh$wave[reused_idx] <- ifelse(
  nzchar(existing_coh$wave[reused_idx]),
  paste0(existing_coh$wave[reused_idx], ";ipci"),
  "ipci"
)

new_meta_rows <- list()
for (k in names(assigned_by_key)) {
  item <- assigned_by_key[[k]]
  if (isTRUE(item$is_new)) {
    jrel <- sprintf("json/%d.json", item$cohortId)
    srel <- sprintf("sql/%d.sql", item$cohortId)
    writeLines(item$json, file.path(pkg_inst, "cohorts", jrel), useBytes = TRUE)
    writeLines(item$sql,  file.path(pkg_inst, "cohorts", srel), useBytes = TRUE)
    src_tag <- if (grepl("^Stock PhenotypeLibrary", item$provenance)) "PhenotypeLibrary_v3.37.0" else item$provenance
    new_meta_rows[[as.character(item$cohortId)]] <- data.frame(
      cohortId = item$cohortId,
      cohortName = item$cohortName,
      source = src_tag,
      wave = "ipci",
      stringsAsFactors = FALSE
    )
  }
}

# Update CohortsToCreate.csv
all_coh <- if (length(new_meta_rows) > 0L) rbind(existing_coh, do.call(rbind, new_meta_rows)) else existing_coh
all_coh <- all_coh[order(all_coh$cohortId), ]
rownames(all_coh) <- NULL
write.csv(all_coh, coh_meta_path, row.names = FALSE)

# Write pkg/inst/tasks/ipci.csv
write.csv(tasks_df, file.path(pkg_inst, "tasks", "ipci.csv"), row.names = FALSE)

# Update pkg/inst/tasks/waves.csv
waves_path <- file.path(pkg_inst, "tasks", "waves.csv")
waves <- read.csv(waves_path, stringsAsFactors = FALSE)
waves <- waves[waves$wave != "ipci", , drop = FALSE]
n_ipci_cohorts <- length(unique(c(tasks_df$targetId, tasks_df$outcomeId)))
ipci_row <- data.frame(
  wave = "ipci",
  title = "IPCI Dutch General Practice Confirmatory Battery (35 PASS_V3 Tasks)",
  description = "35 literature-grounded GP / primary-care prediction tasks (31 Grade A, 4 Grade B), 100% PASS_V3 verified on IPCI version S with 0 look-ahead targets, ranked #1-#35 by plug-and-play quality.",
  nTasks = nrow(tasks_df),
  nCohorts = n_ipci_cohorts,
  status = "ready",
  stringsAsFactors = FALSE
)
waves <- rbind(waves, ipci_row)
write.csv(waves, waves_path, row.names = FALSE)

cat(sprintf("SUCCESS: Bundled wave = 'ipci' (%d tasks, %d unique cohorts; %d newly added -> %d total cohorts in pkg/inst/)\n",
            nrow(tasks_df), n_ipci_cohorts, length(new_meta_rows), nrow(all_coh)))
cat("\n=== TOP 12 RANKED IPCI TASKS ===\n")
print(tasks_df[1:12, c("recommendedRank","taskId","qualityTier","targetId","outcomeId","ipciVersionSEvents","ipciVersionSSiteYearAuroc","ipciVersionSZeroSitesPct")], row.names = FALSE)
cat("\n=== TIER COUNTS ===\n")
print(table(tasks_df$qualityTier))
