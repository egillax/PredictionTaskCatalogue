"""Classic OHDSI PatientLevelPrediction studies collection.

Provides isolated access to verbatim historical OHDSI Circe JSON & pre-compiled
OHDSI SQL cohort bundles for five landmark published prediction studies
(Reps et al. 2018, Williams et al. 2022 Seek COVER, Reps et al. 2020 Stroke in
AFib, Reps et al. 2021 Loss to Follow-Up, and John et al. 2022 Walters Dementia).

This namespace is intentionally kept separate from the main 170-task canonical
zero-lookahead catalogue (`get_tasks()`, `list_settings()`, `list_waves()`):
published historical studies preserve verbatim upstream definitions — including
documented post-index look-ahead criteria where present — and bundle predictor
(covariate) cohorts alongside target and outcome cohorts.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from difflib import get_close_matches
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, TypedDict

from .catalogue import data_dir

if TYPE_CHECKING:
    import prognos as pg
    from prognos.covariates import CohortPresence

CohortRole = Literal["target", "outcome", "predictor"]
StudyFidelity = Literal["verbatim_published", "causal_repaired"]
PrognosIdMode = Literal["cohort_id", "hash"]

_UNSET: Any = object()

_STUDY_ALIASES: dict[str, str] = {
    "reps_2018": "reps_2018_depression",
    "depression_2018": "reps_2018_depression",
    "seek_cover": "seek_cover_2022",
    "cover": "seek_cover_2022",
    "williams_2022": "seek_cover_2022",
    "reps_2020": "reps_2020_afib_stroke",
    "afib_stroke_2020": "reps_2020_afib_stroke",
    "reps_2021": "reps_2021_ltfu_nausea",
    "ltfu_2021": "reps_2021_ltfu_nausea",
    "walters": "john_2022_walters_dementia",
    "walters_dementia": "john_2022_walters_dementia",
    "john_2022": "john_2022_walters_dementia",
}


class ClassicExportResult(TypedDict):
    """Return structure from [`export_study`][prediction_task_catalogue.classic_studies.export_study]."""

    out_dir: Path
    manifest_file: Path
    tasks_file: Path | None
    cohorts_file: Path
    json_files: list[Path]
    sql_files: list[Path]


@dataclass(frozen=True)
class ClassicStudyInfo:
    """Summary metadata for a bundled classic OHDSI prediction study."""

    study_id: str
    short_title: str
    title: str
    year: int
    pmid: str
    pmcid: str
    doi: str
    pattern: str
    fidelity: str
    has_lookahead: bool
    n_targets: int
    n_outcomes: int
    n_predictors: int
    n_tasks: int
    repo_url: str
    license: str
    lookahead_summary: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize this study summary to a plain Python dictionary."""
        return asdict(self)

    def __repr__(self) -> str:
        la = ", has_lookahead=True" if self.has_lookahead else ""
        return (
            f"ClassicStudyInfo(study_id={self.study_id!r}, "
            f"targets={self.n_targets}, outcomes={self.n_outcomes}, "
            f"predictors={self.n_predictors}{la})"
        )


