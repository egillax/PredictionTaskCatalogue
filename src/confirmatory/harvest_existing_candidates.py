"""Harvest existing candidate leads from local assets into a structured pre-screening pool.

Reads (all read-only):
- ~/projects/meds_omop_experiments/configs/tasks/ipci_task_battery_v1.csv
- inputs/results_taskSelection/{literature_gate.csv, new_tasks.csv, task_phenotype_review.csv, dryRun_IPCI/summary.csv}
- data/pilot/extraction/claude-sonnet-5-5.jsonl
- data/search/stream_C.txt (fetches 176 OMOP/OHDSI PubMed titles/abstracts via src/eutils.py)

Writes:
- data/confirmatory_selection/raw_pool.json
- data/confirmatory_selection/stream_C_abstracts.json
"""
import csv
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import eutils  # noqa: E402

OUT_DIR = ROOT / "data" / "confirmatory_selection"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DEV_EXCLUDED_IPCI = {
    "T2DM_to_COPD_3y",
    "Incident_HTN_to_MI_5y",
    "COPD_to_T2DM_3y",
    "hypertension_to_T2DM_3y",
    "Incident_HTN_to_AF_3y",
    "Incident_COPD_to_HF_5y",
    "dementia",
    "lungcancer",
    "readmission_30d",
}
FAILED_EXCLUDED_IPCI = {
    "Incident_HTN_to_CKD_5y",
    "Incident_T2DM_to_CKD_3y",
    "AF_to_stroke_1y",
    "MDD_to_bipolar_1y",
    "T2DM_second_line_to_HF_1y",
}


def load_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    # 1. IPCI dry-run empirical counts
    ipci_dry = {r["taskId"]: r for r in load_csv(ROOT / "inputs/results_taskSelection/dryRun_IPCI/summary.csv")}

    # 2. Untouched ipci_task_battery_v1.csv
    battery_path = pathlib.Path(os.environ.get("MEDS_ROOT", "meds_omop_experiments")) / "configs" / "tasks" / "ipci_task_battery_v1.csv"
    battery_rows = load_csv(battery_path)
    untouched_battery = []
    for r in battery_rows:
        tid = r["task_id"]
        if tid in DEV_EXCLUDED_IPCI or tid in FAILED_EXCLUDED_IPCI:
            continue
        # Match to dryRun_IPCI seen_* or benchmark_* where possible
        dry_match = None
        for cand_key in [f"seen_{tid}", f"seen_{tid.replace('Incident_', '')}", tid]:
            if cand_key in ipci_dry:
                dry_match = ipci_dry[cand_key]
                break
        if tid == "anemia_to_colorectal_cancer_1y" and "benchmark_CCA" in ipci_dry:
            dry_match = ipci_dry["benchmark_CCA"]
        untouched_battery.append({
            **r,
            "ipci_dryrun_population": dry_match["population"] if dry_match else "",
            "ipci_dryrun_events": dry_match["events"] if dry_match else "",
            "ipci_dryrun_deaths_at_risk": dry_match["deaths_at_risk"] if dry_match else "",
        })

    # 3. SAR literature_gate + new_tasks + task_phenotype_review
    lit_gate = load_csv(ROOT / "inputs/results_taskSelection/literature_gate.csv")
    new_tasks = load_csv(ROOT / "inputs/results_taskSelection/new_tasks.csv")
    pheno_rev = {r["task"]: r for r in load_csv(ROOT / "inputs/results_taskSelection/task_phenotype_review.csv")}

    for r in lit_gate:
        tid = r["taskId"]
        dry = ipci_dry.get(tid)
        r["ipci_dryrun_population"] = dry["population"] if dry else ""
        r["ipci_dryrun_events"] = dry["events"] if dry else ""
        pr = pheno_rev.get(tid) or pheno_rev.get(tid + "r")
        r["review_target_source"] = pr["target_source"] if pr else ""
        r["review_target_json"] = pr["target_json"] if pr else ""
        r["review_outcome_source"] = pr["outcome_source"] if pr else ""
        r["review_outcome_json"] = pr["outcome_json"] if pr else ""

    for r in new_tasks:
        tid = r["order"]
        pr = pheno_rev.get(tid) or pheno_rev.get(tid + "b")
        r["review_target_source"] = pr["target_source"] if pr else ""
        r["review_target_json"] = pr["target_json"] if pr else ""
        r["review_outcome_source"] = pr["outcome_source"] if pr else ""
        r["review_outcome_json"] = pr["outcome_json"] if pr else ""

    # 4. Pilot extracted computable tasks
    pilot_records = {r["pmid"]: r for r in map(json.loads, (ROOT / "data/pilot/sample.jsonl").read_text().splitlines())}
    pilot_tasks = []
    for line in (ROOT / "data/pilot/extraction/claude-sonnet-5-5.jsonl").read_text().splitlines():
        row = json.loads(line)
        rec = pilot_records.get(row["pmid"], {})
        for idx, t in enumerate(row.get("tasks", [])):
            if t.get("computable") == "no":
                continue
            pilot_tasks.append({
                "pilot_id": f"{row['pmid']}-{idx}",
                "pmid": row["pmid"],
                "stream": row["stream"],
                "year": rec.get("year", ""),
                "title": rec.get("title", ""),
                "journal": rec.get("journal", ""),
                "doi": rec.get("doi", ""),
                "study_type": row.get("study_type", ""),
                "validation": row.get("validation", ""),
                "named_model": row.get("named_model", ""),
                "c_statistic": row.get("c_statistic", ""),
                "sample_size": row.get("sample_size", ""),
                "events": row.get("events", ""),
                **t,
            })

    # 5. Fetch all 176 Stream C (OMOP/OHDSI) PubMed records
    stream_c_cache = OUT_DIR / "stream_C_abstracts.json"
    if stream_c_cache.exists():
        stream_c = json.loads(stream_c_cache.read_text())
    else:
        pmids_c = [p.strip() for p in (ROOT / "data/search/stream_C.txt").read_text().splitlines() if p.strip()]
        stream_c = eutils.fetch(pmids_c, batch=200)
        stream_c_cache.write_text(json.dumps(stream_c, indent=1))

    pool = {
        "excluded_dev_ipci": sorted(DEV_EXCLUDED_IPCI),
        "excluded_failed_ipci": sorted(FAILED_EXCLUDED_IPCI),
        "untouched_battery_ipci": untouched_battery,
        "sar_literature_gate": lit_gate,
        "sar_new_tasks": new_tasks,
        "pilot_computable_tasks": pilot_tasks,
        "ipci_dryrun_nonzero": [
            r for r in ipci_dry.values()
            if r["events"] not in ("0", "-5", "NA", "")
        ],
    }
    (OUT_DIR / "raw_pool.json").write_text(json.dumps(pool, indent=1))

    print(f"Untouched battery IPCI: {len(untouched_battery)}")
    print(f"SAR literature_gate: {len(lit_gate)} (A/B: {sum(1 for r in lit_gate if r['precedent'] in ('A','B'))})")
    print(f"SAR new_tasks: {len(new_tasks)} (core: {sum(1 for r in new_tasks if r['group']=='core')})")
    print(f"Pilot computable (yes/partly): {len(pilot_tasks)} (yes: {sum(1 for t in pilot_tasks if t['computable']=='yes')})")
    print(f"Stream C OMOP/OHDSI abstracts cached: {len(stream_c)}")
    print(f"IPCI dryRun nonzero event tasks: {len(pool['ipci_dryrun_nonzero'])}")


if __name__ == "__main__":
    main()
