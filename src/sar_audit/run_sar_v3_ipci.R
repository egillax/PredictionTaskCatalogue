#!/usr/bin/env Rscript
# Full TaskDiagnosticsV3 (Modules 1-7, aggregate-only, minCellCount=5) for all 60 non-benchmark SAR tasks
# directly against IPCI version S ($IPCI_DUCKDB) (READ_ONLY).
# Run strictly under:
#   systemd-run --user --scope -p MemoryMax=3500M -p MemorySwapMax=0 Rscript --vanilla src/sar_audit/run_sar_v3_ipci.R

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

MIN_CELL <- 5L
OUT_DIR <- file.path(Sys.getenv("PTC_ROOT", "."), "data/sar_audit/diagnostics_v3/ipci")
dir.create(OUT_DIR, recursive = TRUE, showWarnings = FALSE)
SCRATCH_DB <- "/tmp/ptc_sar60_ipci.duckdb"
SPILL_DIR  <- "/tmp/duckdb_ptc_spill"
dir.create(SPILL_DIR, recursive = TRUE, showWarnings = FALSE)
unlink(SCRATCH_DB)

meta <- fromJSON("/tmp/sar_60_meta.json", simplifyVector = FALSE)
tasks <- meta$tasks
cohorts <- meta$cohorts

con <- dbConnect(duckdb(), dbdir = SCRATCH_DB, config = list(
  memory_limit = "2200MB", threads = "2", preserve_insertion_order = "false", temp_directory = SPILL_DIR
))
on.exit({ try(dbDisconnect(con, shutdown = TRUE), silent = TRUE); unlink(SCRATCH_DB) }, add = TRUE)

dbExecute(con, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))
dbExecute(con, "CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")
DB_LAST_DATE <- as.character(dbGetQuery(con, "SELECT MAX(observation_period_end_date) AS d FROM cdm.main.observation_period")$d[1])
suppress_small <- function(x) ifelse(!is.na(x) & x > 0 & x < MIN_CELL, -MIN_CELL, x)

STOPWORDS <- c("of","in","to","for","the","and","or","with","without","due","by","on","at","from",
               "disorder","disease","finding","procedure","measurement","drug","exposure","unspecified",
               "other","nos","nec","acute","chronic","primary","secondary","history","initial","subsequent",
               "stage","type","syndrome","diagnosis","episode","patient","patients","adults","adult","persons",
               "recorded","newly","first","new","starting","prior","no","non","after","visit","hospital",
               "care","requiring","related","associated","induced","left","right","bilateral","general")

build_kw <- function(items, desc) {
  toks <- character(0)
  for (it in items) {
    if (isTRUE(it$is_excluded)) next
    nm <- tolower(ifelse(is.null(it$concept_name), "", it$concept_name))
    w <- unlist(regmatches(nm, gregexpr("[a-z]{5,}", nm)))
    w <- setdiff(w, STOPWORDS)
    for (x in head(w, 3)) if (!x %in% toks) toks <- c(toks, x)
    if (length(toks) >= 4) break
  }
  if (length(toks) == 0 && nzchar(desc)) {
    w <- unlist(regmatches(tolower(desc), gregexpr("[a-z]{5,}", tolower(desc))))
    toks <- head(unique(setdiff(w, STOPWORDS)), 3)
  }
  paste(head(toks, 4), collapse = "|")
}

cat(sprintf("Materializing %d unique SAR cohorts on IPCI version S...\n", length(cohorts)))
t_mat <- Sys.time()
mat_err <- list()
for (cid_s in names(cohorts)) {
  coh <- cohorts[[cid_s]]
  cid <- as.integer(coh$cid)
  tryCatch({
    sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(coh$json), CirceR::createGenerateOptions(generateStats = FALSE))
    sql <- SqlRender::render(sql, cdm_database_schema = "cdm.main", vocabulary_database_schema = "cdm.main",
                             results_database_schema = "main", target_database_schema = "main",
                             target_cohort_table = "work_cohorts", target_cohort_id = cid, warnOnMissingParameters = FALSE)
    sql <- SqlRender::translate(sql, targetDialect = "duckdb")
    for (s in SqlRender::splitSql(sql)) { s <- trimws(s); if (nzchar(s)) dbExecute(con, s) }
  }, error = function(e) {
    mat_err[[cid_s]] <<- substr(conditionMessage(e), 1, 120)
  })
}
cat(sprintf("  Materialized %d/%d cohorts in %.1fs (errors=%d)\n",
            length(cohorts) - length(mat_err), length(cohorts),
            as.numeric(difftime(Sys.time(), t_mat, units = "secs")), length(mat_err)))

