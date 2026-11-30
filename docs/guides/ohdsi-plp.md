# OHDSI & PatientLevelPrediction Guide

This guide shows how to materialize cohorts with **`CohortGenerator`** and run a clinical prediction model with **`PatientLevelPrediction` (PLP)** using any task from `PredictionTaskCatalogue` — with zero dependency on `PhenotypeLibrary` or `CirceR`.

---

## 1. Materialize Cohorts with `CohortGenerator`

```r
library(PredictionTaskCatalogue)
library(CohortGenerator)

# Pick task #1 in General Practice: AF -> 1-year all-cause mortality (Stock PL #405 + Age >= 18 -> #25)
task    <- getCatalogueTasks(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")

tblNames <- getCohortTableNames(cohortTable = "ptc_gp_af_mort")
createCohortTables(
  connectionDetails    = connectionDetails,
  cohortDatabaseSchema = cohortDatabaseSchema,
  cohortTableNames     = tblNames
)
generateCohortSet(
  connectionDetails    = connectionDetails,
  cdmDatabaseSchema    = cdmDatabaseSchema,
  cohortDatabaseSchema = cohortDatabaseSchema,
  cohortTableNames     = tblNames,
  cohortDefinitionSet  = cohorts
)
```

---

## 2. Map Task Columns to `PatientLevelPrediction`

Every row returned by `getCatalogueTasks()` maps 1-to-1 onto `PatientLevelPrediction::createStudyPopulationSettings()`:

| Catalogue Column | `PatientLevelPrediction` Parameter | Example (`af_to_mortality_1y`) |
|---|---|---|
| `targetId` | `targetId` | `96405` |
| `outcomeId` | `outcomeId` | `25` |
| `riskWindowStart` | `riskWindowStart` | `1` |
| `riskWindowEnd` | `riskWindowEnd` | `365` |
| `washoutDays` | `washoutPeriod` | `365` |
| `removePriorOutcome` | `removeSubjectsWithPriorOutcome` | `TRUE` |

```r
library(PatientLevelPrediction)
library(FeatureExtraction)

databaseDetails <- createDatabaseDetails(
  connectionDetails    = connectionDetails,
  cdmDatabaseSchema    = cdmDatabaseSchema,
  cohortDatabaseSchema = cohortDatabaseSchema,
  cohortTable          = tblNames$cohortTable,
  outcomeDatabaseSchema = cohortDatabaseSchema,
  outcomeTable         = tblNames$cohortTable,
  targetId             = task$targetId[1],
  outcomeIds           = task$outcomeId[1],
  cdmDatabaseName      = "MY_OMOP_CDM"
)

populationSettings <- createStudyPopulationSettings(
  washoutPeriod                  = if ("washoutDays" %in% names(task) && !is.na(task$washoutDays[1])) task$washoutDays[1] else 365L,
  firstExposureOnly              = TRUE,
  removeSubjectsWithPriorOutcome = task$removePriorOutcome[1],
  priorOutcomeLookback           = 99999,
  riskWindowStart                = task$riskWindowStart[1],
  startAnchor                    = "cohort start",
  riskWindowEnd                  = task$riskWindowEnd[1],
  endAnchor                      = "cohort start",
  requireTimeAtRisk              = FALSE
)

# Covariates must end strictly before riskWindowStart (prevents Day-0 discharge-code leakage on riskWindowStart = 0 tasks)
covariateSettings <- createDefaultCovariateSettings(
  endDays = min(0L, task$riskWindowStart[1] - 1L)
)

plpData <- getPlpData(databaseDetails = databaseDetails, covariateSettings = covariateSettings)
results <- runPlp(
  plpData            = plpData,
  outcomeId          = task$outcomeId[1],
  populationSettings = populationSettings,
  modelSettings      = setLassoLogisticRegression()
)
```

---

## 3. Running Aggregate-Only Site Diagnostics (`TaskDiagnosticsV3`)

Before fitting models on a new database, you can screen an entire care setting or wave (aggregate-only, `minCellCount = 5` enforced automatically before zipping):

```r
zipPath <- runCatalogueScreening(
  connectionDetails    = connectionDetails,
  cdmDatabaseSchema    = cdmDatabaseSchema,
  cohortDatabaseSchema = cohortDatabaseSchema,
  databaseName         = "MY_SITE",
  outputFolder         = "./screening_output",
  wave                 = "general_practice",
  minCellCount         = 5L
)
```
