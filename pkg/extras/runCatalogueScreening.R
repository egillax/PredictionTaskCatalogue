#!/usr/bin/env Rscript
# Non-interactive CLI screening runner for one or more databases (mirrors SignalAdaptiveStudy/extras/production/runTaskScreening.R).
# Safe next to a running study: uses its own cohort table ptc_screen_<wave>_<database>.
# Restartable: rerun after an interruption and finished cohorts/tasks are skipped automatically.
#
# Usage (from repository root, after git pull && R CMD INSTALL --no-multiarch pkg):
#   Rscript pkg/extras/runCatalogueScreening.R                         # all databases in cdmSchemas, default wave="wave1" (all 44 tasks)
#   Rscript pkg/extras/runCatalogueScreening.R CCAE MDCD               # specific databases only
#   Rscript pkg/extras/runCatalogueScreening.R --wave=wave1a CCAE MDCR # explicit wave ("wave1", "wave1a", "wave1b") + databases

options(java.parameters = "--add-opens=java.base/java.nio=org.apache.arrow.memory.core,ALL-UNNAMED")
library(PredictionTaskCatalogue)

settingsFile <- if (file.exists("pkg/extras/localSettings.R")) "pkg/extras/localSettings.R" else "extras/localSettings.R"
source(settingsFile)   # scratchSchema, minCellCount, cdmSchemas (optional: wave, onlyTasks)
options(sqlRenderTempEmulationSchema = scratchSchema)

args <- commandArgs(trailingOnly = TRUE)
waveArg <- grep("^--wave=", args, value = TRUE)
wave <- if (length(waveArg) > 0L) sub("^--wave=", "", waveArg[1]) else if (exists("wave")) wave else "wave1"
onlyTasks <- if (exists("onlyTasks")) onlyTasks else NULL
dbArgs <- grep("^--", args, value = TRUE, invert = TRUE)
databases <- if (length(dbArgs) > 0L) dbArgs else names(cdmSchemas)

unknownDbs <- setdiff(databases, names(cdmSchemas))
if (length(unknownDbs) > 0L) {
  stop("Unknown database(s): ", paste(unknownDbs, collapse = ", "),
       ". Available in cdmSchemas: ", paste(names(cdmSchemas), collapse = ", "), call. = FALSE)
}

connectionDetails <- createDatabricksConnectionDetails()

results <- vapply(databases, function(database) {
  tryCatch({
    outDir <- file.path(getwd(), "PredictionTaskCatalogue_screening", wave, database)
    runCatalogueScreening(
      connectionDetails    = connectionDetails,
      cdmDatabaseSchema    = cdmSchemas[[database]],
      cohortDatabaseSchema = scratchSchema,
      databaseName         = database,
      outputFolder         = outDir,
      wave                 = wave,
      onlyTasks            = onlyTasks,
      minCellCount         = minCellCount,
      tempEmulationSchema  = scratchSchema,
      runOrphanScan        = TRUE,
      incremental          = TRUE
    )
  }, error = function(e) paste("FAILED:", conditionMessage(e)))
}, character(1))

message("\n=== PredictionTaskCatalogue Screening Summary (wave = ", wave, ") ===")
message(paste(sprintf("  %-14s : %s", databases, results), collapse = "\n"))
