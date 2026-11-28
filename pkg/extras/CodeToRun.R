# PredictionTaskCatalogue: interactive production screening script (see README_PRODUCTION.md).
# Run step by step in a fresh R session. Site settings live in extras/localSettings.R (git-ignored).
# Nothing patient-level ever leaves the database; only strictly aggregate CSVs (minCellCount enforced)
# are written and zipped.

# Required by Databricks JDBC driver (3.x) on Java >= 16 before Java starts (must run before library()).
options(java.parameters = "--add-opens=java.base/java.nio=org.apache.arrow.memory.core,ALL-UNNAMED")

library(PredictionTaskCatalogue)

# ---- Connection (credentials from environment variables, never in this file) -----------------------
#   DATABASE_SERVER    Databricks host (xxx.cloud.databricks.com), or a full jdbc:databricks://... string
#   DATABASE_PATH      SQL warehouse HTTP path (/sql/1.0/warehouses/...); not needed with full jdbc string
#   DATABASE_PASSWORD  personal access token (user = "token")
#   DATABASE_DRIVER    folder with the JDBC driver (DatabaseConnector::downloadJdbcDrivers("spark", ...))
connectionDetails <- createDatabricksConnectionDetails()

# ---- Site settings ---------------------------------------------------------------------------------
# Copy pkg/extras/localSettings_template.R to pkg/extras/localSettings.R (git-ignored) and edit once.
settingsFile <- if (file.exists("pkg/extras/localSettings.R")) "pkg/extras/localSettings.R" else "extras/localSettings.R"
source(settingsFile)
options(sqlRenderTempEmulationSchema = scratchSchema)
if (!exists("wave"))      wave      <- "wave1"
if (!exists("onlyTasks")) onlyTasks <- NULL

cdmDatabaseSchema <- cdmSchemas[[databaseName]]
outputFolder <- file.path(getwd(), "PredictionTaskCatalogue_screening", wave, databaseName)

# ---- Run screening (cohorts + TaskDiagnosticsV3 M1-M7; restartable if interrupted) -----------------
zipPath <- runCatalogueScreening(
  connectionDetails    = connectionDetails,
  cdmDatabaseSchema    = cdmDatabaseSchema,
  cohortDatabaseSchema = scratchSchema,
  databaseName         = databaseName,
  outputFolder         = outputFolder,
  wave                 = wave,
  onlyTasks            = onlyTasks,
  minCellCount         = minCellCount,
  tempEmulationSchema  = scratchSchema,
  runOrphanScan        = TRUE,
  incremental          = TRUE
)

message("Aggregate-only archive ready to return: ", zipPath)
