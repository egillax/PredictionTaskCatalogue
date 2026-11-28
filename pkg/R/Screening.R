#' Create Databricks / Spark ConnectionDetails from Environment Variables
#'
#' Convenience helper mirroring `SignalAdaptiveStudy`'s Databricks connection
#' convention. Reads `DATABASE_SERVER`, `DATABASE_PATH`, `DATABASE_PASSWORD`,
#' and `DATABASE_DRIVER` from environment variables (never hardcoded in scripts).
#'
#' @param server Databricks hostname or full `jdbc:databricks://...` string.
#' @param httpPath SQL warehouse HTTP path (ignored if `server` starts with `"jdbc:"`).
#' @param password Personal access token (`user = "token"`).
#' @param pathToDriver Path to folder containing the Databricks JDBC driver.
#' @param enableArrow Logical; append `EnableArrow=1;` if not already present.
#'
#' @return A `DatabaseConnector` `connectionDetails` object.
#' @export
createDatabricksConnectionDetails <- function(server = Sys.getenv("DATABASE_SERVER"),
                                              httpPath = Sys.getenv("DATABASE_PATH"),
                                              password = Sys.getenv("DATABASE_PASSWORD"),
                                              pathToDriver = Sys.getenv("DATABASE_DRIVER"),
                                              enableArrow = TRUE) {
  if (!nzchar(server)) {
    stop("DATABASE_SERVER environment variable is not set.", call. = FALSE)
  }
  connectionString <- if (startsWith(server, "jdbc:")) {
    server
  } else {
    if (!nzchar(httpPath)) {
      stop("DATABASE_PATH environment variable is required when DATABASE_SERVER is a hostname.", call. = FALSE)
    }
    sprintf("jdbc:databricks://%s:443/default;transportMode=http;ssl=1;AuthMech=3;httpPath=%s;", server, httpPath)
  }
  if (isTRUE(enableArrow) && !grepl("EnableArrow=", connectionString, ignore.case = TRUE)) {
    connectionString <- paste0(sub(";?$", ";", connectionString), "EnableArrow=1;")
  }
  DatabaseConnector::createConnectionDetails(
    dbms = "spark",
    connectionString = connectionString,
    user = "token",
    password = password,
    pathToDriver = pathToDriver
  )
}

