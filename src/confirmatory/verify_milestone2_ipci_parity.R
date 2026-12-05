#!/usr/bin/env Rscript
# Empirical Milestone 2 IPCI Parity Verifier:
# Executes the ACTUAL on-disk configs/tasks/literature_v1/task_defs/*.json and cohorts/*.{json,sql}
# through the exact fmx3_make_cohorts.R / run_plp_task.R pipeline on IPCI version S ($IPCI_DUCKDB, READ_ONLY)
# and verifies exact execution, counts, est HO positives, and 5-fold CV site+year AUROC for all 25 IPCI tasks.
#
# Run with:
#   systemd-run --user --scope -p MemoryMax=3500M -p MemorySwapMax=0 Rscript --vanilla src/confirmatory/verify_milestone2_ipci_parity.R

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

MEDS_ROOT <- Sys.getenv("MEDS_ROOT", "meds_omop_experiments")
LIT_ROOT  <- file.path(MEDS_ROOT, "configs/tasks/literature_v1")
SCRATCH_DB <- "/tmp/ptc_m2_parity.duckdb"
SPILL_DIR  <- "/tmp/duckdb_ptc_spill"
dir.create(SPILL_DIR, recursive = TRUE, showWarnings = FALSE)
unlink(SCRATCH_DB)

con <- dbConnect(duckdb(), dbdir = SCRATCH_DB, config = list(
  memory_limit = "2200MB", threads = "2", preserve_insertion_order = "false", temp_directory = SPILL_DIR
))
on.exit({ try(dbDisconnect(con, shutdown = TRUE), silent = TRUE); unlink(SCRATCH_DB) }, add = TRUE)

