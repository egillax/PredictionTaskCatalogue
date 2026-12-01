"""Core Python API for PredictionTaskCatalogue.

Zero-dependency standard-library interface sharing the single source of truth
(`pkg/inst/tasks/` and `pkg/inst/cohorts/`) with the companion R package.
"""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from difflib import get_close_matches
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypedDict

if TYPE_CHECKING:
    import pandas as pd
    import polars as pl
    import prognos as pg

_UNSET: Any = object()

CareSetting = Literal["general_practice", "hospital_icu", "claims", "hospital_ehr"]
PrecedentGrade = Literal["A", "B"]
DataFrameBackend = Literal["pandas", "polars"]

CANONICAL_WAVES: tuple[str, ...] = ("general_practice", "hospital_icu", "wave1", "wave2")

_WAVE_ALIASES: dict[str, str] = {
    "ipci": "general_practice",
    "gp": "general_practice",
    "primary_care": "general_practice",
    "mimic": "hospital_icu",
    "icu": "hospital_icu",
    "inpatient_icu": "hospital_icu",
}

_SETTING_ALIASES: dict[str, str] = {
    "big6": "claims",
}


class ExportResult(TypedDict):
    """Return structure from [`export_cohorts`][prediction_task_catalogue.export_cohorts]."""

    out_dir: Path
    tasks_file: Path | None
    cohorts_file: Path
    json_files: list[Path]
    sql_files: list[Path]