#' Run Aggregate-Only Catalogue Task Screening on an OMOP CDM Database
#'
#' Materializes the pre-compiled cohorts for a bundled `PredictionTaskCatalogue`
#' wave via `CohortGenerator`, records censored cohort counts, runs multi-dialect
#' `TaskDiagnosticsV3` (Modules M1-M7), verifies zero small-cell privacy
#' violations (`assertNoSmallCells()`), and writes a single aggregate-only zip
#' archive safe to return from production sites.
#'
#' Safe to run alongside other studies: uses its own wave-scoped cohort table
#' (`ptc_screen_<wave>_<database>` by default). Restartable after an
#' interruption when `incremental = TRUE`.
#'
#' @param connectionDetails A `DatabaseConnector` `connectionDetails` object.
#' @param cdmDatabaseSchema Schema containing the OMOP CDM tables.
#' @param cohortDatabaseSchema Writable schema for cohort tables (and scratch
#'   tables on Spark/Databricks).
#' @param databaseName Short database label (e.g., `"CCAE"`, `"MDCD"`, `"MDCR"`,
#'   `"OPTUM_CLAIMS"`).
#' @param outputFolder Local directory where aggregate CSVs, restart cache, and
#'   the final zip archive will be written.
#' @param wave Screening wave name from [listCatalogueWaves()] (default `"wave1"`, all 44 audited tasks).
#' @param vocabDatabaseSchema Schema containing OMOP vocabulary tables (default
#'   `cdmDatabaseSchema`).
#' @param cohortTable Optional custom cohort table name. Defaults to
#'   `paste0("ptc_screen_", tolower(wave), "_", tolower(databaseName))`.
#' @param onlyTasks Optional character vector of `taskId` values to run.
#' @param minCellCount Minimum cell count for aggregate censoring (default `5L`).
#' @param tempEmulationSchema Temp emulation schema for Spark/Oracle/Snowflake/BigQuery
#'   (defaults to `getOption("sqlRenderTempEmulationSchema", cohortDatabaseSchema)`).
#' @param runOrphanScan Logical; run Module M2 database-native orphan concept
#'   scan (default `TRUE`).
#' @param incremental Logical; skip already-generated cohorts and cached tasks
#'   on restart (default `TRUE`).
#'
#' @return Invisibly returns the path to the aggregate-only zip archive.
#' @export
runCatalogueScreening <- function(connectionDetails,
                                  cdmDatabaseSchema,
                                  cohortDatabaseSchema,
                                  databaseName,
                                  outputFolder,
                                  wave = "wave1",
                                  vocabDatabaseSchema = cdmDatabaseSchema,
                                  cohortTable = NULL,
                                  onlyTasks = NULL,
                                  minCellCount = 5L,
                                  tempEmulationSchema = getOption("sqlRenderTempEmulationSchema"),
                                  runOrphanScan = TRUE,
                                  incremental = TRUE) {
  tStart <- Sys.time()
  minCellCount <- as.integer(minCellCount)
  if (is.null(tempEmulationSchema) || !nzchar(tempEmulationSchema)) {
    tempEmulationSchema <- cohortDatabaseSchema
  }
  if (is.null(cohortTable) || !nzchar(cohortTable)) {
    safeWave <- tolower(gsub("[^a-zA-Z0-9_]", "_", wave))
    safeDb   <- tolower(gsub("[^a-zA-Z0-9_]", "_", databaseName))
    cohortTable <- paste0("ptc_screen_", safeWave, "_", safeDb)
  }

  tasks <- getCatalogueTasks(wave = wave, onlyTasks = onlyTasks)
  definitions <- getCatalogueCohorts(wave = wave, onlyTasks = onlyTasks)
  dir.create(outputFolder, recursive = TRUE, showWarnings = FALSE)
  diagOutDir <- file.path(outputFolder, "taskDiagnosticsV3", databaseName)
  dir.create(diagOutDir, recursive = TRUE, showWarnings = FALSE)

  message(sprintf("[PredictionTaskCatalogue] Wave '%s' on '%s': %d tasks, %d unique cohorts (table: %s.%s)",
                  wave, databaseName, nrow(tasks), nrow(definitions), cohortDatabaseSchema, cohortTable))

  cohortTableNames <- CohortGenerator::getCohortTableNames(cohortTable = cohortTable)
  CohortGenerator::createCohortTables(
    connectionDetails = connectionDetails,
    cohortDatabaseSchema = cohortDatabaseSchema,
    cohortTableNames = cohortTableNames,
    incremental = incremental
  )

  incFolder <- if (isTRUE(incremental)) file.path(outputFolder, "incremental", paste0(wave, "_", databaseName)) else NULL
  if (!is.null(incFolder)) dir.create(incFolder, recursive = TRUE, showWarnings = FALSE)

  generated <- CohortGenerator::generateCohortSet(
    connectionDetails = connectionDetails,
    cdmDatabaseSchema = cdmDatabaseSchema,
    tempEmulationSchema = tempEmulationSchema,
    cohortDatabaseSchema = cohortDatabaseSchema,
    cohortTableNames = cohortTableNames,
    cohortDefinitionSet = definitions,
    stopOnError = FALSE,
    incremental = incremental,
    incrementalFolder = incFolder
  )

  failedCohorts <- integer(0)
  if (is.data.frame(generated) && "generationStatus" %in% names(generated)) {
    failedCohorts <- as.integer(generated$cohortId[!generated$generationStatus %in% c("COMPLETE", "SKIPPED")])
  }
  if (length(failedCohorts) > 0L) {
    message(sprintf("[%s] Failed cohorts (%d): %s", databaseName, length(failedCohorts),
                    paste(failedCohorts, collapse = ", ")))
  }

  # Export strictly censored cohort counts
  cohortCounts <- tryCatch(
    CohortGenerator::getCohortCounts(
      connectionDetails = connectionDetails,
      cohortDatabaseSchema = cohortDatabaseSchema,
      cohortTable = cohortTableNames$cohortTable,
      cohortDefinitionSet = definitions
    ),
    error = function(e) {
      message(sprintf("[%s] Warning: getCohortCounts failed: %s", databaseName, conditionMessage(e)))
      NULL
    }
  )
  extraCsvs <- character(0)
  if (!is.null(cohortCounts) && nrow(cohortCounts) > 0L) {
    cc <- data.frame(
      database = databaseName,
      wave = wave,
      cohort_id = as.integer(cohortCounts$cohortId),
      cohort_name = if ("cohortName" %in% names(cohortCounts)) cohortCounts$cohortName else "",
      cohort_entries = as.numeric(cohortCounts$cohortEntries),
      cohort_subjects = as.numeric(cohortCounts$cohortSubjects),
      stringsAsFactors = FALSE
    )
    cc <- v3CensorCounts(cc, minCellCount = minCellCount)
    ccFile <- file.path(diagOutDir, "cohort_counts_v3.csv")
    utils::write.csv(cc, ccFile, row.names = FALSE)
    extraCsvs <- c(extraCsvs, ccFile)
  }

  usable <- !(tasks$targetId %in% failedCohorts) & !(tasks$outcomeId %in% failedCohorts)
  usableTasks <- tasks[usable, , drop = FALSE]
  if (nrow(usableTasks) == 0L) {
    stop(sprintf("[%s] No runnable tasks remain after cohort generation failures.", databaseName), call. = FALSE)
  }

  runTaskDiagnosticsV3(
    connectionDetails = connectionDetails,
    cdmDatabaseSchema = cdmDatabaseSchema,
    vocabDatabaseSchema = vocabDatabaseSchema,
    cohortDatabaseSchema = cohortDatabaseSchema,
    cohortTable = cohortTable,
    tasks = usableTasks,
    cohortDefinitionSet = definitions,
    databaseName = databaseName,
    outputFolder = outputFolder,
    minCellCount = minCellCount,
    tempEmulationSchema = tempEmulationSchema,
    runOrphanScan = runOrphanScan
  )

  # Write strictly non-patient run metadata
  pkgVer <- as.character(utils::packageVersion("PredictionTaskCatalogue"))
  metaDf <- data.frame(
    package_version = pkgVer,
    diagnostics_version = DIAGNOSTICS_V3_VERSION,
    wave = wave,
    database = databaseName,
    dbms = connectionDetails$dbms,
    min_cell_count = minCellCount,
    n_tasks = nrow(usableTasks),
    n_cohorts_requested = nrow(definitions),
    n_cohorts_failed = length(failedCohorts),
    failed_cohort_ids = paste(failedCohorts, collapse = ";"),
    run_timestamp_utc = format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"),
    elapsed_seconds = round(as.numeric(difftime(Sys.time(), tStart, units = "secs")), 1),
    r_version = R.version.string,
    stringsAsFactors = FALSE
  )
  metaFile <- file.path(diagOutDir, "run_metadata.csv")
  utils::write.csv(metaDf, metaFile, row.names = FALSE)

  # Collect ALL aggregate CSVs, enforce hard privacy gate, and write wave-scoped zip
  allCsvs <- list.files(diagOutDir, pattern = "\\.csv$", full.names = TRUE)
  assertNoSmallCells(allCsvs, minCellCount = minCellCount)

  zipName <- sprintf("PredictionTaskCatalogue_%s_%s_%s.zip",
                     gsub("[^a-zA-Z0-9_-]", "_", wave),
                     gsub("[^a-zA-Z0-9_-]", "_", databaseName),
                     format(Sys.Date(), "%Y%m%d"))
  zipPath <- file.path(outputFolder, zipName)
  unlink(zipPath)
  if (length(allCsvs) > 0L) {
    zip::zipr(zipPath, allCsvs)
  }
  # Remove the raw TaskDiagnosticsV3_<db>_<date>.zip duplicate so only one canonical zip is returned
  rawZip <- file.path(outputFolder, sprintf("TaskDiagnosticsV3_%s_%s.zip", databaseName, format(Sys.Date(), "%Y%m%d")))
  if (file.exists(rawZip) && normalizePath(rawZip, mustWork = FALSE) != normalizePath(zipPath, mustWork = FALSE)) {
    unlink(rawZip)
  }

  message(sprintf("[PredictionTaskCatalogue] DONE (%s, %s): %d aggregate CSVs verified clean (minCellCount=%d) -> %s",
                  wave, databaseName, length(allCsvs), minCellCount, zipPath))
  invisible(zipPath)
}
