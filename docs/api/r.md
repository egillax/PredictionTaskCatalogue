# R API Reference (`PredictionTaskCatalogue`)

The companion R package lives in `pkg/` and shares the exact same bundled cohort definitions and task registries (`pkg/inst/`) with the Python API. It installs cleanly without C++ compilation, `PhenotypeLibrary`, `CirceR`, or Python.

```r
install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
library(PredictionTaskCatalogue)
```

---

## Core Catalogue Functions

### `listCatalogueSettings()`
Returns a `data.frame` of the four canonical clinical care settings (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`), accepted aliases, validated databases, and task/cohort counts.

### `listCatalogueWaves()`
Returns a `data.frame` of all bundled versioned waves (`general_practice`, `hospital_icu`, `wave1`, `wave2`, `wave1c`, `wave1a`, `wave1b`).

### `getCatalogueTasks(wave = NULL, onlyTasks = NULL, setting = NULL, domain = NULL, grade = NULL)`
Loads task specifications by care setting or wave. Accepts aliases such as `"ipci"`, `"gp"`, `"primary_care"`, and `"icu"`.

```r
# General Practice tasks ranked #1 -> #35
gp_tasks <- getCatalogueTasks(setting = "general_practice")

# Filter by clinical domain and precedent grade
gp_cv <- getCatalogueTasks(setting = "general_practice", domain = "cardiovascular", grade = "A")

# Or load a specific production screening wave
w1 <- getCatalogueTasks(wave = "wave1")
```

### `getCatalogueCohorts(wave = NULL, cohortIds = NULL, onlyTasks = NULL, setting = NULL)`
Returns a `CohortGenerator`-ready `cohortDefinitionSet` (`cohortId`, `cohortName`, `json`, `sql`) directly from pre-compiled files under `inst/cohorts/`.

```r
cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
```

### `exportCatalogueCohorts(outDir, wave = NULL, onlyTasks = NULL, cohortIds = NULL, overwrite = TRUE, setting = NULL)`
Writes `<cohortId>.json`, `<cohortId>.sql`, `CohortsToCreate.csv`, and `tasks_<label>.csv` to `outDir`.

```r
exportCatalogueCohorts("./my_cohorts", setting = "general_practice", onlyTasks = "af_to_mortality_1y")
```

---

## Production Database Screening Functions

### `runCatalogueScreening(...)`
Materializes cohorts via `CohortGenerator`, records strictly censored cohort counts (`minCellCount = 5`), executes multi-dialect `TaskDiagnosticsV3` (Modules M1–M7), verifies zero small-cell privacy violations via `assertNoSmallCells()`, and writes one aggregate-only zip archive safe to return from production sites.

```r
# CLI screening across all configured Databricks databases (see pkg/README_PRODUCTION.md)
# Rscript pkg/extras/runCatalogueScreening.R --wave=wave1
# Rscript pkg/extras/runCatalogueScreening.R --wave=wave2
```

### `assertNoSmallCells(files, minCellCount = 5L)`
Privacy gate that scans aggregate CSV files before export and aborts if any patient count column contains an uncensored integer strictly between `0` and `minCellCount`.
