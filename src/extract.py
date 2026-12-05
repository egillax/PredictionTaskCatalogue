"""Extract prediction tasks from pilot records that at least one model included or marked uncertain at screening.

Resumable: records already in the output file are skipped.
Usage: python3 src/extract.py --model claude-sonnet-5-5 [--effort medium] [--workers 4] [--limit N]
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import pathlib
import threading

from claude_cli import call, record_text

ROOT = pathlib.Path(__file__).resolve().parents[1]
PILOT = ROOT / "data" / "pilot"
PROMPT = ROOT / "prompts" / "extraction_v1.md"
SCHEMA = ROOT / "prompts" / "extraction_schema.json"
SCREENING_MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5"]


def screened_in():
    keep = set()
    for model in SCREENING_MODELS:
        for row in map(json.loads, (PILOT / "screening" / f"{model}.jsonl").read_text().splitlines()):
            if row["decision"] != "exclude":
                keep.add(row["pmid"])
    return keep


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()

    prompt = PROMPT.read_text()
    schema = json.dumps(json.loads(SCHEMA.read_text()))
    prompt_sha = hashlib.sha256(prompt.encode()).hexdigest()[:12]
    out_dir = PILOT / "extraction"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{args.model}.jsonl"
    errors = out_dir / f"{args.model}.errors.jsonl"
    done = {json.loads(line)["pmid"] for line in out.read_text().splitlines()} if out.exists() else set()
    keep = screened_in()
    records = [r for r in map(json.loads, (PILOT / "sample.jsonl").read_text().splitlines()) if r["pmid"] in keep]
    todo = [r for r in records if r["pmid"] not in done][: args.limit]
    print(f"{args.model}: {len(keep)} screened in, {len(done)} done, {len(todo)} to extract (prompt {prompt_sha})", flush=True)

    lock = threading.Lock()

    def work(record):
        try:
            envelope = call(args.model, args.effort, prompt, schema, record_text(record))
        except Exception as exc:  # logged; retried on the next run
            with lock, open(errors, "a") as f:
                f.write(json.dumps({"pmid": record["pmid"], "error": str(exc)}) + "\n")
            return False
        row = {"pmid": record["pmid"], "stream": record["stream"], "model": args.model, "effort": args.effort,
               "prompt_file": PROMPT.name, "prompt_sha256": prompt_sha, **envelope["structured_output"],
               "usage": envelope.get("usage"), "cost_usd_list": envelope.get("total_cost_usd"),
               "duration_ms": envelope.get("duration_ms"), "run_at": datetime.datetime.now().isoformat(timespec="seconds")}
        with lock, open(out, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(work, todo))
    print(f"{args.model}: extracted {sum(results)}, failed {len(results) - sum(results)}", flush=True)


if __name__ == "__main__":
    main()
