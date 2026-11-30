"""Command-line interface for PredictionTaskCatalogue (`ptc-catalogue`)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from .catalogue import export_cohorts, get_task, get_task_cohorts, get_tasks, list_waves


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ptc-catalogue",
        description="Inspect and export OMOP CDM prediction tasks and OHDSI cohort JSON/SQL files.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("waves", help="List available catalogue waves")

    p_tasks = sub.add_parser("tasks", help="List tasks in a wave")
    p_tasks.add_argument("--wave", default="ipci", help="Wave name (default: ipci)")
    p_tasks.add_argument("--top", type=int, default=None, help="Show only the top N tasks")
    p_tasks.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    p_show = sub.add_parser("show", help="Show details and cohort IDs for one task")
    p_show.add_argument("task_id", help="Task identifier (e.g. af_to_mortality_1y)")
    p_show.add_argument("--wave", default=None, help="Optional wave name")

    p_exp = sub.add_parser("export", help="Export cohort JSON/SQL files and task manifest to a directory")
    p_exp.add_argument("--wave", default="ipci", help="Wave name (default: ipci)")
    p_exp.add_argument("--tasks", nargs="*", default=None, help="Optional subset of task IDs")
    p_exp.add_argument("--out", required=True, help="Destination directory")

    args = parser.parse_args(argv)

    if args.cmd == "waves":
        for w in list_waves():
            print(f"{w.wave:8s} | {w.n_tasks:2d} tasks | {w.n_cohorts:3d} cohorts | {w.title}")
        return 0

    if args.cmd == "tasks":
        tasks = get_tasks(wave=args.wave)
        if args.top is not None:
            tasks = tasks[: args.top]
        if args.as_json:
            print(json.dumps([t.to_dict() for t in tasks], indent=2))
            return 0
        for idx, t in enumerate(tasks, 1):
            rk = t.recommended_rank if t.recommended_rank is not None else idx
            tier = f" [{t.quality_tier}]" if t.quality_tier else ""
            print(
                f"{rk:2d}. {t.task_id:44s} | T={t.target_id:5d} -> O={t.outcome_id:5d} "
                f"| TAR={t.risk_window_start}..{t.risk_window_end}d{tier}"
            )
        return 0

    if args.cmd == "show":
        t = get_task(args.task_id, wave=args.wave)
        tc, oc = get_task_cohorts(args.task_id, wave=args.wave)
        payload = {
            "task": t.to_dict(),
            "target_cohort": {"cohort_id": tc.cohort_id, "cohort_name": tc.cohort_name, "source": tc.source},
            "outcome_cohort": {"cohort_id": oc.cohort_id, "cohort_name": oc.cohort_name, "source": oc.source},
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.cmd == "export":
        res = export_cohorts(out_dir=args.out, wave=args.wave, only_tasks=args.tasks)
        print(
            f"Exported {len(res['json_files'])} cohorts -> {res['out_dir']} "
            f"(manifest: {res['tasks_file']})"
        )
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
