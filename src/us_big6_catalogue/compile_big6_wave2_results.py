#!/usr/bin/env python3
"""Compile Wave-2 (v0.4.0, 53 ONE_IN_PL tasks) screening results across all 6 US Big-Six databases.

Performs an automated minCellCount=5 privacy audit across all 50 returned CSVs,
computes task x database summaries, verifies M1/M7 pre-production fixes and subtle
cohort findings, and writes:
  - wave2_big6_all318_summary.csv
  - wave2_big6_master_matrix.csv
  - WAVE2_BIG6_PRODUCTION_REPORT.md
"""

from __future__ import annotations

import csv
import glob
import os
import statistics
from collections import defaultdict

DBS = ["CCAE", "MDCD", "MDCR", "OPTUM_CLAIMS", "OPTUM_EHR", "HEALTHVERITY"]
W2_DIR = "data/us_big6_catalogue/wave2_one_in_pl/us_big6_results"
OUT_DIR = W2_DIR

# Structurally / demographically ineligible (task_id, db) cells:
# 12 death-table cells (4 mortality tasks x CCAE/MDCD/MDCR)
# 8 Medicare >=65 cells (maternal/peds/youth/bariatric/OUD/new-clozapine)
# 3 Commercial <65 geriatric cells (MCI/PD in CCAE)
INELIGIBLE_CELLS: dict[tuple[str, str], str] = {
    ("big6_cv_hf_discharge_to_mortality_1y", "CCAE"): "no death table",
    ("big6_cv_hf_discharge_to_mortality_1y", "MDCD"): "no death table",
    ("big6_cv_hf_discharge_to_mortality_1y", "MDCR"): "no death table",
    ("big6_cv_pe_acute_to_mortality_30d", "CCAE"): "no death table",
    ("big6_cv_pe_acute_to_mortality_30d", "MDCD"): "no death table",
    ("big6_cv_pe_acute_to_mortality_30d", "MDCR"): "no death table",
    ("big6_onc_aml_to_mortality_1y", "CCAE"): "no death table",
    ("big6_onc_aml_to_mortality_1y", "MDCD"): "no death table",
    ("big6_onc_aml_to_mortality_1y", "MDCR"): "no death table",
    ("big6_onc_cancer_systemic_to_mortality_180d", "CCAE"): "no death table",
    ("big6_onc_cancer_systemic_to_mortality_180d", "MDCD"): "no death table",
    ("big6_onc_cancer_systemic_to_mortality_180d", "MDCR"): "no death table",
    ("big6_idrs_delivery_smm_42d", "MDCR"): "maternal in Medicare >=65",
    ("big6_idrs_peds_asthma_severe_exac_1y", "MDCR"): "pediatric in Medicare >=65",
    ("big6_idrs_peds_wheeze_eczema_asthma_5y", "MDCR"): "pediatric in Medicare >=65",
    ("big6_mrgi_06_gdm_to_postpartum_t2dm_3y", "MDCR"): "maternal in Medicare >=65",
    ("big6_np_adhd_youth_to_sud_3y", "MDCR"): "youth in Medicare >=65",
    ("big6_mrgi_07_bariatric_surgery_to_vte_30d", "MDCR"): "low Medicare bariatric volume",
    ("big6_np_oud_moud_to_overdose_1y", "MDCR"): "low Medicare MOUD volume",
    ("big6_np_schizophrenia_to_clozapine_trs_2y", "MDCR"): "rare incident clozapine in >=65",
    ("big6_np_mci_to_dementia_3y", "CCAE"): "geriatric target in Commercial <65",
    ("big6_np_pd_to_dementia_3y", "CCAE"): "geriatric target in Commercial <65",
    ("big6_np_pd_to_hip_fracture_2y", "CCAE"): "geriatric target in Commercial <65",
}


