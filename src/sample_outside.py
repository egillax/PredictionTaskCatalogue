"""Pilot only: add 100 records from prediction studies that stream B's routine-data terms exclude.

Appends them to data/pilot/sample.jsonl with stream "X". Usage: python3 src/sample_outside.py
"""
import csv
import json
import pathlib
import random

from eutils import count, fetch, search_ids

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 20261111
SIZE = 100


def main():
    sample_path = ROOT / "data" / "pilot" / "sample.jsonl"
    existing = [json.loads(line) for line in sample_path.read_text().splitlines()]
    if any(r["stream"] == "X" for r in existing):
        print("Stream X already sampled; nothing to do.")
        return
    config = json.loads((ROOT / "config" / "search_strings.json").read_text())
    term = config["pilot_only"]["X"]["term"].format(**config["building_blocks"])
    reported = count(term)
    found = set(search_ids(term))
    with open(ROOT / "data" / "search" / "records.csv") as f:
        in_streams = {row["pmid"] for row in csv.DictReader(f)}
    pool = sorted(found - in_streams, key=int)
    (ROOT / "data" / "cache" / "stream_X.txt").write_text("\n".join(pool) + "\n")
    picked = random.Random(SEED).sample(pool, SIZE)
    records = fetch(picked)
    with open(sample_path, "a") as f:
        for record in records:
            record["stream"] = "X"
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"Stream X: {reported} reported, {len(found)} retrieved, {len(pool)} outside the search streams")
    print(f"Sampled {SIZE} (seed {SEED}); fetched {len(records)}; without abstract {sum(not r['abstract'] for r in records)}")


if __name__ == "__main__":
    main()
