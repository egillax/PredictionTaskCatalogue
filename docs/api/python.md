# Python API Reference

`prediction_task_catalogue` is a pure-standard-library Python package (Python 3.9+, PEP 561 typed via `py.typed`, zero required third-party dependencies).

## Top-Level Functions

::: prediction_task_catalogue.list_settings
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.list_waves
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_tasks
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_tasks_df
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_tasks_polars
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_task
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_cohorts
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_cohort
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.get_task_cohorts
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.export_cohorts
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.render_sql
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.data_dir
    options:
      heading_level: 3
      show_root_heading: true

## Data Models & Type Aliases

::: prediction_task_catalogue.SettingInfo
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.WaveInfo
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.TaskSpec
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.CohortDef
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.ExportResult
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.CareSetting
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.PrecedentGrade
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.DataFrameBackend
    options:
      heading_level: 3
      show_root_heading: true

## Classic OHDSI Studies (`prediction_task_catalogue.classic_studies`)

Isolated namespace for verbatim landmark published OHDSI studies (kept separate from the 170-task zero-lookahead benchmark).

::: prediction_task_catalogue.classic_studies.list_studies
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.get_study
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.get_study_cohorts
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.export_study
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.find_lookahead
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.ClassicStudy
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.ClassicStudyInfo
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.StudyCohortDef
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.PredictorGroup
    options:
      heading_level: 3
      show_root_heading: true

::: prediction_task_catalogue.classic_studies.ClassicTaskSpec
    options:
      heading_level: 3
      show_root_heading: true