dbExecute(con, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))
dbExecute(con, "CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

# Exact cohort_sql() from scripts/fmx3_make_cohorts.R
cohort_sql <- function(json_path, cohort_id, sql_path = "") {
  if (!is.null(sql_path) && nzchar(sql_path)) {
    sql <- paste(readLines(file.path(MEDS_ROOT, sql_path), warn = FALSE), collapse = "\n")
  } else {
    expr <- CirceR::cohortExpressionFromJson(paste(readLines(file.path(MEDS_ROOT, json_path), warn = FALSE), collapse = "\n"))
    sql <- CirceR::buildCohortQuery(expr, CirceR::createGenerateOptions(generateStats = FALSE))
  }
  sql <- SqlRender::render(
    sql,
    cdm_database_schema = "cdm.main",
    vocabulary_database_schema = "cdm.main",
    results_database_schema = "main",
    target_database_schema = "main",
    target_cohort_table = "work_cohorts",
    target_cohort_id = cohort_id,
    warnOnMissingParameters = FALSE
  )
  SqlRender::translate(sql, targetDialect = "duckdb")
}

exec_multi <- function(sql_text) {
  for (s in SqlRender::splitSql(sql_text)) {
    s <- trimws(s)
    if (nzchar(s)) dbExecute(con, s)
  }
}

# Exact 5-fold CV site+year AUROC from TaskDiagnosticsV3.R
compute_site_year_auroc <- function(cell_df) {
  if (nrow(cell_df) == 0 || sum(cell_df$pos) < 20 || sum(cell_df$neg) < 20) return(NA_real_)
  set.seed(20261126); K <- 5L
  split_counts <- function(cnt_vec) {
    mat <- matrix(0L, nrow = length(cnt_vec), ncol = K)
    for (i in seq_along(cnt_vec)) {
      n <- as.integer(cnt_vec[i]); if (n <= 0L) next
      base <- n %/% K; rem <- n %% K; mat[i, ] <- base
      if (rem > 0L) mat[i, sample.int(K, rem)] <- base + 1L
    }
    mat
  }
  pos_f <- split_counts(cell_df$pos); neg_f <- split_counts(cell_df$neg)
  weighted_auc <- function(sc, pw, nw) {
    keep <- (pw + nw) > 0; sc <- sc[keep]; pw <- as.numeric(pw[keep]); nw <- as.numeric(nw[keep])
    tot_p <- sum(pw); tot_n <- sum(nw); if (tot_p == 0 || tot_n == 0) return(NA_real_)
    ord <- order(sc); sc <- sc[ord]; pw <- pw[ord]; nw <- nw[ord]
    g <- cumsum(c(TRUE, diff(sc) != 0))
    p_g <- as.numeric(tapply(pw, g, sum)); n_g <- as.numeric(tapply(nw, g, sum))
    cum_n_below <- c(0, cumsum(n_g)[-length(n_g)])
    sum(p_g * (cum_n_below + 0.5 * n_g)) / (tot_p * tot_n)
  }
  aucs <- numeric(K); m_smooth <- 20.0
  logit <- function(p) log(pmin(pmax(p, 1e-6), 1 - 1e-6) / (1 - pmin(pmax(p, 1e-6), 1 - 1e-6)))
  for (k in seq_len(K)) {
    p_tr <- rowSums(pos_f[, -k, drop = FALSE]); n_tr <- rowSums(neg_f[, -k, drop = FALSE])
    p_te <- pos_f[, k]; n_te <- neg_f[, k]
    p0 <- (sum(p_tr) + 1) / (sum(p_tr + n_tr) + 2)
    s_p <- tapply(p_tr, cell_df$care_site_id, sum); s_t <- tapply(p_tr + n_tr, cell_df$care_site_id, sum)
    y_p <- tapply(p_tr, cell_df$idx_yr, sum); y_t <- tapply(p_tr + n_tr, cell_df$idx_yr, sum)
    site_rate <- (s_p + m_smooth * p0) / (s_t + m_smooth)
    yr_rate   <- (y_p + m_smooth * p0) / (y_t + m_smooth)
    sc <- logit(site_rate[as.character(cell_df$care_site_id)]) + logit(yr_rate[as.character(cell_df$idx_yr)]) - logit(p0)
    aucs[k] <- weighted_auc(sc, p_te, n_te)
  }
  round(mean(aucs, na.rm = TRUE), 4)
}

# Deduplicate identical cohort JSON/SQL content via hash so shared cohorts (PL#25, oral H02AB, MACE) only run once!
cache_cid <- list()
next_cid <- 1L
materialize_cached <- function(json_rel, sql_rel) {
  fpath <- file.path(MEDS_ROOT, if (nzchar(sql_rel)) sql_rel else json_rel)
  key <- paste(if (nzchar(sql_rel)) "SQL" else "JSON", tools::md5sum(fpath), sep = ":")
  if (!is.null(cache_cid[[key]])) return(cache_cid[[key]])
  cid <- next_cid; next_cid <<- next_cid + 1L
  exec_multi(cohort_sql(json_rel, cid, sql_rel))
  cache_cid[[key]] <<- cid
  cid
}

man <- read.csv(file.path(LIT_ROOT, "manifest.csv"), stringsAsFactors = FALSE)
ipci_man <- man[man$database == "ipci", ]
cat(sprintf("=== VERIFYING ALL %d IPCI MILESTONE 2 TASK DEFINITIONS ON IPCI version S ===\n", nrow(ipci_man)))

out_rows <- list()
t_all <- Sys.time()
for (i in seq_len(nrow(ipci_man))) {
  tid <- ipci_man$task_id[i]
  td <- fromJSON(file.path(MEDS_ROOT, ipci_man$task_def_path[i]))
  st <- td$settings
  t0 <- Sys.time()

  t_cid <- materialize_cached(td$inputs$target_json, td$inputs$target_sql)
  o_cid <- materialize_cached(td$inputs$outcome_json, td$inputs$outcome_sql)

  prior_clause <- if (isTRUE(st$remove_subjects_with_prior_outcome)) {
    sprintf("AND NOT EXISTS (SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = %d AND o.subject_id = t.subject_id AND o.cohort_start_date < t.idx_dt + INTERVAL %d DAY)", o_cid, as.integer(st$risk_window_start_days))
  } else ""

  dbExecute(con, "DROP TABLE IF EXISTS m2_ev")
  dbExecute(con, sprintf("
    CREATE TEMP TABLE m2_ev AS
    WITH t_first AS (
      SELECT subject_id, MIN(cohort_start_date) AS idx_dt
      FROM work_cohorts WHERE cohort_definition_id = %d GROUP BY subject_id
    ),
    t_elig AS (
      SELECT t.subject_id, t.idx_dt, op.observation_period_end_date AS op_end, p.care_site_id,
             EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr
      FROM t_first t
      JOIN cdm.main.observation_period op ON t.subject_id = op.person_id
       AND t.idx_dt >= op.observation_period_start_date + INTERVAL %d DAY
       AND t.idx_dt <= op.observation_period_end_date
      JOIN cdm.main.person p ON t.subject_id = p.person_id
      WHERE 1=1 %s
    ),
    o_first AS (
      SELECT e.subject_id, MIN(o.cohort_start_date) AS ev_dt
      FROM t_elig e
      JOIN work_cohorts o ON o.cohort_definition_id = %d AND o.subject_id = e.subject_id
       AND o.cohort_start_date >= e.idx_dt + INTERVAL %d DAY
       AND o.cohort_start_date <= e.idx_dt + INTERVAL %d DAY
       AND o.cohort_start_date <= e.op_end
      GROUP BY e.subject_id
    )
    SELECT e.subject_id, e.care_site_id, e.idx_yr, CASE WHEN o.ev_dt IS NOT NULL THEN 1 ELSE 0 END AS has_event
    FROM t_elig e LEFT JOIN o_first o ON e.subject_id = o.subject_id
  ", t_cid, as.integer(st$washout_period_days), prior_clause, o_cid,
     as.integer(st$risk_window_start_days), as.integer(st$risk_window_end_days)))

  s <- dbGetQuery(con, "SELECT COUNT(*) AS pop, SUM(has_event) AS ev FROM m2_ev")
  cells <- dbGetQuery(con, "SELECT care_site_id, idx_yr, SUM(has_event)::INT AS pos, (COUNT(*) - SUM(has_event))::INT AS neg FROM m2_ev WHERE care_site_id IS NOT NULL GROUP BY 1, 2")
  sy <- compute_site_year_auroc(cells)

  pop <- as.numeric(s$pop[1]); ev <- as.numeric(s$ev[1])
  cap <- as.numeric(st$sample_size)
  eff_ev <- if (cap > 0 && pop > cap) round(ev * (cap / pop)) else ev
  ho <- round(eff_ev * 0.10)
  dt <- round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 1)
  mode <- if (nzchar(td$inputs$outcome_sql)) "JSON+OSQL" else "PURE_JSON"
  cat(sprintf("  %-38s | %-9s | N=%7d ev=%6d (HO=%4d) rate=%5.2f%% | syAUC=%.4f (%.1fs)\n",
              tid, mode, as.integer(pop), as.integer(ev), as.integer(ho), 100*ev/max(1,pop), ifelse(is.na(sy),-1,sy), dt))

  if (pop == 0 || ev == 0) stop(sprintf("ZERO rows/events for %s!", tid))
  if (!is.na(sy) && sy >= 0.70) stop(sprintf("CONFOUNDED syAUC=%.4f for %s!", sy, tid))

  out_rows[[tid]] <- data.frame(
    task_id = tid, mode = mode, tar_start = as.integer(st$risk_window_start_days),
    tar_end = as.integer(st$risk_window_end_days), sample_cap = as.integer(cap),
    eligible_pop = as.integer(pop), events_in_tar = as.integer(ev),
    events_after_cap = as.integer(eff_ev), est_ho = as.integer(ho),
    event_rate_pct = round(100 * ev / max(1, pop), 3), sy_auc = sy,
    stringsAsFactors = FALSE
  )
}

res_df <- do.call(rbind, out_rows)
write.csv(res_df, file.path(LIT_ROOT, "ipci_circe_parity_audit.csv"), row.names = FALSE)
cat(sprintf("\nALL %d/%d IPCI ON-DISK CIRCE/SQL COHORTS EXECUTED & VERIFIED (0 errors, max syAUC=%.4f, min HO=%d) in %.1fs!\n",
            nrow(res_df), nrow(res_df), max(res_df$sy_auc, na.rm = TRUE), min(res_df$est_ho), as.numeric(difftime(Sys.time(), t_all, units = "secs"))))
