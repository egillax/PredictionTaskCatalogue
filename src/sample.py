"""Draw the seeded pilot sample from the search results and fetch titles and abstracts.

Usage: python3 src/sample.py
"""
import collections
import csv
import json
import pathlib
import random

from eutils import fetch

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 20261110
SIZES = {"A": 200, "B": 200, "C": 100}


def main():
    pools = collections.defaultdict(list)
    with open(ROOT / "data" / "search" / "records.csv") as f:
        for row in csv.DictReader(f):
            pools[row["assigned_stream"]].append(row["pmid"])
    rng = random.Random(SEED)
    stream_of = {}
    for key, size in SIZES.items():
        pool = sorted(pools[key], key=int)
        for pmid in rng.sample(pool, min(size, len(pool))):
            stream_of[pmid] = key
    records = fetch(list(stream_of))
    out = ROOT / "data" / "pilot" / "sample.jsonl"
    with open(out, "w") as f:
        for record in records:
            record["stream"] = stream_of[record["pmid"]]
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    missing = len(stream_of) - len(records)
    no_abstract = sum(not r["abstract"] for r in records)
    print(f"Sampled {len(stream_of)} (seed {SEED}); fetched {len(records)}; missing {missing}; without abstract {no_abstract}")
    print("By stream:", dict(collections.Counter(r["stream"] for r in records)))


if __name__ == "__main__":
    main()
