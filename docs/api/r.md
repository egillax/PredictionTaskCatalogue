# R API Reference (`PredictionTaskCatalogue`)

The companion R package lives under `pkg/` and reads the same bundled cohort definitions and task registries as the Python package. It installs without C++ compilation, `PhenotypeLibrary`, `CirceR`, or Python.

```r
remotes::install_github("egillax/PredictionTaskCatalogue", subdir = "pkg")
library(PredictionTaskCatalogue)
```

## Catalogue and Cohort Discovery

### `listCatalogueSettings()`
Returns a `data.frame` describing the canonical clinical care settings (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`), accepted aliases, validated databases, and task/cohort counts.

### `listCatalogueWaves()`
Returns a `data.frame` of all bundled versioned waves (`general_practice`, `hospital_icu`, `wave1`, `wave2`, plus historical subsets).

### `getCatalogueTasks(wave = NULL, onlyTasks = NULL, setting = NULL, domain = NULL, grade = NULL)`

| Argument | Type | Description |
|---|---|---|
| `wave` | `character(1)` or `NULL` | Wave name or alias (`"general_practice"`, `"hospital_icu"`, `"wave1"`, `"wave2"`, `"ipci"`, `"gp"`, `"icu"`). Defaults to `"wave1"` if both `wave` and `setting` are `NULL`. |
| `onlyTasks` | `character` or `NULL` | Optional subset of `taskId` values. |
| `setting` | `character(1)` or `NULL` | Care setting from `listCatalogueSettings()`. |
| `domain` | `character(1)` or `NULL` | Optional clinical domain filter (case-insensitive). |
| `grade` | `character(1)` or `NULL` | Optional precedent grade filter (`"A"`, `"B"`). |

**Returns:** `data.frame` of task definitions (`taskId`, `targetId`, `outcomeId`, `riskWindowStart`, `riskWindowEnd`, `removePriorOutcome`, plus demographic and paper-alignment metadata).

### `getCatalogueCohorts(wave = NULL, cohortIds = NULL, onlyTasks = NULL, setting = NULL)`

| Argument | Type | Description |
|---|---|---|
| `wave` / `setting` | `character(1)` or `NULL` | Scope from which to collect referenced target/outcome cohorts. |
| `cohortIds` | `integer` or `NULL` | Explicit cohort IDs to load directly (overrides `wave`/`setting`). |
| `onlyTasks` | `character` or `NULL` | Restrict loaded cohorts to specific `taskId` values. |

**Returns:** `CohortGenerator`-compatible `data.frame` with columns `cohortId`, `cohortName`, `json`, `sql`.

### `exportCatalogueCohorts(outDir, wave = NULL, onlyTasks = NULL, cohortIds = NULL, overwrite = TRUE, setting = NULL)`
Writes `json/<id>.json`, `sql/<id>.sql`, `CohortsToCreate.csv`, and `tasks_<label>.csv` into `outDir`. When `onlyTasks` is supplied without `wave` or `setting`, searches across all 170 canonical tasks.

**Returns:** Invisibly returns a named `list` (`outDir`, `tasksFile`, `cohortsFile`, `jsonFiles`, `sqlFiles`).

## Site Screening and Privacy Enforcement

### `runCatalogueScreening(connectionDetails, cdmDatabaseSchema, cohortDatabaseSchema, databaseName, outputFolder, wave = "wave1", ...)`
Materializes cohorts via `CohortGenerator`, records censored cohort counts, executes 7-module `TaskDiagnosticsV3`, enforces `assertNoSmallCells(..., minCellCount = 5L)`, and writes a single aggregate-only `.zip` archive safe to share from production sites.

**Returns:** Invisibly returns the path to the aggregate-only `.zip` archive.

### `runTaskDiagnosticsV3(connection, cdmDatabaseSchema, vocabDatabaseSchema, cohortDatabaseSchema, cohortTable, tasks, cohortDefinitionSet, databaseName, outputFolder, minCellCount = 5L, runOrphanScan = TRUE)`
Low-level runner for the 7-module aggregate-only `TaskDiagnosticsV3` battery against an open `DatabaseConnector` connection and pre-materialized cohort table.

### `createDatabricksConnectionDetails(server, httpPath, password, pathToDriver, enableArrow = TRUE)`
Convenience helper reading standard `DATABASE_SERVER`, `DATABASE_PATH`, `DATABASE_PASSWORD`, and `DATABASE_DRIVER` environment variables to build a `DatabaseConnector` Spark/Databricks `connectionDetails` object without hardcoding credentials.

### `assertNoSmallCells(files, minCellCount = 5L)`
Scans one or more aggregate CSV files and aborts with an informative error if any patient-count column contains an uncensored integer strictly between `0` and `minCellCount`.

## Classic OHDSI Studies (Verbatim Historical Replication)

Isolated from the 170-task zero-lookahead benchmark; preserves verbatim upstream definitions (with explicit `hasLookahead` audit columns) plus predictor cohorts grouped by lookback window.

### `listClassicStudies()`
Returns a `data.frame` of all bundled classic OHDSI studies (`studyId`, `shortTitle`, `year`, `pmid`, `doi`, `hasLookahead`, `nTargets`, `nOutcomes`, `nPredictors`, `nTasks`, `repoUrl`, `license`, `lookaheadSummary`).

### `getClassicStudy(studyId)`
Loads study metadata (`$study`), published protocol task rows (`$tasks`), predictor window groups (`$predictorGroups`), and a `CohortGenerator`-ready `cohortDefinitionSet` (`$cohorts`) for a classic study (accepts canonical IDs or aliases such as `"seek_cover"`, `"walters"`, `"reps_2018"`).

### `getClassicStudyCohorts(studyId, role = NULL)`
Returns the `CohortGenerator`-ready `data.frame` (`cohortId`, `cohortName`, `json`, `sql`, plus `key`, `role`, `publishedId`, `predictorGroup`, `windowStart`, `windowEnd`, `hasLookahead`), optionally filtered by `role` (`"target"`, `"outcome"`, `"predictor"`).

### `exportClassicStudyCohorts(studyId, outDir, role = NULL, overwrite = TRUE)`
Exports `json/<key>.json`, `sql/<key>.sql`, `CohortsToCreate.csv`, `tasks_<studyId>.csv`, and `manifest.json` into `outDir`.