@dataclass(frozen=True)
class SettingInfo:
    """Metadata describing a clinical care setting / population category.

    Attributes:
        setting: Canonical setting identifier (`"general_practice"`,
            `"hospital_icu"`, `"claims"`, or `"hospital_ehr"`).
        title: Human-readable care setting name.
        aliases: Alternative names accepted by [`get_tasks`][prediction_task_catalogue.get_tasks].
        primary_waves: Primary bundled waves belonging to this care setting.
        validated_on: Databases on which tasks in this setting passed
            `TaskDiagnosticsV3` validation.
        n_primary_tasks: Number of tasks in this setting's primary curated battery
            (returned by default from `get_tasks(setting)`).
        n_tasks: Total tasks applicable to this setting, including cross-setting
            tasks returned when `include_cross_setting=True`.
        n_cohorts: Unique OHDSI cohorts referenced across all applicable tasks.
        description: Concise clinical summary of the care setting.
    """

    setting: str
    title: str
    aliases: tuple[str, ...]
    primary_waves: tuple[str, ...]
    validated_on: tuple[str, ...]
    n_primary_tasks: int
    n_tasks: int
    n_cohorts: int
    description: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize this care-setting summary to a plain Python dictionary."""
        d = asdict(self)
        d["aliases"] = list(self.aliases)
        d["primary_waves"] = list(self.primary_waves)
        d["validated_on"] = list(self.validated_on)
        return d


@dataclass(frozen=True)
class WaveInfo:
    """Metadata describing a versioned catalogue wave."""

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
        task_id: Unique task identifier (e.g. `"af_to_mortality_1y"`).
        target_id: Integer cohort ID for the target population.
        outcome_id: Integer cohort ID for the outcome event.
        risk_window_start: Time-at-risk start offset in days relative to index.
        risk_window_end: Time-at-risk end offset in days relative to index.
        remove_prior_outcome: Whether subjects with prior outcome are excluded.
        settings: Canonical care settings where this task applies.
        validated_databases: Databases with empirical `PASS_V3` verification.
        washout_days: Minimum prior observation period in days (typically 365).
        outcome_kind: Outcome modality (e.g. `"condition"`, `"mortality"`).
        target_desc: Short clinical description of the target population.
        outcome_desc: Short clinical description of the outcome.
        recommended_rank: Quality rank within the care-setting battery (`1` = best start).
        quality_tier: Quality tier label (e.g. `"Tier 1: Flagship Start-Here"`).
        precedent_grade: Literature precedent grade (`"A"` or `"B"`).
        domain: Clinical domain (e.g. `"cardiovascular"`, `"oncology_redflag"`).
        target_provenance: Origin of the target cohort definition.
        outcome_provenance: Origin of the outcome cohort definition.
        cohort_mode: Execution mode (`"Pure Circe JSON"` or `"Circe JSON + OHDSI SQL"`).
        named_score: Reference clinical risk score or landmark study name.
        primary_pmid: Primary PubMed identifier (PMID).
        min_age: Minimum age in years enforced inside the target cohort (`None` if unrestricted).
        max_age: Maximum age in years enforced inside the target cohort (`None` if unrestricted).
        sex: Sex restriction enforced inside the target cohort (`"female"`, `"male"`, or `""`).
        paper_alignment: Alignment tier relative to `primary_pmid` (`"aligned"`, `"adapted"`, or `""`).
        paper_population: Concise summary of the cited paper's study population, setting, outcome, and horizon.
        paper_deviations: Documented deviations between the cited paper and the OMOP cohort definition, each paired with its rationale.
        extra: Additional wave-specific aggregate metadata columns.
    """

    wave: str
    task_id: str
    target_id: int
    outcome_id: int
    risk_window_start: int
    risk_window_end: int
    remove_prior_outcome: bool
    settings: tuple[str, ...] = ()
    validated_databases: tuple[str, ...] = ()
    washout_days: int | None = None
    outcome_kind: str = ""
    target_desc: str = ""
    outcome_desc: str = ""
    recommended_rank: int | None = None
    quality_tier: str = ""
    precedent_grade: str = ""
    domain: str = ""
    target_provenance: str = ""
    outcome_provenance: str = ""
    cohort_mode: str = ""
    named_score: str = ""
    primary_pmid: str = ""
    min_age: int | None = None
    max_age: int | None = None
    sex: str = ""
    paper_alignment: str = ""
    paper_population: str = ""
    paper_deviations: str = ""
    extra: dict[str, str] = field(default_factory=dict, repr=False)

    @property
    def horizon_days(self) -> int:
        """Return the nominal prediction horizon in days (`risk_window_end`)."""
        return self.risk_window_end

    def to_dict(self) -> dict[str, Any]:
        """Serialize this task specification to a flat Python dictionary."""
        d = asdict(self)
        d["settings"] = ";".join(self.settings)
        d["validated_databases"] = ";".join(self.validated_databases)
        extra = d.pop("extra", {})
        d.update(extra)
        return d

    def __repr__(self) -> str:
        rank = f"rank={self.recommended_rank}, " if self.recommended_rank is not None else ""
        return (
            f"TaskSpec({rank}task_id={self.task_id!r}, "
            f"settings={self.settings!r}, "
            f"target_id={self.target_id}, outcome_id={self.outcome_id}, "
            f"tar='{self.risk_window_start}..{self.risk_window_end}d')"
        )


@dataclass(frozen=True)
class CohortDef:
    """Pre-compiled OHDSI cohort definition (Circe JSON + parameterized OHDSI SQL).

    Large payload fields (`json_str`, `sql`, `json_path`, `sql_path`) are hidden
    from `__repr__` so interactive REPL and notebook inspection stays concise.
    """

    cohort_id: int
    cohort_name: str
    source: str
    waves: tuple[str, ...]
    json_str: str = field(repr=False)
    sql: str = field(repr=False)
    json_path: Path = field(repr=False)
    sql_path: Path = field(repr=False)

    @property
    def json(self) -> dict[str, Any]:
        """Return the parsed OHDSI Circe JSON expression as a Python `dict`."""
        return json.loads(self.json_str)

    def to_prognos(
        self,
        *,
        id: int | None = _UNSET,
        name: str | None = None,
    ) -> pg.Cohort:
        """Convert this cohort definition into a `prognos.Cohort` with Circe JSON attached.

        Lazily imports `prognos` (zero install-time dependency). Defaults `id` to
        `self.cohort_id`; pass `id=None` to let `prognos` assign a content-hash ID.
        """
        try:
            import prognos as pg  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "prognos is required for CohortDef.to_prognos(). Install prognos or use "
                "cohort.json_str / cohort.json_path directly."
            ) from exc
        resolved_id = self.cohort_id if id is _UNSET else id
        resolved_name = self.cohort_name if name is None else name
        return pg.Cohort(id=resolved_id, name=resolved_name, definition=self.json_str)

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