@dataclass(frozen=True)
class StudyCohortDef:
    """Pre-compiled OHDSI cohort definition belonging to a classic published study.

    Large payload fields (`json_str`, `sql`, `json_path`, `sql_path`) are hidden
    from `__repr__` so interactive REPL and notebook inspection stays concise.
    """

    study_id: str
    key: str
    role: CohortRole
    cohort_id: int
    published_id: int | None
    cohort_name: str
    upstream_file: str
    source_url: str
    predictor_group: str | None = None
    window_start: int | None = None
    window_end: int | None = None
    has_lookahead: bool = False
    lookahead_findings: tuple[str, ...] = ()
    lookahead_note: str = ""
    related_canonical_cohorts: tuple[int, ...] = ()
    json_str: str = field(default="", repr=False)
    sql: str = field(default="", repr=False)
    json_path: Path = field(default_factory=Path, repr=False)
    sql_path: Path = field(default_factory=Path, repr=False)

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
        """Convert this study cohort into a `prognos.Cohort` with Circe JSON attached.

        Lazily imports `prognos` (zero install-time dependency). Defaults `id` to
        `self.cohort_id` (matching the published study's IDs); pass `id=None` to
        let `prognos` assign a collision-free content-hash ID instead.
        """
        try:
            import prognos as pg  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "prognos is required for StudyCohortDef.to_prognos(). Install prognos or use "
                "cohort.json_str / cohort.json_path directly."
            ) from exc
        resolved_id = self.cohort_id if id is _UNSET else id
        resolved_name = self.cohort_name if name is None else name
        return pg.Cohort(id=resolved_id, name=resolved_name, definition=self.json_str)

    def to_dict(self, *, parse_json: bool = False) -> dict[str, Any]:
        """Serialize this study cohort definition to a plain Python dictionary."""
        return {
            "study_id": self.study_id,
            "key": self.key,
            "role": self.role,
            "cohort_id": self.cohort_id,
            "published_id": self.published_id,
            "cohort_name": self.cohort_name,
            "upstream_file": self.upstream_file,
            "source_url": self.source_url,
            "predictor_group": self.predictor_group,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "has_lookahead": self.has_lookahead,
            "lookahead_findings": list(self.lookahead_findings),
            "lookahead_note": self.lookahead_note,
            "related_canonical_cohorts": list(self.related_canonical_cohorts),
            "json": self.json if parse_json else self.json_str,
            "sql": self.sql,
            "json_path": str(self.json_path),
            "sql_path": str(self.sql_path),
        }

    def __repr__(self) -> str:
        la = ", has_lookahead=True" if self.has_lookahead else ""
        grp = f", group={self.predictor_group!r}" if self.predictor_group else ""
        return (
            f"StudyCohortDef(key={self.key!r}, role={self.role!r}, "
            f"cohort_id={self.cohort_id}, name={self.cohort_name!r}{grp}{la})"
        )


