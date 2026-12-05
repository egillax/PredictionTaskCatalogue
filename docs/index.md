---
hide:
  - navigation
  - toc
---

<div class="ptc-home-wrap" markdown>

# Prediction Task Catalogue

<p class="ptc-lead">
An OMOP CDM clinical prediction benchmark organized by care setting, with zero target look-ahead and self-contained demographic eligibility. Distributed as a standard-library Python package (<code>prediction_task_catalogue</code>) and a companion R package (<code>PredictionTaskCatalogue</code>) backed by 270 pre-compiled OHDSI Circe JSON and 8-dialect SQL cohorts.
</p>

<div class="ptc-actions">
  <a class="ptc-cta-primary" href="explorer/">Explore 170 Tasks</a>
  <a class="ptc-cta-secondary" href="getting-started/">Getting Started</a>
  <a class="ptc-cta-link" href="methodology/">Read Methodology &amp; QA &rarr;</a>
</div>

## Care Settings

Each clinical care setting bundles tasks matched to that environment's data capture and visit structure, with empirical screening metrics from real OMOP CDM databases.

<div class="ptc-home-table-wrap" markdown>

| Care Setting | Primary Tasks | Validated Databases | Scope |
|---|---:|---|---|
| **[General Practice](populations/general-practice.md)** | 35 | IPCI version S (35/35 [`PASS_V3`](methodology.md#verdict)) | Primary-care screening, chronic disease progression, outpatient labs, and medication safety; ordered #1 to #35. |
| **[Hospital & ICU](populations/hospital-icu.md)** | 38 | MIMIC-IV v3.1 (38/38 [`PASS_V3`](methodology.md#verdict)) | Inpatient, emergency department, and ICU mortality, organ failure, and 30-day readmission; 100% [Grade A](methodology.md#grades) external precedent. |
| **[Administrative Claims](populations/claims-and-ehr.md)** | 97 | CCAE, MDCD, MDCR, Optum Claims, HealthVerity | Multi-domain longitudinal tasks across US commercial, Medicaid, and Medicare claims (Waves 1 and 2). |
| **[Hospital EHR](populations/claims-and-ehr.md)** | 96 | Optum EHR | Integrated health-system EHR longitudinal tasks across 6 clinical domains. |

</div>

See the [Care Settings Overview and Database Matrix](populations/index.md#validated-databases) for database eligibility, `death`-table coverage, and wave definitions.

## Quickstart

=== "Python"

    ```bash
    uv pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
    # or: pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
    ```

    ```python
    import prediction_task_catalogue as ptc

    # List available care settings
    ptc.list_settings()
    # general_practice (35 primary), hospital_icu (38), claims (97), hospital_ehr (96)

    # Load General Practice tasks (ordered #1 to #35 by readiness and diagnostics)
    gp_tasks = ptc.get_tasks("general_practice")
    gp_tasks[0]
    # TaskSpec(rank=1, task_id='af_to_mortality_1y', settings=('general_practice',),
    #          target_id=96405, outcome_id=25, tar='1..365d')

    # Read parsed Circe JSON (dict) and parameterized OHDSI SQL directly
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
    circe_dict = target.json   # ready for ATLAS or Python compilers (e.g. prognos)
    ohdsi_sql  = target.sql    # parameterized OHDSI T-SQL template

    # Export standalone .json / .sql files and CSV manifest
    ptc.export_cohorts("./my_cohorts", only_tasks=["af_to_mortality_1y"])
    ```

=== "CLI"

    ```bash
    ptc settings
    ptc tasks --setting general_practice --top 5
    ptc show af_to_mortality_1y
    ptc export --tasks af_to_mortality_1y --out ./my_cohorts
    ```

=== "R"

    ```r
    remotes::install_github("egillax/PredictionTaskCatalogue", subdir = "pkg")
    library(PredictionTaskCatalogue)

    listCatalogueSettings()
    tasks   <- getCatalogueTasks(setting = "general_practice")
    cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    # `cohorts` passes directly to CohortGenerator::generateCohortSet()

    exportCatalogueCohorts("./my_cohorts", onlyTasks = "af_to_mortality_1y")
    ```

## Design and Verification

1. **Zero target look-ahead:** Automated CI tests parse every target cohort across all 170 tasks and verify that no inclusion window extends past index Day 0.
2. **Empirical screening on real OMOP data:** Tasks are evaluated with aggregate-only diagnostics ([`TaskDiagnosticsV3`](methodology.md)) covering index-code purity, orphan concepts, outcome timing, visit context, site and calendar-year confounding, censoring, and drug routes or lab units.
3. **Shared cohort definitions across Python and R:** Both packages read the same 270 pre-compiled OHDSI Circe JSONs and 8-dialect-verified SQL templates (`spark`, `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, `duckdb`), without requiring `PhenotypeLibrary` or `CirceR` at runtime.
4. **Self-contained eligibility and documented paper deviations:** Every target cohort encodes its described age and sex rules directly in JSON and SQL. All 73 General Practice and Hospital/ICU tasks also record the cited paper's exact study population alongside any OMOP adaptation and its rationale.

</div>
