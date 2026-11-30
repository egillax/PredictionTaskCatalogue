"""Core Python API for PredictionTaskCatalogue.

Pure-stdlib interface (zero required third-party dependencies) sharing the exact
same single source of truth (`pkg/inst/tasks/` and `pkg/inst/cohorts/`) as the R
`PredictionTaskCatalogue` package.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Iterable, Optional, Sequence, Tuple, Union


@dataclass(frozen=True)
class WaveInfo:
    """Metadata for a bundled screening / benchmark wave."""

    wave: str
    title: str
    description: str
    n_tasks: int
    n_cohorts: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TaskSpec:
    """Specification of a single clinical prediction task."""

    wave: str
    task_id: str
    target_id: int
    outcome_id: int
    risk_window_start: int
    risk_window_end: int
    remove_prior_outcome: bool
    washout_days: Optional[int] = None
    outcome_kind: str = ""
    target_desc: str = ""
    outcome_desc: str = ""
    recommended_rank: Optional[int] = None
    quality_tier: str = ""
    precedent_grade: str = ""
    domain: str = ""
    target_provenance: str = ""
    outcome_provenance: str = ""
    cohort_mode: str = ""
    named_score: str = ""
    primary_pmid: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def horizon_days(self) -> int:
        return self.risk_window_end - self.risk_window_start + 1

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        extra = d.pop("extra", {})
        d.update(extra)
        return d


@dataclass(frozen=True)
class CohortDef:
    """Pre-compiled OHDSI cohort definition (Circe JSON + parameterized SQL)."""

    cohort_id: int
    cohort_name: str
    source: str
    waves: Tuple[str, ...]
    json_str: str
    sql: str
    json_path: Path
    sql_path: Path

    @property
    def json(self) -> dict[str, Any]:
        """Return parsed Circe JSON expression as a Python dict."""
        return json.loads(self.json_str)

    def to_dict(self, *, parse_json: bool = False) -> dict[str, Any]:
        return {
            "cohort_id": self.cohort_id,
            "cohort_name": self.cohort_name,
            "source": self.source,
            "waves": list(self.waves),
            "json": self.json if parse_json else self.json_str,
            "sql": self.sql,
            "json_path": str(self.json_path),
            "sql_path": str(self.sql_path),
        }


def data_dir() -> Path:
    """Locate the bundled catalogue data directory (`tasks/` and `cohorts/`).

    Resolves `_data/` inside wheel installs first, falling back to `pkg/inst/`
    in an editable checkout of the repository.
    """
    pkg_dir = Path(__file__).resolve().parent
    bundled = pkg_dir / "_data"
    if (bundled / "tasks" / "waves.csv").is_file():
        return bundled
    repo_inst = pkg_dir.parents[1] / "pkg" / "inst"
    if (repo_inst / "tasks" / "waves.csv").is_file():
        return repo_inst
    raise FileNotFoundError(
        "PredictionTaskCatalogue data files not found. Expected either "
        f"'{bundled}' or '{repo_inst}' containing tasks/waves.csv."
    )


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _parse_bool(val: str) -> bool:
    return str(val).strip().lower() in {"true", "t", "1", "yes"}


def _parse_opt_int(val: Optional[str]) -> Optional[int]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.upper() == "NA":
        return None
    return int(float(s))


def list_waves() -> list[WaveInfo]:
    """List all bundled prediction task waves."""
    rows = _read_csv(data_dir() / "tasks" / "waves.csv")
    return [
        WaveInfo(
            wave=r["wave"],
            title=r["title"],
            description=r["description"],
            n_tasks=int(r["nTasks"]),
            n_cohorts=int(r["nCohorts"]),
            status=r["status"],
        )
        for r in rows
    ]


def _row_to_task(wave: str, row: dict[str, str]) -> TaskSpec:
    known = {
        "taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd",
        "removePriorOutcome", "washoutDays", "outcomeKind", "targetDesc", "outcomeDesc",
        "recommendedRank", "qualityTier", "precedentGrade", "domain",
        "targetProvenance", "outcomeProvenance", "cohortMode", "namedScore", "primaryPmid",
    }
    extra = {k: v for k, v in row.items() if k not in known}
    return TaskSpec(
        wave=wave,
        task_id=row["taskId"],
        target_id=int(row["targetId"]),
        outcome_id=int(row["outcomeId"]),
        risk_window_start=int(row["riskWindowStart"]),
        risk_window_end=int(row["riskWindowEnd"]),
        remove_prior_outcome=_parse_bool(row["removePriorOutcome"]),
        washout_days=_parse_opt_int(row.get("washoutDays")),
        outcome_kind=row.get("outcomeKind", ""),
        target_desc=row.get("targetDesc", ""),
        outcome_desc=row.get("outcomeDesc", ""),
        recommended_rank=_parse_opt_int(row.get("recommendedRank")),
        quality_tier=row.get("qualityTier", ""),
        precedent_grade=row.get("precedentGrade", ""),
        domain=row.get("domain", ""),
        target_provenance=row.get("targetProvenance", ""),
        outcome_provenance=row.get("outcomeProvenance", ""),
        cohort_mode=row.get("cohortMode", ""),
        named_score=row.get("namedScore", ""),
        primary_pmid=row.get("primaryPmid", ""),
        extra=extra,
    )


def get_tasks(
    wave: str = "ipci",
    only_tasks: Optional[Sequence[str]] = None,
) -> list[TaskSpec]:
    """Load prediction task specifications for a bundled wave.

    Args:
        wave: Wave name from :func:`list_waves` (e.g. ``"ipci"``, ``"wave1"``,
            ``"wave2"``, ``"wave1c"``).
        only_tasks: Optional sequence of ``task_id`` values to filter to.
    """
    task_file = data_dir() / "tasks" / f"{wave}.csv"
    if not task_file.is_file():
        avail = ", ".join(w.wave for w in list_waves())
        raise ValueError(f"Unknown wave '{wave}'. Available waves: {avail}")

    tasks = [_row_to_task(wave, r) for r in _read_csv(task_file)]
    if only_tasks is not None:
        wanted = list(only_tasks)
        by_id = {t.task_id: t for t in tasks}
        unknown = [tid for tid in wanted if tid not in by_id]
        if unknown:
            raise ValueError(
                f"Unknown task_id(s) in wave '{wave}': {', '.join(unknown)}"
            )
        wanted_set = set(wanted)
        tasks = [t for t in tasks if t.task_id in wanted_set]
    return tasks


def get_tasks_df(
    wave: str = "ipci",
    only_tasks: Optional[Sequence[str]] = None,
):
    """Load prediction task specifications as a ``pandas.DataFrame`` (requires pandas)."""
    try:
        import pandas as pd  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "pandas is required for get_tasks_df(). Install with "
            "`pip install 'prediction-task-catalogue[pandas]'` or use get_tasks()."
        ) from exc
    return pd.DataFrame([t.to_dict() for t in get_tasks(wave=wave, only_tasks=only_tasks)])


def get_task(task_id: str, wave: Optional[str] = None) -> TaskSpec:
    """Fetch a single :class:`TaskSpec` by ``task_id``.

    If ``wave`` is ``None``, searches waves in canonical priority order
    (``ipci``, ``wave1``, ``wave2``, then remaining waves).
    """
    if wave is not None:
        return get_tasks(wave=wave, only_tasks=[task_id])[0]

    waves = [w.wave for w in list_waves()]
    priority = [w for w in ("ipci", "wave1", "wave2") if w in waves] + [
        w for w in waves if w not in ("ipci", "wave1", "wave2")
    ]
    for w in priority:
        for t in get_tasks(wave=w):
            if t.task_id == task_id:
                return t
    raise KeyError(f"Task '{task_id}' not found in any bundled wave ({', '.join(waves)}).")


def _cohort_registry() -> dict[int, dict[str, str]]:
    meta_file = data_dir() / "cohorts" / "CohortsToCreate.csv"
    return {int(r["cohortId"]): r for r in _read_csv(meta_file)}


def get_cohort(cohort_id: int) -> CohortDef:
    """Load a single pre-compiled OHDSI cohort definition by integer ID."""
    return get_cohorts(cohort_ids=[int(cohort_id)])[0]


def get_cohorts(
    wave: str = "ipci",
    cohort_ids: Optional[Iterable[int]] = None,
    only_tasks: Optional[Sequence[str]] = None,
) -> list[CohortDef]:
    """Load pre-compiled OHDSI Circe JSON and SQL cohort definitions.

    Args:
        wave: Wave name from :func:`list_waves` (ignored when ``cohort_ids`` is given).
        cohort_ids: Explicit integer cohort IDs to load.
        only_tasks: Optional sequence of ``task_id`` values within ``wave``.
    """
    reg = _cohort_registry()
    if cohort_ids is None:
        tasks = get_tasks(wave=wave, only_tasks=only_tasks)
        ids = sorted({cid for t in tasks for cid in (t.target_id, t.outcome_id)})
    else:
        ids = sorted({int(c) for c in cohort_ids})

    missing = [cid for cid in ids if cid not in reg]
    if missing:
        raise ValueError(f"Cohort ID(s) missing from bundled registry: {missing}")

    root = data_dir() / "cohorts"
    out: list[CohortDef] = []
    for cid in ids:
        row = reg[cid]
        jpath = root / "json" / f"{cid}.json"
        spath = root / "sql" / f"{cid}.sql"
        if not jpath.is_file() or not spath.is_file():
            raise FileNotFoundError(
                f"Missing bundled cohort files for cohort_id={cid}: {jpath}, {spath}"
            )
        waves_tuple = tuple(w for w in row.get("wave", "").split(";") if w)
        out.append(
            CohortDef(
                cohort_id=cid,
                cohort_name=row["cohortName"],
                source=row.get("source", ""),
                waves=waves_tuple,
                json_str=jpath.read_text(encoding="utf-8"),
                sql=spath.read_text(encoding="utf-8"),
                json_path=jpath,
                sql_path=spath,
            )
        )
    return out


def get_task_cohorts(
    task_id: str,
    wave: Optional[str] = None,
) -> Tuple[CohortDef, CohortDef]:
    """Return ``(target_cohort, outcome_cohort)`` for a single task."""
    task = get_task(task_id=task_id, wave=wave)
    return get_cohort(task.target_id), get_cohort(task.outcome_id)


def render_sql(
    sql: str,
    *,
    cdm_database_schema: str,
    target_database_schema: str,
    target_cohort_table: str,
    target_cohort_id: int,
    vocabulary_database_schema: Optional[str] = None,
    results_database_schema: Optional[str] = None,
) -> str:
    """Substitute standard OHDSI SqlRender ``@parameter`` tokens in cohort SQL.

    Note: Bundled SQL files are OHDSI SQL-Server-dialect templates ready for
    ``SqlRender::translate()`` (R) or OHDSI ``SqlRender`` / ``prognos`` dialect
    translation in Python.
    """
    params = {
        "cdm_database_schema": cdm_database_schema,
        "vocabulary_database_schema": vocabulary_database_schema or cdm_database_schema,
        "target_database_schema": target_database_schema,
        "results_database_schema": results_database_schema or target_database_schema,
        "target_cohort_table": target_cohort_table,
        "target_cohort_id": str(int(target_cohort_id)),
    }
    pattern = re.compile(r"@(" + "|".join(re.escape(k) for k in params) + r")\b")
    return pattern.sub(lambda m: params[m.group(1)], sql)


def export_cohorts(
    out_dir: Union[str, Path],
    wave: str = "ipci",
    only_tasks: Optional[Sequence[str]] = None,
    cohort_ids: Optional[Iterable[int]] = None,
    overwrite: bool = True,
) -> dict[str, Any]:
    """Export Circe JSON, OHDSI SQL, and CSV manifests to a local directory.

    Writes:
      - ``<out_dir>/json/<cohortId>.json``
      - ``<out_dir>/sql/<cohortId>.sql``
      - ``<out_dir>/CohortsToCreate.csv``
      - ``<out_dir>/tasks_<wave>.csv`` (when ``cohort_ids`` is ``None``)
    """
    dest = Path(out_dir)
    json_dir = dest / "json"
    sql_dir = dest / "sql"
    json_dir.mkdir(parents=True, exist_ok=True)
    sql_dir.mkdir(parents=True, exist_ok=True)

    cohorts = get_cohorts(wave=wave, cohort_ids=cohort_ids, only_tasks=only_tasks)
    tasks = get_tasks(wave=wave, only_tasks=only_tasks) if cohort_ids is None else None

    json_files: list[Path] = []
    sql_files: list[Path] = []
    for c in cohorts:
        jf = json_dir / f"{c.cohort_id}.json"
        sf = sql_dir / f"{c.cohort_id}.sql"
        if overwrite or not jf.exists():
            jf.write_text(c.json_str, encoding="utf-8")
        if overwrite or not sf.exists():
            sf.write_text(c.sql, encoding="utf-8")
        json_files.append(jf)
        sql_files.append(sf)

    cohorts_file = dest / "CohortsToCreate.csv"
    with cohorts_file.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cohortId", "cohortName", "source", "jsonFile", "sqlFile"])
        for c in cohorts:
            w.writerow([
                c.cohort_id,
                c.cohort_name,
                c.source,
                f"json/{c.cohort_id}.json",
                f"sql/{c.cohort_id}.sql",
            ])

    tasks_file: Optional[Path] = None
    if tasks is not None:
        tasks_file = dest / f"tasks_{wave}.csv"
        rows = [t.to_dict() for t in tasks]
        with tasks_file.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    return {
        "out_dir": dest.resolve(),
        "tasks_file": tasks_file,
        "cohorts_file": cohorts_file,
        "json_files": json_files,
        "sql_files": sql_files,
    }
