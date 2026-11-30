# PredictionTaskCatalogue

A curated, zero-lookahead **OMOP CDM clinical prediction task catalogue** organized by **clinical care setting** — shipped as a **zero-dependency Python package** (`prediction_task_catalogue`) with a companion **R API** (`PredictionTaskCatalogue`) and **`250` pre-compiled OHDSI Circe JSON & 8-dialect SQL cohorts**.

<div class="grid cards" markdown>

-   :material-stethoscope:{ .lg .middle } **General Practice — 35 Tasks**

    ---

    Longitudinal primary-care screening, chronic disease progression, labs, and medication safety. **35/35** passed empirical screening ([`PASS_V3`](methodology.md#verdict)) on IPCI version S and ranked `#1`–`#35`.

    [:octicons-arrow-right-24: Browse General Practice](populations/general-practice.md)

-   :material-hospital-building:{ .lg .middle } **Hospital & ICU — 38 Tasks**

    ---

    Acute inpatient, emergency department, ICU organ failure, mortality, and 30-day readmission. **100% [Grade A](methodology.md#grades)** external literature precedent, **38/38** [`PASS_V3`](methodology.md#verdict) on MIMIC-IV v3.1.

    [:octicons-arrow-right-24: Browse Hospital & ICU](populations/hospital-icu.md)

-   :material-database-check:{ .lg .middle } **Claims & Hospital EHR — 97 Tasks**

    ---

    Multi-domain longitudinal tasks across US commercial, Medicaid, Medicare claims and integrated EHRs: **Wave 1** (`44/44` benchmark-ready across 6 US databases) + **Wave 2** (`53` expansion tasks, `45/53` clean with `8` queued for polish confirmation).

    [:octicons-arrow-right-24: Browse Claims & EHR](populations/claims-and-ehr.md)

-   :material-table-search:{ .lg .middle } **Interactive Task Explorer**

    ---

    Search and filter all **170 zero-lookahead tasks** by care setting, clinical domain, horizon, or Stock PhenotypeLibrary provenance with one-click copyable Python, CLI, and R snippets.

    [:octicons-arrow-right-24: Open Task Explorer](explorer.md)

</div>

---

## 30-Second Quickstart

=== "Python (Primary)"

    ```bash
    uv pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
    # or: pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
    ```

    ```python
    import prediction_task_catalogue as ptc

    # 1. Discover available care settings
    ptc.list_settings()
    # general_practice (35 primary), hospital_icu (38), claims (97), hospital_ehr (96)

    # 2. Fetch General Practice tasks (ranked #1 -> #35 by plug-and-play quality)
    gp_tasks = ptc.get_tasks("general_practice")
    gp_tasks[0]
    # TaskSpec(rank=1, task_id='af_to_mortality_1y', settings=('general_practice',),
    #          target_id=96405, outcome_id=25, tar='1..365d')

    # 3. Pull parsed Circe JSON (dict) and parameterized OHDSI SQL directly
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
    circe_dict = target.json   # parsed Circe dict ready for ATLAS or Python compilers (e.g. prognos)
    ohdsi_sql  = target.sql    # parameterized OHDSI T-SQL template

    # 4. Export raw .json / .sql files + CSV manifest in one line
    ptc.export_cohorts("./my_cohorts", only_tasks=["af_to_mortality_1y"])
    ```

=== "CLI"

    ```bash
    ptc settings
    ptc tasks --setting general_practice --top 5
    ptc show af_to_mortality_1y
    ptc export --tasks af_to_mortality_1y --out ./my_cohorts
    ```

=== "R (Companion API)"

    ```r
    install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
    library(PredictionTaskCatalogue)

    listCatalogueSettings()
    tasks   <- getCatalogueTasks(setting = "general_practice")
    cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    # `cohorts` is directly CohortGenerator::generateCohortSet()-compatible!

    exportCatalogueCohorts("./my_cohorts", onlyTasks = "af_to_mortality_1y")
    ```

---

## Core Design Principles

1. **Zero Target Look-Ahead:** Every target cohort across all 170 tasks is programmatically tested in CI to ensure inclusion rules never peek past index Day 0.
2. **Empirically Audited on Real OMOP Data:** Tasks are screened through our 7-module aggregate-only [`TaskDiagnosticsV3`](methodology.md) pipeline (index-code purity, orphan concepts, temporal corroboration, visit context, site+year confounding, 3-way censoring, and drug route / lab unit checks).
3. **Single Source of Truth Across Python & R:** One pre-compiled set of `250` OHDSI Circe JSONs and 8-dialect-verified SQL templates (`spark`, `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, `duckdb`) powers both packages — requiring neither `PhenotypeLibrary` nor `CirceR` at runtime.
4. **Self-Contained Eligibility & Transparent Provenance:** Every target cohort enforces its described age (and sex) eligibility directly inside its Circe JSON and SQL (zero hidden post-hoc demographic filters required) while explicitly recording whether it is unmodified Stock PhenotypeLibrary, Stock PhenotypeLibrary `+ Age`, or a care-setting-adapted definition.
