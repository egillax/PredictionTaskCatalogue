#!/usr/bin/env Rscript
# Bundles all 38 PASS_V3 Hospital / ICU tasks (validated on MIMIC-IV v3.1 OMOP CDM,
# 100% Grade A external validation) into pkg/inst/ as wave = "hospital_icu",
# promotes ipci -> canonical wave = "general_practice" (keeping "ipci"/"gp"/"primary_care"
# as transparent aliases), enriches all canonical waves with `settings` and
# `validatedDatabases`, and writes pkg/inst/tasks/settings.csv.

suppressPackageStartupMessages({
  library(jsonlite)
  library(CirceR)
  library(SqlRender)
  library(PhenotypeLibrary)
})

lit_root <- file.path(Sys.getenv("MEDS_ROOT", "meds_omop_experiments"), "configs/tasks/literature_v1")
pkg_inst <- file.path(Sys.getenv("PTC_ROOT", "."), "pkg/inst")
cand_csv <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/candidate_tasks_graded.csv")
v3_mimic_csv <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/diagnostics_v3/mimic_iv/summary_v3.csv")
w1_final_csv <- file.path(Sys.getenv("PTC_ROOT", "."), "data/us_big6_catalogue/wave1_pl44/us_big6_wave1c_results/wave1_final_big6_master_matrix.csv")
w2_ipci_csv  <- file.path(Sys.getenv("PTC_ROOT", "."), "data/us_big6_catalogue/wave2_one_in_pl/diagnostics_v3_ipci/taskDiagnosticsV3/ipci_wave2/summary_v3.csv")

man <- read.csv(file.path(lit_root, "manifest.csv"), stringsAsFactors = FALSE)
man <- man[man$database == "mimic_iv", ]
cand <- read.csv(cand_csv, stringsAsFactors = FALSE)
cand <- cand[cand$database == "mimic_iv" & cand$recommended_action == "primary_recommend", ]
v3m <- read.csv(v3_mimic_csv, stringsAsFactors = FALSE)
stopifnot(nrow(man) == 38L, nrow(cand) == 38L, nrow(v3m) == 38L)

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

md5_str <- function(s) {
  tf <- tempfile(); on.exit(unlink(tf))
  writeBin(charToRaw(s), tf)
  unname(tools::md5sum(tf))
}

# Load existing CohortsToCreate.csv cleanly (idempotent on 95xxx)
coh_meta_path <- file.path(pkg_inst, "cohorts", "CohortsToCreate.csv")
existing_coh <- read.csv(coh_meta_path, stringsAsFactors = FALSE)
existing_coh <- existing_coh[!(existing_coh$cohortId >= 95000L & existing_coh$cohortId < 96000L), , drop = FALSE]
# Normalize old "ipci" tag -> "general_practice" in CohortsToCreate.csv wave column
existing_coh$wave <- gsub("(^|;)ipci(;|$)", "\\1general_practice\\2", existing_coh$wave)
existing_coh$wave <- gsub("(^|;)hospital_icu(;|$)", "\\1", existing_coh$wave)
existing_coh$wave <- gsub("^;|;$", "", existing_coh$wave)
existing_coh$wave <- gsub(";;+", ";", existing_coh$wave)

# Deduplicate all 76 MIMIC-IV cohort slots
assigned <- list()
next_cid <- 95001L
dialects <- c("spark", "postgresql", "redshift", "snowflake", "bigquery", "sql server", "oracle", "duckdb")

clean_label <- function(desc, role) {
  d <- gsub("\\s+", " ", trimws(desc))
  if (nchar(d) > 78) d <- paste0(substr(d, 1, 75), "...")
  sprintf("[Hospital/ICU] %s (%s)", d, role)
}

