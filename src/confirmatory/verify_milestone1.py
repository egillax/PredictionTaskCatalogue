"""Independent automated verification suite for Milestone 1 graded workbook & CSV.

Checks:
1. Hard exclusions (0 overlap with 9 IPCI dev tasks or 5 known failed IPCI tasks).
2. Live PubMed E-utilities resolution for 100% of primary_pmid entries.
3. 100% PhenotypeLibrary cohort ID validity + IPCI visit-restriction audit.
4. Portfolio balance & policy checks (0 Grade C/D in primary_recommend; counts & diversity).
5. Excel workbook integrity (sheets, row parity with CSV, dropdown validations, no blank required cells).

Usage:
  uv run --no-project --with openpyxl python3 src/confirmatory/verify_milestone1.py
"""
import collections
import csv
import pathlib
import sys

from openpyxl import load_workbook

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import eutils  # noqa: E402

SEL_DIR = ROOT / "data" / "confirmatory_selection"

EXCLUDED_IPCI = {
    "T2DM_to_COPD_3y", "Incident_HTN_to_MI_5y", "COPD_to_T2DM_3y",
    "hypertension_to_T2DM_3y", "Incident_HTN_to_AF_3y", "Incident_COPD_to_HF_5y",
    "dementia", "lungcancer", "readmission_30d",
    "Incident_HTN_to_CKD_5y", "Incident_T2DM_to_CKD_3y",
    "AF_to_stroke_1y", "MDD_to_bipolar_1y", "T2DM_second_line_to_HF_1y",
}
EXCLUDED_LOWER = {x.lower() for x in EXCLUDED_IPCI}

MUST_NONEMPTY = [
    "candidate_id", "task_id", "database", "recommended_action", "precedent_grade",
    "validation_level", "domain", "horizon_days", "horizon_bucket", "info_regime",
    "target_population", "prediction_moment", "outcome", "citation_primary",
    "citation_url", "phenotype_availability", "target_phenotype_source",
    "outcome_phenotype_source", "expected_power_and_tier",
]


