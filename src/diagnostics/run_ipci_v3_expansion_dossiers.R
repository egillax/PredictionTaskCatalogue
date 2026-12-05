#!/usr/bin/env Rscript
# Runs full TaskDiagnosticsV3 (Modules 1-7, aggregate-only, minCellCount=5) directly on the
# ACTUAL on-disk Milestone 2 Circe JSONs for the 10 newly added IPCI expansion tasks + updated pad_to_mace_3y,
# then cleanly merges the results into data/confirmatory_selection/diagnostics_v3/ipci/*.csv (35/35 IPCI tasks!).
#
# Run with:
#   systemd-run --user --scope -p MemoryMax=3500M -p MemorySwapMax=0 Rscript --vanilla src/diagnostics/run_ipci_v3_expansion_dossiers.R

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

MIN_CELL_COUNT <- 5L
MEDS_ROOT <- Sys.getenv("MEDS_ROOT", "meds_omop_experiments")
LIT_ROOT  <- file.path(MEDS_ROOT, "configs/tasks/literature_v1")
OUT_DIR   <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/diagnostics_v3/ipci")
SCRATCH_DB <- "/tmp/ptc_diag_v3_exp11.duckdb"
SPILL_DIR  <- "/tmp/duckdb_ptc_spill"
dir.create(SPILL_DIR, recursive = TRUE, showWarnings = FALSE)
unlink(SCRATCH_DB)

con <- dbConnect(duckdb(), dbdir = SCRATCH_DB, config = list(
  memory_limit = "2200MB", threads = "2", preserve_insertion_order = "false", temp_directory = SPILL_DIR
))
on.exit({ try(dbDisconnect(con, shutdown = TRUE), silent = TRUE); unlink(SCRATCH_DB) }, add = TRUE)

dbExecute(con, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))
dbExecute(con, "CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

DB_LAST_DATE <- as.character(dbGetQuery(con, "SELECT MAX(observation_period_end_date) AS d FROM cdm.main.observation_period")$d[1])
suppress_small <- function(x) ifelse(!is.na(x) & x > 0 & x < MIN_CELL_COUNT, -MIN_CELL_COUNT, x)

entry_concept_items <- function(json_str) {
  expr <- fromJSON(json_str, simplifyVector = FALSE)
  ids <- unlist(lapply(expr$PrimaryCriteria$CriteriaList, function(crit) lapply(crit, function(x) x$CodesetId)))
  rows <- lapply(expr$ConceptSets, function(set) {
    if (!set$id %in% ids) return(NULL)
    do.call(rbind, lapply(set$expression$items, function(item) {
      data.frame(
        concept_id = as.numeric(item$concept$CONCEPT_ID),
        include_descendants = as.integer(isTRUE(item$includeDescendants)),
        is_excluded = as.integer(isTRUE(item$isExcluded))
      )
    }))
  })
  res <- do.call(rbind, rows)
  if (is.null(res) || nrow(res) == 0) return(NULL)
  unique(res)
}

cohort_meta <- list()
cache_cid <- list()
next_cid <- 100L

materialize_json <- function(json_rel) {
  fpath <- file.path(MEDS_ROOT, json_rel)
  key <- as.character(tools::md5sum(fpath))
  if (!is.null(cache_cid[[key]])) return(cache_cid[[key]])
  cid <- next_cid; next_cid <<- next_cid + 1L
  txt <- paste(readLines(fpath, warn = FALSE), collapse = "\n")
  sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(txt), CirceR::createGenerateOptions(generateStats = FALSE))
  sql <- SqlRender::render(sql, cdm_database_schema = "cdm.main", vocabulary_database_schema = "cdm.main",
                           results_database_schema = "main", target_database_schema = "main",
                           target_cohort_table = "work_cohorts", target_cohort_id = cid, warnOnMissingParameters = FALSE)
  sql <- SqlRender::translate(sql, targetDialect = "duckdb")
  for (s in SqlRender::splitSql(sql)) { s <- trimws(s); if (nzchar(s)) dbExecute(con, s) }
  cohort_meta[[as.character(cid)]] <<- list(cid = cid, items = entry_concept_items(txt))
  cache_cid[[key]] <<- cid
  cid
}

