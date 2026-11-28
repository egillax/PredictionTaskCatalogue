#!/usr/bin/env python3
"""
Compile Wave-1 (44 BOTH_IN_PL Big-Six tasks) audit deliverables combining:
  - Exhaustive Static Circe + Future-Window (+days and +Inf) + Athena Vocabulary audit
  - Live IPCI duckyS.duckdb TaskDiagnosticsV3 (M1-M7, minCellCount = 5)
  - Big-Six Catalogue metadata (us_big6_prediction_task_catalogue.json)
Outputs:
  - data/us_big6_catalogue/wave1_pl44/wave1_pl44_audit_v3.csv
  - data/us_big6_catalogue/wave1_pl44/WAVE1_PL44_AUDIT_REPORT.md
  - data/us_big6_catalogue/wave1_pl44/production_bundle/tasks_wave1a_verbatim_clean.csv
  - data/us_big6_catalogue/wave1_pl44/production_bundle/tasks_wave1_all44_reference.csv
"""
import csv, json, os, re, shutil, collections

BASE = "/home/egill/github/PredictionTaskCatalogue/data/us_big6_catalogue/wave1_pl44"
CAT_JSON = "/home/egill/github/PredictionTaskCatalogue/data/us_big6_catalogue/us_big6_prediction_task_catalogue.json"
STATIC_CSV = f"{BASE}/wave1_pl44_static_audit.csv"
IPCI_DIR = f"{BASE}/diagnostics_v3/taskDiagnosticsV3/ipci"
BUNDLE_DIR = f"{BASE}/production_bundle"
os.makedirs(BUNDLE_DIR, exist_ok=True)

# Exhaustive target look-ahead map verified from Circe JSON + compiled SQL (including +Inf and End.Days=None!)
TARGET_LOOKAHEAD = {
    36:   "+Inf (AdditionalCriteria requires 2nd HIV dx anytime after index)",
    54:   "+42d (InclusionRules requires febrile seizure confirmation within [0..+42d])",
    730:  "+Inf & +1d (InclusionRules[3] excludes Hereditary Pancreatitis with End.Days=None -> NO SQL date bound; Inc[1] +1d AP dx)",
    748:  "+60d (PrimaryCriteria CorrelatedCriteria peeks [-60..+60d])",
    813:  "+30d (InclusionRules allows CRC dx [-365..+30d] post-resection)",
    923:  "+Inf (AdditionalCriteria requires 2nd CKD dx/eGFR anytime after index)",
    930:  "+90d (AdditionalCriteria requires 2nd ESRD dx [+1..+90d] -> 90d immortal time)",
    957:  "+Inf (AdditionalCriteria requires 2nd T2DM dx/drug/HbA1c anytime after index)",
    1021: "+365d & +60d (PrimaryCriteria CorrelatedCriteria peeks up to +365d)",
    1433: "+301d (Pregnancy episode anchors on LMP/conception, NOT live birth date! 1,227 future windows)",
}