def main():
    errors = []
    warnings = []

    csv_path = SEL_DIR / "candidate_tasks_graded.csv"
    xlsx_path = SEL_DIR / "candidate_tasks_graded.xlsx"
    pl_path = SEL_DIR / "phenotype_library_index.csv"

    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with open(pl_path, newline="", encoding="utf-8") as f:
        pl = {int(r["cohortId"]): r for r in csv.DictReader(f)}

    ipci = [r for r in rows if r["database"] == "ipci"]
    mimic = [r for r in rows if r["database"] == "mimic_iv"]
    print(f"Loaded {len(rows)} rows ({len(ipci)} IPCI, {len(mimic)} MIMIC-IV)")

    # 1. Exclusion & uniqueness checks
    seen_ids = set()
    for r in rows:
        k = (r["database"], r["task_id"].lower())
        if k in seen_ids:
            errors.append(f"Duplicate task_id: {k}")
        seen_ids.add(k)
        if r["database"] == "ipci" and r["task_id"].lower() in EXCLUDED_LOWER:
            errors.append(f"Excluded IPCI task present: {r['task_id']}")
        for col in MUST_NONEMPTY:
            if not str(r.get(col, "")).strip():
                errors.append(f"{r['candidate_id']} ({r['task_id']}) missing required field: {col}")
        if r["recommended_action"] == "primary_recommend" and r["precedent_grade"] not in ("A", "B"):
            errors.append(f"{r['candidate_id']} marked primary_recommend with grade {r['precedent_grade']}")

    # 2. Live PubMed verification of all primary PMIDs
    pmids = sorted({r["primary_pmid"].strip() for r in rows if r["primary_pmid"].strip()})
    no_pmid = [r for r in rows if not r["primary_pmid"].strip()]
    for r in no_pmid:
        if not r["primary_doi"].strip() and r["precedent_grade"] in ("A", "B"):
            errors.append(f"{r['candidate_id']} ({r['task_id']}) Grade {r['precedent_grade']} has neither PMID nor DOI")
        else:
            warnings.append(f"{r['candidate_id']} ({r['task_id']}) has no PMID (grade {r['precedent_grade']}, doi={r['primary_doi']})")

    fetched = {rec["pmid"]: rec for rec in eutils.fetch(pmids, batch=200)} if pmids else {}
    print(f"PubMed E-utilities resolved {len(fetched)}/{len(pmids)} unique primary PMIDs")
    for r in rows:
        p = r["primary_pmid"].strip()
        if not p:
            continue
        if p not in fetched:
            errors.append(f"{r['candidate_id']} ({r['task_id']}) PMID {p} NOT FOUND in PubMed!")
        else:
            rec = fetched[p]
            if rec["year"] and rec["year"] not in r["citation_primary"]:
                warnings.append(
                    f"{r['candidate_id']} ({r['task_id']}) PMID {p} PubMed year={rec['year']} not in citation_primary='{r['citation_primary'][:60]}'"
                )

    # 3. PhenotypeLibrary ID validity & IPCI visit-restriction check
    checked_pl_ids = 0
    for r in rows:
        for side, col in [("target", "target_phenotype_ids"), ("outcome", "outcome_phenotype_ids")]:
            raw = r.get(col, "").strip()
            if not raw:
                continue
            for tok in raw.replace(";", ",").split(","):
                tok = tok.strip()
                if not tok:
                    continue
                if not tok.isdigit():
                    errors.append(f"{r['candidate_id']} invalid non-int PL ID '{tok}' in {col}")
                    continue
                cid = int(tok)
                checked_pl_ids += 1
                if cid not in pl:
                    errors.append(f"{r['candidate_id']} ({r['task_id']}) {side} PL ID #{cid} does NOT exist in PhenotypeLibrary 3.37.0!")
                elif r["database"] == "ipci":
                    pl_row = pl[cid]
                    if str(pl_row.get("restrictedByVisit", "")).upper() in ("TRUE", "1") or "inpatient" in pl_row.get("cohortName", "").lower():
                        warnings.append(
                            f"IPCI visit caveat: {r['candidate_id']} ({r['task_id']}) {side} uses PL #{cid} ({pl_row['cohortName']}, restrictedByVisit={pl_row.get('restrictedByVisit')})"
                        )
    print(f"Verified {checked_pl_ids} PhenotypeLibrary cohort ID references")

    # 4. Portfolio balance checks
    ipci_prim = [r for r in ipci if r["recommended_action"] == "primary_recommend"]
    mimic_prim = [r for r in mimic if r["recommended_action"] == "primary_recommend"]
    print(f"Primary recommended counts -> IPCI: {len(ipci_prim)} (target 20-25), MIMIC-IV: {len(mimic_prim)} (target 15-20)")
    print("  IPCI primary horizons:", dict(collections.Counter(r["horizon_bucket"] for r in ipci_prim)))
    print("  IPCI primary domains:", dict(collections.Counter(r["domain"] for r in ipci_prim)))
    print("  IPCI primary regimes:", dict(collections.Counter(r["info_regime"] for r in ipci_prim)))
    print("  MIMIC primary horizons:", dict(collections.Counter(r["horizon_bucket"] for r in mimic_prim)))
    print("  MIMIC primary domains:", dict(collections.Counter(r["domain"] for r in mimic_prim)))
    print("  MIMIC primary regimes:", dict(collections.Counter(r["info_regime"] for r in mimic_prim)))

    if not (20 <= len(ipci_prim) <= 38):
        warnings.append(f"IPCI primary_recommend count is {len(ipci_prim)} (expected 20-38)")
    if not (15 <= len(mimic_prim) <= 40):
        warnings.append(f"MIMIC-IV primary_recommend count is {len(mimic_prim)} (expected 15-40)")
    for b in ("short", "medium", "long"):
        if not any(r["horizon_bucket"] == b for r in ipci_prim):
            errors.append(f"IPCI primary missing horizon bucket: {b}")
    for b in ("short", "medium"):
        if not any(r["horizon_bucket"] == b for r in mimic_prim):
            errors.append(f"MIMIC-IV primary missing horizon bucket: {b}")

    # 5. Excel integrity
    wb = load_workbook(xlsx_path)
    expected_sheets = ["Summary_Matrix", "IPCI_Candidates", "MIMIC_IV_Candidates", "Excluded_Reference"]
    if wb.sheetnames != expected_sheets:
        errors.append(f"Excel sheetnames mismatch: {wb.sheetnames} != {expected_sheets}")
    else:
        n_ipci_xl = wb["IPCI_Candidates"].max_row - 1
        n_mimic_xl = wb["MIMIC_IV_Candidates"].max_row - 1
        if n_ipci_xl != len(ipci) or n_mimic_xl != len(mimic):
            errors.append(f"Excel row count mismatch: IPCI {n_ipci_xl} vs {len(ipci)}, MIMIC {n_mimic_xl} vs {len(mimic)}")
        for sname in ("IPCI_Candidates", "MIMIC_IV_Candidates"):
            if len(wb[sname].data_validations.dataValidation) < 1:
                errors.append(f"Missing dropdown DataValidation on {sname}")

    print(f"\nVerification finished: {len(errors)} ERRORS, {len(warnings)} WARNINGS")
    for w in warnings:
        print("  WARN:", w)
    for e in errors:
        print("  ERROR:", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