build_concept_set_table <- function(items_df) {
  dbExecute(con, "DROP TABLE IF EXISTS cs_items; DROP TABLE IF EXISTS cs_ids;")
  if (is.null(items_df) || nrow(items_df) == 0) return(character(0))
  dbWriteTable(con, "cs_items", items_df, temporary = TRUE, overwrite = TRUE)
  dbExecute(con, "
    CREATE TEMP TABLE cs_ids AS
    SELECT DISTINCT c.concept_id, c.domain_id
    FROM (
      SELECT a.descendant_concept_id AS concept_id FROM cs_items i
      JOIN cdm.main.concept_ancestor a ON a.ancestor_concept_id = i.concept_id
      WHERE i.include_descendants = 1 AND i.is_excluded = 0
      UNION ALL
      SELECT i.concept_id FROM cs_items i WHERE i.include_descendants = 0 AND i.is_excluded = 0
    ) inc
    JOIN cdm.main.concept c ON c.concept_id = inc.concept_id
    WHERE c.concept_id NOT IN (
      SELECT a.descendant_concept_id FROM cs_items i
      JOIN cdm.main.concept_ancestor a ON a.ancestor_concept_id = i.concept_id
      WHERE i.include_descendants = 1 AND i.is_excluded = 1
      UNION ALL
      SELECT i.concept_id FROM cs_items i WHERE i.include_descendants = 0 AND i.is_excluded = 1
    )
  ")
  dbGetQuery(con, "SELECT DISTINCT domain_id FROM cs_ids")$domain_id
}

compute_index_codes <- function(task_id, role, cid, sample_tbl) {
  meta <- cohort_meta[[as.character(cid)]]
  if (is.null(meta) || is.null(meta$items)) return(NULL)
  domains <- build_concept_set_table(meta$items)
  dom_map <- list(
    Condition   = c("condition_occurrence", "condition_concept_id", "condition_source_value", "condition_start_date"),
    Drug        = c("drug_exposure", "drug_concept_id", "drug_source_value", "drug_exposure_start_date"),
    Measurement = c("measurement", "measurement_concept_id", "measurement_source_value", "measurement_date"),
    Procedure   = c("procedure_occurrence", "procedure_concept_id", "procedure_source_value", "procedure_date"),
    Observation = c("observation", "observation_concept_id", "observation_source_value", "observation_date")
  )
  use_doms <- intersect(domains, names(dom_map))
  if (length(use_doms) == 0) return(NULL)
  parts <- vapply(use_doms, function(d) {
    m <- dom_map[[d]]
    sprintf("
      SELECT r.person_id AS subject_id, r.%s AS concept_id, COALESCE(CAST(r.%s AS VARCHAR), '') AS source_val
      FROM cdm.main.%s r
      JOIN %s s ON s.subject_id = r.person_id AND r.%s = s.event_dt
      JOIN cs_ids cs ON cs.concept_id = r.%s
    ", m[2], m[3], m[1], sample_tbl, m[4], m[2])
  }, character(1))
  q <- sprintf("
    WITH hits AS (%s),
    tot AS (SELECT COUNT(DISTINCT subject_id) AS n_tot FROM %s)
    SELECT h.concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
           STRING_AGG(DISTINCT NULLIF(h.source_val, ''), ', ') FILTER (WHERE h.source_val != '') AS sample_source_vals,
           COUNT(DISTINCT h.subject_id) AS n_persons,
           ROUND(100.0 * COUNT(DISTINCT h.subject_id) / NULLIF((SELECT n_tot FROM tot), 0), 2) AS pct_of_sample
    FROM hits h JOIN cdm.main.concept c ON c.concept_id = h.concept_id
    GROUP BY 1, 2, 3, 4 ORDER BY n_persons DESC LIMIT 10
  ", paste(parts, collapse = " UNION ALL "), sample_tbl)
  df <- dbGetQuery(con, q)
  if (nrow(df) == 0) return(NULL)
  df$sample_source_vals <- substr(ifelse(is.na(df$sample_source_vals), "", df$sample_source_vals), 1, 80)
  df$n_persons <- suppress_small(df$n_persons)
  cbind(task_id = task_id, role = role, cohort_id = cid, df, stringsAsFactors = FALSE)
}

compute_orphans <- function(task_id, role, cid, kw_regex) {
  if (!nzchar(kw_regex)) return(NULL)
  meta <- cohort_meta[[as.character(cid)]]
  if (is.null(meta) || is.null(meta$items)) return(NULL)
  domains <- build_concept_set_table(meta$items)
  dom_filter <- if (length(domains)) paste0("AND c.domain_id IN (", paste(sprintf("'%s'", domains), collapse = ","), ")") else ""
  q <- sprintf("
    SELECT c.concept_id, c.concept_name, c.domain_id, c.vocabulary_id, cc.person_count
    FROM cdm.main.concept_counts cc JOIN cdm.main.concept c ON c.concept_id = cc.concept_id
    WHERE c.standard_concept = 'S' AND cc.person_count >= 500 %s
      AND REGEXP_MATCHES(LOWER(c.concept_name), '%s')
      AND c.concept_id NOT IN (SELECT concept_id FROM cs_ids)
    ORDER BY cc.person_count DESC LIMIT 8
  ", dom_filter, kw_regex)
  df <- tryCatch(dbGetQuery(con, q), error = function(e) data.frame())
  if (nrow(df) == 0) return(NULL)
  df$person_count <- suppress_small(df$person_count)
  cbind(task_id = task_id, role = role, cohort_id = cid, df, stringsAsFactors = FALSE)
}

compute_temporal_profile <- function(task_id, sample_tbl) {
  n_samp <- dbGetQuery(con, sprintf("SELECT COUNT(*) AS n FROM %s", sample_tbl))$n[1]
  if (n_samp == 0) return(NULL)
  q_cond <- sprintf("
    WITH ev AS (
      SELECT s.subject_id, co.condition_concept_id AS concept_id,
             CASE WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                  WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                  WHEN co.condition_start_date = s.event_dt THEN 'day0'
                  WHEN co.condition_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
             END AS win
      FROM %s s JOIN cdm.main.condition_occurrence co ON co.person_id = s.subject_id
       AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
    )
    SELECT 'Condition' AS domain, e.concept_id, c.concept_name,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / %d, 1) AS pct_m365_m31,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / %d, 1) AS pct_m30_m1,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / %d, 1) AS pct_day0,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / %d, 1) AS pct_p1_p30,
           COUNT(DISTINCT subject_id) AS any_n
    FROM ev e JOIN cdm.main.concept c ON c.concept_id = e.concept_id
    WHERE e.win IS NOT NULL GROUP BY 1, 2, 3 ORDER BY pct_day0 DESC, pct_m30_m1 DESC, any_n DESC LIMIT 8
  ", sample_tbl, n_samp, n_samp, n_samp, n_samp)
  q_drug <- sprintf("
    WITH ev AS (
      SELECT s.subject_id, ca.ancestor_concept_id AS concept_id,
             CASE WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                  WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                  WHEN d.drug_exposure_start_date = s.event_dt THEN 'day0'
                  WHEN d.drug_exposure_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
             END AS win
      FROM %s s JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
       AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
      JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
      JOIN cdm.main.concept ac ON ca.ancestor_concept_id = ac.concept_id AND ac.vocabulary_id = 'ATC' AND ac.concept_class_id = 'ATC 4th'
    )
    SELECT 'Drug_ATC4' AS domain, e.concept_id, c.concept_name,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / %d, 1) AS pct_m365_m31,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / %d, 1) AS pct_m30_m1,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / %d, 1) AS pct_day0,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / %d, 1) AS pct_p1_p30,
           COUNT(DISTINCT subject_id) AS any_n
    FROM ev e JOIN cdm.main.concept c ON c.concept_id = e.concept_id
    WHERE e.win IS NOT NULL GROUP BY 1, 2, 3 ORDER BY pct_day0 DESC, pct_p1_p30 DESC, any_n DESC LIMIT 6
  ", sample_tbl, n_samp, n_samp, n_samp, n_samp)
  df <- rbind(dbGetQuery(con, q_cond), dbGetQuery(con, q_drug))
  if (nrow(df) == 0) return(NULL)
  df$any_n <- suppress_small(df$any_n)
  cbind(task_id = task_id, df, stringsAsFactors = FALSE)
}

