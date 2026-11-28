"""Group extracted tasks into task families (one LLM call), then report the yield per stream.

Only tasks judged computable (yes or partly) are grouped.
Usage: python3 src/families.py [--model claude-sonnet-5-5]
"""
import argparse
import collections
import hashlib
import json
import pathlib

from claude_cli import call

ROOT = pathlib.Path(__file__).resolve().parents[1]
PILOT = ROOT / "data" / "pilot"
PROMPT = ROOT / "prompts" / "families_v1.md"
SCHEMA = {
    "type": "object",
    "properties": {"families": {"type": "array", "items": {
        "type": "object",
        "properties": {"target": {"type": "string"}, "moment_type": {"type": "string"}, "outcome": {"type": "string"},
                       "task_ids": {"type": "array", "items": {"type": "string"}}},
        "required": ["target", "moment_type", "outcome", "task_ids"], "additionalProperties": False}}},
    "required": ["families"], "additionalProperties": False,
}
STREAMS = ["A", "B", "C", "X"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--extraction", default="claude-sonnet-5-5")
    args = parser.parse_args()

    rows = [json.loads(line) for line in (PILOT / "extraction" / f"{args.extraction}.jsonl").read_text().splitlines()]
    tasks = {}
    for row in rows:
        for i, t in enumerate(row["tasks"]):
            if t["computable"] in ("yes", "partly"):
                tasks[f"{row['pmid']}-{i}"] = {**t, "pmid": row["pmid"], "stream": row["stream"]}
    lines = [f"{k} | {t['target_concept']} | {t['moment_type']} | {t['outcome_concept']}" for k, t in tasks.items()]
    prompt = PROMPT.read_text()
    envelope = call(args.model, "medium", prompt, json.dumps(SCHEMA), "\n".join(lines), attempts=2, timeout=1800)
    families = envelope["structured_output"]["families"]

    family_of, seen = {}, collections.Counter()
    for n, fam in enumerate(families):
        for task_id in fam["task_ids"]:
            seen[task_id] += 1
            if task_id in tasks and task_id not in family_of:
                family_of[task_id] = n
    for task_id in tasks:  # anything the model dropped becomes its own family
        if task_id not in family_of:
            families.append({"target": tasks[task_id]["target_concept"], "moment_type": tasks[task_id]["moment_type"],
                             "outcome": tasks[task_id]["outcome_concept"], "task_ids": [task_id]})
            family_of[task_id] = len(families) - 1
    out = {"model": args.model, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()[:12],
           "n_tasks": len(tasks), "dropped_by_model": sum(1 for t in tasks if seen[t] == 0),
           "duplicated_by_model": sum(1 for t, c in seen.items() if c > 1), "families": families}
    (PILOT / "families.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")

    streams_of = collections.defaultdict(set)
    for task_id, n in family_of.items():
        streams_of[n].add(tasks[task_id]["stream"])
    used = sorted(set(family_of.values()))
    print(f"Computable tasks: {len(tasks)} from {len({t['pmid'] for t in tasks.values()})} records; families: {len(used)}"
          f" (dropped by model {out['dropped_by_model']}, duplicated {out['duplicated_by_model']})")
    print(f"{'stream':8s}{'records':>9s}{'tasks':>7s}{'families':>10s}{'only here':>11s}")
    for s in STREAMS:
        recs = sum(1 for r in rows if r["stream"] == s and any(t["computable"] != "no" for t in r["tasks"]))
        n_tasks = sum(1 for t in tasks.values() if t["stream"] == s)
        fams = [n for n in used if s in streams_of[n]]
        only = [n for n in fams if streams_of[n] == {s}]
        print(f"{s:8s}{recs:9d}{n_tasks:7d}{len(fams):10d}{len(only):11d}")
    in_search = {n for n in used if streams_of[n] & {"A", "B", "C"}}
    x_new = [n for n in used if "X" in streams_of[n] and n not in in_search]
    print(f"Families from stream X not found in A, B or C: {len(x_new)} of {sum('X' in streams_of[n] for n in used)}")
    print("Largest families:")
    for n in sorted(used, key=lambda n: -len(families[n]["task_ids"]))[:12]:
        f = families[n]
        print(f"  {len(f['task_ids']):3d}  {f['target']} | {f['moment_type']} -> {f['outcome']}  [{''.join(sorted(streams_of[n]))}]")


if __name__ == "__main__":
    main()
