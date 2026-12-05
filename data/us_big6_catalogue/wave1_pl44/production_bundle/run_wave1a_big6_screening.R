#!/usr/bin/env Rscript
# ==============================================================================
# run_wave1a_big6_screening.R
# Ready-to-run OHDSI production screening script for Wave-1A Big-Six tasks
# (strictly causal t <= 0, zero-lookahead PhenotypeLibrary cohorts ONLY).
#
# Runs CohortGenerator::generateCohortSet() + TaskDiagnosticsV3_SAR.R (M1-M7)
# and writes strictly aggregate-only CSVs (minCellCount = 5) + zip archive.
# Works on PostgreSQL, Redshift, Spark/Databricks, Snowflake, BigQuery,
# Oracle, SQL Server, and DuckDB.
# ==============================================================================

runWave1aBig6Screening <- function(connectionDetails,
                                   cdmDatabaseSchema,
                                   vocabDatabaseSchema = cdmDatabaseSchema,
                                   cohortDatabaseSchema,
                                   databaseName,
                                   outputFolder,
                                   bundleDir = ".",
                                   diagnosticsV3Script = file.path(bundleDir, "TaskDiagnosticsV3_SAR.R"),
                                   minCellCount = 5L,
                                   tempEmulationSchema = getOption("sqlRenderTempEmulationSchema")) {
  source(diagnosticsV3Script)
  tasks <- utils::read.csv(file.path(bundleDir, "tasks_wave1a_verbatim_clean.csv"), stringsAsFactors = FALSE)
  definitions <- readRDS(file.path(bundleDir, "cohorts_wave1a_verbatim_clean.rds"))

  dir.create(outputFolder, recursive = TRUE, showWarnings = FALSE)
  cohortTable <- paste0("ptc_big6_w1a_", tolower(gsub("[^a-zA-Z0-9_]", "_", databaseName)))
  tables <- CohortGenerator::getCohortTableNames(cohortTable)

  CohortGenerator::createCohortTables(
    connectionDetails = connectionDetails,
    cohortDatabaseSchema = cohortDatabaseSchema,
    cohortTableNames = tables,
    incremental = TRUE
  )
  generated <- CohortGenerator::generateCohortSet(
    connectionDetails = connectionDetails,
    cdmDatabaseSchema = cdmDatabaseSchema,
    tempEmulationSchema = tempEmulationSchema,
    cohortDatabaseSchema = cohortDatabaseSchema,
    cohortTableNames = tables,
    cohortDefinitionSet = definitions,
    stopOnError = FALSE,
    incremental = TRUE,
    incrementalFolder = file.path(outputFolder, "incremental", databaseName)
  )
  failed <- generated$cohortId[!generated$generationStatus %in% c("COMPLETE", "SKIPPED")]
  if (length(failed)) message("Failed cohorts: ", paste(failed, collapse = ", "))
  usable <- !tasks$targetId %in% failed & !tasks$outcomeId %in% failed

  zipPath <- runTaskDiagnosticsV3(
    connectionDetails = connectionDetails,
    cdmDatabaseSchema = cdmDatabaseSchema,
    vocabDatabaseSchema = vocabDatabaseSchema,
    cohortDatabaseSchema = cohortDatabaseSchema,
    cohortTable = cohortTable,
    tasks = tasks[usable, ],
    cohortDefinitionSet = definitions,
    databaseName = databaseName,
    outputFolder = outputFolder,
    minCellCount = minCellCount,
    tempEmulationSchema = tempEmulationSchema,
    runOrphanScan = TRUE
  )
  message("Done! Strictly aggregate-only V3 archive ready to return: ", zipPath)
  invisible(zipPath)
}