def _parse_opt_int(val: str | None) -> int | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.upper() == "NA":
        return None
    return int(float(s))


def _split_semi(val: str | None) -> tuple[str, ...]:
    if not val:
        return ()
    return tuple(x.strip() for x in str(val).split(";") if x.strip())


def _hint(unknown: str, candidates: Iterable[str]) -> str:
    matches = get_close_matches(unknown, list(candidates), n=3, cutoff=0.5)
    if not matches:
        return ""
    quoted = ", ".join(repr(m) for m in matches)
    return f" Did you mean: {quoted}?"


@cache
def _load_settings_cached() -> tuple[SettingInfo, ...]:
    rows = _read_csv(data_dir() / "tasks" / "settings.csv")
    return tuple(
        SettingInfo(
            setting=r["setting"],
            title=r["title"],
            aliases=_split_semi(r.get("aliases")),
            primary_waves=_split_semi(r.get("primaryWaves")),
            validated_on=_split_semi(r.get("validatedOn")),
            n_primary_tasks=int(r.get("nPrimaryTasks") or r["nTasks"]),
            n_tasks=int(r["nTasks"]),
            n_cohorts=int(r["nCohorts"]),
            description=r["description"],
        )
        for r in rows
    )


@cache
def _load_waves_cached() -> tuple[WaveInfo, ...]:
    rows = _read_csv(data_dir() / "tasks" / "waves.csv")
    return tuple(
        WaveInfo(
            wave=r["wave"],
            title=r["title"],
            description=r["description"],
            n_tasks=int(r["nTasks"]),
            n_cohorts=int(r["nCohorts"]),
            status=r["status"],
        )
        for r in rows
    )


def list_settings() -> list[SettingInfo]:
    """List canonical clinical care settings available in the catalogue.

    Returns:
        List of [`SettingInfo`][prediction_task_catalogue.SettingInfo] entries covering `general_practice`, `hospital_icu`, `claims`, and `hospital_ehr`.

    Examples:
        ```python
        import prediction_task_catalogue as ptc

        for s in ptc.list_settings():
            print(s.setting, s.n_primary_tasks, s.validated_on)
        # general_practice 35 ('IPCI_vS',)
        # hospital_icu 38 ('MIMIC_IV_v3.1',)
        # claims 97 ('CCAE', 'MDCD', 'MDCR', 'OPTUM_CLAIMS', 'HEALTHVERITY')
        # hospital_ehr 96 ('OPTUM_EHR',)
        ```
    """
    return list(_load_settings_cached())


def list_waves() -> list[WaveInfo]:
    """List all bundled versioned catalogue waves.

    Returns:
        List of [`WaveInfo`][prediction_task_catalogue.WaveInfo] entries.
    """
    return list(_load_waves_cached())


def _resolve_setting(name: str) -> str | None:
    low = name.strip().lower()
    if low in _SETTING_ALIASES:
        return _SETTING_ALIASES[low]
    for s in _load_settings_cached():
        if low == s.setting or low in (a.lower() for a in s.aliases):
            return s.setting
    return None


def _resolve_wave(name: str) -> str | None:
    low = name.strip().lower()
    wave_names = {w.wave for w in _load_waves_cached()}
    if low in wave_names:
        return low
    if low in _WAVE_ALIASES and _WAVE_ALIASES[low] in wave_names:
        return _WAVE_ALIASES[low]
    return None