build_cs_ids <- function(items) {
  dbExecute(con, "DROP TABLE IF EXISTS cs_items; DROP TABLE IF EXISTS cs_ids;")
  if (length(items) == 0) return(character(0))
  df <- data.frame(
    concept_id = vapply(items, function(x) as.numeric(x$concept_id), numeric(1)),
    include_descendants = vapply(items, function(x) as.integer(isTRUE(x$include_descendants)), integer(1)),
    is_excluded = vapply(items, function(x) as.integer(isTRUE(x$is_excluded)), integer(1))
  )
  df <- unique(df)
  dbWriteTable(con, "cs_items", df, temporary = TRUE, overwrite = TRUE)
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

compute_index_codes <- function(task_id, role, cid, sample_tbl, items) {
  doms <- build_cs_ids(items)
  dom_map <- list(
    Condition   = c("condition_occurrence", "condition_concept_id", "condition_source_value", "condition_start_date"),
    Drug        = c("drug_exposure", "drug_concept_id", "drug_source_value", "drug_exposure_start_date"),
    Measurement = c("measurement", "measurement_concept_id", "measurement_source_value", "measurement_date"),
    Procedure   = c("procedure_occurrence", "procedure_concept_id", "procedure_source_value", "procedure_date"),
    Observation = c("observation", "observation_concept_id", "observation_source_value", "observation_date"),
    Visit       = c("visit_occurrence", "visit_concept_id", "visit_source_value", "visit_start_date")
  )
  use_d <- intersect(doms, names(dom_map))
  if (length(use_d) == 0) return(NULL)
  parts <- vapply(use_d, function(d) {
    m <- dom_map[[d]]
    sprintf("SELECT r.person_id AS subject_id, r.%s AS concept_id, COALESCE(CAST(r.%s AS VARCHAR), '') AS sv FROM cdm.main.%s r JOIN %s s ON s.subject_id = r.person_id AND r.%s = s.event_dt JOIN cs_ids cs ON cs.concept_id = r.%s",
            m[2], m[3], m[1], sample_tbl, m[4], m[2])
  }, character(1))
  q <- sprintf("
    WITH hits AS (%s), tot AS (SELECT COUNT(DISTINCT subject_id) AS n_tot FROM %s)
    SELECT h.concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
           STRING_AGG(DISTINCT NULLIF(h.sv, ''), ', ') FILTER (WHERE h.sv != '') AS sample_source_vals,
           COUNT(DISTINCT h.subject_id) AS n_persons,
           ROUND(100.0 * COUNT(DISTINCT h.subject_id) / NULLIF((SELECT n_tot FROM tot), 0), 2) AS pct_of_sample
    FROM hits h JOIN cdm.main.concept c ON c.concept_id = h.concept_id
    GROUP BY 1,2,3,4 ORDER BY n_persons DESC LIMIT 8
  ", paste(parts, collapse = " UNION ALL "), sample_tbl)
  df <- dbGetQuery(con, q)
  if (nrow(df) == 0) return(NULL)
  df$sample_source_vals <- substr(ifelse(is.na(df$sample_source_vals), "", df$sample_source_vals), 1, 80)
  df$n_persons <- suppress_small(df$n_persons)
  cbind(task_id = task_id, role = role, cohort_id = cid, df, stringsAsFactors = FALSE)
}

compute_orphans <- function(task_id, role, cid, items, desc) {
  kw <- build_kw(items, desc)
  if (!nzchar(kw)) return(NULL)
  doms <- intersect(build_cs_ids(items), c("Condition", "Drug", "Procedure", "Measurement"))
  if (length(doms) == 0) return(NULL)
  d_in <- paste(sprintf("'%s'", doms), collapse = ",")
  q <- sprintf("
    SELECT c.concept_id, c.concept_name, c.domain_id, c.vocabulary_id, cc.person_count
    FROM cdm.main.concept_counts cc JOIN cdm.main.concept c ON c.concept_id = cc.concept_id
    WHERE c.standard_concept = 'S' AND cc.person_count >= 500 AND c.domain_id IN (%s)
      AND REGEXP_MATCHES(LOWER(c.concept_name), '%s')
      AND c.concept_id NOT IN (SELECT concept_id FROM cs_ids)
    ORDER BY cc.person_count DESC LIMIT 6
  ", d_in, kw)
  df <- tryCatch(dbGetQuery(con, q), error = function(e) data.frame())
  if (nrow(df) == 0) return(NULL)
  df$person_count <- suppress_small(df$person_count)
  cbind(task_id = task_id, role = role, cohort_id = cid, df, stringsAsFactors = FALSE)
}

compute_sy_auroc <- function(cell_df) {
  if (nrow(cell_df) == 0 || sum(cell_df$pos) < 20 || sum(cell_df$neg) < 20) return(NA_real_)
  set.seed(20261127); K <- 5L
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

sum_list <- list(); cod_list <- list(); orp_list <- list(); tmp_list <- list(); vis_list <- list()
cat(sprintf("=== RUNNING V3 (M1-M7) ON %d SAR TASKS ON IPCI version S ===\n", length(tasks)))

for (t in tasks) {
  tid <- t$task_id; tcid <- as.integer(t$target_cid); ocid <- as.integer(t$outcome_cid)
  tar_s <- as.integer(t$tar_start); tar_e <- as.integer(t$tar_end); okind <- t$outcome_kind
  if (!is.null(mat_err[[as.character(tcid)]]) || !is.null(mat_err[[as.character(ocid)]])) {
    sum_list[[tid]] <- data.frame(
      task_id = tid, priority = t$priority, database = "ipci", outcome_kind = okind,
      tar_start = tar_s, tar_end = tar_e, raw_target_persons = 0, population = 0, events = 0,
      event_rate_pct = 0, median_age = NA_real_, pct_female = NA_real_,
      early_d1_7_pct = NA_real_, early_ratio = NA_real_, pct_complete_noncase = NA_real_,
      pct_admin_censored = NA_real_, pct_true_ltfu = NA_real_, pct_competing_death = NA_real_,
      auroc_site_plus_year = NA_real_, pct_zero_event_sites = NA_real_,
      top_target_code = "", top_outcome_code = "", n_orphan_candidates = 0L,
      v3_flags = "cohort-sql-error", v3_verdict = "SQL_ERROR", stringsAsFactors = FALSE
    )
    next
  }

  dbExecute(con, "DROP TABLE IF EXISTS diag_ev; DROP TABLE IF EXISTS samp_t; DROP TABLE IF EXISTS samp_o;")
  dbExecute(con, sprintf("
    CREATE TEMP TABLE diag_ev AS
    WITH t_first AS (SELECT subject_id, MIN(cohort_start_date) AS idx_dt FROM work_cohorts WHERE cohort_definition_id = %d GROUP BY subject_id),
    t_elig AS (
      SELECT t.subject_id, t.idx_dt, op.observation_period_end_date AS op_end,
             p.care_site_id, p.gender_concept_id, (EXTRACT(YEAR FROM t.idx_dt) - p.year_of_birth)::INT AS age_at_idx,
             EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr
      FROM t_first t
      JOIN cdm.main.observation_period op ON t.subject_id = op.person_id
       AND t.idx_dt >= op.observation_period_start_date + INTERVAL 365 DAY AND t.idx_dt <= op.observation_period_end_date
      JOIN cdm.main.person p ON t.subject_id = p.person_id
      WHERE NOT EXISTS (
        SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = %d AND o.subject_id = t.subject_id
          AND o.cohort_start_date < t.idx_dt + INTERVAL %d DAY
      )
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
           CASE WHEN d.death_date IS NOT NULL AND d.death_date >= e.idx_dt + INTERVAL 1 DAY AND d.death_date <= e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS died_in_tar
    FROM t_elig e LEFT JOIN o_first o ON e.subject_id = o.subject_id
    LEFT JOIN cdm.main.death d ON e.subject_id = d.person_id
  ", tcid, ocid, tar_s, ocid, tar_s, tar_e, tar_s, tar_s, tar_e, tar_e))

  raw_t <- dbGetQuery(con, sprintf("SELECT COUNT(DISTINCT subject_id) AS n FROM work_cohorts WHERE cohort_definition_id = %d", tcid))$n[1]
  s <- dbGetQuery(con, sprintf("
    SELECT COUNT(*) AS population, SUM(has_event) AS events,
           ROUND(MEDIAN(age_at_idx), 1) AS median_age,
           ROUND(100.0 * SUM(CASE WHEN gender_concept_id = 8532 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_female,
           SUM(CASE WHEN has_event = 1 AND tar_day <= 7 THEN 1 ELSE 0 END) AS events_d1_7,
           SUM(CASE WHEN has_event = 0 AND follow_days >= %d THEN 1 ELSE 0 END) AS complete_noncases,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 1 THEN 1 ELSE 0 END) AS competing_deaths,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 0 AND follow_days < %d AND op_end >= DATE '%s' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS admin_censored,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 0 AND follow_days < %d AND op_end <  DATE '%s' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS true_ltfu,
           SUM(CAST(CASE WHEN has_event = 1 THEN tar_day ELSE tar_follow END AS BIGINT)) AS person_days
    FROM diag_ev
  ", tar_e, tar_e, DB_LAST_DATE, tar_e, DB_LAST_DATE))

  pop <- as.numeric(s$population[1]); ev <- as.numeric(ifelse(is.na(s$events[1]), 0, s$events[1]))
  early_share <- if (ev > 0) as.numeric(s$events_d1_7[1]) / ev else NA_real_
  const_share <- if (pop > 0) min(1, 7 * pop / max(1, as.numeric(s$person_days[1]))) else NA_real_
  early_ratio <- if (!is.na(early_share) && ev >= 10 && tar_e >= 31 && !is.na(const_share) && const_share > 0) round(early_share / const_share, 2) else NA_real_

  auroc_sy <- NA_real_; zero_site_pct <- NA_real_
  if (pop > 0) {
    site_agg <- dbGetQuery(con, "SELECT care_site_id, COUNT(*) AS n, SUM(has_event) AS ev FROM diag_ev GROUP BY 1")
    zero_site_pct <- round(100 * sum(site_agg$n[site_agg$ev == 0]) / max(1, sum(site_agg$n)), 2)
  }
  if (ev >= 20 && (pop - ev) >= 20) {
    cells <- dbGetQuery(con, "SELECT care_site_id, idx_yr, SUM(has_event)::INT AS pos, (COUNT(*) - SUM(has_event))::INT AS neg FROM diag_ev WHERE care_site_id IS NOT NULL GROUP BY 1, 2")
    auroc_sy <- compute_sy_auroc(cells)
  }

  dbExecute(con, "CREATE TEMP TABLE samp_t AS SELECT subject_id, idx_dt AS event_dt FROM diag_ev ORDER BY HASH(subject_id) LIMIT 20000")
  dbExecute(con, "CREATE TEMP TABLE samp_o AS SELECT subject_id, ev_dt AS event_dt, idx_dt FROM diag_ev WHERE has_event = 1 ORDER BY HASH(subject_id) LIMIT 5000")

  c_t <- if (pop >= 5) compute_index_codes(tid, "target", tcid, "samp_t", cohorts[[as.character(tcid)]]$concept_items) else NULL
  c_o <- if (ev >= 5) compute_index_codes(tid, "outcome", ocid, "samp_o", cohorts[[as.character(ocid)]]$concept_items) else NULL
  if (!is.null(c_t)) cod_list[[paste0(tid, "_t")]] <- c_t
  if (!is.null(c_o)) cod_list[[paste0(tid, "_o")]] <- c_o

  o_t <- compute_orphans(tid, "target", tcid, cohorts[[as.character(tcid)]]$concept_items, t$target_desc)
  o_o <- compute_orphans(tid, "outcome", ocid, cohorts[[as.character(ocid)]]$concept_items, t$outcome_desc)
  if (!is.null(o_t)) orp_list[[paste0(tid, "_t")]] <- o_t
  if (!is.null(o_o)) orp_list[[paste0(tid, "_o")]] <- o_o
  n_orph <- (if (!is.null(o_t)) nrow(o_t) else 0L) + (if (!is.null(o_o)) nrow(o_o) else 0L)

  if (ev >= 5) {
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
      FROM v GROUP BY 1 ORDER BY n_cases DESC LIMIT 5
    ")
    if (nrow(vc) > 0) { vc$n_cases <- suppress_small(vc$n_cases); vis_list[[tid]] <- cbind(task_id = tid, vc, stringsAsFactors = FALSE) }
  }
  if (ev >= 25) {
    n_samp <- dbGetQuery(con, "SELECT COUNT(*) AS n FROM samp_o")$n[1]
    tp_c <- dbGetQuery(con, sprintf("
      WITH ev AS (
        SELECT s.subject_id, co.condition_concept_id AS concept_id,
               CASE WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                    WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                    WHEN co.condition_start_date = s.event_dt THEN 'day0'
                    WHEN co.condition_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
               END AS win
        FROM samp_o s JOIN cdm.main.condition_occurrence co ON co.person_id = s.subject_id
         AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
      )
      SELECT 'Condition' AS domain, e.concept_id, c.concept_name,
             ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / %d, 1) AS pct_m365_m31,
             ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / %d, 1) AS pct_m30_m1,
             ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / %d, 1) AS pct_day0,
             ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / %d, 1) AS pct_p1_p30,
             COUNT(DISTINCT subject_id) AS any_n
      FROM ev e JOIN cdm.main.concept c ON c.concept_id = e.concept_id
      WHERE e.win IS NOT NULL GROUP BY 1,2,3 ORDER BY pct_day0 DESC, pct_m30_m1 DESC, any_n DESC LIMIT 5
    ", n_samp, n_samp, n_samp, n_samp))
    tp_d <- dbGetQuery(con, sprintf("
      WITH ev AS (
        SELECT s.subject_id, ca.ancestor_concept_id AS concept_id,
               CASE WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                    WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                    WHEN d.drug_exposure_start_date = s.event_dt THEN 'day0'
                    WHEN d.drug_exposure_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
               END AS win
        FROM samp_o s JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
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
      WHERE e.win IS NOT NULL GROUP BY 1,2,3 ORDER BY pct_day0 DESC, pct_p1_p30 DESC, any_n DESC LIMIT 4
    ", n_samp, n_samp, n_samp, n_samp))
    tp <- rbind(tp_c, tp_d)
    if (nrow(tp) > 0) { tp$any_n <- suppress_small(tp$any_n); tmp_list[[tid]] <- cbind(task_id = tid, tp, stringsAsFactors = FALSE) }
  }

  flags <- c()
  if (ev < 100) flags <- c(flags, if (ev == 0) "zero-events-in-ipci" else "low-events(<100)")
  if (!is.na(auroc_sy) && auroc_sy >= 0.70) flags <- c(flags, "site-year-auroc>=0.70")
  if (!is.na(zero_site_pct) && zero_site_pct > 25 && ev >= 100) flags <- c(flags, "zero-sites>25%")
  if (!is.na(early_ratio) && early_ratio > 5) flags <- c(flags, "early-events-spike")
  if (n_orph > 0) flags <- c(flags, sprintf("orphans(%d)", n_orph))

  verdict <- if (ev < 100) "ZERO_OR_LOW"
             else if (any(grepl("site-year-auroc|zero-sites", flags))) "CONFOUNDING_FLAG"
             else if (any(grepl("early-events", flags))) "REVIEW_FLAG"
             else "PASS_V3"

  top_t <- if (!is.null(c_t) && nrow(c_t) > 0) sprintf("%s (%.0f%%)", substr(c_t$concept_name[1], 1, 32), c_t$pct_of_sample[1]) else ""
  top_o <- if (!is.null(c_o) && nrow(c_o) > 0) sprintf("%s (%.0f%%)", substr(c_o$concept_name[1], 1, 32), c_o$pct_of_sample[1]) else ""

  sum_list[[tid]] <- data.frame(
    task_id = tid, priority = t$priority, database = "ipci", outcome_kind = okind,
    tar_start = tar_s, tar_end = tar_e, raw_target_persons = suppress_small(raw_t),
    population = suppress_small(pop), events = suppress_small(ev),
    event_rate_pct = if (pop > 0) round(100 * ev / pop, 3) else 0,
    median_age = if (pop > 0) s$median_age[1] else NA_real_,
    pct_female = if (pop > 0) s$pct_female[1] else NA_real_,
    early_d1_7_pct = if (!is.na(early_share)) round(100 * early_share, 1) else NA_real_,
    early_ratio = early_ratio,
    pct_complete_noncase = if (pop > 0) round(100 * s$complete_noncases[1] / pop, 1) else NA_real_,
    pct_admin_censored = if (pop > 0) round(100 * s$admin_censored[1] / pop, 1) else NA_real_,
    pct_true_ltfu = if (pop > 0) round(100 * s$true_ltfu[1] / pop, 1) else NA_real_,
    pct_competing_death = if (pop > 0) round(100 * s$competing_deaths[1] / pop, 1) else NA_real_,
    auroc_site_plus_year = auroc_sy, pct_zero_event_sites = zero_site_pct,
    top_target_code = top_t, top_outcome_code = top_o, n_orphan_candidates = n_orph,
    v3_flags = paste(flags, collapse = "; "), v3_verdict = verdict, stringsAsFactors = FALSE
  )
  if (ev >= 100) {
    cat(sprintf("  %-10s | %-16s | pop=%7.0f ev=%6.0f (%4.1f%%) | syAUC=%.3f 0site=%4.1f%% | d1-7=%4.1f%%(x%.1f) | orph=%d | %s\n",
                tid, verdict, pop, ev, 100 * ev / max(1, pop),
                ifelse(is.na(auroc_sy), -1, auroc_sy), ifelse(is.na(zero_site_pct), -1, zero_site_pct),
                ifelse(is.na(early_share), 0, 100 * early_share), ifelse(is.na(early_ratio), 0, early_ratio),
                n_orph, paste(flags, collapse = ",")))
  }
}

write.csv(do.call(rbind, sum_list), file.path(OUT_DIR, "summary_v3.csv"), row.names = FALSE)
if (length(cod_list)) write.csv(do.call(rbind, cod_list), file.path(OUT_DIR, "index_codes.csv"), row.names = FALSE)
if (length(orp_list)) write.csv(do.call(rbind, orp_list), file.path(OUT_DIR, "orphan_concepts.csv"), row.names = FALSE)
if (length(tmp_list)) write.csv(do.call(rbind, tmp_list), file.path(OUT_DIR, "temporal_profile.csv"), row.names = FALSE)
if (length(vis_list)) write.csv(do.call(rbind, vis_list), file.path(OUT_DIR, "visit_context.csv"), row.names = FALSE)
cat(sprintf("\nDONE IPCI SAR-60 V3: %d tasks -> %s\n", length(sum_list), OUT_DIR))
print(table(do.call(rbind, sum_list)$v3_verdict))
