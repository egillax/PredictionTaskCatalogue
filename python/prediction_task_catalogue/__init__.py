"""PredictionTaskCatalogue Python API.

Pure-stdlib Python interface to the bundled OMOP CDM clinical prediction task
waves (`ipci`, `wave1`, `wave2`, `wave1c`) and pre-compiled OHDSI Circe JSON +
multi-dialect SQL cohorts.
"""

from .catalogue import (
    CohortDef,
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
    list_waves,
    render_sql,
)

__version__ = "0.5.0"

__all__ = [
    "__version__",
    "WaveInfo",
    "TaskSpec",
    "CohortDef",
    "data_dir",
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