def _row_to_task(wave: str, row: dict[str, str]) -> TaskSpec:
    known = {
        "taskId",
        "targetId",
        "outcomeId",
        "riskWindowStart",
        "riskWindowEnd",
        "removePriorOutcome",
        "washoutDays",
        "outcomeKind",
        "targetDesc",
        "outcomeDesc",
        "recommendedRank",
        "qualityTier",
        "precedentGrade",
        "domain",
        "targetProvenance",
        "outcomeProvenance",
        "cohortMode",
        "namedScore",
        "primaryPmid",
        "settings",
        "validatedDatabases",
        "minAge",
        "maxAge",
        "sex",
        "paperAlignment",
        "paperPopulation",
        "paperDeviations",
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
        cohort_mode=row.get("cohortMode") or "Pure Circe JSON",
        named_score=row.get("namedScore", ""),
        primary_pmid=row.get("primaryPmid", ""),
        min_age=_parse_opt_int(row.get("minAge")),
        max_age=_parse_opt_int(row.get("maxAge")),
        sex=(row.get("sex") or "").strip().lower(),
        paper_alignment=(row.get("paperAlignment") or "").strip(),
        paper_population=(row.get("paperPopulation") or "").strip(),
        paper_deviations=(row.get("paperDeviations") or "").strip(),
        extra=extra,
    )


@cache
def _load_wave_tasks(wave: str) -> tuple[TaskSpec, ...]:
    task_file = data_dir() / "tasks" / f"{wave}.csv"
    if not task_file.is_file():
        avail = [w.wave for w in _load_waves_cached()]
        raise ValueError(
            f"Unknown wave '{wave}'. Available waves: {', '.join(avail)}.{_hint(wave, avail)}"
        )
    return tuple(_row_to_task(wave, r) for r in _read_csv(task_file))


