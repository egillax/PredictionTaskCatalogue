# Getting Started

`PredictionTaskCatalogue` is designed as a **zero-dependency Python package** with a **companion pure-R package**, both reading from the exact same pre-compiled OHDSI cohort definitions.

---

## Installation

=== "Python (pip / uv)"

    Requires **Python 3.9+**. Core API has **zero third-party dependencies** (`pandas` is optional if you want DataFrame helpers).

    ```bash
    # Install directly from GitHub
    pip install git+https://github.com/egillax/PredictionTaskCatalogue.git

    # Or from a local checkout
    git clone https://github.com/egillax/PredictionTaskCatalogue.git
    cd PredictionTaskCatalogue
    pip install .

    # Editable install for contributors (reads pkg/inst/ directly)
    pip install -e .

    # Optional pandas support for get_tasks_df()
    pip install ".[pandas]"
    ```

=== "R (CohortGenerator / PLP)"

    Requires only standard OHDSI lightweight packages (`CohortGenerator`, `DatabaseConnector`, `SqlRender`, `jsonlite`, `zip`). Requires **no** `PhenotypeLibrary`, `CirceR`, `Cyclops`, or Python at runtime.

    ```r
    # From a local checkout (from the repository root)
    install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")

    # Or directly from GitHub
    remotes::install_github("egillax/PredictionTaskCatalogue", subdir = "pkg")
    ```

---

## Filtering Tasks by Care Setting & Clinical Properties

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    # Browse care settings (general_practice, hospital_icu, claims, hospital_ehr)
    for s in ptc.list_settings():
        print(f"{s.setting:18s} ({s.n_tasks} tasks) — validated on {', '.join(s.validated_on)}")

    # Filter General Practice tasks by clinical domain, precedent grade, and horizon
    gp_cv = ptc.get_tasks("general_practice", domain="cardiovascular", grade="A")
    short_icu = ptc.get_tasks("hospital_icu", max_horizon_days=30)
    ccae_verified = ptc.get_tasks("claims", validated_on="CCAE")

    # Optional pandas DataFrame view
    df = ptc.get_tasks_df("general_practice")
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    listCatalogueSettings()
    gp_cv <- getCatalogueTasks(setting = "general_practice", domain = "cardiovascular", grade = "A")
    icu   <- getCatalogueTasks(setting = "hospital_icu")
    w1    <- getCatalogueTasks(wave = "wave1")
    ```

!!! note "Backwards-Compatible Aliases"
    Aliases such as `"primary_care"`, `"gp"`, `"ipci"` resolve transparently to `"general_practice"`, and `"icu"`, `"mimic"` resolve to `"hospital_icu"`. Existing Databricks screening scripts using `wave = "wave1"`, `"wave1c"`, or `"wave2"` continue to work unchanged.

---

## Fetching Cohorts (Circe JSON & Multi-Dialect OHDSI SQL)

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    # Fetch both cohorts for a single task
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")

    print(target.cohort_id, target.cohort_name)
    print(target.source)       # PhenotypeLibrary_v3.37.0 (unmodified stock PL #405)

    # 1. Circe JSON as a Python dict or raw string (for ATLAS, Circe, prognos, etc.)
    circe_dict = target.json
    circe_str  = target.json_str

    # 2. Parameterized OHDSI SQL (ready for SqlRender dialect translation)
    rendered = ptc.render_sql(
        target.sql,
        cdm_database_schema="cdm",
        target_database_schema="scratch",
        target_cohort_table="my_cohorts",
        target_cohort_id=target.cohort_id,
    )
    ```

=== "R (CohortGenerator)"

    ```r
    library(PredictionTaskCatalogue)
    library(CohortGenerator)

    # Get CohortGenerator-ready data.frame (cohortId, cohortName, json, sql)
    cohorts <- getCatalogueCohorts("general_practice", onlyTasks = "af_to_mortality_1y")

    # Materialize directly into any OMOP CDM supported by DatabaseConnector
    tblNames <- getCohortTableNames("ptc_gp_demo")
    createCohortTables(connectionDetails, cohortDatabaseSchema = "scratch", cohortTableNames = tblNames)
    generateCohortSet(
      connectionDetails = connectionDetails,
      cdmDatabaseSchema = "cdm",
      cohortDatabaseSchema = "scratch",
      cohortTableNames = tblNames,
      cohortDefinitionSet = cohorts
    )
    ```

---

## Exporting JSON & SQL Files to Disk

If you want standalone `.json` and `.sql` files (for importing into ATLAS, passing to `prognos` / MEDS pipelines, or archiving a study package):

=== "Python"

    ```python
    res = ptc.export_cohorts(
        "./exported_gp",
        setting="general_practice",
        only_tasks=["af_to_mortality_1y", "hf_to_mortality_1y"],
    )
    # Writes:
    #   ./exported_gp/json/{25,405,94002}.json
    #   ./exported_gp/sql/{25,405,94002}.sql
    #   ./exported_gp/CohortsToCreate.csv
    #   ./exported_gp/tasks_general_practice.csv
    ```

=== "CLI"

    ```bash
    ptc-catalogue export \
      --setting general_practice \
      --tasks af_to_mortality_1y hf_to_mortality_1y \
      --out ./exported_gp
    ```

=== "R"

    ```r
    exportCatalogueCohorts(
      outDir    = "./exported_gp",
      setting   = "general_practice",
      onlyTasks = c("af_to_mortality_1y", "hf_to_mortality_1y")
    )
    ```
