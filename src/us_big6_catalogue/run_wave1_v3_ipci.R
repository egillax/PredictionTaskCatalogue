#!/usr/bin/env Rscript
# Live TaskDiagnosticsV3 (Modules 1-7) on IPCI version S ($IPCI_DUCKDB) for all 44 Wave-1 BOTH_IN_PL Big-6 tasks.
# Uses our production OHDSI multi-dialect TaskDiagnosticsV3_SAR.R directly (aggregate-only, minCellCount = 5).

suppressPackageStartupMessages({
  library(DatabaseConnector)
  library(SqlRender)
  library(jsonlite)
})

source(file.path(Sys.getenv("PTC_ROOT", "."), "src/sar_audit/TaskDiagnosticsV3_SAR.R"))

bundle <- fromJSON("/tmp/wave1_pl44_bundle.json", simplifyVector = FALSE)
out_dir <- file.path(Sys.getenv("PTC_ROOT", "."), "data/us_big6_catalogue/wave1_pl44/diagnostics_v3")
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

# Build tasks data frame
tasks_df <- do.call(rbind, lapply(bundle$tasks, function(t) {
  data.frame(
    taskId = as.character(t$task_id),
    targetId = as.numeric(t$pl_target_id),
    outcomeId = as.numeric(t$pl_outcome_id),
    riskWindowStart = as.integer(t$tar_start_days),
    riskWindowEnd = as.integer(t$tar_end_days),
    washoutDays = 365L,
    removePriorOutcome = isTRUE(t$remove_prior_outcome),
    outcomeKind = as.character(t$outcome_kind),
    targetDesc = as.character(t$target_desc),
    outcomeDesc = as.character(t$outcome_desc),
    stringsAsFactors = FALSE
  )
}))

cds <- do.call(rbind, lapply(names(bundle$cohorts), function(cid) {
  c <- bundle$cohorts[[cid]]
  data.frame(cohortId = as.numeric(c$cid), json = as.character(c$json), sql_duckdb = as.character(c$sql_duckdb), stringsAsFactors = FALSE)
}))

cd <- DatabaseConnector::createConnectionDetails(dbms = "duckdb", server = ":memory:")
conn <- DatabaseConnector::connect(cd)
on.exit(DatabaseConnector::disconnect(conn), add = TRUE)

DatabaseConnector::executeSql(conn, "SET memory_limit='2200MB'; SET threads=2; SET preserve_insertion_order=false;", progressBar = FALSE, reportOverallTime = FALSE)
DatabaseConnector::executeSql(conn, sprintf("ATTACH '%s' AS ipci (READ_ONLY);", Sys.getenv("IPCI_DUCKDB")), progressBar = FALSE, reportOverallTime = FALSE)
DatabaseConnector::executeSql(conn, "CREATE SCHEMA IF NOT EXISTS work; CREATE TABLE work.wave1_pl_cohort (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE);", progressBar = FALSE, reportOverallTime = FALSE)

t0 <- Sys.time()
skip_cids <- c(1433) # Disqualified statically: 3.7MB SQL, +301d LMP look-ahead, 1,189 invalid concepts
cds_run <- cds[!cds$cohortId %in% skip_cids, ]
cat(sprintf("Materializing %d unique PL cohorts on IPCI version S ($IPCI_DUCKDB) (skipping statically disqualified PL#1433)...\n", nrow(cds_run)))
flush.console()
errs <- 0L
for (k in seq_len(nrow(cds_run))) {
  tk0 <- Sys.time()
  sql_r <- SqlRender::render(
    cds_run$sql_duckdb[k],
    cdm_database_schema = "ipci.main",
    vocabulary_database_schema = "ipci.main",
    target_database_schema = "work",
    target_cohort_table = "wave1_pl_cohort",
    target_cohort_id = cds_run$cohortId[k],
    results_database_schema = "work",
    warnOnMissingParameters = FALSE
  )
  ok <- tryCatch({
    DatabaseConnector::executeSql(conn, sql_r, progressBar = FALSE, reportOverallTime = FALSE)
    TRUE
  }, error = function(e) {
    errs <<- errs + 1L
    cat(sprintf("  COHORT %d FAILED: %s\n", cds_run$cohortId[k], conditionMessage(e)))
    FALSE
  })
  dt <- as.numeric(difftime(Sys.time(), tk0, units = "secs"))
  if (dt >= 2 || k %% 10 == 0 || k == nrow(cds_run)) {
    cat(sprintf("  [%2d/%2d] PL#%4d %.1fs\n", k, nrow(cds_run), cds_run$cohortId[k], dt))
    flush.console()
  }
}
cat(sprintf("Materialized %d/%d PL cohorts in %.1fs (errors=%d)\n", nrow(cds_run) - errs, nrow(cds_run), as.numeric(difftime(Sys.time(), t0, units = "secs")), errs))
flush.console()

tasks_run <- tasks_df[!tasks_df$targetId %in% skip_cids & !tasks_df$outcomeId %in% skip_cids, ]
zipPath <- runTaskDiagnosticsV3(
  connection = conn,
  cdmDatabaseSchema = "ipci.main",
  vocabDatabaseSchema = "ipci.main",
  cohortDatabaseSchema = "work",
  cohortTable = "wave1_pl_cohort",
  tasks = tasks_run,
  cohortDefinitionSet = cds[, c("cohortId", "json")],
  databaseName = "ipci",
  outputFolder = out_dir,
  minCellCount = 5L,
  runOrphanScan = TRUE
)
cat(sprintf("\nDONE Wave-1 PL44 IPCI V3 -> %s\n", zipPath))
sm <- read.csv(file.path(out_dir, "taskDiagnosticsV3", "ipci", "summary_v3.csv"))
print(table(sm$v3_verdict))
