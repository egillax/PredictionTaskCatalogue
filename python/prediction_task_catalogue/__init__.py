"""PredictionTaskCatalogue — Python-first OMOP CDM clinical prediction task catalogue.

Provides zero-dependency access to 170 curated, zero-lookahead clinical
prediction tasks across **General Practice** (35 tasks, IPCI version S),
**Hospital & ICU** (38 tasks, MIMIC-IV v3.1), and **US Claims & Hospital EHR**
(97 tasks across Waves 1–2), together with 226 pre-compiled OHDSI Circe JSONs
and multi-dialect SQL definitions.
"""

from .catalogue import (
    CohortDef,
    SettingInfo,
    TaskSpec,
    WaveInfo,
    data_dir,
    export_cohorts,
    get_cohort,
    get_cohorts,
    get_task,
    get_task_cohorts,
    get_tasks,
    get_tasks_df,
    list_settings,
    list_waves,
    render_sql,
)

__version__ = "0.6.0"

__all__ = [
    "__version__",
    "SettingInfo",
    "WaveInfo",
    "TaskSpec",
    "CohortDef",
    "data_dir",
    "list_settings",
    "list_waves",
    "get_tasks",
    "get_tasks_df",
    "get_task",
    "get_cohorts",
    "get_cohort",
    "get_task_cohorts",
    "export_cohorts",
    "render_sql",
]
