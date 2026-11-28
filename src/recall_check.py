"""Internal recall check, not reported: does the search retrieve the papers behind tasks with known precedent?

Reads the earlier SAR literature tables in inputs/ (private, not committed) and writes data/recall/ (also not committed).
Usage: python3 src/recall_check.py   (after src/search.py)
"""
import csv
import glob
import pathlib
import re

from eutils import pmid_for_doi, pmid_for_pmcid

ROOT = pathlib.Path(__file__).resolve().parents[1]
INPUTS = ROOT / "inputs" / "results_taskSelection"
FIELDS = ["citationUrl", "pmidOrDoi", "secondCitationUrl"]
PMID_PATTERNS = [r"PMID[:\s]*(\d{5,9})", r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{5,9})", r"europepmc\.org/(?:abstract|article)/MED/(\d{5,9})"]


def identifiers(row):
    text = " ".join(row.get(f, "") or "" for f in FIELDS)
    pmids = {m for p in PMID_PATTERNS for m in re.findall(p, text, re.I)}
    dois = {d.rstrip(".") for d in re.findall(r"(10\.\d{4,9}/[^\s;|,()]+)", text)}
    pmcids = set(re.findall(r"(PMC\d+)", text))
    return pmids, dois, pmcids


def known_tasks():
    tasks = []
    with open(INPUTS / "new_tasks.csv", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["group"] in ("core", "flagged"):
                tasks.append((row["order"], "wider search", f"{row['target']} -> {row['outcome']}", row))
    for path in sorted(glob.glob(str(INPUTS / "literature" / "lit_*.csv"))):
        with open(path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row["precedent"] in ("A", "B"):
                    tasks.append((row["taskId"], "precedent gate", row.get("citationTitle", ""), row))
    return tasks


def main():
    streams = {}
    for path in sorted((ROOT / "data" / "search").glob("stream_*.txt")):
        streams[path.stem.split("_")[1]] = set(path.read_text().split())
    resolved = {}
    out_rows = []
    for task_id, source, label, row in known_tasks():
        pmids, dois, pmcids = identifiers(row)
        for doi in dois:
            if doi not in resolved:
                resolved[doi] = pmid_for_doi(doi)
        for pmcid in pmcids:
            if pmcid not in resolved:
                resolved[pmcid] = pmid_for_pmcid(pmcid)
        pmids |= {resolved[x] for x in dois | pmcids if resolved.get(x)}
        hits = sorted({k for k, s in streams.items() for p in pmids if p in s})
        out_rows.append({"task_id": task_id, "source": source, "label": label[:120], "pmids": ";".join(sorted(pmids)),
                         "found_in": ";".join(hits)})
    out = ROOT / "data" / "recall" / "recall_tasks.csv"
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        writer.writeheader()
        writer.writerows(out_rows)
    with_ids = [r for r in out_rows if r["pmids"]]
    found = [r for r in with_ids if r["found_in"]]
    print(f"Known tasks: {len(out_rows)}; with a PubMed record: {len(with_ids)}; found by the search: {len(found)}")
    for key in sorted(streams):
        print(f"  stream {key}: {sum(key in r['found_in'].split(';') for r in with_ids)}")
    print("Not found:")
    for r in with_ids:
        if not r["found_in"]:
            print(f"  {r['task_id']:9s} {r['label'][:90]}  [{r['pmids']}]")
    print("No PubMed record:", ", ".join(r["task_id"] for r in out_rows if not r["pmids"]))


if __name__ == "__main__":
    main()
