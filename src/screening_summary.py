"""Summarise the pilot's LLM screening: decisions per stream and model, and agreement between the two models.

Usage: python3 src/screening_summary.py
"""
import collections
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCREENING = ROOT / "data" / "pilot" / "screening"
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5"]
STREAMS = ["A", "B", "C", "X"]


def load(model):
    return {r["pmid"]: r for r in map(json.loads, (SCREENING / f"{model}.jsonl").read_text().splitlines())}


def kappa(pairs, labels):
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    first = collections.Counter(a for a, _ in pairs)
    second = collections.Counter(b for _, b in pairs)
    expected = sum(first[k] * second[k] for k in labels) / n ** 2
    return observed, (observed - expected) / (1 - expected) if expected < 1 else float("nan")


def main():
    runs = {m: load(m) for m in MODELS}
    for model, rows in runs.items():
        print(f"\n== {model}: {len(rows)} records")
        print(f"{'stream':8s}{'n':>5s}{'include':>9s}{'uncertain':>11s}{'exclude':>9s}{'incl %':>8s}")
        for s in STREAMS:
            d = collections.Counter(r["decision"] for r in rows.values() if r["stream"] == s)
            n = sum(d.values())
            if n:
                print(f"{s:8s}{n:5d}{d['include']:9d}{d['uncertain']:11d}{d['exclude']:9d}{100 * d['include'] / n:7.0f}%")
        reasons = collections.Counter(r["reason"] for r in rows.values() if r["decision"] == "exclude")
        print("exclusion reasons:", dict(reasons.most_common()))
        seconds = [r["duration_ms"] / 1000 for r in rows.values() if r.get("duration_ms")]
        cost = sum(r.get("cost_usd_list") or 0 for r in rows.values())
        print(f"median {sorted(seconds)[len(seconds) // 2]:.1f} s per call; list-price equivalent ${cost:.2f} (covered by the subscription)")

    shared = sorted(set(runs[MODELS[0]]) & set(runs[MODELS[1]]), key=int)
    pairs = [(runs[MODELS[0]][p]["decision"], runs[MODELS[1]][p]["decision"]) for p in shared]
    observed, k = kappa(pairs, ["include", "exclude", "uncertain"])
    print(f"\n== Haiku vs Sonnet on {len(shared)} records: agreement {100 * observed:.0f}%, kappa {k:.2f}")
    print("rows Haiku, columns Sonnet:")
    table = collections.Counter(pairs)
    labels = ["include", "uncertain", "exclude"]
    print(f"{'':11s}" + "".join(f"{x:>11s}" for x in labels))
    for a in labels:
        print(f"{a:11s}" + "".join(f"{table[(a, b)]:11d}" for b in labels))


if __name__ == "__main__":
    main()