compute_site_year_auroc <- function(cell_df) {
  if (nrow(cell_df) == 0 || sum(cell_df$pos) < 20 || sum(cell_df$neg) < 20) return(NA_real_)
  set.seed(20261126); K <- 5L
  split_counts <- function(cnt_vec) {
    mat <- matrix(0L, nrow = length(cnt_vec), ncol = K)
    for (i in seq_along(cnt_vec)) { n <- as.integer(cnt_vec[i]); if (n <= 0L) next; base <- n %/% K; rem <- n %% K; mat[i,] <- base; if (rem > 0L) mat[i, sample.int(K, rem)] <- base + 1L }
    mat
  }
  pos_f <- split_counts(cell_df$pos); neg_f <- split_counts(cell_df$neg)
  w_auc <- function(sc, pw, nw) {
    keep <- (pw + nw) > 0; sc <- sc[keep]; pw <- as.numeric(pw[keep]); nw <- as.numeric(nw[keep])
    if (sum(pw) == 0 || sum(nw) == 0) return(NA_real_)
    ord <- order(sc); sc <- sc[ord]; pw <- pw[ord]; nw <- nw[ord]
    g <- cumsum(c(TRUE, diff(sc) != 0)); p_g <- as.numeric(tapply(pw, g, sum)); n_g <- as.numeric(tapply(nw, g, sum))
    sum(p_g * (c(0, cumsum(n_g)[-length(n_g)]) + 0.5 * n_g)) / (sum(pw) * sum(nw))
  }
  logit <- function(p) log(pmin(pmax(p, 1e-6), 1 - 1e-6) / (1 - pmin(pmax(p, 1e-6), 1 - 1e-6)))
  aucs <- sapply(seq_len(K), function(k) {
    p_tr <- rowSums(pos_f[, -k, drop = FALSE]); n_tr <- rowSums(neg_f[, -k, drop = FALSE])
    p0 <- (sum(p_tr) + 1) / (sum(p_tr + n_tr) + 2)
    sr <- (tapply(p_tr, cell_df$care_site_id, sum) + 20 * p0) / (tapply(p_tr + n_tr, cell_df$care_site_id, sum) + 20)
    yr <- (tapply(p_tr, cell_df$idx_yr, sum) + 20 * p0) / (tapply(p_tr + n_tr, cell_df$idx_yr, sum) + 20)
    w_auc(logit(sr[as.character(cell_df$care_site_id)]) + logit(yr[as.character(cell_df$idx_yr)]) - logit(p0), pos_f[, k], neg_f[, k])
  })
  round(mean(aucs, na.rm = TRUE), 4)
}