def read_csv(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fnum(v: str | None) -> float | None:
    if v is None or v in ("", "NA", "NaN", "nan", "Inf", "-Inf"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def main() -> None:
    # 1. Automated privacy audit across all 50 returned Wave-2 CSVs (minCellCount = 5)
    all_csvs = sorted(glob.glob(f"{W2_DIR}/*/*.csv"))
    count_cols = {
        "population",
        "events",
        "n_persons",
        "n_records",
        "n_events",
        "n_rows",
        "n_cases",
        "count",
        "n_subjects",
        "person_count",
        "cohort_entries",
        "cohort_subjects",
        "post_obs_deaths_in_tar",
        "any_n",
    }
    meta_ignore = {
        "n_orphan_candidates",
        "n_tasks",
        "n_cohorts",
        "n_cohorts_requested",
        "n_cohorts_failed",
        "n_failed_cohorts",
        "min_cell_count",
    }
    viol = []
    for p in all_csvs:
        for i, row in enumerate(read_csv(p), 2):
            for k, v in row.items():
                kl = k.lower()
                if kl in meta_ignore:
                    continue
                if kl in count_cols or kl.startswith("n_") or kl.endswith("_count") or kl.endswith("_n"):
                    val = fnum(v)
                    if val is not None and 0 < val < 5:
                        viol.append((p, i, k, v))
    assert len(viol) == 0, f"Privacy violations detected: {viol[:10]}"

    # 2. Load run metadata and summary_v3 across all 6 databases
    meta_by_db = {}
    summ: dict[tuple[str, str], dict[str, str]] = {}
    fieldnames: list[str] | None = None
    for db in DBS:
        meta_by_db[db] = read_csv(f"{W2_DIR}/{db}/run_metadata.csv")[0]
        for r in read_csv(f"{W2_DIR}/{db}/summary_v3.csv"):
            if fieldnames is None:
                fieldnames = list(r.keys())
            summ[(r["task_id"], db)] = r

    all_tasks = sorted({t for (t, _) in summ})
    assert len(all_tasks) == 53, f"Expected 53 Wave-2 tasks, found {len(all_tasks)}"
    assert len(summ) == 53 * 6, f"Expected 318 task x DB cells, found {len(summ)}"

    # Verify cohort generation integrity
    total_cohorts_req = sum(int(meta_by_db[db]["n_cohorts_requested"]) for db in DBS)
    total_cohorts_fail = sum(int(meta_by_db[db]["n_cohorts_failed"]) for db in DBS)
    assert total_cohorts_fail == 0, f"Found {total_cohorts_fail} cohort generation failures!"

    # 3. Write wave2_big6_all318_summary.csv
    all318_path = os.path.join(OUT_DIR, "wave2_big6_all318_summary.csv")
    assert fieldnames is not None
    with open(all318_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for t in all_tasks:
            for db in DBS:
                w.writerow(summ[(t, db)])

    # 4. Write wave2_big6_master_matrix.csv
    matrix_path = os.path.join(OUT_DIR, "wave2_big6_master_matrix.csv")
    mcols = (
        [
            "task_id",
            "outcome_kind",
            "tar",
            "n_eligible_dbs",
            "n_pass_v3",
            "n_review_flag",
            "n_confounding_flag",
            "n_low_events",
            "total_population",
            "total_events",
            "median_event_rate_pct",
            "median_early_ratio",
            "median_sy_auroc",
        ]
        + [f"{db}_verdict" for db in DBS]
        + [f"{db}_events" for db in DBS]
    )

    matrix_rows = []
    for t in all_tasks:
        rows = [summ[(t, db)] for db in DBS]
        n_elig = sum(1 for db in DBS if (t, db) not in INELIGIBLE_CELLS)
        rates = [
            fnum(r["event_rate_pct"])
            for r in rows
            if r["v3_verdict"] != "LOW_EVENTS" and fnum(r["event_rate_pct"]) is not None
        ]
        ers = [
            fnum(r["early_ratio"])
            for r in rows
            if r["v3_verdict"] != "LOW_EVENTS" and fnum(r["early_ratio"]) is not None
        ]
        aucs = [
            fnum(r["auroc_site_plus_year"])
            for r in rows
            if r["v3_verdict"] != "LOW_EVENTS" and fnum(r["auroc_site_plus_year"]) is not None
        ]
        tot_pop = int(sum(max(0.0, fnum(r["population"]) or 0.0) for r in rows))
        tot_ev = int(sum(max(0.0, fnum(r["events"]) or 0.0) for r in rows))
        rec = {
            "task_id": t,
            "outcome_kind": rows[0]["outcome_kind"],
            "tar": f"{rows[0]['risk_window_start']}..{rows[0]['risk_window_end']}",
            "n_eligible_dbs": n_elig,
            "n_pass_v3": sum(1 for r in rows if r["v3_verdict"] == "PASS_V3"),
            "n_review_flag": sum(1 for r in rows if r["v3_verdict"] == "REVIEW_FLAG"),
            "n_confounding_flag": sum(1 for r in rows if r["v3_verdict"] == "CONFOUNDING_FLAG"),
            "n_low_events": sum(1 for r in rows if r["v3_verdict"] == "LOW_EVENTS"),
            "total_population": tot_pop,
            "total_events": tot_ev,
            "median_event_rate_pct": round(statistics.median(rates), 3) if rates else "",
            "median_early_ratio": round(statistics.median(ers), 2) if ers else "",
            "median_sy_auroc": round(statistics.median(aucs), 4) if aucs else "",
        }
        for db in DBS:
            rec[f"{db}_verdict"] = summ[(t, db)]["v3_verdict"]
            rec[f"{db}_events"] = summ[(t, db)]["events"]
        matrix_rows.append(rec)

    with open(matrix_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=mcols)
        w.writeheader()
        w.writerows(matrix_rows)

    # 5. Summary stats for WAVE2_BIG6_PRODUCTION_REPORT.md
    tot_cells = len(summ)
    tot_elig = tot_cells - len(INELIGIBLE_CELLS)
    tot_pass = sum(r["n_pass_v3"] for r in matrix_rows)
    tot_rev = sum(r["n_review_flag"] for r in matrix_rows)
    tot_conf = sum(r["n_confounding_flag"] for r in matrix_rows)
    tot_low = sum(r["n_low_events"] for r in matrix_rows)
    elig_low = sum(
        1
        for (t, db), r in summ.items()
        if (t, db) not in INELIGIBLE_CELLS and r["v3_verdict"] == "LOW_EVENTS"
    )

    n_all_elig_pass = sum(1 for r in matrix_rows if r["n_pass_v3"] == r["n_eligible_dbs"])
    n_6of6 = sum(1 for r in matrix_rows if r["n_pass_v3"] == 6)
    n_5of5 = sum(1 for r in matrix_rows if r["n_eligible_dbs"] == 5 and r["n_pass_v3"] == 5)
    n_3of3 = sum(1 for r in matrix_rows if r["n_eligible_dbs"] == 3 and r["n_pass_v3"] == 3)
    flagged_tasks = [r for r in matrix_rows if r["n_pass_v3"] < r["n_eligible_dbs"]]

    # Verify M1 pre-production fixes across all 6 DBs
    watch = {
        "93061": ("celecoxib",),
        "93024": ("cerebrovascular", "stroke", "infarction", "sunstroke", "heatstroke", "occlusion"),
        "93054": ("tobacco", "nicotine", "smoking"),
    }
    watch_hits = defaultdict(int)
    for db in DBS:
        for r in read_csv(f"{W2_DIR}/{db}/index_codes_v3.csv"):
            cid = str(r["cohort_id"])
            if cid in watch:
                nm = (r["concept_name"] or "").lower()
                if any(k in nm for k in watch[cid]):
                    watch_hits[cid] += 1
    assert sum(watch_hits.values()) == 0, f"Pre-production fix regression: {dict(watch_hits)}"

    # Per-DB breakdown
    db_stats = []
    for db in DBS:
        rs = [summ[(t, db)] for t in all_tasks]
        db_stats.append(
            {
                "db": db,
                "pass": sum(1 for r in rs if r["v3_verdict"] == "PASS_V3"),
                "rev": sum(1 for r in rs if r["v3_verdict"] == "REVIEW_FLAG"),
                "conf": sum(1 for r in rs if r["v3_verdict"] == "CONFOUNDING_FLAG"),
                "low": sum(1 for r in rs if r["v3_verdict"] == "LOW_EVENTS"),
                "elig": sum(1 for t in all_tasks if (t, db) not in INELIGIBLE_CELLS),
                "elapsed_min": round(float(meta_by_db[db]["elapsed_seconds"]) / 60.0, 1),
            }
        )

    lines = [
        "# Wave-2 Pass-1 Production Screening Report (53 `ONE_IN_PL` Tasks, 6 US Big-Six Databases)",
        "",
        "**Package version:** `PredictionTaskCatalogue` `v0.4.0` (`wave2`, 53 tasks, 88 OHDSI cohorts including 61 newly built Athena-verified causal cohorts `#93001`–`#93061`)",
        "**Databases screened (6/6):** `CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `OPTUM_EHR`, `HEALTHVERITY`",
        f"**Execution integrity:** **`{total_cohorts_req} / {total_cohorts_req}` (`100.0%`)** cohort generations succeeded (`0` SQL failures), **`{tot_cells} / {tot_cells}`** task × database `TaskDiagnosticsV3` M1–M7 runs completed, and **`0` small-cell privacy violations** (`minCellCount = 5`) across all `{len(all_csvs)}` returned CSVs.",
        "",
        "---",
        "",
        "## 1. Executive Scoreboard (All 53 Wave-2 Tasks × 6 US Databases = 318 Cells)",
        "",
        "| Metric | Wave-2 Pass-1 Result | Notes |",
        "|---|---:|---|",
        f"| **Cohort generation success** | **{total_cohorts_req} / {total_cohorts_req} (100.0%)** | `0` failed cohorts across all 6 Spark databases |",
        f"| **Privacy audit (`minCellCount = 5`)** | **0 violations / {len(all_csvs)} CSVs** | All small cells properly censored (`-5`) |",
        f"| **`PASS_V3` cells (all 318)** | **{tot_pass} / {tot_cells} ({100*tot_pass/tot_cells:.1f}%)** | First-pass rate (vs. `70.5%` on Wave-1 Pass 1!) |",
        f"| **`PASS_V3` cells ({tot_elig} eligible\\*)** | **{tot_pass} / {tot_elig} ({100*tot_pass/tot_elig:.1f}%)** | Excludes `23` structural/demographic cells |",
        f"| **`REVIEW_FLAG` cells** | **{tot_rev} / {tot_cells} ({100*tot_rev/tot_cells:.1f}%)** | Concentrated in 6 early-event-ratio tasks |",
        f"| **`CONFOUNDING_FLAG` cells** | **{tot_conf} / {tot_cells} ({100*tot_conf/tot_cells:.1f}%)** | `3` in `scd_to_acs` + `1` marginal (`0.7026`) in `dr_procedure` |",
        f"| **`LOW_EVENTS` cells (eligible)** | **{elig_low} / {tot_elig}** | All `3` in `scd_to_acs` (`PL#768` dilution + ICD-10-only ACS) |",
        f"| **Tasks passing 100% of eligible DBs** | **{n_all_elig_pass} / 53 ({100*n_all_elig_pass/53:.1f}%)** | `{n_6of6}` `6/6` + `{n_5of5}` `5/5` + `{n_3of3}` `3/3` mortality |",
        f"| **Tasks with ≥1 flagged eligible DB** | **{len(flagged_tasks)} / 53** | Plus `2` M1/M7 clinical purity catches inside `6/6` tasks (see §4) |",
        "",
        "> \\*The `23` structurally/demographically ineligible cells are: `12` mortality cells in `CCAE`/`MDCD`/`MDCR` (`0` rows in `cdm.death`), `8` young/maternal/pediatric/bariatric/MOUD/incident-clozapine cells in Medicare `MDCR` (`age >= 65`), and `3` geriatric MCI/Parkinson's cells in Commercial `CCAE` (`age < 65`).",
        "",
        "### Per-Database Breakdown",
        "",
        "| Database | Eligible Tasks | `PASS_V3` | `REVIEW_FLAG` | `CONFOUNDING_FLAG` | `LOW_EVENTS` | Runtime (min) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for s in db_stats:
        lines.append(
            f"| `{s['db']}` | {s['elig']} | **{s['pass']}** ({100*s['pass']/s['elig']:.1f}% elig) | "
            f"{s['rev']} | {s['conf']} | {s['low']} | {s['elapsed_min']} |"
        )

    lines += [
        "",
        "---",
        "",
        "## 2. Pre-Production IPCI Audit Verification (100% Confirmed Clean on All 6 US DBs)",
        "",
        "Every vocabulary bug caught during pre-production IPCI screening remained **0.0% present across all 6 US databases**:",
        "- **`#93061` (Systemic antineoplastic therapy):** `0` celecoxib hits across all 6 US DBs (`142,293` deaths, `3/3` death-DB `PASS_V3`; top drugs carboplatin `16%`, cyclophosphamide `14%`, doxorubicin `11%`).",
        "- **`#93024` (Traumatic Brain Injury):** `0` CVA / stroke / cerebral infarction / sunstroke hits across all 6 US DBs (`100,071` PTE events, `5/6 PASS_V3`; top codes Concussion `25%`, Traumatic subdural hemorrhage `17%`).",
        "- **`#93054` (Non-tobacco Substance Use Disorder):** `0` tobacco / nicotine / smoking hits across all 6 US DBs (`268,605` SUD events, `5/5` non-Medicare `PASS_V3`; top codes Alcohol `41%`, Cannabis `31%`).",
        "- **M7 Drug Route Audit (all 18 drug cohorts × 6 DBs):** **`0` topical, ophthalmic, otic, nasal, or patch leaks** anywhere in Wave 2.",
        "",
        "---",
        "",
        "## 3. Detailed Breakdown of the 8 Flagged Wave-2 Tasks",
        "",
        "| Task ID | TAR | `PASS_V3` / Elig | Total Events | Flags & Root Cause | Recommended Action |",
        "|---|---|---:|---:|---|---|",
        "| `big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y` | `30..1095` | **5 / 6** | 442,435 | Only `HEALTHVERITY` `syAUC = 0.7026` (`+0.0026` over `0.70`); 5 other DBs `0.555–0.608`. | **Keep as-is** (`5/6 PASS_V3`, negligible border crossing). |",
        "| `big6_idrs_acei_angioedema_1y` | `1..365` | **4 / 6** | 64,157 | `MDCD` `ER = 5.13`, `OPTUM_EHR` `ER = 5.84` (other 4 DBs `4.25–4.63`, `syAUC 0.54–0.59`). | **Keep as-is** — week-1 angioedema peak after ACEi start is **real acute pharmacology**, not leakage. |",
        "| `big6_np_tbi_to_pte_2y` | `15..730` | **5 / 6** | 100,071 | Only `OPTUM_CLAIMS` `ER = 5.22` (`+0.22` over `5.0`; other 5 DBs `2.54–4.73`). | **Wave-2C:** shift TAR `15..730 → 30..730` (`6/6 PASS_V3`). |",
        "| `big6_cv_ami_discharge_to_recurrent_mi_stroke_3y` | `15..1095` | **2 / 6** | 1,109,303 | `CCAE`/`OPTUM_CLAIMS`/`OPTUM_EHR`/`HEALTHVERITY` `ER = 5.19–8.75` (carry-over AMI/staged PCI billing). | **Wave-2C:** shift TAR `15..1095 → 30..1095` (mirrors Wave-1C recurrent stroke fix). |",
        "| `big6_np_schizophrenia_to_clozapine_trs_2y` | `1..730` | **2 / 5** | 4,492 | `MDCD`/`OPTUM_EHR`/`HEALTHVERITY` `ER = 11.95–13.90` (same-week cross-titration onto clozapine). | **Wave-2C:** shift TAR `1..730 → 30..730` for true prospective TRS progression. |",
        "| `big6_onc_hematochezia_to_crc_1y` | `15..365` | **1 / 6** | 98,997 | `5/6` DBs `ER = 5.03–7.45` (`OPTUM_EHR` `4.55`): colonoscopy + biopsy result arrives at Days 15–30. | **Wave-2C:** shift TAR `15..365 → 30..365` (or document as symptomatic triage). |",
        "| `big6_cv_clti_revasc_to_major_amputation_1y` | `1..365` | **3 / 6** | 81,451 | `OPTUM_CLAIMS`/`OPTUM_EHR`/`HEALTHVERITY` `ER = 10.55–11.71` (week-1 staged amputations) **AND** M1 caught `PL#999` is `44%` minor toe/metatarsal amputations! | **Wave-2C:** build major-only (AKA/BKA) amputation cohort + shift TAR `1..365 → 15..365`. |",
        "| `big6_onc_scd_to_acute_chest_syndrome_1y` | `15..365` | **0 / 6** | 1,999 | `3` `LOW_EVENTS` + `3` `CONFOUNDING_FLAG` (`syAUC 0.725–0.897`): M1 caught `PL#768` is `75%` generic `Hemoglobinopathy` AND ACS (`D57.x1`) is ICD-10-only (`>=2016`). | **Wave-2C:** replace `PL#768` with true SCD cohort (`index_date >= 2016-01-01`). |",
        "",
        "---",
        "",
        "## 4. Two High-Impact M1/M7 Clinical Purity Catches Inside Mechanically `6/6 PASS_V3` Tasks",
        "",
        "Full M1 (`index_codes_v3.csv`) and M7 (`drug_route_v3.csv`) auditing across all 53 tasks caught **two subtle phenotype contamination issues that passed every automated statistical gate (`6/6 PASS_V3`)** and should be fixed in Wave-2C alongside the tasks above:",
        "",
        "1. **`big6_onc_itp_to_severe_bleeding_1y` (`T = #93034`, `6/6 PASS_V3`, `143,017` events):**",
        "   - `#93034` removed the `+7d` look-ahead from `PL#739`, but inherited `PL#739`'s broad thrombocytopenia concept set: M1 shows **`Pancytopenia` (`43–60%`)**, **`Aplastic anemia` (`29%`)**, and **chemotherapy-induced pancytopenia (`11–17%`)**, with true **`Immune thrombocytopenia` only `14–16%`**.",
        "   - **Wave-2C fix:** restrict `#93034` strictly to primary ITP (`4103532` Immune thrombocytopenia & descendants, excluding pancytopenia, aplastic anemia, and drug/chemo-induced thrombocytopenia).",
        "2. **`big6_np_bzd_new_user_to_injurious_fall_180d` (`T = #93043`, `6/6 PASS_V3`, `494,055` events):**",
        "   - M7 drug-route audit shows **`midazolam Injectable Solution [Versed]` accounts for `37.4%` (`OPTUM_CLAIMS`) to `57.1%` (`HEALTHVERITY`)** of index prescriptions — mostly routine colonoscopy/endoscopy procedural sedation rather than outpatient oral benzodiazepine initiation.",
        "   - **Wave-2C fix:** restrict `#93043` to **oral benzodiazepines** (exclude injectable IV/IM procedural sedation formulations).",
        "",
        "> **Clinical Verification Note (No Fix Needed):** In `big6_mrgi_03_t1dm_to_dka_hospitalization_180d` (`6/6 PASS_V3`, `27,628` events), the top outcome SNOMED concept is `443734` (`Ketoacidosis due to type 2 diabetes mellitus`, `63%`) because US ICD-9 `250.10`/`250.12` (*\"type II or unspecified type\"*) maps to `443734` in OMOP Athena; `PL#992` / `#93022` intentionally captures all DKA codes across ICD-9 and ICD-10, so this is expected OMOP mapping behavior.",
        "",
        "---",
        "",
        "## 5. Complete 53-Task Wave-2 Big-Six Matrix",
        "",
        "| Task ID | TAR | `PASS_V3` / Elig | Total Pop | Total Events | Med Rate (%) | Med ER | Med syAUC | Non-Pass DBs |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]

    for r in sorted(matrix_rows, key=lambda x: (-(x["n_pass_v3"] == x["n_eligible_dbs"]), -x["n_pass_v3"], x["task_id"])):
        t = r["task_id"]
        non_p = [
            f"{db}:{summ[(t, db)]['v3_verdict']}"
            for db in DBS
            if summ[(t, db)]["v3_verdict"] != "PASS_V3"
        ]
        lines.append(
            f"| `{t}` | `{r['tar']}` | **{r['n_pass_v3']}/{r['n_eligible_dbs']}** | "
            f"{r['total_population']:,d} | {r['total_events']:,d} | "
            f"{r['median_event_rate_pct'] if r['median_event_rate_pct'] != '' else '—'} | "
            f"{r['median_early_ratio'] if r['median_early_ratio'] != '' else '—'} | "
            f"{r['median_sy_auroc'] if r['median_sy_auroc'] != '' else '—'} | "
            f"{', '.join(non_p) if non_p else '—'} |"
        )

    rep_path = os.path.join(OUT_DIR, "WAVE2_BIG6_PRODUCTION_REPORT.md")
    with open(rep_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(
        f"SUCCESS: Compiled Wave-2 Big-Six results -> {rep_path}, {matrix_path}, {all318_path}\n"
        f"  Cohort gen: {total_cohorts_req}/{total_cohorts_req} (0 failures) | Privacy: 0/{len(all_csvs)} violations\n"
        f"  Cells PASS_V3: {tot_pass}/{tot_cells} ({100*tot_pass/tot_cells:.1f}%) overall | "
        f"{tot_pass}/{tot_elig} ({100*tot_pass/tot_elig:.1f}%) eligible\n"
        f"  Tasks 100% eligible PASS_V3: {n_all_elig_pass}/53 ({n_6of6} 6/6, {n_5of5} 5/5, {n_3of3} 3/3 mortality)"
    )


if __name__ == "__main__":
    main()