# Verified structural categories for every one of the 44 BOTH_IN_PL tasks
# Bucket:
#   WAVE1A_READY_VERBATIM_PL            = Causal t<=0 verbatim PL target + valid PL outcome (0 look-ahead, ready to run in US Big-6 NOW!)
#   WAVE1B_NEEDS_OUTCOME_VISIT_FILTER   = Target causal, Outcome PL lacks Inpatient/ED restriction (#931, #123, #1330, #1261)
#   WAVE1B_NEEDS_VISIT_OR_DISCHARGE_FIX = Target causal, but lacks discharge-alive (END_DATE) or outpatient-only visit filter
#   WAVE1B_NEEDS_TARGET_REBUILD         = Target PL has +30d..+Inf future look-ahead (10 PLs!), missing drug-start wrapper (4 PLs), or #805 Limit=First bug
def classify_task(t, st, ip):
    tid = t["task_id"]
    tcid = int(t["pl_target_id"])
    ocid = int(t["pl_outcome_id"])
    sflags = st.get("static_flags", "")
    issues = []
    fixes = []

    # 1. Target future look-ahead (hard blocker for verbatim use!)
    has_la = tcid in TARGET_LOOKAHEAD
    if has_la:
        issues.append(f"TARGET FUTURE LOOK-AHEAD in PL#{tcid}: {TARGET_LOOKAHEAD[tcid]}")
        if tcid == 1433:
            fixes.append("Replace PL#1433 with delivery-date-anchored live birth cohort (Condition/Procedure delivery + liveborn, age 12-55, NO future window)")
        elif tcid == 730:
            fixes.append("Fix PL#730 InclusionRules[3] End to Days=0,Coeff=-1 (<= day 0), remove +1d Inc[1], and anchor on discharge alive (END_DATE)")
        else:
            fixes.append(f"Strip future window from PL#{tcid} (require confirmation strictly <= day 0, or index on the confirming 2nd event)")

    # 2. PL#805 Limit=First self-recurrence bug
    if tcid == 805 and ocid == 805:
        issues.append("SELF-RECURRENCE BUG: PL#805 uses Limit=First (returns 0 recurrent SBO events when used as both T and O!)")
        fixes.append("Clone PL#805 for O with PrimaryCriteriaLimit=All, EndStrategy=StartDate+14, and Inpatient/ED visit restriction")

    # 3. Missing drug-start filter in verbatim PL target
    if "T:PL_MISSING_DRUG_START_CRITERION" in sflags and tcid not in (930,):
        issues.append(f"PL#{tcid} captures all diagnosed disease without the drug-initiation anchor specified in target_desc")
        fixes.append(f"Wrap PL#{tcid} with DrugExposure index (new users of target drug nested in PL#{tcid} diagnosis <= day 0, as in PL#1066)")

    # 4. Missing outpatient-only filter on outpatient CAP / UTI targets (would mix inpatient stays into 30d hospitalization!)
    outpt_only_targets = {"big6_idrs_cap_outpt_hosp_30d", "big6_idrs_uti_outpt_hosp_30d"}
    if tid in outpt_only_targets:
        issues.append(f"PL#{tcid} lacks outpatient-only visit filter (includes inpatient-diagnosed CAP/UTI -> contaminates 30d hospitalization outcome PL#23)")
        fixes.append(f"Add exclusion rule to PL#{tcid}: 0 Inpatient/ER-IP visits (9201/262) overlapping day 0 (or restrict PrimaryCriteria to Outpatient/ER 9202/9203)")

    # 5. Discharge vs admission anchor on acute inpatient survivor targets
    discharge_blockers = {
        "big6_idrs_sepsis_survivor_readmit_1y",
        "big6_np_psych_discharge_to_readmission_30d",
        "big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y",
        "big6_cv_post_stroke_no_af_to_incident_af_2y",
    }
    discharge_notes = {
        "big6_np_ischemic_stroke_to_recurrent_stroke_1y",
        "big6_np_ich_to_late_seizure_2y",
        "big6_surg_asbo_to_recurrent_sbo_2y",
    }
    if tid in discharge_blockers:
        extra = " (+1d inpatient admit lag in PL#75; TAR 1..730d captures index-stay telemetry AF)" if tid == "big6_cv_post_stroke_no_af_to_incident_af_2y" else ""
        issues.append(f"PL#{tcid} anchors on diagnosis/visit start rather than hospital discharge alive (visit_end_date){extra}")
        fixes.append(f"Add Circe DateAdjustment StartWith=END_DATE (discharge alive) to PL#{tcid} (or require >=14d blanking after visit end)")
    elif tid in discharge_notes:
        issues.append(f"PL#{tcid} anchors on admission date (mitigated by {t['tar_start_days']}d TAR blanking; verify index-stay tail in US V3)")

    # 6. Overnight-stay EndWindow >= +1d nuance on PL#865, #868, #875
    if tcid in (865, 868, 875):
        if tid == "big6_surg_cardiac_to_mortality_30d":
            issues.append("PL#875 requires overnight inpatient stay (EndWindow >= +1d), excluding day-0 intraoperative deaths (use TAR 1..30d verbatim, or strip EW>=+1d for 0..30d)")
            fixes.append("Packaged with riskWindowStart=1 (1..30d overnight-survivor mortality) for causal exactness; strip EW>=+1d if day-0 operative deaths required")
        else:
            issues.append(f"PL#{tcid} requires overnight inpatient stay (EndWindow >= +1d, excluding ambulatory/day-0 discharges; clean for TAR 1..30d)")

    # 7. Outcome missing hospital/ED restriction when outcome_desc requires hospital/ED care
    missing_hosp_outcomes = {996, 931, 123, 1330, 1261, 267}
    if ocid in missing_hosp_outcomes and "O:MISSING_HOSPITAL_ED_RESTRICTION" in sflags:
        obs_note = " (and PL#931 is Observation-only)" if ocid == 931 else ""
        obs_fix = " and add Condition fall codes" if ocid == 931 else ""
        issues.append(f"Outcome PL#{ocid} lacks mandatory Inpatient/ED visit restriction{obs_note}")
        fixes.append(f"Add Inpatient/ED VisitOccurrence restriction (9201/262/9203) to PL#{ocid}{obs_fix}")

    # 8. Measurement/Observation domain in target (claims heterogeneity risk)
    if tcid in (36, 72, 333):
        issues.append(f"PL#{tcid} includes Measurement/Observation paths (works in EHR+claims via Condition OR-path; verify claims-only share in US V3)")

    # 9. Minor vocab hygiene (non-standard / invalid / missing descendants)
    hygiene = [f for f in sflags.split("; ") if any(k in f for k in ("invalid/missing", "non-standard", "missing-descendants", "missing-EndStrategy"))]
    if hygiene:
        issues.append("Vocab/Circe hygiene: " + ", ".join(hygiene))
        fixes.append("Optionally refresh deprecated/non-standard concepts and missing descendants against live Athena vocab (Capr/Phenelope)")

    # 10. Live IPCI V3 findings (note: IPCI is Dutch GP EHR, so inpatient/CPT tasks naturally have low/0 IPCI counts)
    ip_ev = int(float(ip.get("events", 0) or 0)) if ip else 0
    ip_fl = ip.get("v3_flags", "") if ip else ""
    if ip_ev >= 100 and "early-events-spike" in ip_fl:
        issues.append(f"IPCI V3 early-events-spike (d1-7={ip.get('early_d1_7_pct')}%, ratio={ip.get('early_ratio')}x)")
        fixes.append("Evaluate 14-30d TAR blanking sensitivity in US claims V3 to separate diagnostic workup from prospective risk")
    if ip_ev >= 100 and "site-year-auroc>=0.70" in ip_fl:
        site_why = "expected for IPCI GP inpatient linkage" if ocid in (23, 938) else "IPCI GP practice coding heterogeneity"
        issues.append(f"IPCI V3 site-year confounding (syAUC={ip.get('auroc_site_plus_year')}, 0site={ip.get('pct_zero_event_sites')}%, {site_why}; verify in US claims)")

    # Empirical live IPCI M1/M3/M4 catches from index_codes_v3.csv & summary_v3.csv
    if tcid == 72:
        issues.insert(0, "LIVE IPCI M1 CONTAMINATION: PL#72 (Influenza) contains 15.6% SARS-CoV-2/COVID-19 rapid antigen & PCR LOINC tests (757685, 706163)!")
        fixes.insert(0, "Exclude SARS-CoV-2/COVID-19 LOINC concepts from PL#72 + add Inpatient/ED filter to PL#1261")
    if ocid == 1330:
        issues.insert(0, "LIVE IPCI M1 CONTAMINATION: PL#1330 (Acute Overdose) is 100% Alcohol intoxication (4104431) in IPCI!")
        fixes.insert(0, "Exclude alcohol intoxication from PL#1330 to isolate drug/stimulant overdose + add ED/Inpatient filter")
    if ocid == 254:
        issues.append("LIVE IPCI M4 BACK-DATING BUG: PL#254 (DRE) indexes on 1st ASM start + +Inf look-ahead -> 11.34x day 1-7 spike (49% Levetiracetam)!")
        fixes.append("Index DRE outcome on 3rd-line ASM initiation date (NOT 1st ASM start) so outcome date reflects actual treatment failure")
    if tcid == 748:
        issues.append("LIVE IPCI M1 MIX: PL#748 (Psoriatic arthritis) indexes 39% Rheumatoid arthritis + 34% Ankylosing spondylitis alongside 59% PsA")
    if tcid == 1350:
        issues.append("LIVE IPCI M1 BROADNESS: PL#1350 (Primary Psychiatric) indexes 20% panic/stress, 17% exhaustion, 10% ADHD, 4% dementia, 2% Alzheimer's")
    if tcid == 990:
        issues.insert(0, "PL#990 is all-age/all-bone fracture (IPCI mean_age=44.7, early_ratio=0.69x); clean all-fx recurrence, restrict age>=50 + MOF sites for osteoporosis")
    if tcid == 74:
        issues.append("LIVE IPCI M1 SCOPE NOTE: PL#74 captures 63% intracerebral hemorrhage + 37% subarachnoid hemorrhage (hemorrhagic stroke broadly)")
    if tid == "big6_cv_post_stroke_no_af_to_incident_af_2y":
        issues.append("LIVE IPCI M4 CONFIRMED: 28.6% of AF events occur on days 1-7 (early_ratio=22.66x), confirming index-stay inpatient telemetry AF bleed!")

    # Determine final Wave-1 readiness bucket
    if has_la or (tcid == 805 and ocid == 805) or ("T:PL_MISSING_DRUG_START_CRITERION" in sflags and tcid != 930) or tcid == 72:
        bucket = "WAVE1B_NEEDS_TARGET_REBUILD"
    elif tid in discharge_blockers or tid in outpt_only_targets:
        bucket = "WAVE1B_NEEDS_VISIT_OR_DISCHARGE_FIX"
    elif ocid in missing_hosp_outcomes and "O:MISSING_HOSPITAL_ED_RESTRICTION" in sflags:
        bucket = "WAVE1B_NEEDS_OUTCOME_VISIT_FILTER"
    else:
        bucket = "WAVE1A_READY_VERBATIM_PL"
        if not fixes:
            fixes.append("Ready verbatim for US Big-6 V3 production screening!")

    return bucket, "; ".join(issues) if issues else "Clean causal PL target & outcome (0 structural stoppers)", "; ".join(fixes)