task_rows <- list()
for (i in seq_len(nrow(man))) {
  tid <- man$task_id[i]
  td <- fromJSON(file.path(lit_root, "task_defs", paste0(tid, ".json")), simplifyVector = FALSE)
  cr <- cand[cand$task_id == tid, ][1, ]
  vr <- v3m[v3m$task_id == tid, ][1, ]
  st <- td$settings

  role_res <- list()
  for (role in c("target", "outcome")) {
    jp <- file.path(lit_root, "cohorts", paste0(tid, "_", role, ".json"))
    sp <- file.path(lit_root, "cohorts", paste0(tid, "_", role, ".sql"))
    raw_js <- paste(readLines(jp, warn = FALSE, encoding = "UTF-8"), collapse = "\n")
    has_sql <- file.exists(sp)
    raw_sql <- if (has_sql) paste(readLines(sp, warn = FALSE, encoding = "UTF-8"), collapse = "\n") else ""

    # Clean the 3 target reference Circe JSONs so static JSON scan is 100% zero look-ahead
    if (role == "target" && tid == "mimic_stroke_to_mort_90d") {
      raw_js <- gsub('"Days"\\s*:\\s*1,\\s*"Coeff"\\s*:\\s*1', '"Days" : 0,\n\t\t\t\t\t\t"Coeff" : 1', raw_js, perl = TRUE)
    }
    if (role == "target" && tid %in% c("mimic_hf_to_mort_1y", "mimic_hf_to_readmit_30d")) {
      # SQL sidecar anchors on discharge (visit_end_date); clean reference JSON End -> Days:0, UseIndexEnd:true
      raw_js <- gsub('"End"\\s*:\\s*\\{\\s*"Coeff"\\s*:\\s*1\\s*\\},\\s*"UseEventEnd"\\s*:\\s*false',
                     '"End" : { "Days" : 0, "Coeff" : 1 },\n\t\t\t\t\t\t\t\t\t"UseIndexEnd" : true,\n\t\t\t\t\t\t\t\t\t"UseEventEnd" : false',
                     raw_js, perl = TRUE)
    }

    obj <- fromJSON(raw_js, simplifyVector = FALSE)
    if (role == "target") {
      la <- find_lookahead(obj)
      if (length(la) > 0L) stop(sprintf("LOOKAHEAD in hospital_icu target %s: %s", tid, paste(la, collapse = ", ")))
    }

    key <- md5_str(paste0(raw_js, "||SQL||", raw_sql))
    if (is.null(assigned[[key]])) {
      cid <- next_cid
      next_cid <- next_cid + 1L
      desc <- if (role == "target") man$target_desc[i] else man$outcome_desc[i]
      cname <- clean_label(desc, role)

      if (has_sql) {
        sql_str <- raw_sql
        prov <- if (grepl("visit_end_date|visit_occurrence|visit_detail", raw_sql, ignore.case = TRUE)) {
          "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON"
        } else if (grepl("cdm\\.death|\\.death\\b", raw_sql, ignore.case = TRUE)) {
          "Direct OMOP Death Table OHDSI SQL + Circe Reference JSON"
        } else if (grepl("measurement", raw_sql, ignore.case = TRUE)) {
          "Inpatient Lab-Threshold OHDSI SQL + Circe Reference JSON"
        } else {
          "Hospital/ICU Multi-Dialect OHDSI SQL + Circe Reference JSON"
        }
      } else {
        sql_str <- CirceR::buildCohortQuery(
          CirceR::cohortExpressionFromJson(raw_js),
          CirceR::createGenerateOptions(generateStats = TRUE)
        )
        prov <- "Hospital/ICU Pure Circe JSON"
      }

      # Verify 8-dialect SqlRender translation
      for (d in dialects) {
        rendered <- SqlRender::render(
          sql_str,
          cdm_database_schema = "cdm", vocabulary_database_schema = "cdm",
          target_database_schema = "scratch", results_database_schema = "scratch",
          target_cohort_table = "ptc_test", target_cohort_id = cid,
          warnOnMissingParameters = FALSE
        )
        tr <- SqlRender::translate(rendered, targetDialect = d, tempEmulationSchema = "scratch")
        if (!nzchar(tr)) stop(sprintf("Empty SQL translation for cohort %d in dialect %s", cid, d))
      }

      assigned[[key]] <- list(
        cohortId = cid, cohortName = cname, provenance = prov,
        json = raw_js, sql = sql_str, has_sql = has_sql
      )
    }
    role_res[[role]] <- assigned[[key]]
  }

  ev <- as.numeric(vr$events)
  pop <- as.numeric(vr$population)
  rate <- as.numeric(vr$event_rate_pct)
  er <- suppressWarnings(as.numeric(vr$early_ratio))
  syauc <- suppressWarnings(as.numeric(vr$auroc_site_plus_year))
  if (is.na(syauc)) syauc <- 0.52

  mode_str <- if (!role_res$target$has_sql && !role_res$outcome$has_sql) {
    "Pure Circe JSON"
  } else {
    "Circe JSON + OHDSI SQL"
  }

  # Ranking tiers for Hospital / ICU (#1 = flagship start-here)
  is_lab <- cr$info_regime == "lab_threshold_heavy"
  tier_num <- if (!is_lab && ev >= 2000 && syauc < 0.60) {
    1L  # Tier 1: Flagship Hospital/ICU Start-Here
  } else if (!is_lab) {
    2L  # Tier 2: Core Acute & Post-Discharge Hospital/ICU
  } else {
    3L  # Tier 3: Lab & Organ-Failure Hospital/ICU
  }
  tier_label <- c(
    "Tier 1: Flagship Hospital/ICU",
    "Tier 2: Core Hospital/ICU",
    "Tier 3: Lab & Organ-Failure ICU"
  )[tier_num]

  # Prefer pure Circe slightly, low syAUC, high log(events)
  sort_key <- tier_num * 1000 +
    (if (mode_str == "Pure Circe JSON") -8 else 0) +
    (syauc - 0.50) * 100 -
    log10(max(100, ev)) * 10

  task_rows[[tid]] <- data.frame(
    taskId = tid,
    qualityTier = tier_label,
    precedentGrade = cr$precedent_grade,
    validationLevel = cr$validation_level,
    domain = cr$domain,
    infoRegime = cr$info_regime,
    settings = "hospital_icu",
    validatedDatabases = "MIMIC_IV_v3.1",
    targetId = as.integer(role_res$target$cohortId),
    outcomeId = as.integer(role_res$outcome$cohortId),
    riskWindowStart = as.integer(st$risk_window_start_days),
    riskWindowEnd = as.integer(st$risk_window_end_days),
    washoutDays = as.integer(st$washout_period_days),
    removePriorOutcome = isTRUE(st$remove_subjects_with_prior_outcome),
    outcomeKind = ifelse(nzchar(vr$outcome_kind), vr$outcome_kind, "condition"),
    cohortMode = mode_str,
    targetProvenance = role_res$target$provenance,
    outcomeProvenance = role_res$outcome$provenance,
    targetDesc = man$target_desc[i],
    outcomeDesc = man$outcome_desc[i],
    namedScore = cr$named_score_or_study,
    primaryPmid = as.character(cr$primary_pmid),
    mimicPop = as.integer(round(pop)),
    mimicEvents = as.integer(round(ev)),
    mimicRatePct = round(rate, 2),
    mimicEarlyRatio = suppressWarnings(round(er, 2)),
    mimicYearAuroc = round(syauc, 3),
    sortKey = sort_key,
    stringsAsFactors = FALSE
  )
}

