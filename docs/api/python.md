# Python API & CLI Reference

`prediction_task_catalogue` is a pure-standard-library Python package (Python 3.9+, zero required third-party dependencies).

## Top-Level Functions

::: prediction_task_catalogue.catalogue
    options:
      members:
        - list_settings
        - list_waves
        - get_tasks
        - get_tasks_df
        - get_task
        - get_cohorts
        - get_cohort
        - get_task_cohorts
        - export_cohorts
        - render_sql
        - data_dir

## Data Models

::: prediction_task_catalogue.catalogue
    options:
      members:
        - SettingInfo
        - WaveInfo
        - TaskSpec
        - CohortDef

## Command-Line Interface (`ptc-catalogue`)

Installing the Python package registers the `ptc-catalogue` CLI entry point (also runnable as `python -m prediction_task_catalogue`):

```bash
# List care settings and aliases
ptc-catalogue settings

# List all bundled waves
ptc-catalogue waves

# List top 10 General Practice tasks (or filter by domain / grade)
ptc-catalogue tasks --setting general_practice --top 10
ptc-catalogue tasks --setting general_practice --domain cardiovascular --grade A

# Inspect full metadata + cohort IDs for one task (JSON output)
ptc-catalogue show af_to_mortality_1y

# Export Circe JSONs, OHDSI SQLs, and CSV manifests to a directory
ptc-catalogue export --setting general_practice --tasks af_to_mortality_1y hf_to_mortality_1y --out ./out
```