def main():
    cat = {t["task_id"]: t for t in json.load(open(CAT_JSON))}
    static_rows = list(csv.DictReader(open(STATIC_CSV)))
    ipci_sum = {}
    if os.path.exists(f"{IPCI_DIR}/summary_v3.csv"):
        ipci_sum = {r["task_id"]: r for r in csv.DictReader(open(f"{IPCI_DIR}/summary_v3.csv"))}
    print(f"Loaded {len(static_rows)} static rows, {len(ipci_sum)} live IPCI V3 rows.")

    out_rows = []
    w1a_tasks = []
    all44_ref = []

    for st in static_rows:
        tid = st["task_id"]
        t = cat[tid]
        ip = ipci_sum.get(tid, {})
        bucket, issues, fixes = classify_task(t, st, ip)
        row = {
            "task_id": tid,
            "wave1_bucket": bucket,
            "big6_tier": t["big6_tier"],
            "domain": t["domain"],
            "evidence_grade": t["evidence_grade"],
            "named_score_or_study": t["named_score_or_study"],
            "primary_pmid": t["primary_pmid"],
            "pl_target_id": t["pl_target_id"],
            "pl_target_name": st["pl_target_name"],
            "pl_outcome_id": t["pl_outcome_id"],
            "pl_outcome_name": st["pl_outcome_name"],
            "tar_start_days": t["tar_start_days"],
            "tar_end_days": t["tar_end_days"],
            "outcome_kind": t["outcome_kind"],
            "remove_prior_outcome": t["remove_prior_outcome"],
            "static_severity": st["static_severity"],
            "target_lookahead": TARGET_LOOKAHEAD.get(int(t["pl_target_id"]), "NONE"),
            "ipci_pop": ip.get("population", ""),
            "ipci_events": ip.get("events", ""),
            "ipci_v3_verdict": ip.get("v3_verdict", ""),
            "ipci_early_d1_7_pct": ip.get("early_d1_7_pct", ""),
            "ipci_early_ratio": ip.get("early_ratio", ""),
            "ipci_sy_auc": ip.get("auroc_site_plus_year", ""),
            "ipci_zero_site_pct": ip.get("pct_zero_event_sites", ""),
            "ipci_top_target": ip.get("top_target_code", ""),
            "ipci_top_outcome": ip.get("top_outcome_code", ""),
            "ipci_v3_flags": ip.get("v3_flags", ""),
            "audit_issues": issues,
            "recommended_fixes": fixes,
        }
        out_rows.append(row)

        rws = int(t["tar_start_days"])
        if tid == "big6_surg_cardiac_to_mortality_30d" and rws == 0:
            rws = 1  # PL#875 requires EndWindow >= +1d (overnight stay), so TAR 1..30d avoids day-0 immortal time verbatim
        t_screen = {
            "taskId": tid,
            "group": t["domain"],
            "big6Tier": t["big6_tier"],
            "wave1Bucket": bucket,
            "targetId": int(t["pl_target_id"]),
            "outcomeId": int(t["pl_outcome_id"]),
            "riskWindowStart": rws,
            "riskWindowEnd": int(t["tar_end_days"]),
            "outcomeKind": t["outcome_kind"],
            "removePriorOutcome": "TRUE" if t["remove_prior_outcome"] else "FALSE",
            "targetDesc": t["target_desc"],
            "outcomeDesc": t["outcome_desc"],
        }
        all44_ref.append(t_screen)
        if bucket == "WAVE1A_READY_VERBATIM_PL":
            w1a_tasks.append(t_screen)

    bucket_ord = {
        "WAVE1A_READY_VERBATIM_PL": 1,
        "WAVE1B_NEEDS_OUTCOME_VISIT_FILTER": 2,
        "WAVE1B_NEEDS_VISIT_OR_DISCHARGE_FIX": 3,
        "WAVE1B_NEEDS_TARGET_REBUILD": 4,
    }
    out_rows.sort(key=lambda r: (bucket_ord[r["wave1_bucket"]], r["big6_tier"], r["domain"], r["task_id"]))

    # Write main audit CSV
    out_csv = f"{BASE}/wave1_pl44_audit_v3.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    # Write production bundle CSVs + copy TaskDiagnosticsV3_SAR.R into production_bundle
    for fn, arr in [("tasks_wave1a_verbatim_clean.csv", w1a_tasks), ("tasks_wave1_all44_reference.csv", all44_ref)]:
        p = f"{BUNDLE_DIR}/{fn}"
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(arr[0].keys()))
            w.writeheader()
            w.writerows(arr)
    shutil.copy2("/home/egill/github/PredictionTaskCatalogue/src/sar_audit/TaskDiagnosticsV3_SAR.R", f"{BUNDLE_DIR}/TaskDiagnosticsV3_SAR.R")

    # Summary stats
    by_b = collections.Counter(r["wave1_bucket"] for r in out_rows)
    ipci_pass = [r for r in out_rows if r["ipci_v3_verdict"] == "PASS_V3"]
    ipci_ge100 = [r for r in out_rows if float(r["ipci_events"] or 0) >= 100]
    print("Wave-1 buckets:", dict(by_b))
    print(f"IPCI live V3 >=100 events: {len(ipci_ge100)} tasks | PASS_V3: {len(ipci_pass)}")

    def fn_num(v):
        if v in ("", None, "NA"): return "-"
        n = int(float(v))
        return f"<{abs(n)}" if n < 0 else f"{n:,}"

    md = []
    md.append("# Wave-1 Big-Six Catalogue (`44 BOTH_IN_PL` Tasks) — Static + Live IPCI V3 Audit & Production Screening Bundle")
    md.append("")
    md.append("**Date:** 2026-11-28  ")
    md.append("**Scope:** All **44 `BOTH_IN_PL` tasks** (`57` unique PhenotypeLibrary `v3.37.0` cohorts; `38` `6/6` Claims-Universal, `3` `5/6`, `3` `3/6` DOD-mortality) from [us_big6_prediction_task_catalogue.csv](file:///home/egill/github/PredictionTaskCatalogue/data/us_big6_catalogue/us_big6_prediction_task_catalogue.csv).")
    md.append("**Checks Executed:**")
    md.append("1. **CirceR compilation:** `57 / 57` verbatim PhenotypeLibrary cohorts compiled (`0` compile errors).")
    md.append("2. **Exhaustive Static Circe + Future-Window (`+days` & `+Inf`) + Athena Vocabulary & Drug-Route Audit** across all `57` cohorts.")
    md.append("3. **Live `TaskDiagnosticsV3` (M1–M7, aggregate-only `minCellCount = 5`) on IPCI (`duckyS.duckdb`)** via [TaskDiagnosticsV3_SAR.R](file:///home/egill/github/PredictionTaskCatalogue/src/sar_audit/TaskDiagnosticsV3_SAR.R). *(Note: `mi-arran` was unreachable on the current network; [run_wave1_v3_mimic.py](file:///home/egill/github/PredictionTaskCatalogue/src/us_big6_catalogue/run_wave1_v3_mimic.py) is ready to run on MIMIC-IV once VPN is connected.)*")
    md.append("")
    md.append("## 1. Executive Triage — Why Auditing Verbatim PhenotypeLibrary Cohorts Matters")
    md.append("")
    md.append("| Readiness Bucket | Tasks | Meaning & Action |")
    md.append("|---|---:|---|")
    md.append(f"| **`WAVE1A_READY_VERBATIM_PL`** | **{by_b['WAVE1A_READY_VERBATIM_PL']}** | **Strictly causal `t <= 0` PL Target + valid PL Outcome (0 look-ahead, 0 missing visit/drug/discharge anchor).** Packaged in `production_bundle/` and ready to screen on the Big Six US DBs immediately! |")
    md.append(f"| **`WAVE1B_NEEDS_OUTCOME_VISIT_FILTER`** | **{by_b['WAVE1B_NEEDS_OUTCOME_VISIT_FILTER']}** | Target is causal, but verbatim Outcome PL lacks Inpatient/ED visit restriction (`PL#931`, `#123`, `#1330`, `#1261`). Simple 1-rule surgical fix. |")
    md.append(f"| **`WAVE1B_NEEDS_VISIT_OR_DISCHARGE_FIX`** | **{by_b['WAVE1B_NEEDS_VISIT_OR_DISCHARGE_FIX']}** | Acute hospital survivor or outpatient-triage Target PL needs `DateAdjustment(StartWith='END_DATE')` discharge-alive anchor (`PL#411`, `#1350`, `#362`, `#75` post-stroke AF) OR outpatient-only filter excluding concurrent inpatient stays (`PL#1261` CAP, `#1301` UTI). |")
    md.append(f"| **`WAVE1B_NEEDS_TARGET_REBUILD`** | **{by_b['WAVE1B_NEEDS_TARGET_REBUILD']}** | **DO NOT USE VERBATIM:** Target PL has **`+30d` to `+Inf` future look-ahead leakage** (**10 PL cohorts**, including CirceR `End.Days=None` unbounded rules!), missing drug-start wrapper (4 PL cohorts), or `PL#805` `Limit=First` self-recurrence (`0` events). |")
    md.append(f"| **Total** | **{len(out_rows)}** | **IPCI live V3 (`>= 100` ev): {len(ipci_ge100)} tasks (`{len(ipci_pass)}` `PASS_V3`)** |")
    md.append("")
    md.append("> [!WARNING]")
    md.append("> **Critical Scientific Finding — 10 Verbatim PhenotypeLibrary Target Cohorts Contain Future Look-Ahead Leakage (`+30d` to `+Inf`):**  ")
    md.append("> PhenotypeLibrary cohorts are often designed for retrospective descriptive epidemiology (confirming or excluding diagnoses *after* index date). Used verbatim as `t = 0` prediction **Targets**, they leak future outcomes and induce immortal-time bias (note `PL#730` uses Circe JSON `End: {Coeff:-1}` with `Days=null`, which CirceR compiles with **no SQL upper date bound**):")
    for cid, desc in sorted(TARGET_LOOKAHEAD.items()):
        md.append(f"> - **`PL#{cid}`**: `{desc}`")
    md.append("")
    md.append("> [!IMPORTANT]")
    md.append("> **Live IPCI `TaskDiagnosticsV3` Empirical Catches (Static Audit Alone Would Have Missed Several of These!):**")
    md.append("> - **`PL#72` (Influenza):** `15.6%` of index events in IPCI (`3,891` persons) are **SARS-CoV-2 / COVID-19 rapid antigen & PCR LOINC tests (`757685`, `706163`)**!")
    md.append("> - **`PL#1330` (Acute Overdose):** `100%` of events in IPCI are **Alcohol intoxication (`4104431`)**, with `<5` ED/Inpatient visits.")
    md.append("> - **`PL#254` (Drug-Resistant Epilepsy Outcome):** Back-dates outcome to 1st ASM start (`49% Levetiracetam`, `early_ratio = 11.34x`, `16.1%` in days 1–7) because of `+Inf` look-ahead from first prescription.")
    md.append("> - **`PL#75 -> PL#405` (Post-Stroke AF, TAR `1..730d`):** Empirically confirms inpatient telemetry bleed (`28.6%` of all 2-year AF events occur in days 1–7, `early_ratio = 22.66x`).")
    md.append("> - **`PL#805 -> PL#805` (Recurrent SBO):** Empirically confirms `Limit=First` self-recurrence bug (`pop = 3,910`, `events = 0`).")
    md.append("> - **`PL#748` (Psoriatic arthritis):** Mixes `39%` Rheumatoid arthritis + `34%` Ankylosing spondylitis alongside `59%` PsA; **`PL#1350`** mixes `20%` panic/stress, `17%` exhaustion, `10%` ADHD, `4%` dementia, `2%` Alzheimer's.")
    md.append("> - **Wave-1A Core Validated Clean on IPCI:** `PL#405` (`94.5%` AF / `5.8%` flutter), `PL#1031` (`34%` AMI / `32%` angina), `PL#770` (`100%` HTN), `PL#571` (`87%` Schizophrenia + subtypes), `PL#858` (`100%` RA), `PL#1066` (**100% injectable/IV TNFa biologics** — adalimumab/etanercept/golimumab/certolizumab/infliximab, zero route contamination), `PL#249` (`100%` cerebral infarction), `PL#1007` (`100%` epilepsy), `PL#990` (all-age bone fracture recurrence, `pop = 173,569`, `ev = 20,170`, `early_ratio = 0.69x`; note `mean_age = 44.7` includes fingers/toes unless restricted to age `>= 50` MOF sites).")
    md.append("")
    md.append("## 2. Wave-1A — Ready Verbatim for Immediate US Big-Six Production Screening (" + str(by_b["WAVE1A_READY_VERBATIM_PL"]) + " Tasks)")
    md.append("")
    md.append("Packaged in [production_bundle/](file:///home/egill/github/PredictionTaskCatalogue/data/us_big6_catalogue/wave1_pl44/production_bundle) (`tasks_wave1a_verbatim_clean.csv` + `cohorts_wave1a_verbatim_clean.rds` + `run_wave1a_big6_screening.R` + `TaskDiagnosticsV3_SAR.R`):")
    md.append("")
    md.append("| Task ID | Tier | Domain | TAR (rmP) | PL T → O | IPCI Pop/Ev (V3) | Static / Live Notes |")
    md.append("|---|---|---|---|---|---|---|")
    for r in [x for x in out_rows if x["wave1_bucket"] == "WAVE1A_READY_VERBATIM_PL"]:
        ip_s = f"{fn_num(r['ipci_pop'])}/{fn_num(r['ipci_events'])} ({r['ipci_v3_verdict'][:4]})" if r["ipci_v3_verdict"] else "-"
        rmp = "T" if r["remove_prior_outcome"] else "F"
        rws_disp = "1*" if r["task_id"] == "big6_surg_cardiac_to_mortality_30d" else str(r["tar_start_days"])
        note_clean = r["audit_issues"].split(";")[0]
        md.append(f"| `{r['task_id']}` | `{r['big6_tier'][:3]}` | `{r['domain']}` | {rws_disp}..{r['tar_end_days']}d ({rmp}) | `#{r['pl_target_id']}`→`#{r['pl_outcome_id']}` | {ip_s} | {note_clean} |")
    md.append("")
    md.append("*`*` `big6_surg_cardiac_to_mortality_30d` uses `riskWindowStart = 1` in `tasks_wave1a_verbatim_clean.csv` because verbatim `PL#875` requires an overnight inpatient stay (`EndWindow >= +1d`), which excludes day-0 intraoperative deaths.*")
    md.append("")
    md.append("## 3. Wave-1B — Require Targeted Surgical Cohort Fixes Before US Screening (" + str(len(out_rows) - by_b["WAVE1A_READY_VERBATIM_PL"]) + " Tasks)")
    md.append("")
    md.append("| Task ID | Bucket | Tier | PL T → O | IPCI Pop/Ev | Primary Verified Issue & Exact Surgical Fix |")
    md.append("|---|---|---|---|---|---|")
    for r in [x for x in out_rows if x["wave1_bucket"] != "WAVE1A_READY_VERBATIM_PL"]:
        ip_s = f"{fn_num(r['ipci_pop'])}/{fn_num(r['ipci_events'])}" if r["ipci_v3_verdict"] else "-"
        bshort = r["wave1_bucket"].replace("WAVE1B_NEEDS_", "")
        iss_clean = r["audit_issues"].split(";")[0]
        fix_clean = r["recommended_fixes"].split(";")[0]
        md.append(f"| `{r['task_id']}` | `{bshort}` | `{r['big6_tier'][:3]}` | `#{r['pl_target_id']}`→`#{r['pl_outcome_id']}` | {ip_s} | {iss_clean}. **Fix:** {fix_clean} |")
    md.append("")
    md.append("## 4. How to Run Wave-1A in US Production (`CCAE / MDCD / MDCR / Optum / HealthVerity`)")
    md.append("```r")
    md.append("source('data/us_big6_catalogue/wave1_pl44/production_bundle/run_wave1a_big6_screening.R')")
    md.append("zipPath <- runWave1aBig6Screening(")
    md.append("  connectionDetails    = connectionDetails,")
    md.append("  cdmDatabaseSchema    = cdmDatabaseSchema,")
    md.append("  cohortDatabaseSchema = cohortDatabaseSchema,")
    md.append("  databaseName         = 'CCAE',")
    md.append("  outputFolder         = 'output/big6_wave1a',")
    md.append("  bundleDir            = 'data/us_big6_catalogue/wave1_pl44/production_bundle'")
    md.append(")")
    md.append("```")

    out_md = f"{BASE}/WAVE1_PL44_AUDIT_REPORT.md"
    open(out_md, "w").write("\n".join(md) + "\n")
    print(f"Wrote {out_csv}, {out_md}, and production_bundle ({len(w1a_tasks)} Wave-1A ready tasks).")

if __name__ == "__main__":
    main()