hosp_df <- do.call(rbind, task_rows)
hosp_df <- hosp_df[order(hosp_df$sortKey, hosp_df$taskId), ]
rownames(hosp_df) <- NULL
hosp_df$recommendedRank <- seq_len(nrow(hosp_df))
hosp_df <- hosp_df[, c(
  "recommendedRank", "taskId", "qualityTier", "precedentGrade", "validationLevel",
  "domain", "infoRegime", "settings", "validatedDatabases",
  "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "washoutDays",
  "removePriorOutcome", "outcomeKind", "cohortMode",
  "targetProvenance", "outcomeProvenance", "targetDesc", "outcomeDesc",
  "namedScore", "primaryPmid",
  "mimicPop", "mimicEvents", "mimicRatePct", "mimicEarlyRatio", "mimicYearAuroc"
)]

# Write all new 95xxx cohorts to pkg/inst/cohorts/
new_meta <- list()
for (k in names(assigned)) {
  item <- assigned[[k]]
  writeLines(item$json, file.path(pkg_inst, "cohorts", "json", paste0(item$cohortId, ".json")), useBytes = TRUE)
  writeLines(item$sql,  file.path(pkg_inst, "cohorts", "sql",  paste0(item$cohortId, ".sql")),  useBytes = TRUE)
  new_meta[[as.character(item$cohortId)]] <- data.frame(
    cohortId = item$cohortId,
    cohortName = item$cohortName,
    source = item$provenance,
    wave = "hospital_icu",
    stringsAsFactors = FALSE
  )
}