@dataclass(frozen=True)
class PredictorGroup:
    """Named group of predictor (covariate) cohorts sharing a single lookback window."""

    name: str
    window_start: int | None
    window_end: int | None
    cohorts: tuple[StudyCohortDef, ...]

    def to_prognos(self, *, id_mode: PrognosIdMode = "cohort_id") -> list[pg.Cohort]:
        """Convert all predictor cohorts in this group to a list of `prognos.Cohort` objects."""
        if id_mode not in ("cohort_id", "hash"):
            raise ValueError(f"Unsupported id_mode '{id_mode}'. Choose 'cohort_id' or 'hash'.")
        if id_mode == "hash":
            return [c.to_prognos(id=None) for c in self.cohorts]
        return [c.to_prognos() for c in self.cohorts]

    def to_prognos_presence(
        self,
        *,
        name: str | None = None,
        id_mode: PrognosIdMode = "cohort_id",
    ) -> CohortPresence:
        """Build a `prognos.covariates.CohortPresence` analysis for this predictor group.

        Uses the published group name (`self.name`) and lookback window
        (`Window(self.window_start, self.window_end)`) so cohort names align
        directly with published `Model.from_coefficients` keys.
        """
        try:
            from prognos.covariates import (  # type: ignore[import-not-found]
                CohortPresence,
                Window,
            )
        except ImportError as exc:
            raise ImportError(
                "prognos is required for PredictorGroup.to_prognos_presence()."
            ) from exc
        return CohortPresence(
            self.to_prognos(id_mode=id_mode),
            window=Window(self.window_start, self.window_end),
            name=self.name if name is None else name,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize this predictor group summary to a plain Python dictionary."""
        return {
            "name": self.name,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "cohort_keys": [c.key for c in self.cohorts],
            "cohort_ids": [c.cohort_id for c in self.cohorts],
        }

    def __repr__(self) -> str:
        ws = "-Inf" if self.window_start is None else str(self.window_start)
        we = "+Inf" if self.window_end is None else str(self.window_end)
        return (
            f"PredictorGroup(name={self.name!r}, window='{ws}..{we}d', "
            f"n_cohorts={len(self.cohorts)})"
        )


@dataclass(frozen=True)
class ClassicTaskSpec:
    """Published prediction problem specification within a classic OHDSI study."""

    study_id: str
    task_id: str
    target_key: str
    outcome_key: str
    target_id: int
    outcome_id: int
    risk_window_start: int
    risk_window_end: int
    washout_days: int
    first_entry_only: bool
    remove_prior_outcome: bool
    incomplete_follow_up: str
    start_date: str | None = None
    end_date: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize this classic task specification to a flat Python dictionary."""
        return asdict(self)

    def __repr__(self) -> str:
        return (
            f"ClassicTaskSpec(task_id={self.task_id!r}, "
            f"target={self.target_key!r} (#{self.target_id}), "
            f"outcome={self.outcome_key!r} (#{self.outcome_id}), "
            f"tar='{self.risk_window_start}..{self.risk_window_end}d')"
        )


@dataclass(frozen=True)
class ClassicStudy:
    """Complete bundle of cohorts, predictor groups, and protocol metadata for a classic study."""

    study_id: str
    title: str
    short_title: str
    citation: str
    year: int
    pmid: str
    pmcid: str
    doi: str
    repo_url: str
    repo_sha: str
    license: str
    fidelity: str
    fidelity_notes: str
    pattern: str
    has_lookahead: bool
    lookahead_summary: str
    targets: Mapping[str, StudyCohortDef]
    outcomes: Mapping[str, StudyCohortDef]
    predictors: Mapping[str, StudyCohortDef]
    predictor_groups: Mapping[str, PredictorGroup]
    tasks: tuple[ClassicTaskSpec, ...]

    @property
    def target(self) -> StudyCohortDef:
        """Return the single target cohort when the study defines exactly one target."""
        if len(self.targets) != 1:
            keys = ", ".join(repr(k) for k in self.targets)
            raise ValueError(
                f"Study '{self.study_id}' defines {len(self.targets)} targets ({keys}). "
                "Access a specific target via study.targets[key]."
            )
        return next(iter(self.targets.values()))

    @property
    def outcome(self) -> StudyCohortDef:
        """Return the single outcome cohort when the study defines exactly one outcome."""
        if len(self.outcomes) != 1:
            keys = ", ".join(repr(k) for k in self.outcomes)
            raise ValueError(
                f"Study '{self.study_id}' defines {len(self.outcomes)} outcomes ({keys}). "
                "Access a specific outcome via study.outcomes[key]."
            )
        return next(iter(self.outcomes.values()))

    def all_cohorts(self, *, role: CohortRole | None = None) -> list[StudyCohortDef]:
        """Return all cohorts in this study, optionally filtered by `role`."""
        if role is None:
            return [
                *self.targets.values(),
                *self.outcomes.values(),
                *self.predictors.values(),
            ]
        if role == "target":
            return list(self.targets.values())
        if role == "outcome":
            return list(self.outcomes.values())
        if role == "predictor":
            return list(self.predictors.values())
        raise ValueError(f"Unknown role '{role}'. Choose 'target', 'outcome', or 'predictor'.")

    def cohort(self, key_or_id: str | int) -> StudyCohortDef:
        """Fetch any target, outcome, or predictor cohort by slug key or integer cohort ID."""
        all_c = self.all_cohorts()
        if isinstance(key_or_id, int) and not isinstance(key_or_id, bool):
            for c in all_c:
                if c.cohort_id == key_or_id:
                    return c
            for c in all_c:
                if c.published_id == key_or_id:
                    return c
            avail_ids = [c.cohort_id for c in all_c]
            raise KeyError(
                f"Cohort ID {key_or_id} not found in study '{self.study_id}'. "
                f"Available cohort IDs: {avail_ids}."
            )
        key = str(key_or_id).strip()
        by_key = {c.key: c for c in all_c}
        if key in by_key:
            return by_key[key]
        hint = _hint(key, by_key.keys())
        raise KeyError(f"Cohort key '{key}' not found in study '{self.study_id}'.{hint}")

    def to_dict(self) -> dict[str, Any]:
        """Serialize study metadata, tasks, predictor groups, and cohort summaries."""
        return {
            "study_id": self.study_id,
            "title": self.title,
            "short_title": self.short_title,
            "citation": self.citation,
            "year": self.year,
            "pmid": self.pmid,
            "pmcid": self.pmcid,
            "doi": self.doi,
            "repo_url": self.repo_url,
            "repo_sha": self.repo_sha,
            "license": self.license,
            "fidelity": self.fidelity,
            "fidelity_notes": self.fidelity_notes,
            "pattern": self.pattern,
            "has_lookahead": self.has_lookahead,
            "lookahead_summary": self.lookahead_summary,
            "targets": [c.key for c in self.targets.values()],
            "outcomes": [c.key for c in self.outcomes.values()],
            "predictors": [c.key for c in self.predictors.values()],
            "predictor_groups": [g.to_dict() for g in self.predictor_groups.values()],
            "tasks": [t.to_dict() for t in self.tasks],
        }

    def __repr__(self) -> str:
        la = ", has_lookahead=True" if self.has_lookahead else ""
        return (
            f"ClassicStudy(study_id={self.study_id!r}, "
            f"targets={len(self.targets)}, outcomes={len(self.outcomes)}, "
            f"predictors={len(self.predictors)}, tasks={len(self.tasks)}{la})"
        )


def _classic_dir() -> Path:
    root = data_dir() / "classic_studies"
    if not (root / "studies.csv").is_file():
        raise FileNotFoundError(f"Classic studies registry not found at '{root / 'studies.csv'}'.")
    return root


def _hint(unknown: str, candidates: Iterable[str]) -> str:
    matches = get_close_matches(unknown, list(candidates), n=3, cutoff=0.45)
    if not matches:
        return ""
    quoted = ", ".join(repr(m) for m in matches)
    return f" Did you mean: {quoted}?"


def _to_num(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val).strip()
    return int(float(s)) if s else None


def find_lookahead(circe_expr: Any, path: str = "") -> list[str]:
    """Audit a parsed OHDSI Circe JSON expression for post-index look-ahead criteria.

    Detects positive `StartWindow.End` offsets and positive
    `ObservationWindow.PostDays` values, excluding visit-bounded criteria where
    `StartWindow.End = +Inf` is paired with `EndWindow.UseIndexEnd = True` and
    `End <= 0` (events constrained to occur within the index visit).
    """
    found: list[str] = []
    if isinstance(circe_expr, dict):
        sw = circe_expr.get("StartWindow")
        ew = circe_expr.get("EndWindow")
        if isinstance(sw, dict) and isinstance(sw.get("End"), dict):
            coeff = _to_num(sw["End"].get("Coeff", 1))
            if coeff is None:
                coeff = 1
            days = _to_num(sw["End"].get("Days", None))
            if (days is None and coeff > 0) or (days is not None and days * coeff > 0):
                is_visit_bounded = False
                if (
                    isinstance(ew, dict)
                    and ew.get("UseIndexEnd") is True
                    and isinstance(ew.get("End"), dict)
                ):
                    ec = _to_num(ew["End"].get("Coeff", 1))
                    if ec is None:
                        ec = 1
                    ed = _to_num(ew["End"].get("Days", None))
                    if ed is not None and ed * ec <= 0:
                        is_visit_bounded = True
                if not is_visit_bounded:
                    found.append(
                        f"{path}/StartWindow.End:+{'Inf' if days is None else days * coeff}d"
                    )
        ow = circe_expr.get("ObservationWindow")
        if isinstance(ow, dict):
            post = _to_num(ow.get("PostDays", 0))
            if post is not None and post > 0:
                found.append(f"{path}/ObservationWindow.PostDays:+{post}d")
        for k, v in circe_expr.items():
            found.extend(find_lookahead(v, f"{path}/{k}"))
    elif isinstance(circe_expr, list):
        for i, v in enumerate(circe_expr):
            found.extend(find_lookahead(v, f"{path}[{i}]"))
    return found


@cache
def _load_studies_cached() -> tuple[ClassicStudyInfo, ...]:
    csv_path = _classic_dir() / "studies.csv"
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return tuple(
        ClassicStudyInfo(
            study_id=r["studyId"],
            short_title=r["shortTitle"],
            title=r["title"],
            year=int(r["year"]),
            pmid=r["pmid"],
            pmcid=r["pmcid"],
            doi=r["doi"],
            pattern=r["pattern"],
            fidelity=r["fidelity"],
            has_lookahead=r["hasLookahead"].strip().lower() in {"true", "t", "1", "yes"},
            n_targets=int(r["nTargets"]),
            n_outcomes=int(r["nOutcomes"]),
            n_predictors=int(r["nPredictors"]),
            n_tasks=int(r["nTasks"]),
            repo_url=r["repoUrl"],
            license=r["license"],
            lookahead_summary=r["lookaheadSummary"],
        )
        for r in rows
    )


def _resolve_study_id(study_id: str) -> str:
    raw = study_id.strip().lower()
    available = [s.study_id for s in _load_studies_cached()]
    if raw in available:
        return raw
    if raw in _STUDY_ALIASES and _STUDY_ALIASES[raw] in available:
        return _STUDY_ALIASES[raw]
    hint = _hint(raw, [*available, *_STUDY_ALIASES.keys()])
    raise KeyError(
        f"Unknown classic study '{study_id}'. Available studies: {', '.join(available)}.{hint}"
    )


def list_studies() -> list[ClassicStudyInfo]:
    """List all landmark published OHDSI studies bundled in `classic_studies`.

    Examples:
        ```python
        from prediction_task_catalogue import classic_studies as cs

        for s in cs.list_studies():
            print(s.study_id, s.n_targets, s.n_outcomes, s.n_predictors, s.has_lookahead)
        ```
    """
    return list(_load_studies_cached())


@cache
def _load_study_cached(study_id: str) -> ClassicStudy:
    sdir = _classic_dir() / study_id
    mpath = sdir / "manifest.json"
    if not mpath.is_file():
        raise FileNotFoundError(f"Classic study manifest not found at '{mpath}'.")
    raw = json.loads(mpath.read_text(encoding="utf-8"))

    targets: dict[str, StudyCohortDef] = {}
    outcomes: dict[str, StudyCohortDef] = {}
    predictors: dict[str, StudyCohortDef] = {}
    by_key: dict[str, StudyCohortDef] = {}

    for entry in raw["cohorts"]:
        key = entry["key"]
        jpath = sdir / "cohorts" / "json" / f"{key}.json"
        spath = sdir / "cohorts" / "sql" / f"{key}.sql"
        if not jpath.is_file() or not spath.is_file():
            raise FileNotFoundError(
                f"Missing bundled cohort files for classic study '{study_id}/{key}': {jpath}, {spath}"
            )
        cdef = StudyCohortDef(
            study_id=study_id,
            key=key,
            role=entry["role"],
            cohort_id=int(entry["cohort_id"]),
            published_id=int(entry["published_id"])
            if entry.get("published_id") is not None
            else None,
            cohort_name=entry["cohort_name"],
            upstream_file=entry["upstream_file"],
            source_url=entry["source_url"],
            predictor_group=entry.get("predictor_group"),
            window_start=entry.get("window_start"),
            window_end=entry.get("window_end"),
            has_lookahead=bool(entry.get("has_lookahead", False)),
            lookahead_findings=tuple(entry.get("lookahead_findings") or ()),
            lookahead_note=entry.get("lookahead_note") or "",
            related_canonical_cohorts=tuple(
                int(x) for x in (entry.get("related_canonical_cohorts") or ())
            ),
            json_str=jpath.read_text(encoding="utf-8"),
            sql=spath.read_text(encoding="utf-8"),
            json_path=jpath,
            sql_path=spath,
        )
        by_key[key] = cdef
        if cdef.role == "target":
            targets[key] = cdef
        elif cdef.role == "outcome":
            outcomes[key] = cdef
        elif cdef.role == "predictor":
            predictors[key] = cdef
        else:
            raise ValueError(f"Unsupported cohort role '{cdef.role}' in {mpath}")

    pgroups: dict[str, PredictorGroup] = {}
    for g in raw.get("predictor_groups") or []:
        gname = g["name"]
        pgroups[gname] = PredictorGroup(
            name=gname,
            window_start=g.get("window_start"),
            window_end=g.get("window_end"),
            cohorts=tuple(by_key[k] for k in g["cohort_keys"]),
        )

    tasks = tuple(
        ClassicTaskSpec(
            study_id=study_id,
            task_id=t["task_id"],
            target_key=t["target_key"],
            outcome_key=t["outcome_key"],
            target_id=by_key[t["target_key"]].cohort_id,
            outcome_id=by_key[t["outcome_key"]].cohort_id,
            risk_window_start=int(t["risk_window_start"]),
            risk_window_end=int(t["risk_window_end"]),
            washout_days=int(t["washout_days"]),
            first_entry_only=bool(t["first_entry_only"]),
            remove_prior_outcome=bool(t["remove_prior_outcome"]),
            incomplete_follow_up=str(t["incomplete_follow_up"]),
            start_date=t.get("start_date"),
            end_date=t.get("end_date"),
            notes=t.get("notes") or "",
        )
        for t in raw.get("tasks") or []
    )

    return ClassicStudy(
        study_id=raw["study_id"],
        title=raw["title"],
        short_title=raw["short_title"],
        citation=raw["citation"],
        year=int(raw["year"]),
        pmid=str(raw["pmid"]),
        pmcid=str(raw["pmcid"]),
        doi=str(raw["doi"]),
        repo_url=str(raw["repo_url"]),
        repo_sha=str(raw["repo_sha"]),
        license=str(raw["license"]),
        fidelity=str(raw["fidelity"]),
        fidelity_notes=str(raw["fidelity_notes"]),
        pattern=str(raw["pattern"]),
        has_lookahead=bool(raw["has_lookahead"]),
        lookahead_summary=str(raw["lookahead_summary"]),
        targets=MappingProxyType(targets),
        outcomes=MappingProxyType(outcomes),
        predictors=MappingProxyType(predictors),
        predictor_groups=MappingProxyType(pgroups),
        tasks=tasks,
    )


def get_study(study_id: str) -> ClassicStudy:
    """Load a bundled classic OHDSI prediction study by `study_id` or alias.

    Examples:
        ```python
        from prediction_task_catalogue import classic_studies as cs

        cover = cs.get_study("seek_cover_2022")
        flu = cover.targets["flu_proxy"].to_prognos()
        comorbidities = cover.predictor_groups["comorbidities"].to_prognos_presence()
        ```
    """
    return _load_study_cached(_resolve_study_id(study_id))


def get_study_cohorts(
    study_id: str,
    *,
    role: CohortRole | None = None,
) -> list[StudyCohortDef]:
    """Load all cohort definitions for a classic study, optionally filtered by `role`."""
    return get_study(study_id).all_cohorts(role=role)


def export_study(
    study_id: str,
    out_dir: str | Path,
    *,
    role: CohortRole | None = None,
    overwrite: bool = True,
) -> ClassicExportResult:
    """Export a classic study's Circe JSONs, OHDSI SQLs, CSV manifests, and `manifest.json`."""
    study = get_study(study_id)
    cohorts = study.all_cohorts(role=role)

    dest = Path(out_dir)
    json_dir = dest / "json"
    sql_dir = dest / "sql"
    json_dir.mkdir(parents=True, exist_ok=True)
    sql_dir.mkdir(parents=True, exist_ok=True)

    json_files: list[Path] = []
    sql_files: list[Path] = []
    for c in cohorts:
        jf = json_dir / f"{c.key}.json"
        sf = sql_dir / f"{c.key}.sql"
        if overwrite or not jf.exists():
            jf.write_text(c.json_str, encoding="utf-8")
        if overwrite or not sf.exists():
            sf.write_text(c.sql, encoding="utf-8")
        json_files.append(jf)
        sql_files.append(sf)

    cohorts_file = dest / "CohortsToCreate.csv"
    with cohorts_file.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "cohortId",
                "publishedId",
                "key",
                "role",
                "cohortName",
                "predictorGroup",
                "windowStart",
                "windowEnd",
                "hasLookahead",
                "jsonFile",
                "sqlFile",
            ]
        )
        for c in cohorts:
            w.writerow(
                [
                    c.cohort_id,
                    "" if c.published_id is None else c.published_id,
                    c.key,
                    c.role,
                    c.cohort_name,
                    c.predictor_group or "",
                    "" if c.window_start is None else c.window_start,
                    "" if c.window_end is None else c.window_end,
                    "TRUE" if c.has_lookahead else "FALSE",
                    f"json/{c.key}.json",
                    f"sql/{c.key}.sql",
                ]
            )

    tasks_file: Path | None = None
    if role is None and study.tasks:
        tasks_file = dest / f"tasks_{study.study_id}.csv"
        rows = [t.to_dict() for t in study.tasks]
        with tasks_file.open("w", encoding="utf-8", newline="") as f:
            dw = csv.DictWriter(f, fieldnames=list(rows[0].keys()), restval="")
            dw.writeheader()
            dw.writerows(rows)

    manifest_file = dest / "manifest.json"
    if overwrite or not manifest_file.exists():
        src_manifest = _classic_dir() / study.study_id / "manifest.json"
        manifest_file.write_text(src_manifest.read_text(encoding="utf-8"), encoding="utf-8")

    return ClassicExportResult(
        out_dir=dest.resolve(),
        manifest_file=manifest_file,
        tasks_file=tasks_file,
        cohorts_file=cohorts_file,
        json_files=json_files,
        sql_files=sql_files,
    )


__all__ = [
    "ClassicExportResult",
    "ClassicStudy",
    "ClassicStudyInfo",
    "ClassicTaskSpec",
    "CohortRole",
    "PredictorGroup",
    "PrognosIdMode",
    "StudyCohortDef",
    "StudyFidelity",
    "export_study",
    "find_lookahead",
    "get_study",
    "get_study_cohorts",
    "list_studies",
]
