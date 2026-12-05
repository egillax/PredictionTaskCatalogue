# Site settings for extras/CodeToRun.R and extras/runCatalogueScreening.R.
# Copy this file to extras/localSettings.R (git-ignored, so git pull never touches it) and fill it in.
# If you already run SignalAdaptiveStudy on this machine, you can copy its extras/localSettings.R directly!
# Credentials do NOT go here: they come from environment variables (DATABASE_SERVER, DATABASE_PATH,
# DATABASE_PASSWORD, DATABASE_DRIVER).

scratchSchema <- "scratch"         # writable schema (e.g. catalog.schema); cohort tables & temp emulation
minCellCount  <- 5L                # site minimum cell count (counts 1..4 censored to -5)

databaseName  <- "CCAE"            # database for CodeToRun.R (one of names(cdmSchemas))
wave          <- "wave1"           # wave to screen: "wave1" (all 44), "wave1a" (17 verbatim), or "wave1b" (27 repaired)

# CDM (and vocabulary) schema of each database, keyed by the short name used in output files
cdmSchemas <- c(
  CCAE         = "cdm_ccae",
  MDCD         = "cdm_mdcd",
  MDCR         = "cdm_mdcr",
  OPTUM_EHR    = "cdm_optum_ehr",
  OPTUM_CLAIMS = "cdm_optum_claims",
  HEALTHVERITY = "cdm_healthverity"
)

# Optional: restrict to a subset of taskIds (see PredictionTaskCatalogue::getCatalogueTasks(wave)$taskId)
# onlyTasks <- c("big6_cv_af_no_hf_to_incident_hf_hosp_3y", "big6_surg_ra_to_ild_3y")