compute_m7 <- function(task_id, case_tbl, elig_tbl) {
  out <- list(audit_type = "", metric_summary = "", flag = "")
  if (task_id == "lab_ckd3_to_hyperkalemia_lab_3y") {
    r <- dbGetQuery(con, sprintf("
      SELECT COUNT(*) AS n_rows,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.05), 2) AS p05,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.50), 2) AS p50,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.95), 2) AS p95,
             ROUND(100.0 * SUM(CASE WHEN m.unit_concept_id = 8753 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_mmol
      FROM %s s JOIN cdm.main.measurement m ON m.person_id = s.subject_id
       AND m.measurement_concept_id = 3005456 AND m.measurement_date = s.event_dt AND m.value_as_number >= 5.5
    ", case_tbl))
    out <- list(
      audit_type = "lab_etl_audit",
      metric_summary = sprintf("Outcome K+ (LOINC 3005456): %.1f%% mmol/L (unit 8753), quantiles p05=%.2f / p50=%.2f / p95=%.2f mmol/L (prior K+>=5.5 excluded at baseline)",
                               r$pct_mmol[1], r$p05[1], r$p50[1], r$p95[1]),
      flag = ""
    )
  } else if (task_id == "adults_routine_labs_to_cirrhosis_5y") {
    r <- dbGetQuery(con, sprintf("
      SELECT COUNT(*) AS n_rows,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.05), 1) AS p05,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.50), 1) AS p50,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.95), 1) AS p95,
             ROUND(100.0 * SUM(CASE WHEN m.unit_concept_id = 8749 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_umol
      FROM (SELECT subject_id, idx_dt FROM %s ORDER BY HASH(subject_id) LIMIT 5000) e
      JOIN cdm.main.measurement m ON m.person_id = e.subject_id
       AND m.measurement_concept_id = 40762887 AND m.measurement_date = e.idx_dt AND m.value_as_number IS NOT NULL
    ", elig_tbl))
    out <- list(
      audit_type = "lab_etl_audit",
      metric_summary = sprintf("Baseline Creatinine (LOINC 40762887): %.1f%% umol/L (unit 8749), quantiles p05=%.1f / p50=%.1f / p95=%.1f umol/L",
                               r$pct_umol[1], r$p05[1], r$p50[1], r$p95[1]),
      flag = ""
    )
  } else if (task_id == "oac_new_user_to_gi_bleed_3y") {
    r <- dbGetQuery(con, sprintf("
      WITH tot AS (SELECT COUNT(*) AS n FROM %s),
      ppi AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
         AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 14 DAY AND s.event_dt + INTERVAL 30 DAY
        JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id IN (21600095, 21601031)
      ),
      hosp AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.visit_occurrence v ON v.person_id = s.subject_id
         AND s.event_dt BETWEEN v.visit_start_date - INTERVAL 7 DAY AND v.visit_end_date + INTERVAL 7 DAY
        WHERE v.visit_concept_id IN (9201, 9203, 262)
      )
      SELECT (SELECT n FROM tot) AS ns, (SELECT COUNT(*) FROM ppi) AS n_ppi, (SELECT COUNT(*) FROM hosp) AS n_hosp
    ", case_tbl, case_tbl, case_tbl))
    out <- list(
      audit_type = "proxy_corroboration",
      metric_summary = sprintf("GI bleed clinical corroboration: %.1f%% PPI/iron Rx within [-14..+30d]; %.1f%% ED/Inpatient visit within +/-7d",
                               100 * r$n_ppi[1] / max(1, r$ns[1]), 100 * r$n_hosp[1] / max(1, r$ns[1])),
      flag = ""
    )
  } else if (task_id == "herpes_zoster_to_phn_180d") {
    r <- dbGetQuery(con, sprintf("
      WITH tot AS (SELECT COUNT(*) AS n FROM %s),
      neuro_rx AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
         AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 14 DAY AND s.event_dt + INTERVAL 30 DAY
        JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id IN (21604427, 21604687, 21604254, 21604303)
      )
      SELECT (SELECT n FROM tot) AS ns, (SELECT COUNT(*) FROM neuro_rx) AS nr
    ", case_tbl, case_tbl))
    out <- list(
      audit_type = "proxy_corroboration",
      metric_summary = sprintf("PHN corroborated by neuropathic pain / analgesic Rx (gabapentinoids/TCAs/opioids/analgesics) within [-14..+30d]: %.1f%%",
                               100 * r$nr[1] / max(1, r$ns[1])),
      flag = ""
    )
  }
  out
}

# 10 newly added IPCI tasks + refreshed pad_to_mace_3y (with +442774 Intermittent claudication)
tasks_run <- list(
  list("adults50_to_major_osteoporotic_fracture_5y", "acute",   "", "fracture of femur|fracture of hip|vertebral fracture|fracture of radius|fracture of humerus"),
  list("adults50_to_colorectal_cancer_5y",           "chronic", "", "malignant.*colon|malignant.*rectum|colorectal.*malign|colorectal cancer"),
  list("incident_t2dm_to_af_5y",                     "chronic", "type 2 diabetes", "atrial fibrillation|atrial flutter"),
  list("t2dm_to_stroke_5y",                          "acute",   "type 2 diabetes", "cerebral infarction|ischemic stroke|cerebrovascular accident"),
  list("adults_to_hip_fracture_3y",                  "acute",   "", "fracture of femur|fracture of hip|neck of femur"),
  list("oac_new_user_to_gi_bleed_3y",                "acute",   "apixaban|rivaroxaban|dabigatran|edoxaban|acenocoumarol|phenprocoumon", "gastrointestinal hemorrhage|gastrointestinal bleeding|melena|hematemesis"),
  list("lab_ckd3_to_hyperkalemia_lab_3y",            "acute",   "glomerular filtration", "potassium.*blood|potassium.*serum"),
  list("adults_routine_labs_to_cirrhosis_5y",        "chronic", "creatinine.*serum|creatinine.*blood", "cirrhosis of liver|hepatic cirrhosis"),
  list("t2dm_to_diabetic_neuropathy_5y",             "chronic", "type 2 diabetes", "diabetic neuropathy|neuropathy due to diabetes|polyneuropathy"),
  list("herpes_zoster_to_phn_180d",                  "acute",   "herpes zoster|shingles", "postherpetic"),
  list("pad_to_mace_3y",                             "acute",   "peripheral vascular|peripheral arterial|claudication", "myocardial infarction|cerebral infarction|ischemic stroke")
)

cli_args <- commandArgs(trailingOnly = TRUE)
if (length(cli_args) > 0) {
  tasks_run <- Filter(function(x) x[[1]] %in% cli_args, tasks_run)
  stopifnot(length(tasks_run) > 0)
}

new_summary <- list(); new_codes <- list(); new_orphans <- list(); new_temporal <- list(); new_visits <- list()

cat(sprintf("=== RUNNING FULL V3 (M1-M7) ON %d EXPANSION/UPDATED ON-DISK IPCI TASKS ===\n", length(tasks_run)))
for (sp in tasks_run) {
  tid <- sp[[1]]; okind <- sp[[2]]; t_kw <- sp[[3]]; o_kw <- sp[[4]]
  t0 <- Sys.time()
  td <- fromJSON(file.path(LIT_ROOT, "task_defs", paste0(tid, ".json")))
  st <- td$settings
  t_cid <- materialize_json(td$inputs$target_json)
  o_cid <- materialize_json(td$inputs$outcome_json)
  tar_start <- as.integer(st$risk_window_start_days)
  tar_end   <- as.integer(st$risk_window_end_days)
  washout   <- as.integer(st$washout_period_days)
  rm_prior  <- isTRUE(st$remove_subjects_with_prior_outcome)

  prior_clause <- if (rm_prior) {
    sprintf("AND NOT EXISTS (SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = %d AND o.subject_id = t.subject_id AND o.cohort_start_date < t.idx_dt + INTERVAL %d DAY)", o_cid, tar_start)
  } else ""

  dbExecute(con, "DROP TABLE IF EXISTS diag_ev; DROP TABLE IF EXISTS samp_t; DROP TABLE IF EXISTS samp_o;")
  dbExecute(con, sprintf("
    CREATE TEMP TABLE diag_ev AS
    WITH t_first AS (SELECT subject_id, MIN(cohort_start_date) AS idx_dt FROM work_cohorts WHERE cohort_definition_id = %d GROUP BY subject_id),
    t_elig AS (
      SELECT t.subject_id, t.idx_dt, op.observation_period_start_date AS op_start, op.observation_period_end_date AS op_end,
             p.care_site_id, p.gender_concept_id, (EXTRACT(YEAR FROM t.idx_dt) - p.year_of_birth)::INT AS age_at_idx,
             EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr
      FROM t_first t
      JOIN cdm.main.observation_period op ON t.subject_id = op.person_id
       AND t.idx_dt >= op.observation_period_start_date + INTERVAL %d DAY AND t.idx_dt <= op.observation_period_end_date
      JOIN cdm.main.person p ON t.subject_id = p.person_id
      WHERE 1=1 %s
    ),
    o_first AS (
      SELECT e.subject_id, MIN(o.cohort_start_date) AS ev_dt
      FROM t_elig e JOIN work_cohorts o ON o.cohort_definition_id = %d AND o.subject_id = e.subject_id
       AND o.cohort_start_date >= e.idx_dt + INTERVAL %d DAY
       AND o.cohort_start_date <= e.idx_dt + INTERVAL %d DAY
       AND o.cohort_start_date <= e.op_end
      GROUP BY e.subject_id
    )
    SELECT e.*, o.ev_dt,
           CASE WHEN o.ev_dt IS NOT NULL THEN 1 ELSE 0 END AS has_event,
           CASE WHEN o.ev_dt IS NOT NULL THEN DATE_DIFF('day', e.idx_dt + INTERVAL %d DAY, o.ev_dt) + 1 ELSE NULL END AS tar_day,
           GREATEST(0, DATE_DIFF('day', e.idx_dt + INTERVAL %d DAY, LEAST(e.op_end, e.idx_dt + INTERVAL %d DAY)) + 1) AS tar_follow,
           DATE_DIFF('day', e.idx_dt, e.op_end) AS follow_days,
           CASE WHEN d.death_date IS NOT NULL AND d.death_date >= e.idx_dt + INTERVAL 1 DAY AND d.death_date <= e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS died_in_tar,
           CASE WHEN d.death_date IS NOT NULL AND d.death_date > e.op_end AND d.death_date <= e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS died_post_obs
    FROM t_elig e LEFT JOIN o_first o ON e.subject_id = o.subject_id
    LEFT JOIN cdm.main.death d ON e.subject_id = d.person_id
  ", t_cid, washout, prior_clause, o_cid, tar_start, tar_end, tar_start, tar_start, tar_end, tar_end, tar_end))

  dbExecute(con, "CREATE TEMP TABLE samp_t AS SELECT subject_id, idx_dt AS event_dt FROM diag_ev ORDER BY HASH(subject_id) LIMIT 25000")
  dbExecute(con, "CREATE TEMP TABLE samp_o AS SELECT subject_id, ev_dt AS event_dt, idx_dt FROM diag_ev WHERE has_event = 1 ORDER BY HASH(subject_id) LIMIT 5000")

  s <- dbGetQuery(con, sprintf("
    SELECT COUNT(*) AS population, SUM(has_event) AS events,
           ROUND(MEDIAN(age_at_idx), 1) AS median_age,
           ROUND(100.0 * SUM(CASE WHEN gender_concept_id = 8532 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_female,
           SUM(CASE WHEN has_event = 1 AND tar_day <= 7 THEN 1 ELSE 0 END) AS events_d1_7,
           SUM(CASE WHEN has_event = 0 AND follow_days >= %d THEN 1 ELSE 0 END) AS complete_noncases,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 1 THEN 1 ELSE 0 END) AS competing_deaths,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 0 AND follow_days < %d AND op_end >= DATE '%s' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS admin_censored,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 0 AND follow_days < %d AND op_end <  DATE '%s' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS true_ltfu,
           SUM(died_post_obs) AS post_obs_deaths_in_tar,
           SUM(CAST(CASE WHEN has_event = 1 THEN tar_day ELSE tar_follow END AS BIGINT)) AS person_days
    FROM diag_ev
  ", tar_end, tar_end, DB_LAST_DATE, tar_end, DB_LAST_DATE))

  cells <- dbGetQuery(con, "SELECT care_site_id, idx_yr, SUM(has_event)::INT AS pos, (COUNT(*) - SUM(has_event))::INT AS neg FROM diag_ev WHERE care_site_id IS NOT NULL GROUP BY 1, 2")
  auroc_sy <- compute_site_year_auroc(cells)
  site_agg <- dbGetQuery(con, "SELECT care_site_id, COUNT(*) AS n, SUM(has_event) AS ev FROM diag_ev GROUP BY 1")
  zero_site_pct <- round(100 * sum(site_agg$n[site_agg$ev == 0]) / max(1, sum(site_agg$n)), 2)

  vc <- dbGetQuery(con, "
    WITH v AS (
      SELECT s.subject_id, COALESCE(c.concept_name, 'No_Visit_On_Day') AS visit_type,
             MAX(CASE WHEN vo.visit_start_date = s.event_dt THEN 1 ELSE 0 END) AS eq_vstart
      FROM samp_o s
      LEFT JOIN cdm.main.visit_occurrence vo ON vo.person_id = s.subject_id AND s.event_dt BETWEEN vo.visit_start_date AND vo.visit_end_date
      LEFT JOIN cdm.main.concept c ON c.concept_id = vo.visit_concept_id GROUP BY 1, 2
    )
    SELECT visit_type, COUNT(DISTINCT subject_id) AS n_cases,
           ROUND(100.0 * COUNT(DISTINCT subject_id) / NULLIF((SELECT COUNT(*) FROM samp_o), 0), 1) AS pct_cases,
           ROUND(100.0 * SUM(eq_vstart) / NULLIF(COUNT(*), 0), 1) AS pct_on_vstart
    FROM v GROUP BY 1 ORDER BY n_cases DESC LIMIT 6
  ")
  if (nrow(vc) > 0) { vc$n_cases <- suppress_small(vc$n_cases); new_visits[[tid]] <- cbind(task_id = tid, vc, stringsAsFactors = FALSE) }

  c_t <- compute_index_codes(tid, "target", t_cid, "samp_t")
  c_o <- compute_index_codes(tid, "outcome", o_cid, "samp_o")
  if (!is.null(c_t)) new_codes[[paste0(tid, "_t")]] <- c_t
  if (!is.null(c_o)) new_codes[[paste0(tid, "_o")]] <- c_o

  o_t <- compute_orphans(tid, "target", t_cid, t_kw)
  o_o <- compute_orphans(tid, "outcome", o_cid, o_kw)
  if (!is.null(o_t)) new_orphans[[paste0(tid, "_t")]] <- o_t
  if (!is.null(o_o)) new_orphans[[paste0(tid, "_o")]] <- o_o
  n_orph <- (if (!is.null(o_t)) nrow(o_t) else 0L) + (if (!is.null(o_o)) nrow(o_o) else 0L)

  tp <- compute_temporal_profile(tid, "samp_o")
  if (!is.null(tp)) new_temporal[[tid]] <- tp
  m7 <- compute_m7(tid, "samp_o", "diag_ev")

  pop <- as.numeric(s$population[1]); ev <- as.numeric(s$events[1])
  early_share <- if (ev > 0) as.numeric(s$events_d1_7[1]) / ev else 0
  const_share <- min(1, 7 * pop / max(1, as.numeric(s$person_days[1])))
  early_ratio <- if (tar_end >= 31 && const_share > 0) round(early_share / const_share, 2) else NA_real_

  flags <- c()
  if (!is.na(auroc_sy) && auroc_sy >= 0.70) flags <- c(flags, "site-year-auroc>=0.70")
  if (zero_site_pct > 25) flags <- c(flags, "zero-sites>25%")
  if (!is.na(early_ratio) && early_ratio > 5) flags <- c(flags, "early-events-spike")
  if (nzchar(m7$flag)) flags <- c(flags, m7$flag)
  if (n_orph > 0) flags <- c(flags, sprintf("orphans(%d)", n_orph))
  v3_status <- if (any(grepl("site-year-auroc|zero-sites", flags))) "CONFOUNDING_FLAG"
               else if (any(grepl("early-events|proxy-corroboration|specificity|baseline-above", flags))) "REVIEW_FLAG"
               else "PASS_V3"

  top_o_code <- if (!is.null(c_o) && nrow(c_o) > 0) sprintf("%s (%.0f%%)", substr(c_o$concept_name[1], 1, 35), c_o$pct_of_sample[1]) else "(death/visit/lab)"
  dt <- round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 1)
  cat(sprintf("  %-42s | %-10s | syAUC=%.3f 0site=%4.1f%% | d1-7=%4.1f%% (x%.1f) | top=%-30s | %s (%.1fs)\n",
              tid, v3_status, ifelse(is.na(auroc_sy), -1, auroc_sy), zero_site_pct,
              100 * early_share, ifelse(is.na(early_ratio), 0, early_ratio),
              substr(top_o_code, 1, 30), paste(flags, collapse = ","), dt))

  new_summary[[tid]] <- data.frame(
    task_id = tid, database = "ipci", outcome_kind = okind,
    tar_start = tar_start, tar_end = tar_end, horizon_days = tar_end - tar_start + 1L,
    population = suppress_small(pop), events = suppress_small(ev),
    event_rate_pct = round(100 * ev / max(1, pop), 3),
    median_age = s$median_age[1], pct_female = s$pct_female[1],
    early_d1_7_pct = round(100 * early_share, 1), early_ratio = early_ratio,
    pct_complete_noncase = round(100 * s$complete_noncases[1] / max(1, pop), 1),
    pct_admin_censored = round(100 * s$admin_censored[1] / max(1, pop), 1),
    pct_true_ltfu = round(100 * s$true_ltfu[1] / max(1, pop), 1),
    pct_competing_death = round(100 * s$competing_deaths[1] / max(1, pop), 1),
    post_obs_deaths_in_tar = suppress_small(s$post_obs_deaths_in_tar[1]),
    auroc_site_plus_year = auroc_sy, pct_zero_event_sites = zero_site_pct,
    top_outcome_code = top_o_code, n_orphan_candidates = n_orph,
    m7_audit_type = m7$audit_type, m7_summary = m7$metric_summary,
    v3_flags = paste(flags, collapse = "; "), v3_verdict = v3_status,
    stringsAsFactors = FALSE
  )
}

# Cleanly merge into existing diagnostics_v3/ipci/*.csv (replacing refreshed task_ids, keeping existing 24 untouched)
refreshed_ids <- vapply(tasks_run, function(x) x[[1]], character(1))
merge_csv <- function(fname, new_list) {
  fpath <- file.path(OUT_DIR, fname)
  old_df <- if (file.exists(fpath)) read.csv(fpath, stringsAsFactors = FALSE) else data.frame()
  if (nrow(old_df) > 0) old_df <- old_df[!old_df$task_id %in% refreshed_ids, , drop = FALSE]
  add_df <- if (length(new_list) > 0) do.call(rbind, new_list) else data.frame()
  merged <- if (nrow(old_df) > 0 && nrow(add_df) > 0) rbind(old_df, add_df) else if (nrow(add_df) > 0) add_df else old_df
  write.csv(merged, fpath, row.names = FALSE)
  nrow(merged)
}

n_sum <- merge_csv("summary_v3.csv", new_summary)
n_cod <- merge_csv("index_codes.csv", new_codes)
n_orp <- merge_csv("orphan_concepts.csv", new_orphans)
n_tmp <- merge_csv("temporal_profile.csv", new_temporal)
n_vis <- merge_csv("visit_context.csv", new_visits)

cat(sprintf("\nMERGED 35-TASK IPCI V3 DIAGNOSTICS: summary=%d tasks, codes=%d, orphans=%d, temporal=%d, visits=%d\n",
            n_sum, n_cod, n_orp, n_tmp, n_vis))
final_sum <- read.csv(file.path(OUT_DIR, "summary_v3.csv"), stringsAsFactors = FALSE)
print(table(final_sum$v3_verdict))
