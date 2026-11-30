"""Core Python API for PredictionTaskCatalogue.

Pure-stdlib interface (zero required third-party dependencies) sharing the exact
single source of truth (``pkg/inst/tasks/`` and ``pkg/inst/cohorts/``) with the
companion R ``PredictionTaskCatalogue`` package.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Iterable, Optional, Sequence, Tuple, Union


CANONICAL_WAVES: Tuple[str, ...] = ("general_practice", "hospital_icu", "wave1", "wave2")

_WAVE_ALIASES: dict[str, str] = {
    "ipci": "general_practice",
    "gp": "general_practice",
    "primary_care": "general_practice",
    "mimic": "hospital_icu",
    "icu": "hospital_icu",
    "inpatient_icu": "hospital_icu",
}


@dataclass(frozen=True)
class SettingInfo:
    """Metadata for a clinical care setting / population category.

    Attributes:
        setting: Canonical setting identifier (e.g. ``"general_practice"``,
            ``"hospital_icu"``, ``"claims"``, ``"hospital_ehr"``).
        title: Human-readable care setting name.
        aliases: Alternative names accepted by :func:`get_tasks`.
        primary_waves: Primary bundled waves belonging to this care setting.
        validated_on: Databases on which tasks in this setting have passed
            ``TaskDiagnosticsV3`` screening.
        n_tasks: Number of tasks applicable to this care setting.
        n_cohorts: Number of unique OHDSI cohorts referenced in this setting.
        description: Concise clinical summary of the care setting.
    """

    setting: str
    title: str
    aliases: Tuple[str, ...]
    primary_waves: Tuple[str, ...]
    validated_on: Tuple[str, ...]
    n_tasks: int
    n_cohorts: int
    description: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize this setting summary to a plain Python dictionary."""
        d = asdict(self)
        d["aliases"] = list(self.aliases)
        d["primary_waves"] = list(self.primary_waves)
        d["validated_on"] = list(self.validated_on)
        return d


