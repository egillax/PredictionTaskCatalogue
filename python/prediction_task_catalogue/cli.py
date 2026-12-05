"""Command-line interface for PredictionTaskCatalogue (`ptc`)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from . import __version__, classic_studies
from .catalogue import (
    export_cohorts,
    get_task,
    get_task_cohorts,
    get_tasks,
    list_settings,
    list_waves,
)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the `ptc` command-line interface."""
    parser = argparse.ArgumentParser(
        prog="ptc",
        description="Browse and export OMOP CDM prediction tasks and OHDSI cohort JSON/SQL files.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_set = sub.add_parser("settings", help="List available clinical care settings")
    p_set.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    p_wav = sub.add_parser("waves", help="List available catalogue waves")
    p_wav.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    p_tasks = sub.add_parser("tasks", help="List tasks by care setting or wave")
    p_tasks.add_argument(
        "--setting",
        default=None,
        help="Care setting (general_practice, hospital_icu, claims, hospital_ehr)",
    )
    p_tasks.add_argument(
        "--wave",
        default=None,
        help="Specific wave name (general_practice, hospital_icu, wave1, wave2)",
    )
    p_tasks.add_argument("--domain", default=None, help="Filter by clinical domain")
    p_tasks.add_argument("--grade", default=None, help="Filter by precedent grade (A or B)")
    p_tasks.add_argument("--min-horizon", type=int, default=None, help="Minimum horizon in days")
    p_tasks.add_argument("--max-horizon", type=int, default=None, help="Maximum horizon in days")
    p_tasks.add_argument(
        "--validated-on",
        default=None,
        help="Filter to tasks validated on a database (e.g. IPCI_vS, MIMIC_IV_v3.1, CCAE)",
    )
    p_tasks.add_argument(
        "--include-cross-setting",
        action="store_true",
        help="Include cross-setting GP-viable tasks when --setting general_practice",
    )
    p_tasks.add_argument("--top", type=int, default=None, help="Show only the top N tasks")
    p_tasks.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    p_show = sub.add_parser("show", help="Show details and cohort IDs for one task")
    p_show.add_argument("task_id", help="Task identifier (e.g. af_to_mortality_1y)")
    p_show.add_argument("--setting", default=None, help="Optional care setting")
    p_show.add_argument("--wave", default=None, help="Optional wave name")

    p_exp = sub.add_parser(
        "export",
        help="Export cohort JSON/SQL files and task manifest to a directory "
        "(exports all 170 canonical tasks if --setting, --wave, and --tasks are all omitted)",
    )
    p_exp.add_argument("--setting", default=None, help="Care setting to export")
    p_exp.add_argument("--wave", default=None, help="Wave name to export")
    p_exp.add_argument(
        "--tasks",
        nargs="*",
        default=None,
        help="Optional subset of task IDs (searched across all settings when --setting/--wave omitted)",
    )
    p_exp.add_argument("--out", required=True, help="Destination directory")

    p_classic = sub.add_parser(
        "classic",
        help="Browse and export verbatim landmark OHDSI PLP studies (separate from zero-lookahead catalogue)",
    )
    classic_sub = p_classic.add_subparsers(dest="classic_cmd", required=True)

    p_cl_list = classic_sub.add_parser("list", help="List bundled classic OHDSI studies")
    p_cl_list.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    p_cl_show = classic_sub.add_parser(
        "show", help="Show cohorts, predictor groups, and look-ahead audit for one classic study"
    )
    p_cl_show.add_argument("study_id", help="Classic study identifier (e.g. seek_cover_2022)")
    p_cl_show.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    p_cl_exp = classic_sub.add_parser(
        "export", help="Export JSON/SQL files and manifests for a classic study"
    )
    p_cl_exp.add_argument("study_id", help="Classic study identifier (e.g. seek_cover_2022)")
    p_cl_exp.add_argument(
        "--role",
        choices=("target", "outcome", "predictor"),
        default=None,
        help="Optional cohort role filter",
    )
    p_cl_exp.add_argument("--out", required=True, help="Destination directory")

    args = parser.parse_args(argv)

    try:
        if args.cmd == "settings":
            settings = list_settings()
            if args.as_json:
                print(json.dumps([s.to_dict() for s in settings], indent=2))
                return 0
            for s in settings:
                als = ", ".join(s.aliases)
                print(
                    f"{s.setting:18s} | {s.n_primary_tasks:3d} primary "
                    f"({s.n_tasks:3d} total) | {s.n_cohorts:3d} cohorts | aliases: {als}"
                )
            return 0

        if args.cmd == "waves":
            waves = list_waves()
            if args.as_json:
                print(json.dumps([w.to_dict() for w in waves], indent=2))
                return 0
            for w in waves:
                print(f"{w.wave:18s} | {w.n_tasks:3d} tasks | {w.n_cohorts:3d} cohorts | {w.title}")
            return 0

        if args.cmd == "tasks":
            tasks = get_tasks(
                setting=args.setting,
                wave=args.wave,
                domain=args.domain,
                grade=args.grade,
                min_horizon_days=args.min_horizon,
                max_horizon_days=args.max_horizon,
                validated_on=args.validated_on,
                include_cross_setting=args.include_cross_setting,
            )
            if args.top is not None:
                tasks = tasks[: args.top]
            if args.as_json:
                print(json.dumps([t.to_dict() for t in tasks], indent=2))
                return 0
            for idx, t in enumerate(tasks, 1):
                rk = t.recommended_rank if t.recommended_rank is not None else idx
                tier = f" [{t.quality_tier}]" if t.quality_tier else ""
                print(
                    f"{rk:3d}. {t.task_id:44s} | T={t.target_id:5d} -> O={t.outcome_id:5d} "
                    f"| TAR={t.risk_window_start}..{t.risk_window_end}d{tier}"
                )
            return 0

        if args.cmd == "show":
            t = get_task(args.task_id, setting=args.setting, wave=args.wave)
            tc, oc = get_task_cohorts(args.task_id, setting=args.setting, wave=args.wave)
            payload = {
                "task": t.to_dict(),
                "target_cohort": {
                    "cohort_id": tc.cohort_id,
                    "cohort_name": tc.cohort_name,
                    "source": tc.source,
                },
                "outcome_cohort": {
                    "cohort_id": oc.cohort_id,
                    "cohort_name": oc.cohort_name,
                    "source": oc.source,
                },
            }
            print(json.dumps(payload, indent=2))
            return 0

        if args.cmd == "export":
            res = export_cohorts(
                out_dir=args.out,
                setting=args.setting,
                wave=args.wave,
                only_tasks=args.tasks,
            )
            print(
                f"Exported {len(res['json_files'])} cohorts -> {res['out_dir']} "
                f"(manifest: {res['tasks_file']})"
            )
            return 0

        if args.cmd == "classic":
            if args.classic_cmd == "list":
                studies = classic_studies.list_studies()
                if args.as_json:
                    print(json.dumps([s.to_dict() for s in studies], indent=2))
                    return 0
                for s in studies:
                    la_tag = " [TARGET LOOK-AHEAD]" if s.has_lookahead else ""
                    print(
                        f"{s.study_id:28s} | T={s.n_targets} O={s.n_outcomes:2d} P={s.n_predictors:2d} "
                        f"| {s.short_title}{la_tag}"
                    )
                return 0

            if args.classic_cmd == "show":
                st = classic_studies.get_study(args.study_id)
                if args.as_json:
                    print(json.dumps(st.to_dict(), indent=2))
                    return 0
                la_flag = "YES (verbatim published)" if st.has_lookahead else "NO"
                print(f"{st.title} [{st.study_id}]")
                print(f"Citation : {st.citation}")
                print(f"PMID/DOI : PMID {st.pmid} | DOI {st.doi} | License: {st.license}")
                print(f"Lookahead: {la_flag} — {st.lookahead_summary}")
                print(
                    f"Cohorts  : {len(st.targets)} target(s), {len(st.outcomes)} outcome(s), "
                    f"{len(st.predictors)} predictor(s) in {len(st.predictor_groups)} group(s)"
                )
                for c in st.all_cohorts():
                    la_c = " [look-ahead]" if c.has_lookahead else ""
                    grp = f" ({c.predictor_group})" if c.predictor_group else ""
                    print(
                        f"  [{c.role:9s}] {c.key:46s} | id={c.cohort_id:5d} | {c.cohort_name}{grp}{la_c}"
                    )
                return 0

            if args.classic_cmd == "export":
                res = classic_studies.export_study(
                    study_id=args.study_id,
                    out_dir=args.out,
                    role=args.role,
                )
                print(
                    f"Exported {len(res['json_files'])} classic-study cohorts -> {res['out_dir']} "
                    f"(cohorts: {res['cohorts_file']})"
                )
                return 0
    except (KeyError, ValueError, FileNotFoundError) as exc:
        msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else str(exc)
        print(f"error: {msg}", file=sys.stderr)
        return 2

    return 1


if __name__ == "__main__":
    sys.exit(main())
