---
hide:
  - navigation
---

# Getting Started

`PredictionTaskCatalogue` ships as a standard-library Python package (`prediction_task_catalogue`) and a companion R package (`PredictionTaskCatalogue`), both reading the same 250 pre-compiled OHDSI cohort definitions.

## Installation

=== "Python (`uv` / `pip`)"

    Requires Python 3.9 or newer. The core API uses only the Python standard library.

    ```bash
    # With uv (recommended)
    uv add "prediction-task-catalogue @ git+https://github.com/egillax/PredictionTaskCatalogue.git"
    # or into an existing environment:
    uv pip install git+https://github.com/egillax/PredictionTaskCatalogue.git

    # With pip
    pip install git+https://github.com/egillax/PredictionTaskCatalogue.git

    # From a local clone (editable install for development)
    git clone https://github.com/egillax/PredictionTaskCatalogue.git
    cd PredictionTaskCatalogue
    uv pip install -e .

    # Optional Polars or pandas DataFrame support
    uv pip install ".[polars]"
    uv pip install ".[pandas]"
    ```

=== "R (`CohortGenerator` / `PatientLevelPrediction`)"

    Requires `CohortGenerator`, `DatabaseConnector`, `SqlRender`, `jsonlite`, and `zip`. Neither `PhenotypeLibrary`, `CirceR`, `Cyclops`, nor Python is needed at runtime.

    ```r
    # Directly from GitHub
    remotes::install_github("egillax/PredictionTaskCatalogue", subdir = "pkg")

    # Or from a local checkout (repository root)
    install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
    ```

## Listing Care Settings and Tasks

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    for s in ptc.list_settings():
        print(f"{s.setting:18s} | {s.n_primary_tasks:2d} primary | validated: {', '.join(s.validated_on)}")
    ```

    Expected output:

    ```text
    general_practice   | 35 primary | validated: IPCI_vS
    hospital_icu       | 38 primary | validated: MIMIC_IV_v3.1
    claims             | 97 primary | validated: CCAE, MDCD, MDCR, OPTUM_CLAIMS, HEALTHVERITY
    hospital_ehr       | 96 primary | validated: OPTUM_EHR
    ```

    Filter by clinical domain, precedent grade, horizon, or validated database:

    ```python
    # Grade-A cardiovascular tasks in General Practice
    gp_cv = ptc.get_tasks("general_practice", domain="cardiovascular", grade="A")

    # Short-horizon (<= 30 day) Hospital & ICU tasks
    icu_30d = ptc.get_tasks("hospital_icu", max_horizon_days=30)

    # Claims tasks empirically validated on CCAE
    ccae_ready = ptc.get_tasks("claims", validated_on="CCAE")

    # Polars or pandas DataFrame views (optional extras)
    df_pl = ptc.get_tasks_polars("general_practice")
    df_pd = ptc.get_tasks_df("general_practice", backend="pandas")
    ```

=== "CLI"

    ```bash
    ptc tasks --setting general_practice --top 5
    ```

    Expected output (`T`/`O` = Target/Outcome cohort IDs; `TAR` = Time-at-Risk window in days):

    ```text
      1. af_to_mortality_1y                           | T=96405 -> O=   25 | TAR=1..365d
      2. dementia_to_mortality_1y                     | T=  864 -> O=   25 | TAR=1..365d
      3. adults_to_incident_af_6m                     | T=96071 -> O=  405 | TAR=1..180d
      4. adults40_to_ascvd_mace_5y                    | T=94029 -> O=94028 | TAR=1..1825d
      5. hf_to_mortality_1y                           | T=94002 -> O=   25 | TAR=1..365d
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    listCatalogueSettings()
    gp_cv <- getCatalogueTasks(setting = "general_practice", domain = "cardiovascular", grade = "A")
    icu   <- getCatalogueTasks(setting = "hospital_icu")
    ```

Use `setting=` (default) to pick tasks for your clinical environment (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`). Use `wave=` when pinning a specific release batch (such as `wave="wave1"` for the 44-task verified Claims & EHR core, or `wave="wave2"` for the 53-task expansion). Aliases `"primary_care"`, `"gp"`, and `"ipci"` map to `"general_practice"`, while `"icu"` and `"mimic"` map to `"hospital_icu"`.

## Fetching Cohorts and Exporting Files

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    # Inspect target and outcome cohorts in memory
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
    print(target)
    # CohortDef(cohort_id=96405, cohort_name='Atrial Fibrillation or Flutter (Stock PL #405, Age >= 18)',
    #           source='PhenotypeLibrary_v3.37.0_AgeFiltered', waves=('general_practice', 'wave1'))

    # Access parsed Circe JSON dict or OHDSI T-SQL template
    circe_dict = target.json
    rendered_tsql = ptc.render_sql(
        target.sql,
        cdm_database_schema="cdm",
        target_database_schema="scratch",
        target_cohort_table="my_cohorts",
        target_cohort_id=target.cohort_id,
    )

    # Export standalone .json / .sql files and CSV manifests for any task(s)
    res = ptc.export_cohorts("./exported_tasks", only_tasks=["af_to_mortality_1y", "mimic_admit_to_mort_30d"])
    print(res["tasks_file"], len(res["json_files"]))
    ```

    !!! warning "SQL Dialect Note for `render_sql()`"
        Bundled `.sql` files are OHDSI SQL Server (T-SQL) templates using `#Codesets` temporary tables and `DATEADD`. `render_sql()` performs `@parameter` substitution only. When running against PostgreSQL, DuckDB, Databricks/Spark, Snowflake, BigQuery, Redshift, or Oracle, translate the template with OHDSI `SqlRender` or a Circe-to-SQL engine (see [Python Pipelines Guide](guides/python-pipelines.md)).

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    exportCatalogueCohorts("./exported_tasks", onlyTasks = c("af_to_mortality_1y", "mimic_admit_to_mort_30d"))
    ```

## Next Steps

- **[Task Explorer](explorer.md):** Filter all 170 tasks by care setting, domain, horizon, and provenance, and inspect documented paper deviations.
- **[Care Settings & Database Matrix](populations/index.md):** Match your OMOP CDM database to the appropriate task battery.
- **[Python Pipelines Guide](guides/python-pipelines.md):** Integrate cohorts with Polars, pandas, DuckDB, MEDS, or Python Circe compilers (`prognos`).
- **[OHDSI & PatientLevelPrediction Guide](guides/ohdsi-plp.md):** Run tasks with `CohortGenerator` and `PatientLevelPrediction`.
- **[Methodology & Quality Assurance](methodology.md):** Review zero-lookahead enforcement, precedent grades, and the seven-module `TaskDiagnosticsV3` screening suite.
