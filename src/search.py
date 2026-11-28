"""Run the search streams against PubMed and save PMID lists, deduplicated across streams.

Usage: python3 src/search.py
"""
import collections
import csv
import datetime
import json
import pathlib

from eutils import count, search_ids

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "search"


def main():
    config = json.loads((ROOT / "config" / "search_strings.json").read_text())
    blocks = config["building_blocks"]
    log = {"run_date": datetime.date.today().isoformat(), "strings_version": config["version"], "streams": {}}
    found = {}
    for key, stream in config["streams"].items():
        term = stream["term"].format(**blocks)
        reported = count(term)
        found[key] = set(search_ids(term))
        (OUT / f"stream_{key}.txt").write_text("\n".join(sorted(found[key], key=int)) + "\n")
        log["streams"][key] = {"name": stream["name"], "term": term, "count_reported": reported,
                               "pmids_retrieved": len(found[key])}
        note = "" if reported == len(found[key]) else "  <- differs from reported count"
        print(f"Stream {key}: {reported} reported, {len(found[key])} retrieved{note}")

    priority = config["dedup_priority"]
    every = set().union(*found.values())
    assigned = collections.Counter()
    with open(OUT / "records.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["pmid", "streams", "assigned_stream"])
        for pmid in sorted(every, key=int):
            streams = [k for k in priority if pmid in found[k]]
            assigned[streams[0]] += 1
            writer.writerow([pmid, ";".join(streams), streams[0]])
    log["unique_records"] = len(every)
    log["assigned_by_priority"] = dict(assigned)
    (OUT / "search_log.json").write_text(json.dumps(log, indent=2) + "\n")
    print(f"Unique records: {len(every)}; assigned by priority {priority}: {dict(assigned)}")


if __name__ == "__main__":
    main()