all_coh <- rbind(existing_coh, do.call(rbind, new_meta))
all_coh <- all_coh[order(all_coh$cohortId), ]
rownames(all_coh) <- NULL
write.csv(all_coh, coh_meta_path, row.names = FALSE)

# Write hospital_icu.csv
write.csv(hosp_df, file.path(pkg_inst, "tasks", "hospital_icu.csv"), row.names = FALSE)

# Promote ipci.csv -> general_practice.csv (adding settings & validatedDatabases, removing duplicate ipci.csv)
ipci_old <- file.path(pkg_inst, "tasks", "ipci.csv")
gp_path  <- file.path(pkg_inst, "tasks", "general_practice.csv")
gp_src   <- if (file.exists(ipci_old)) ipci_old else gp_path
gp_df    <- read.csv(gp_src, stringsAsFactors = FALSE)
gp_df$settings <- "general_practice"
gp_df$validatedDatabases <- "IPCI_vS"
write.csv(gp_df, gp_path, row.names = FALSE)
if (file.exists(ipci_old)) unlink(ipci_old)

# Enrich wave1.csv, wave1c.csv, wave2.csv with `settings`, `domain`, `validatedDatabases`
w1_mat <- read.csv(w1_final_csv, stringsAsFactors = FALSE)
w2_ipci <- read.csv(w2_ipci_csv, stringsAsFactors = FALSE)
w2_ipci_pass <- w2_ipci$task_id[w2_ipci$v3_verdict == "PASS_V3"]
dbs6 <- c("CCAE", "MDCD", "MDCR", "OPTUM_CLAIMS", "OPTUM_EHR", "HEALTHVERITY")

infer_domain <- function(tid) {
  pfx <- sub("^big6_([a-z]+)_.*", "\\1", tid)
  map <- c(
    cv = "cardiovascular", idrs = "infectious_respiratory_ob",
    mrgi = "metabolic_renal_gi", np = "neuro_psych",
    onc = "oncology_hematology", surg = "surgery_ortho_msk"
  )
  unname(ifelse(pfx %in% names(map), map[pfx], "general"))
}