def get_tasks(
    setting: CareSetting | str | None = None,
    *,
    wave: str | None = None,
    domain: str | None = None,
    grade: PrecedentGrade | str | None = None,
    min_horizon_days: int | None = None,
    max_horizon_days: int | None = None,
    cohort_mode: str | None = None,
    validated_on: str | None = None,
    include_cross_setting: bool = False,
    only_tasks: Sequence[str] | None = None,
) -> list[TaskSpec]:
    """Load prediction task specifications by clinical care setting or wave.

    The first positional argument accepts either a canonical care setting (or
    alias such as `"general_practice"`, `"primary_care"`, `"gp"`, `"ipci"`,
    `"hospital_icu"`, `"icu"`, `"claims"`, `"hospital_ehr"`) or a specific wave
    name (`"wave1"`, `"wave2"`). Calling `get_tasks()` with no arguments returns
    all 170 unique canonical tasks across every care setting.

    Args:
        setting: Care setting name/alias, or wave name passed positionally.
        wave: Explicit wave name (e.g. `"general_practice"`, `"hospital_icu"`,
            `"wave1"`, `"wave2"`).
        domain: Optional clinical domain filter (case-insensitive exact match).
        grade: Optional literature precedent grade filter (`"A"` or `"B"`).
        min_horizon_days: Optional lower bound on `risk_window_end`.
        max_horizon_days: Optional upper bound on `risk_window_end`.
        cohort_mode: Optional substring filter on `cohort_mode` (e.g. `"Pure Circe"`).
        validated_on: Optional database name filter (e.g. `"IPCI_vS"`, `"CCAE"`,
            `"MIMIC_IV_v3.1"`).
        include_cross_setting: When `setting="general_practice"`, include
            additional GP-viable tasks from claims/EHR waves (`False` returns
            the 35 primary ranked GP tasks; `True` returns all 41).
        only_tasks: Optional sequence of `task_id` values to subset to.

    Returns:
        List of matching [`TaskSpec`][prediction_task_catalogue.TaskSpec] objects.

    Raises:
        ValueError: If `setting`, `wave`, or any entry in `only_tasks` is unknown.

    Examples:
        ```python
        import prediction_task_catalogue as ptc

        gp = ptc.get_tasks("general_practice")
        len(gp)  # 35

        gp_cv = ptc.get_tasks("general_practice", domain="cardiovascular", grade="A")
        short_icu = ptc.get_tasks("hospital_icu", max_horizon_days=30)
        ```
    """
    tasks: list[TaskSpec] = []
    scope_label = "catalogue"
    all_settings = _load_settings_cached()
    all_waves = _load_waves_cached()

    if wave is not None:
        resolved_w = _resolve_wave(wave)
        if resolved_w is None:
            avail = [w.wave for w in all_waves]
            raise ValueError(
                f"Unknown wave '{wave}'. Available waves: {', '.join(avail)}.{_hint(wave, avail)}"
            )
        tasks = list(_load_wave_tasks(resolved_w))
        scope_label = f"wave '{resolved_w}'"
        if setting is not None:
            resolved_s = _resolve_setting(setting)
            if resolved_s is None:
                avail = [s.setting for s in all_settings]
                raise ValueError(
                    f"Unknown care setting '{setting}'. "
                    f"Available settings: {', '.join(avail)}.{_hint(setting, avail)}"
                )
            tasks = [t for t in tasks if resolved_s in t.settings]
    elif setting is not None:
        resolved_s = _resolve_setting(setting)
        resolved_w = _resolve_wave(setting)
        if resolved_s is not None:
            scope_label = f"setting '{resolved_s}'"
            s_info = next(s for s in all_settings if s.setting == resolved_s)
            waves_to_scan = CANONICAL_WAVES if include_cross_setting else s_info.primary_waves
            seen: set[str] = set()
            for w in waves_to_scan:
                for t in _load_wave_tasks(w):
                    if resolved_s in t.settings and t.task_id not in seen:
                        tasks.append(t)
                        seen.add(t.task_id)
        elif resolved_w is not None:
            scope_label = f"wave '{resolved_w}'"
            tasks = list(_load_wave_tasks(resolved_w))
        else:
            avail_s = [s.setting for s in all_settings]
            avail_w = [w.wave for w in all_waves]
            raise ValueError(
                f"Unknown care setting or wave '{setting}'. "
                f"Settings: {', '.join(avail_s)}. Waves: {', '.join(avail_w)}."
                f"{_hint(setting, avail_s + avail_w)}"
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
            hint = _hint(unknown[0], by_id.keys()) if len(unknown) == 1 else ""
            raise ValueError(f"Unknown task_id(s) in {scope_label}: {', '.join(unknown)}.{hint}")
        wanted_set = set(wanted)
        tasks = [t for t in tasks if t.task_id in wanted_set]
    return tasks


def get_tasks_df(
    setting: CareSetting | str | None = None,
    *,
    wave: str | None = None,
    domain: str | None = None,
    grade: PrecedentGrade | str | None = None,
    min_horizon_days: int | None = None,
    max_horizon_days: int | None = None,
    cohort_mode: str | None = None,
    validated_on: str | None = None,
    include_cross_setting: bool = False,
    only_tasks: Sequence[str] | None = None,
    backend: DataFrameBackend = "pandas",
) -> pd.DataFrame | pl.DataFrame:
    """Load prediction task specifications as a `pandas` or `polars` DataFrame.

    Args:
        setting: Care setting name/alias, or wave name passed positionally.
        wave: Explicit wave name.
        domain: Optional clinical domain filter.
        grade: Optional precedent grade filter (`"A"` or `"B"`).
        min_horizon_days: Optional lower bound on `risk_window_end`.
        max_horizon_days: Optional upper bound on `risk_window_end`.
        cohort_mode: Optional substring filter on `cohort_mode`.
        validated_on: Optional database name filter.
        include_cross_setting: Include cross-setting tasks for `general_practice`.
        only_tasks: Optional sequence of `task_id` values.
        backend: DataFrame library (`"pandas"` or `"polars"`).

    Returns:
        A `pandas.DataFrame` or `polars.DataFrame` with one row per task.
    """
    rows = [
        t.to_dict()
        for t in get_tasks(
            setting=setting,
            wave=wave,
            domain=domain,
            grade=grade,
            min_horizon_days=min_horizon_days,
            max_horizon_days=max_horizon_days,
            cohort_mode=cohort_mode,
            validated_on=validated_on,
            include_cross_setting=include_cross_setting,
            only_tasks=only_tasks,
        )
    ]
    if backend == "polars":
        try:
            import polars as pl  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "polars is required for backend='polars'. Install with "
                "`pip install 'prediction-task-catalogue[polars]'`."
            ) from exc
        return pl.DataFrame(rows)
    if backend == "pandas":
        try:
            import pandas as pd  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "pandas is required for backend='pandas'. Install with "
                "`pip install 'prediction-task-catalogue[pandas]'` or pass backend='polars'."
            ) from exc
        return pd.DataFrame(rows)
    raise ValueError(f"Unsupported backend '{backend}'. Choose 'pandas' or 'polars'.")