@dataclass(frozen=True)
class WaveInfo:
    """Metadata for a versioned catalogue wave."""

    wave: str
    title: str
    description: str
    n_tasks: int
    n_cohorts: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize this wave summary to a plain Python dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class TaskSpec:
    """Specification of a single clinical prediction task.

    Attributes:
        wave: Primary bundled wave containing this task.
        task_id: Unique task identifier (e.g. ``"af_to_mortality_1y"``).
        target_id: Integer cohort ID for the target population.
        outcome_id: Integer cohort ID for the outcome event.
        risk_window_start: Time-at-risk start offset in days relative to index.
        risk_window_end: Time-at-risk end offset in days relative to index.
        remove_prior_outcome: Whether subjects with prior outcome are excluded.
        settings: Canonical care settings where this task applies.
        validated_databases: Databases with empirical ``PASS_V3`` verification.
        washout_days: Minimum prior observation period in days (typically 365).
        outcome_kind: Outcome modality (e.g. ``"condition"``, ``"mortality"``).
        target_desc: Short clinical description of the target population.
        outcome_desc: Short clinical description of the outcome.
        recommended_rank: Quality rank within the care-setting battery (1 = best start).
        quality_tier: Quality tier label (e.g. ``"Tier 1: Flagship Start-Here"``).
        precedent_grade: Literature precedent grade (``"A"`` or ``"B"``).
        domain: Clinical domain (e.g. ``"cardiovascular"``, ``"oncology_redflag"``).
        target_provenance: Exact origin of the target cohort definition.
        outcome_provenance: Exact origin of the outcome cohort definition.
        cohort_mode: Execution mode (``"Pure Circe JSON"`` or ``"Circe JSON + OHDSI SQL"``).
        named_score: Reference clinical score / landmark study name.
        primary_pmid: Primary PubMed identifier (PMID).
        extra: Additional wave-specific metadata columns.
    """

    wave: str
    task_id: str
    target_id: int
    outcome_id: int
    risk_window_start: int
    risk_window_end: int
    remove_prior_outcome: bool
    settings: Tuple[str, ...] = ()
    validated_databases: Tuple[str, ...] = ()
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
        """Return nominal prediction horizon in days (``risk_window_end``)."""
        return self.risk_window_end

    def to_dict(self) -> dict[str, Any]:
        """Serialize this task specification to a flat Python dictionary."""
        d = asdict(self)
        d["settings"] = ";".join(self.settings)
        d["validated_databases"] = ";".join(self.validated_databases)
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
        """Return the parsed OHDSI Circe JSON expression as a Python dict."""
        return json.loads(self.json_str)

    def to_dict(self, *, parse_json: bool = False) -> dict[str, Any]:
        """Serialize this cohort definition to a plain Python dictionary."""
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
    """Locate the bundled catalogue data directory (``tasks/`` and ``cohorts/``).

    Resolves ``_data/`` inside wheel installs first, falling back to
    ``pkg/inst/`` in an editable checkout of the repository.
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


def _split_semi(val: Optional[str]) -> Tuple[str, ...]:
    if not val:
        return ()
    return tuple(x.strip() for x in str(val).split(";") if x.strip())


def list_settings() -> list[SettingInfo]:
    """List canonical clinical care settings available in the catalogue.

    Returns:
        A list of :class:`SettingInfo` records covering ``general_practice``,
        ``hospital_icu``, ``claims``, and ``hospital_ehr``.
    """
    rows = _read_csv(data_dir() / "tasks" / "settings.csv")
    return [
        SettingInfo(
            setting=r["setting"],
            title=r["title"],
            aliases=_split_semi(r.get("aliases")),
            primary_waves=_split_semi(r.get("primaryWaves")),
            validated_on=_split_semi(r.get("validatedOn")),
            n_tasks=int(r["nTasks"]),
            n_cohorts=int(r["nCohorts"]),
            description=r["description"],
        )
        for r in rows
    ]


def list_waves() -> list[WaveInfo]:
    """List all bundled versioned catalogue waves."""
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


def _resolve_setting(name: str) -> Optional[str]:
    low = name.strip().lower()
    for s in list_settings():
        if low == s.setting or low in (a.lower() for a in s.aliases):
            return s.setting
    return None


def _resolve_wave(name: str) -> Optional[str]:
    low = name.strip().lower()
    wave_names = {w.wave for w in list_waves()}
    if low in wave_names:
        return low
    if low in _WAVE_ALIASES and _WAVE_ALIASES[low] in wave_names:
        return _WAVE_ALIASES[low]
    return None


def _row_to_task(wave: str, row: dict[str, str]) -> TaskSpec:
    known = {
        "taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd",
        "removePriorOutcome", "washoutDays", "outcomeKind", "targetDesc", "outcomeDesc",
        "recommendedRank", "qualityTier", "precedentGrade", "domain",
        "targetProvenance", "outcomeProvenance", "cohortMode", "namedScore", "primaryPmid",
        "settings", "validatedDatabases",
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
        settings=_split_semi(row.get("settings")),
        validated_databases=_split_semi(row.get("validatedDatabases")),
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


def _load_wave_tasks(wave: str) -> list[TaskSpec]:
    task_file = data_dir() / "tasks" / f"{wave}.csv"
    if not task_file.is_file():
        avail = ", ".join(w.wave for w in list_waves())
        raise ValueError(f"Unknown wave '{wave}'. Available waves: {avail}")
    return [_row_to_task(wave, r) for r in _read_csv(task_file)]


def get_tasks(
    setting: Optional[str] = None,
    *,
    wave: Optional[str] = None,
    domain: Optional[str] = None,
    grade: Optional[str] = None,
    min_horizon_days: Optional[int] = None,
    max_horizon_days: Optional[int] = None,
    cohort_mode: Optional[str] = None,
    validated_on: Optional[str] = None,
    include_cross_setting: bool = False,
    only_tasks: Optional[Sequence[str]] = None,
) -> list[TaskSpec]:
    """Load prediction task specifications by clinical care setting or wave.

    The first positional argument accepts either a canonical care setting (or
    alias such as ``"general_practice"``, ``"primary_care"``, ``"gp"``,
    ``"ipci"``, ``"hospital_icu"``, ``"icu"``, ``"claims"``, ``"hospital_ehr"``)
    or a specific screening wave (``"wave1"``, ``"wave2"``, ``"wave1c"``).
    Calling ``get_tasks()`` with no arguments returns all 170 unique canonical
    tasks across every care setting.

    Args:
        setting: Care setting name/alias, or wave name when passed positionally.
        wave: Explicit wave name (e.g. ``"wave1"``, ``"wave2"``, ``"general_practice"``).
        domain: Optional clinical domain filter (case-insensitive exact match).
        grade: Optional literature precedent grade filter (e.g. ``"A"`` or ``"B"``).
        min_horizon_days: Optional lower bound on ``risk_window_end``.
        max_horizon_days: Optional upper bound on ``risk_window_end``.
        cohort_mode: Optional substring filter on ``cohort_mode`` (e.g. ``"Pure Circe"``).
        validated_on: Optional database name filter (e.g. ``"IPCI_vS"``, ``"CCAE"``,
            ``"MIMIC_IV_v3.1"``).
        include_cross_setting: When ``setting="general_practice"``, include
            additional GP-viable tasks from Big-Six waves (`False` returns the
            35 ranked primary GP tasks; `True` returns all 41).
        only_tasks: Optional sequence of ``task_id`` values to subset to.

    Returns:
        List of matching :class:`TaskSpec` objects.
    """
    tasks: list[TaskSpec] = []
    scope_label = "catalogue"

    if wave is not None:
        resolved_w = _resolve_wave(wave)
        if resolved_w is None:
            avail = ", ".join(w.wave for w in list_waves())
            raise ValueError(f"Unknown wave '{wave}'. Available waves: {avail}")
        tasks = _load_wave_tasks(resolved_w)
        scope_label = f"wave '{resolved_w}'"
        if setting is not None:
            resolved_s = _resolve_setting(setting)
            if resolved_s is None:
                avail = ", ".join(s.setting for s in list_settings())
                raise ValueError(f"Unknown care setting '{setting}'. Available settings: {avail}")
            tasks = [t for t in tasks if resolved_s in t.settings]
    elif setting is not None:
        # Accept either a setting name/alias OR a wave name (e.g. get_tasks("wave1"))
        resolved_s = _resolve_setting(setting)
        resolved_w = _resolve_wave(setting)
        if resolved_s is not None:
            scope_label = f"setting '{resolved_s}'"
            s_info = next(s for s in list_settings() if s.setting == resolved_s)
            waves_to_scan = CANONICAL_WAVES if include_cross_setting else s_info.primary_waves
            seen: set[str] = set()
            for w in waves_to_scan:
                for t in _load_wave_tasks(w):
                    if resolved_s in t.settings and t.task_id not in seen:
                        tasks.append(t)
                        seen.add(t.task_id)
        elif resolved_w is not None:
            scope_label = f"wave '{resolved_w}'"
            tasks = _load_wave_tasks(resolved_w)
        else:
            avail_s = ", ".join(s.setting for s in list_settings())
            avail_w = ", ".join(w.wave for w in list_waves())
            raise ValueError(
                f"Unknown care setting or wave '{setting}'. "
                f"Settings: {avail_s}. Waves: {avail_w}."
            )
    else:
        seen_all: set[str] = set()
        for w in CANONICAL_WAVES:
            for t in _load_wave_tasks(w):
                if t.task_id not in seen_all:
                    tasks.append(t)
                    seen_all.add(t.task_id)

    if domain is not None:
        d_low = domain.strip().lower()
        tasks = [t for t in tasks if t.domain.lower() == d_low]
    if grade is not None:
        g_up = grade.strip().upper()
        tasks = [t for t in tasks if t.precedent_grade.upper() == g_up]
    if min_horizon_days is not None:
        tasks = [t for t in tasks if t.risk_window_end >= int(min_horizon_days)]
    if max_horizon_days is not None:
        tasks = [t for t in tasks if t.risk_window_end <= int(max_horizon_days)]
    if cohort_mode is not None:
        cm_low = cohort_mode.strip().lower()
        tasks = [t for t in tasks if cm_low in t.cohort_mode.lower()]
    if validated_on is not None:
        db_low = validated_on.strip().lower()
        tasks = [t for t in tasks if any(d.lower() == db_low for d in t.validated_databases)]

    if only_tasks is not None:
        wanted = list(only_tasks)
        by_id = {t.task_id: t for t in tasks}
        unknown = [tid for tid in wanted if tid not in by_id]
        if unknown:
            raise ValueError(
                f"Unknown task_id(s) in {scope_label}: {', '.join(unknown)}"
            )
        wanted_set = set(wanted)
        tasks = [t for t in tasks if t.task_id in wanted_set]
    return tasks


def get_tasks_df(
    setting: Optional[str] = None,
    **kwargs: Any,
):
    """Load prediction task specifications as a ``pandas.DataFrame`` (requires pandas).

    Accepts the exact same filter arguments as :func:`get_tasks`.
    """
    try:
        import pandas as pd  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "pandas is required for get_tasks_df(). Install with "
            "`pip install 'prediction-task-catalogue[pandas]'` or use get_tasks()."
        ) from exc
    return pd.DataFrame([t.to_dict() for t in get_tasks(setting=setting, **kwargs)])


def get_task(
    task_id: str,
    *,
    setting: Optional[str] = None,
    wave: Optional[str] = None,
) -> TaskSpec:
    """Fetch a single :class:`TaskSpec` by ``task_id``.

    Searches across all canonical waves when neither ``setting`` nor ``wave`` is given.
    """
    if setting is not None or wave is not None:
        return get_tasks(setting=setting, wave=wave, only_tasks=[task_id])[0]

    for w in CANONICAL_WAVES:
        for t in _load_wave_tasks(w):
            if t.task_id == task_id:
                return t
    raise KeyError(f"Task '{task_id}' not found in any bundled wave.")


def _cohort_registry() -> dict[int, dict[str, str]]:
    meta_file = data_dir() / "cohorts" / "CohortsToCreate.csv"
    return {int(r["cohortId"]): r for r in _read_csv(meta_file)}


def get_cohort(cohort_id: int) -> CohortDef:
    """Load a single pre-compiled OHDSI cohort definition by integer ID."""
    return get_cohorts(cohort_ids=[int(cohort_id)])[0]


def get_cohorts(
    setting: Optional[str] = None,
    *,
    wave: Optional[str] = None,
    cohort_ids: Optional[Iterable[int]] = None,
    only_tasks: Optional[Sequence[str]] = None,
) -> list[CohortDef]:
    """Load pre-compiled OHDSI Circe JSON and SQL cohort definitions.

    Args:
        setting: Care setting name/alias (or wave name passed positionally).
        wave: Explicit wave name (ignored when ``cohort_ids`` is given).
        cohort_ids: Explicit integer cohort IDs to load.
        only_tasks: Optional sequence of ``task_id`` values to restrict to.
    """
    reg = _cohort_registry()
    if cohort_ids is None:
        tasks = get_tasks(setting=setting, wave=wave, only_tasks=only_tasks)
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
        waves_tuple = _split_semi(row.get("wave"))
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
    *,
    setting: Optional[str] = None,
    wave: Optional[str] = None,
) -> Tuple[CohortDef, CohortDef]:
    """Return ``(target_cohort, outcome_cohort)`` for a single prediction task."""
    task = get_task(task_id=task_id, setting=setting, wave=wave)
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
    """Substitute standard OHDSI SqlRender ``@parameter`` tokens in cohort SQL."""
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
    setting: Optional[str] = None,
    *,
    wave: Optional[str] = None,
    only_tasks: Optional[Sequence[str]] = None,
    cohort_ids: Optional[Iterable[int]] = None,
    overwrite: bool = True,
) -> dict[str, Any]:
    """Export Circe JSON, OHDSI SQL, and CSV manifests to a local directory.

    Writes:
      - ``<out_dir>/json/<cohortId>.json``
      - ``<out_dir>/sql/<cohortId>.sql``
      - ``<out_dir>/CohortsToCreate.csv``
      - ``<out_dir>/tasks_<label>.csv`` (when ``cohort_ids`` is ``None``)
    """
    dest = Path(out_dir)
    json_dir = dest / "json"
    sql_dir = dest / "sql"
    json_dir.mkdir(parents=True, exist_ok=True)
    sql_dir.mkdir(parents=True, exist_ok=True)

    if setting is None and wave is None and cohort_ids is None:
        setting = "general_practice"

    cohorts = get_cohorts(setting=setting, wave=wave, cohort_ids=cohort_ids, only_tasks=only_tasks)
    tasks = get_tasks(setting=setting, wave=wave, only_tasks=only_tasks) if cohort_ids is None else None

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
    if tasks is not None and len(tasks) > 0:
        label = (
            _resolve_wave(wave) if wave is not None
            else (_resolve_setting(setting) or _resolve_wave(setting) or "catalogue")
            if setting is not None else "catalogue"
        )
        tasks_file = dest / f"tasks_{label}.csv"
        rows = [t.to_dict() for t in tasks]
        all_keys: list[str] = []
        for row in rows:
            for k in row:
                if k not in all_keys:
                    all_keys.append(k)
        with tasks_file.open("w", encoding="utf-8", newline="") as f:
            dw = csv.DictWriter(f, fieldnames=all_keys, restval="")
            dw.writeheader()
            dw.writerows(rows)

    return {
        "out_dir": dest.resolve(),
        "tasks_file": tasks_file,
        "cohorts_file": cohorts_file,
        "json_files": json_files,
        "sql_files": sql_files,
    }
