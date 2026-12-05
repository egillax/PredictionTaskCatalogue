# Python Pipelines Guide (`Polars`, `pandas`, `prognos`, `MEDS`)

`prediction_task_catalogue` supports Python clinical ML workflows using only the Python standard library.

## 1. Browsing and Selecting Tasks with Polars or pandas

```python
import prediction_task_catalogue as ptc

# Load General Practice tasks into Polars (pip install "prediction-task-catalogue[polars]")
df = ptc.get_tasks_polars("general_practice")

# Filter to Grade-A tasks with horizon <= 1 year (365 days)
short_med = df.filter(
    (df["precedent_grade"] == "A") & (df["risk_window_end"] <= 365)
)
print(short_med.select(["recommended_rank", "task_id", "target_id", "outcome_id", "risk_window_end"]))
```

For `pandas`, pass `backend="pandas"` (the default of `get_tasks_df`):

```python
pdf = ptc.get_tasks_df("hospital_icu", max_horizon_days=30)
```

## 2. Passing Circe JSONs into Python Cohort Engines (`prognos`, MEDS, or ATLAS)

Every cohort returned by `get_task_cohorts()` or `get_cohorts()` exposes both the parsed OHDSI Circe JSON dictionary (`cohort.json`, compatible with ATLAS and Python Circe compilers such as `prognos`) and raw UTF-8 text (`cohort.json_str`):

```python
import prediction_task_catalogue as ptc

task = ptc.get_task("af_to_mortality_1y")
target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")

# Option A: Pass directly into prognos (lazy import, zero install-time dependency)
# pg_target, pg_outcome = target.to_prognos(), outcome.to_prognos()

# Option B: Pass parsed Circe dicts directly in memory
target_circe = target.json
outcome_circe = outcome.json

# Option C: Export files on disk for CLI or batch pipelines
exported = ptc.export_cohorts("./work/af_mortality", only_tasks=["af_to_mortality_1y"])
print("Target JSON:", exported["json_files"][0])
print("Manifest:", exported["tasks_file"])
```

For verbatim published OHDSI `PatientLevelPrediction` studies (including multi-outcome studies and predictor/covariate cohort bundles such as Seek COVER and Walters Dementia), see the isolated [Classic OHDSI Studies](../classic-studies.md) collection (`prediction_task_catalogue.classic_studies`).

!!! info "Pure Circe JSON vs. Multi-Dialect OHDSI SQL"
    - 34/35 General Practice tasks, 2/38 Hospital & ICU tasks, and 97/97 Claims & EHR tasks are Pure Circe JSON (`task.cohort_mode == "Pure Circe JSON"`).
    - 36/38 Hospital & ICU tasks (requiring exact hospital/ICU discharge timestamps or patient-relative KDIGO creatinine rises) and 1/35 General Practice task (`lab_ckd3_to_ckd_progression_3y`, requiring a patient-relative >=40% eGFR decline) provide both a Circe reference JSON and a verified multi-dialect OHDSI SQL template (`cohort.sql`).

## 3. Working with Pre-Compiled OHDSI SQL Templates

Bundled `.sql` files are OHDSI SQL Server (T-SQL) templates using standard `@parameter` placeholders (`@cdm_database_schema`, `@vocabulary_database_schema`, `@target_database_schema`, `@results_database_schema`, `@target_cohort_table`, `@target_cohort_id`).

```python
import prediction_task_catalogue as ptc

target, _ = ptc.get_task_cohorts("af_to_mortality_1y")
rendered_tsql = ptc.render_sql(
    target.sql,
    cdm_database_schema="cdm",
    target_database_schema="scratch",
    target_cohort_table="cohorts",
    target_cohort_id=target.cohort_id,
)
```

!!! warning "Translating to Non-SQL-Server Dialects"
    `render_sql()` substitutes `@parameter` tokens only. It does not translate T-SQL constructs (`#Codesets` temp tables, `DATEADD`, `UPDATE STATISTICS`) to PostgreSQL, DuckDB, Databricks/Spark, Snowflake, BigQuery, Redshift, or Oracle.

    To execute bundled `.sql` templates against another DBMS:

    - **In Python:** Pass `cohort.json` into a Python Circe compiler (such as `prognos`), or translate `rendered_tsql` with OHDSI `SqlRender`.
    - **In R:** Pass `getCatalogueCohorts()` directly to `CohortGenerator::generateCohortSet()`, which renders and translates across all 8 OHDSI dialects automatically.

## 4. Batch-Iterating Over a Care Setting

```python
import prediction_task_catalogue as ptc

for task in ptc.get_tasks("general_practice", domain="cardiovascular"):
    target, outcome = ptc.get_task_cohorts(task.task_id)
    print(
        f"#{task.recommended_rank:2d} {task.task_id:38s} | "
        f"TAR {task.risk_window_start}..{task.risk_window_end}d | "
        f"T={target.cohort_id} ({target.source}) -> O={outcome.cohort_id}"
    )
```