def get_tasks_polars(
    setting: CareSetting | str | None = None,
    *,
    wave: str | None = None,
    domain: str | None = None,
    grade: PrecedentGrade | str | None = None,
    min_horizon_days: int | None = None,
    max_horizon_days: int | None = None,
    cohort_mode: str | None = None,
    validated_on: str | None = None,
    include_cross_setting: bool = False,
    only_tasks: Sequence[str] | None = None,
) -> pl.DataFrame:
    """Convenience wrapper returning tasks as a `polars.DataFrame`."""
    return get_tasks_df(  # type: ignore[return-value]
        setting=setting,
        wave=wave,
        domain=domain,
        grade=grade,
        min_horizon_days=min_horizon_days,
        max_horizon_days=max_horizon_days,
        cohort_mode=cohort_mode,
        validated_on=validated_on,
        include_cross_setting=include_cross_setting,
        only_tasks=only_tasks,
        backend="polars",
    )


def get_task(
    task_id: str,
    *,
    setting: CareSetting | str | None = None,
    wave: str | None = None,
) -> TaskSpec:
    """Fetch a single [`TaskSpec`][prediction_task_catalogue.TaskSpec] by `task_id`.

    Searches across all canonical waves when neither `setting` nor `wave` is given.

    Raises:
        KeyError: If `task_id` is not found in the requested scope (with close-match hints).

    Examples:
        ```python
        import prediction_task_catalogue as ptc

        t = ptc.get_task("af_to_mortality_1y")
        print(t.target_id, t.outcome_id, t.risk_window_start, t.risk_window_end)
        # 405 25 1 365
        ```
    """
    candidates = get_tasks(setting=setting, wave=wave)
    for t in candidates:
        if t.task_id == task_id:
            return t
    scope = (
        f"wave '{wave}'"
        if wave is not None
        else f"setting '{setting}'"
        if setting is not None
        else "any bundled wave"
    )
    hint = _hint(task_id, (t.task_id for t in candidates))
    raise KeyError(f"Task '{task_id}' not found in {scope}.{hint}")


@cache
def _cohort_registry() -> dict[int, dict[str, str]]:
    meta_file = data_dir() / "cohorts" / "CohortsToCreate.csv"
    return {int(r["cohortId"]): r for r in _read_csv(meta_file)}


def get_cohort(cohort_id: int) -> CohortDef:
    """Load a single pre-compiled OHDSI cohort definition by integer ID."""
    return get_cohorts(cohort_ids=[int(cohort_id)])[0]