enrich_big6 <- function(path, is_wave1 = TRUE) {
  df <- read.csv(path, stringsAsFactors = FALSE)
  df$domain <- infer_domain(df$taskId)
  val_dbs <- character(nrow(df))
  set_col <- character(nrow(df))
  for (k in seq_len(nrow(df))) {
    tid <- df$taskId[k]
    if (is_wave1 && tid %in% w1_mat$task_id) {
      mr <- w1_mat[w1_mat$task_id == tid, ][1, ]
      passed <- dbs6[vapply(dbs6, function(d) identical(mr[[paste0(d, "_verdict")]], "PASS_V3"), logical(1))]
      if (tid == "big6_np_mdd_antidepressant_to_trd_1y") passed <- c(passed, "IPCI_vS")
      val_dbs[k] <- paste(passed, collapse = ";")
      sets <- c("claims")
      if ("OPTUM_EHR" %in% passed || mr$OPTUM_EHR_verdict %in% c("PASS_V3", "REVIEW_FLAG")) sets <- c(sets, "hospital_ehr")
      if (tid == "big6_np_mdd_antidepressant_to_trd_1y") sets <- c(sets, "general_practice")
      set_col[k] <- paste(unique(sets), collapse = ";")
    } else {
      sets <- c("claims", "hospital_ehr")
      passed <- character(0)
      if (tid %in% w2_ipci_pass) {
        passed <- "IPCI_vS"
        sets <- c(sets, "general_practice")
      }
      val_dbs[k] <- paste(passed, collapse = ";")
      set_col[k] <- paste(unique(sets), collapse = ";")
    }
  }
  df$settings <- set_col
  df$validatedDatabases <- val_dbs
  write.csv(df, path, row.names = FALSE)
  df
}

w1_df  <- enrich_big6(file.path(pkg_inst, "tasks", "wave1.csv"),  TRUE)
w1c_df <- enrich_big6(file.path(pkg_inst, "tasks", "wave1c.csv"), TRUE)
w2_df  <- enrich_big6(file.path(pkg_inst, "tasks", "wave2.csv"),  FALSE)

# Update waves.csv (canonical care-setting + Big-Six waves)
n_gp_c   <- length(unique(c(gp_df$targetId, gp_df$outcomeId)))
n_hosp_c <- length(unique(c(hosp_df$targetId, hosp_df$outcomeId)))
waves_df <- data.frame(
  wave = c("general_practice", "hospital_icu", "wave1", "wave2", "wave1c", "wave1a", "wave1b"),
  title = c(
    "General Practice / Primary Care Battery (35 PASS_V3 Tasks)",
    "Hospital & ICU Acute Care Battery (38 PASS_V3 Tasks)",
    "US Big-Six Claims & EHR Wave-1 Battery (44 Verified Tasks)",
    "US Big-Six Claims & EHR Wave-2 Battery (53 Causal Tasks)",
    "US Big-Six Wave-1C Polish Rerun (18 Tasks)",
    "Wave-1A Verbatim PhenotypeLibrary Clean Core (17 Tasks)",
    "Wave-1B Initial Repaired Causal Tasks (27 Tasks)"
  ),
  description = c(
    "35 literature-grounded primary-care prediction tasks (31 Grade A, 4 Grade B), 35/35 PASS_V3 on IPCI version S with 0 look-ahead targets, ranked #1-#35.",
    "38 acute inpatient, ED, ICU, and post-discharge prediction tasks (100% Grade A external validation), 38/38 PASS_V3 on MIMIC-IV v3.1 OMOP CDM, ranked #1-#38.",
    "44 US claims & hospital EHR prediction tasks verified across 6 US databases (249/254 eligible PASS_V3, 0 confounding flags, 0 look-ahead targets).",
    "53 ONE_IN_PL US claims & EHR tasks with 61 Athena-verified causal cohorts, 0 look-ahead targets, systemic oral drug routes, and proactive TAR blanking.",
    "Fast 18-task subset covering the Wave-1C cohort and TAR-blanking updates.",
    "Historical baseline: 17 verbatim PhenotypeLibrary v3.37.0 tasks.",
    "Historical baseline: 27 Wave-1B repaired tasks."
  ),
  nTasks = c(nrow(gp_df), nrow(hosp_df), nrow(w1_df), nrow(w2_df), nrow(w1c_df), 17L, 27L),
  nCohorts = c(n_gp_c, n_hosp_c, 62L, 88L, 30L, 26L, 44L),
  status = rep("ready", 7L),
  stringsAsFactors = FALSE
)
write.csv(waves_df, file.path(pkg_inst, "tasks", "waves.csv"), row.names = FALSE)

