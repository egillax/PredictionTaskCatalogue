"""PredictionTaskCatalogue — Python-first OMOP CDM clinical prediction task catalogue.

Zero-dependency access to 170 curated, zero-lookahead clinical prediction tasks
across **General Practice** (35 tasks, IPCI version S), **Hospital & ICU**
(38 tasks, MIMIC-IV v3.1), and **Claims & Hospital EHR** (97 tasks across
Waves 1-2), together with 270 pre-compiled OHDSI Circe JSONs and multi-dialect
SQL definitions.
"""

from . import classic_studies
from .catalogue import (
    CareSetting,
    CohortDef,
    DataFrameBackend,
    ExportResult,
    PrecedentGrade,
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
    get_tasks_polars,
    list_settings,
    list_waves,
    render_sql,
)

__version__ = "0.12.0"

__all__ = [
    "CareSetting",
    "CohortDef",
    "DataFrameBackend",
    "ExportResult",
    "PrecedentGrade",
    "SettingInfo",
    "TaskSpec",
    "WaveInfo",
    "__version__",
    "classic_studies",
    "data_dir",
    "export_cohorts",
    "get_cohort",
    "get_cohorts",
    "get_task",
    "get_task_cohorts",
    "get_tasks",
    "get_tasks_df",
    "get_tasks_polars",
    "list_settings",
    "list_waves",
    "render_sql",
]