def get_cohorts(
    setting: CareSetting | str | None = None,
    *,
    wave: str | None = None,
    cohort_ids: Iterable[int] | None = None,
    only_tasks: Sequence[str] | None = None,
) -> list[CohortDef]:
    """Load pre-compiled OHDSI Circe JSON and SQL cohort definitions.

    Args:
        setting: Care setting name/alias (or wave name passed positionally).
        wave: Explicit wave name (ignored when `cohort_ids` is given).
        cohort_ids: Explicit integer cohort IDs to load directly.
        only_tasks: Optional sequence of `task_id` values to restrict to.

    Returns:
        List of [`CohortDef`][prediction_task_catalogue.CohortDef] objects sorted by `cohort_id`.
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
        out.append(
            CohortDef(
                cohort_id=cid,
                cohort_name=row["cohortName"],
                source=row.get("source", ""),
                waves=_split_semi(row.get("wave")),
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
    setting: CareSetting | str | None = None,
    wave: str | None = None,
) -> tuple[CohortDef, CohortDef]:
    """Return `(target_cohort, outcome_cohort)` for a single prediction task.

    Examples:
        ```python
        import prediction_task_catalogue as ptc

        target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
        target.cohort_id, outcome.cohort_id  # (405, 25)
        circe_expr = target.json             # parsed OHDSI Circe dict
        ```
    """
    task = get_task(task_id=task_id, setting=setting, wave=wave)
    return get_cohort(task.target_id), get_cohort(task.outcome_id)


def render_sql(
    sql: str,
    *,
    cdm_database_schema: str,
    target_database_schema: str,
    target_cohort_table: str,
    target_cohort_id: int,
    vocabulary_database_schema: str | None = None,
    results_database_schema: str | None = None,
) -> str:
    """Substitute standard OHDSI SqlRender `@parameter` tokens in cohort SQL.

    Note:
        Bundled `.sql` files are OHDSI SQL Server (T-SQL) templates (using
        `#Codesets` temp tables and `DATEADD`). This helper performs `@parameter`
        substitution only — when targeting PostgreSQL, DuckDB, Spark/Databricks,
        Snowflake, BigQuery, Redshift, or Oracle, translate the rendered SQL
        through OHDSI `SqlRender` (or a Circe-to-SQL translator such as `prognos`).

    Examples:
        ```python
        import prediction_task_catalogue as ptc

        target, _ = ptc.get_task_cohorts("af_to_mortality_1y")
        rendered = ptc.render_sql(
            target.sql,
            cdm_database_schema="cdm",
            target_database_schema="scratch",
            target_cohort_table="cohorts",
            target_cohort_id=target.cohort_id,
        )
        ```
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
    out_dir: str | Path,
    setting: CareSetting | str | None = None,
    *,
    wave: str | None = None,
    only_tasks: Sequence[str] | None = None,
    cohort_ids: Iterable[int] | None = None,
    overwrite: bool = True,
) -> ExportResult:
    """Export Circe JSON, OHDSI SQL, and CSV manifests to a local directory.

    Matches [`get_tasks`][prediction_task_catalogue.get_tasks] scope semantics:
    pass `setting` or `wave` to export a care setting / wave, `only_tasks` to
    export specific tasks across any care setting, `cohort_ids` to export
    specific cohorts, or omit all filters to export all 170 canonical tasks.

    Writes:

    - `<out_dir>/json/<cohortId>.json`
    - `<out_dir>/sql/<cohortId>.sql`
    - `<out_dir>/CohortsToCreate.csv`
    - `<out_dir>/tasks_<label>.csv` (when `cohort_ids` is `None`)

    Examples:
        ```python
        import prediction_task_catalogue as ptc

        res = ptc.export_cohorts("./my_task", only_tasks=["af_to_mortality_1y"])
        print(res["tasks_file"], len(res["json_files"]))
        ```
    """
    dest = Path(out_dir)
    json_dir = dest / "json"
    sql_dir = dest / "sql"
    json_dir.mkdir(parents=True, exist_ok=True)
    sql_dir.mkdir(parents=True, exist_ok=True)

    cohorts = get_cohorts(setting=setting, wave=wave, cohort_ids=cohort_ids, only_tasks=only_tasks)
    tasks = (
        get_tasks(setting=setting, wave=wave, only_tasks=only_tasks) if cohort_ids is None else None
    )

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
            w.writerow(
                [
                    c.cohort_id,
                    c.cohort_name,
                    c.source,
                    f"json/{c.cohort_id}.json",
                    f"sql/{c.cohort_id}.sql",
                ]
            )

    tasks_file: Path | None = None
    if tasks is not None and len(tasks) > 0:
        label = (
            _resolve_wave(wave)
            if wave is not None
            else (_resolve_setting(setting) or _resolve_wave(setting) or "catalogue")
            if setting is not None
            else "catalogue"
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

    return ExportResult(
        out_dir=dest.resolve(),
        tasks_file=tasks_file,
        cohorts_file=cohorts_file,
        json_files=json_files,
        sql_files=sql_files,
    )
