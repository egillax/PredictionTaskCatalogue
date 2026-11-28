"""Screen pilot records with Claude through Claude Code's non-interactive mode (runs on a Claude subscription).

Each call is isolated: replaced system prompt, no tools, no MCP servers, no settings files, empty working directory.
Resumable: records already in the output file are skipped.
Usage: python3 src/screen.py --model claude-haiku-5-5 [--effort medium] [--workers 4] [--limit N]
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
PROMPT = ROOT / "prompts" / "screening_v1.md"
SCHEMA = ROOT / "prompts" / "screening_schema.json"
SAMPLE = ROOT / "data" / "pilot" / "sample.jsonl"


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
    out_dir = ROOT / "data" / "pilot" / "screening"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{args.model}.jsonl"
    errors = out_dir / f"{args.model}.errors.jsonl"
    done = {json.loads(line)["pmid"] for line in out.read_text().splitlines()} if out.exists() else set()
    records = [json.loads(line) for line in SAMPLE.read_text().splitlines()]
    todo = [r for r in records if r["pmid"] not in done][: args.limit]
    print(f"{args.model}: {len(done)} done, {len(todo)} to screen (prompt {prompt_sha}, effort {args.effort})", flush=True)

    lock = threading.Lock()

    def work(record):
        try:
            envelope = call(args.model, args.effort, prompt, schema, record_text(record))
        except Exception as exc:  # keep going; failures are logged and retried on the next run
            with lock, open(errors, "a") as f:
                f.write(json.dumps({"pmid": record["pmid"], "error": str(exc)}) + "\n")
            return False
        result = envelope["structured_output"]
        row = {"pmid": record["pmid"], "stream": record["stream"], "model": args.model, "effort": args.effort,
               "prompt_file": PROMPT.name, "prompt_sha256": prompt_sha, **result,
               "usage": envelope.get("usage"), "cost_usd_list": envelope.get("total_cost_usd"),
               "duration_ms": envelope.get("duration_ms"), "run_at": datetime.datetime.now().isoformat(timespec="seconds")}
        with lock, open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        return True

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(work, todo))
    print(f"{args.model}: screened {sum(results)}, failed {len(results) - sum(results)}", flush=True)


if __name__ == "__main__":
    main()
