# Getting Started

`PredictionTaskCatalogue` ships as a **zero-dependency Python package** (`prediction_task_catalogue`) with a **companion pure-R package** (`PredictionTaskCatalogue`), both powered by the same pre-compiled OHDSI cohort definitions.

---

## Installation

=== "Python (`uv` / `pip`)"

    Requires **Python 3.9+**. Core API uses the Python standard library only.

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

    Requires only lightweight OHDSI packages (`CohortGenerator`, `DatabaseConnector`, `SqlRender`, `jsonlite`, `zip`). Requires **no** `PhenotypeLibrary`, `CirceR`, `Cyclops`, or Python at runtime.

    ```r
    # From a local checkout (repository root)
    install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")

    # Or directly from GitHub
    remotes::install_github("egillax/PredictionTaskCatalogue", subdir = "pkg")
    ```

---

## First Steps: Discovering Care Settings & Tasks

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

    Filter orthogonally by clinical domain, precedent grade, horizon, or empirically validated database:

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
      1. af_to_mortality_1y                           | T=96405 -> O=   25 | TAR=1..365d [Tier 1: Flagship Start-Here]
      2. dementia_to_mortality_1y                     | T=  864 -> O=   25 | TAR=1..365d [Tier 1: Flagship Start-Here]
      3. adults_to_incident_af_6m                     | T=96071 -> O=  405 | TAR=1..180d [Tier 1: Flagship Start-Here]
      4. adults40_to_ascvd_mace_5y                    | T=94029 -> O=94028 | TAR=1..1825d [Tier 1: Flagship Start-Here]
      5. hf_to_mortality_1y                           | T=94002 -> O=   25 | TAR=1..365d [Tier 1: Flagship Start-Here]
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    listCatalogueSettings()
    gp_cv <- getCatalogueTasks(setting = "general_practice", domain = "cardiovascular", grade = "A")
    icu   <- getCatalogueTasks(setting = "hospital_icu")
    ```

!!! note "Care settings vs. waves (and aliases)"
    Use **`setting=`** (default) to pick tasks for your clinical environment (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`). Use **`wave=`** when pinning a specific release batch (such as `wave="wave1"` for the 44-task fully verified Claims & EHR core, or `wave="wave2"` for the 53-task expansion). Friendly aliases `"primary_care"`, `"gp"`, and `"ipci"` map to `"general_practice"`, while `"icu"` and `"mimic"` map to `"hospital_icu"`.

---

## Fetching Cohorts & Exporting Files

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    # 1. Inspect target & outcome cohorts in memory (concise REPL repr!)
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

    # 2. Export standalone .json / .sql files + CSV manifests for any task(s)
    res = ptc.export_cohorts("./exported_tasks", only_tasks=["af_to_mortality_1y", "mimic_admit_to_mort_30d"])
    print(res["tasks_file"], len(res["json_files"]))
    ```

    !!! warning "SQL Dialect Note for `render_sql()`"
        Bundled `.sql` files are **OHDSI SQL Server (T-SQL) templates** (using `#Codesets` temp tables and `DATEADD`). `render_sql()` performs `@parameter` substitution only. When running against PostgreSQL, DuckDB, Databricks/Spark, Snowflake, BigQuery, Redshift, or Oracle, translate the template using OHDSI `SqlRender` or a Circe-to-SQL engine (see [Python Pipelines Guide](guides/python-pipelines.md)).

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    exportCatalogueCohorts("./exported_tasks", onlyTasks = c("af_to_mortality_1y", "mimic_admit_to_mort_30d"))
    ```

---

## Next Steps

<div class="grid cards" markdown>

-   :material-table-search:{ .lg .middle } **Explore All 170 Tasks**

    Filter by care setting, domain, horizon, and provenance in the [Interactive Task Explorer](explorer.md).

-   :material-language-python:{ .lg .middle } **Python Pipelines Guide**

    Integrate cohorts into Polars, pandas, DuckDB, MEDS, or Python Circe compilers (`prognos`) in [Python Pipelines](guides/python-pipelines.md).

-   :material-language-r:{ .lg .middle } **OHDSI & PLP Guide**

    Wire tasks directly into `CohortGenerator` and `PatientLevelPrediction` in [OHDSI & PLP](guides/ohdsi-plp.md).

-   :material-shield-check:{ .lg .middle } **Quality Methodology**

    Read how zero look-ahead, Precedent Grades, and `TaskDiagnosticsV3` work in [Methodology & QA](methodology.md).

</div>