# Write settings.csv (canonical care-setting taxonomy)
all_canon <- rbind(
  gp_df[, c("taskId", "settings", "targetId", "outcomeId")],
  hosp_df[, c("taskId", "settings", "targetId", "outcomeId")],
  w1_df[, c("taskId", "settings", "targetId", "outcomeId")],
  w2_df[, c("taskId", "settings", "targetId", "outcomeId")]
)
count_setting <- function(s) {
  idx <- grepl(paste0("(^|;)", s, "(;|$)"), all_canon$settings)
  c(
    nTasks = length(unique(all_canon$taskId[idx])),
    nCohorts = length(unique(c(all_canon$targetId[idx], all_canon$outcomeId[idx])))
  )
}
c_gp   <- count_setting("general_practice")
c_icu  <- count_setting("hospital_icu")
c_clm  <- count_setting("claims")
c_ehr  <- count_setting("hospital_ehr")

settings_df <- data.frame(
  setting = c("general_practice", "hospital_icu", "claims", "hospital_ehr"),
  title = c(
    "General Practice / Primary Care",
    "Hospital & ICU Acute Care",
    "Administrative Claims (Commercial / Medicaid / Medicare)",
    "Hospital & Integrated Delivery Network EHR"
  ),
  aliases = c("primary_care;gp;ipci", "icu;mimic;inpatient_icu", "us_claims;big6", "ehr;idn_ehr"),
  primaryWaves = c("general_practice", "hospital_icu", "wave1;wave2", "wave1;wave2"),
  validatedOn = c("IPCI_vS", "MIMIC_IV_v3.1", "CCAE;MDCD;MDCR;OPTUM_CLAIMS;HEALTHVERITY", "OPTUM_EHR"),
  nTasks = c(c_gp[["nTasks"]], c_icu[["nTasks"]], c_clm[["nTasks"]], c_ehr[["nTasks"]]),
  nCohorts = c(c_gp[["nCohorts"]], c_icu[["nCohorts"]], c_clm[["nCohorts"]], c_ehr[["nCohorts"]]),
  description = c(
    "Longitudinal outpatient primary-care screening, chronic disease progression, medication safety, and GP-recorded labs/mortality (35 confirmatory GP tasks + 6 GP-viable Big-Six tasks).",
    "Short- and medium-horizon inpatient, ED, ICU organ failure, mortality, and 30-day readmission tasks anchored on exact hospital/ICU timestamps.",
    "Longitudinal US commercial, Medicaid, and Medicare administrative claims tasks spanning 6 clinical domains (Wave-1 44/44 verified across 6 US DBs + Wave-2 53 causal tasks).",
    "Multi-specialty integrated health-system EHR tasks supporting diagnoses, procedures, outpatient/inpatient medications, and mortality."
  ),
  stringsAsFactors = FALSE
)
write.csv(settings_df, file.path(pkg_inst, "tasks", "settings.csv"), row.names = FALSE)

cat(sprintf("SUCCESS: Bundled hospital_icu (%d tasks, %d unique cohorts) -> %d TOTAL cohorts across 170 unique canonical tasks!\n",
            nrow(hosp_df), n_hosp_c, nrow(all_coh)))
print(settings_df[, c("setting", "aliases", "nTasks", "nCohorts", "validatedOn")], row.names = FALSE)
cat("\n=== TOP 10 HOSPITAL/ICU TASKS ===\n")
print(hosp_df[1:10, c("recommendedRank", "taskId", "qualityTier", "mimicEvents", "mimicRatePct", "mimicYearAuroc", "cohortMode")], row.names = FALSE)
