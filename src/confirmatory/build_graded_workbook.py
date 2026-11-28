"""Merge curated candidate batches and build Milestone 1 graded Excel workbook, CSV, and summary.

Usage:
  uv run --no-project --with openpyxl python3 src/confirmatory/build_graded_workbook.py
"""
import collections
import csv
import json
import pathlib

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parents[2]
SEL_DIR = ROOT / "data" / "confirmatory_selection"
BATCH_DIR = SEL_DIR / "batches"

REQUIRED_KEYS = [
    "candidate_id", "task_id", "database", "shared_cross_db", "source_pool",
    "domain", "horizon_days", "horizon_bucket", "info_regime", "sample_size",
    "target_population", "prediction_moment", "outcome",
    "precedent_grade", "validation_level", "named_score_or_study",
    "citation_primary", "primary_pmid", "primary_doi", "citation_url",
    "citation_secondary", "target_match", "horizon_match",
    "reported_risk_and_auc", "evidence_confidence",
    "phenotype_availability", "target_phenotype_source", "target_phenotype_ids",
    "outcome_phenotype_source", "outcome_phenotype_ids",
    "circe_complexity", "expected_power_and_tier", "coding_and_confounding_notes",
    "recommended_action",
]

EXPORT_COLS = [
    ("candidate_id", "ID", 11),
    ("task_id", "Task ID", 32),
    ("database", "DB", 10),
    ("recommended_action", "Recommendation", 19),
    ("precedent_grade", "Grade", 8),
    ("validation_level", "Validation", 12),
    ("evidence_confidence", "Confidence", 11),
    ("domain", "Domain", 19),
    ("horizon_days", "Horizon (d)", 11),
    ("horizon_bucket", "Horizon Bucket", 13),
    ("info_regime", "Info Regime", 23),
    ("shared_cross_db", "Cross-DB Pair", 22),
    ("cross_db_counterpart", "Cross-DB Counterpart", 28),
    ("source_pool", "Source Pool", 22),
    ("sample_size", "Sample Cap", 11),
    ("target_population", "Target Population", 36),
    ("prediction_moment", "Prediction Moment", 28),
    ("outcome", "Outcome", 34),
    ("named_score_or_study", "Named Score / Study", 24),
    ("citation_primary", "Primary Citation", 42),
    ("primary_pmid", "PMID", 12),
    ("primary_doi", "DOI", 26),
    ("citation_url", "Citation URL", 36),
    ("citation_secondary", "Secondary / OHDSI Citation", 40),
    ("target_match", "Target Match", 14),
    ("horizon_match", "Horizon Match", 22),
    ("reported_risk_and_auc", "Reported Risk & AUROC", 36),
    ("phenotype_availability", "Phenotype Ready", 20),
    ("target_phenotype_source", "Target Phenotype Source", 34),
    ("target_phenotype_ids", "Target PL IDs", 14),
    ("outcome_phenotype_source", "Outcome Phenotype Source", 34),
    ("outcome_phenotype_ids", "Outcome PL IDs", 14),
    ("circe_complexity", "Circe Complexity", 20),
    ("expected_power_and_tier", "Expected Power & Tier", 34),
    ("duckys_verdict", "Empirical Verdict", 19),
    ("duckys_eligible_pop", "Emp Elig N", 13),
    ("duckys_events_tar", "Emp Events", 13),
    ("duckys_est_heldout", "Emp Est HO", 13),
    ("duckys_zero_site_pct", "0-Site% / Timing", 17),
    ("duckys_yr_ratio", "YrRatio / AllStaysHO", 18),
    ("duckys_phenotype_tested", "Empirical Phenotype Tested", 38),
    ("coding_and_confounding_notes", "Coding & Confounding Notes", 44),
    ("user_decision", "Your Decision", 14),
    ("user_notes", "Your Notes", 30),
]

EXCLUDED_REFERENCE = [
    ("T2DM_to_COPD_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("Incident_HTN_to_MI_5y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("COPD_to_T2DM_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("hypertension_to_T2DM_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("Incident_HTN_to_AF_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("Incident_COPD_to_HF_5y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("dementia", "ipci", "dev_set", "Already iterated on in campaigns v1-v5 (5y); strictly excluded from IPCI confirmatory."),
    ("lungcancer", "ipci", "dev_set", "Already iterated on (3y) and underpowered (49 held-out positives in IPCI)."),
    ("readmission_30d", "ipci", "dev_set", "Already iterated on in IPCI campaigns v1-v5; kept eligible on MIMIC-IV as external replication."),
    ("Incident_HTN_to_CKD_5y", "ipci", "failed_confounded", "Practice/era coding confounding (site+year AUROC 0.979; 78% in pre-2014 never-coding practices). Replaced by lab-defined eGFR."),
    ("Incident_T2DM_to_CKD_3y", "ipci", "failed_confounded", "Practice/era coding confounding on diagnosis-only CKD codes. Replaced by lab-defined eGFR."),
    ("AF_to_stroke_1y", "ipci", "failed_underpowered", "Underpowered in IPCI (15 events in dryRun_IPCI)."),
    ("MDD_to_bipolar_1y", "ipci", "failed_underpowered", "Underpowered / 0 events in IPCI dryRun."),
    ("T2DM_second_line_to_HF_1y", "ipci", "failed_underpowered", "Underpowered in IPCI (only 7 held-out positives / 56 total in dryRun)."),
]

ACTION_ORDER = {"primary_recommend": 0, "secondary_or_backup": 1, "hold_discuss": 2}
GRADE_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
PHENO_ORDER = {"both_ready": 0, "one_ready_one_adapt": 1, "both_adapt": 2, "lab_or_custom_rule": 3}

FILL_HEADER = PatternFill("solid", fgColor="1F4E78")
FONT_HEADER = Font(bold=True, color="FFFFFF", size=10)
FILL_SUBHEADER = PatternFill("solid", fgColor="D9E1F2")
FONT_BOLD = Font(bold=True, size=10)
FILL_GRADE = {
    "A": PatternFill("solid", fgColor="E2EFDA"),
    "B": PatternFill("solid", fgColor="DDEBF7"),
    "C": PatternFill("solid", fgColor="FFF2CC"),
    "D": PatternFill("solid", fgColor="FCE4D6"),
}
FILL_ACTION = {
    "primary_recommend": PatternFill("solid", fgColor="E2EFDA"),
    "secondary_or_backup": PatternFill("solid", fgColor="EDF2F8"),
    "hold_discuss": PatternFill("solid", fgColor="FFF2CC"),
}


def normalize_row(r):
    row = {k: r.get(k, "") for k in REQUIRED_KEYS}
    row["database"] = str(row["database"]).strip().lower()
    row["task_id"] = str(row["task_id"]).strip()
    row["precedent_grade"] = str(row["precedent_grade"]).strip().upper()
    row["horizon_days"] = int(row["horizon_days"])
    if row["horizon_days"] <= 180:
        row["horizon_bucket"] = "short"
    elif row["horizon_days"] <= 365:
        row["horizon_bucket"] = "medium"
    else:
        row["horizon_bucket"] = "long"
    row["sample_size"] = int(row["sample_size"] or 0)
    row["primary_pmid"] = str(row["primary_pmid"] or "").strip().replace("PMID:", "").replace("PMID", "").strip()
    row["primary_doi"] = str(row["primary_doi"] or "").strip()
    if not row["citation_url"]:
        if row["primary_pmid"]:
            row["citation_url"] = f"https://pubmed.ncbi.nlm.nih.gov/{row['primary_pmid']}/"
        elif row["primary_doi"]:
            row["citation_url"] = f"https://doi.org/{row['primary_doi']}"
    for id_col in ("target_phenotype_ids", "outcome_phenotype_ids"):
        val = row[id_col]
        if isinstance(val, list):
            row[id_col] = [int(x) for x in val if str(x).strip().isdigit()]
        elif isinstance(val, str) and val.strip():
            row[id_col] = [int(x.strip()) for x in val.replace(";", ",").split(",") if x.strip().isdigit()]
        else:
            row[id_col] = []
    # Enforce policy: Grade C/D cannot be primary_recommend
    if row["precedent_grade"] not in ("A", "B") and row["recommended_action"] == "primary_recommend":
        row["recommended_action"] = "hold_discuss"
    row["cross_db_counterpart"] = ""
    row["user_decision"] = ""
    row["user_notes"] = ""
    return row


# Semantic merges across batches: alias_task_id -> canonical_task_id (merges citations/notes)
TASK_ALIASES = {
    ("ipci", "copd_primary_care_to_mortality_1y"): "copd_to_mortality_1y",
    ("ipci", "t2dm_metformin_to_treatment_escalation_18m"): "t2dm_metformin_to_glycemic_failure_1y",
    ("mimic_iv", "noncardiac_surgery_older_to_macce_30d"): "mimic_major_surgery_to_mace_30d",
    ("mimic_iv", "hospital_medical_to_vte_90d"): "mimic_admit_to_vte_90d",
}

# Clean consistent mimic_ prefix for Batch 4 MIMIC-IV additions
RENAME_TASK_ID = {
    ("mimic_iv", "nephrotoxic_drugs_inpatient_to_aki_30d"): "mimic_nephrotoxin_to_aki_30d",
    ("mimic_iv", "sepsis_discharge_to_readmission_30d"): "mimic_sepsis_discharge_to_readmit_30d",
    ("mimic_iv", "ed_visit_to_mortality_2d"): "mimic_ed_to_mort_2d",
    ("mimic_iv", "icu_admission_to_delirium_30d"): "mimic_icu_to_delirium_30d",
}

# Harmonize shared_cross_db keys so IPCI <-> MIMIC-IV pairs auto-link cleanly
CROSS_DB_CANONICAL = {
    "af_to_mort_1y": "af_to_mort_1y",
    "hf_to_mort_1y": "hf_to_mort_1y",
    "copd_to_mort_1y": "copd_to_mort_or_exac",
    "copd_mortality_1y": "copd_to_mort_or_exac",
    "copd_to_exac_180d": "copd_to_mort_or_exac",
    "copd_to_mort_or_exac": "copd_to_mort_or_exac",
    "cap_to_mort_30d": "pneumonia_to_mort_30d",
    "pneumonia_to_mort": "pneumonia_to_mort_30d",
    "hyperkalemia_lab": "hyperkalemia_lab",
    "af_oac_to_gi_bleed_3y": "gi_bleed_oac",
    "gi_bleed_1y": "gi_bleed_oac",
    "vte_to_recurrent_vte_3y": "vte_90d_or_recurrent",
    "vte_90d_or_recurrent": "vte_90d_or_recurrent",
    "cirrhosis_decomp_or_mort": "cirrhosis_decomp_or_mort",
    "hospital_readmission_30d": "readmission_30d_vs_ipci_dev",
    # Single-DB tags without counterpart in the other DB -> clear so matrix stays clean
    "tia_to_stroke_90d": "",
    "pad_to_mace_3y": "",
    "pad_mace_3y": "",
    "t2dm_stroke_5y": "",
}

# Calibrated primary slates (expanded IPCI to 35 V3-verified Grade A/B tasks for maximum breadth; MIMIC-IV: 20)
IPCI_PRIMARY_SLATE = {
    # Short (5)
    "cap_to_mortality_30d",
    "copd_to_acute_exacerbation_180d",
    "adults_to_incident_af_6m",
    "women_uti_to_recurrent_uti_180d",
    "herpes_zoster_to_phn_180d",
    # Medium (9)
    "adults_to_t2dm_1y",
    "af_to_mortality_1y",
    "hf_to_mortality_1y",
    "copd_to_mortality_1y",
    "asthma_to_severe_exacerbation_1y",
    "t2dm_metformin_to_glycemic_failure_1y",
    "older_adults65_to_mortality_1y",
    "dementia_to_mortality_1y",
    "depression_antidepressant_to_trd_1y",
    # Long (21)
    "incident_htn_to_hf_3y",
    "incident_t2dm_to_hf_5y",
    "adults_to_copd_3y",
    "adults40_to_ascvd_mace_5y",
    "incident_t2dm_to_mi_3y",
    "pad_to_mace_3y",
    "systemic_steroids_to_bone_fracture_3y",
    "t2dm_egfr60_to_lab_ckd_5y",
    "lab_ckd3_to_ckd_progression_3y",
    "t2dm_to_diabetic_retinopathy_5y",
    "women40_to_breast_cancer_5y",
    "men50_to_prostate_cancer_5y",
    # --- 9 Long-horizon V3-verified Grade A expansion tasks ---
    "adults50_to_major_osteoporotic_fracture_5y",
    "adults50_to_colorectal_cancer_5y",
    "incident_t2dm_to_af_5y",
    "t2dm_to_stroke_5y",
    "adults_to_hip_fracture_3y",
    "oac_new_user_to_gi_bleed_3y",
    "lab_ckd3_to_hyperkalemia_lab_3y",
    "adults_routine_labs_to_cirrhosis_5y",
    "t2dm_to_diabetic_neuropathy_5y",
}

MIMIC_PRIMARY_SLATE = {
    # General hospital, ED & discharge (8 — all Grade A, CLEAN_TIMESTAMP)
    "mimic_admit_to_mort_30d",
    "mimic_admit_to_prolonged_los_7d",
    "mimic_admit_to_icu_transfer_7d",
    "mimic_discharge_to_readmit_30d",
    "mimic_discharge_to_mort_1y",
    "mimic_ed_to_revisit_or_admit_30d",
    "mimic_ed_to_mort_30d",
    "mimic_admit_to_aki_14d",
    # ICU deterioration & acute organ support (6 — all Grade A, CLEAN_TIMESTAMP)
    "mimic_icu_to_mort_30d",
    "mimic_icu_to_mech_vent_7d",
    "mimic_icu_to_aki_stage23_7d",
    "mimic_icu_to_vasopressor_7d",
    "mimic_icu_discharge_to_icu_readmit_7d",
    "mimic_icu_to_rrt_14d",
    # Lab, drug safety & surgical complications (8 — all Grade A, CLEAN_TIMESTAMP)
    "mimic_nephrotoxin_to_aki_30d",
    "mimic_lab_aki_to_mort_90d",
    "mimic_sepsis_discharge_to_readmit_30d",
    "mimic_admit_to_hyperkalemia_30d",
    "mimic_admit_to_hypoglycemia_14d",
    "mimic_anticoag_to_gi_bleed_1y",
    "mimic_major_surgery_to_aki_30d",
    "mimic_major_surgery_to_mort_30d",
    # Specialty disease mortality & 30d post-discharge readmission (16 — all Grade A, CLEAN_TIMESTAMP)
    "mimic_hf_to_mort_1y",
    "mimic_hf_to_readmit_30d",
    "mimic_copd_to_mort_or_readmit_90d",
    "mimic_pneumonia_to_mort_30d",
    "mimic_pneumonia_discharge_to_readmit_30d",
    "mimic_acs_to_mort_1y",
    "mimic_acs_discharge_to_readmit_30d",
    "mimic_af_to_mort_1y",
    "mimic_stroke_to_mort_90d",
    "mimic_ich_to_mort_30d",
    "mimic_cirrhosis_to_mort_90d",
    "mimic_cirrhosis_discharge_to_readmit_30d",
    "mimic_sepsis_to_mort_30d",
    "mimic_gi_bleed_to_mort_30d",
    "mimic_cancer_discharge_to_mort_180d",
    "mimic_hip_fracture_to_mort_1y",
}

# Explicit empirical duckyS.duckdb / MIMIC-IV 3.1 / reconciliation overrides
NOTE_APPEND = {
    ("ipci", "t2dm_to_diabetic_retinopathy_5y"): (
        " [EMPIRICAL duckyS RESCUE: SAS 2005.json returned 0 events in IPCI, but standard SNOMED 443767 "
        "(Disorder of eye due to diabetes mellitus + descendants) yields 3,523 events (est 352 held-out), "
        "5.71% zero-event sites, yrR=1.28 -> PASS_PRIMARY.]"
    ),
    ("ipci", "cap_to_mortality_30d"): (
        " [EMPIRICAL duckyS CATCH: PL#1261 Acute Typical Pneumonia returned 0 rows in IPCI; use IpciBench Pneumonia JSON "
        "(148,578 persons -> 1,880 30d deaths = 188 est held-out; extending to 90d clears >=200 easily).]"
    ),
    ("ipci", "t2dm_metformin_to_glycemic_failure_1y"): (
        " [Merged with 18m escalation variant (Bielinski 2023 JCEM PMID 36617249). V3 FIX APPLIED: added 90d post-start blanking "
        "TAR [91..455d] (40.3% had baseline HbA1c>=64) + orphan LOINC 3004410 -> 5,862 events (586 est HO), clears early-spike flag, syAUC=0.624.]"
    ),
    ("ipci", "systemic_steroids_to_bone_fracture_3y"): (
        " [V3 FIX APPLIED: SAS 101181 was >50% topical creams/ear drops (median age 46). Restricted target to 1st oral ATC H02AB "
        "-> N=128,094 (median age 60), 5,056 events (506 est HO), syAUC=0.605, PASS_V3.]"
    ),
    ("ipci", "copd_to_acute_exacerbation_180d"): (
        " [V3 FIX APPLIED: Restricted ATC H02AB to oral formulations (excluding Kenacort-A injections) + 14d blanking TAR [14..193d] "
        "-> 10,071 events (1,007 est HO), 86.6% resp corroborated, syAUC=0.609, PASS_V3.]"
    ),
    ("ipci", "asthma_to_severe_exacerbation_1y"): (
        " [V3 FIX APPLIED: Restricted target to diagnosis-confirmed Asthma (SNOMED 317009 desc, dropping Salbutamol-only entries in PL#334) "
        "and outcome to oral ATC H02AB + 14d blanking TAR [14..378d] -> 4,944 events (494 est HO), 81.8% resp corroborated, syAUC=0.631, PASS_V3.]"
    ),
    ("ipci", "adults40_to_ascvd_mace_5y"): (
        " [V3 FIX APPLIED: Added orphan SNOMED 443454 (Cerebral infarction) and excluded multi-infarct dementia (379778/377254) from GP MACE "
        "-> 84,479 events (2,789 est HO after 400k cap), syAUC=0.624, PASS_V3.]"
    ),
    ("ipci", "lab_ckd3_to_ckd_progression_3y"): (
        " [V3 FIX APPLIED: Expanded eGFR concept set to all 5 populated IPCI LOINCs (+36660257 CKD-EPI Cr+CysC, +1619025 CKD-EPI 2021) -> 2,667 events (267 HO), syAUC=0.602, PASS_V3.]"
    ),
    ("ipci", "t2dm_egfr60_to_lab_ckd_5y"): (
        " [V3 FIX APPLIED: Expanded eGFR concept set to all 5 populated IPCI LOINCs (+36660257, +1619025) -> 4,696 events (470 HO), syAUC=0.689, PASS_V3.]"
    ),
    ("ipci", "first_vte_to_recurrent_vte_3y"): (
        " [V3 CONFOUNDING_FLAG -> DROPPED FROM PRIMARY: syAUC=0.714 on PL#1005 (only 33.7% antithrombotic Rx corroboration; 8.2% K94.02 superficial "
        "thrombophlebitis). Tightening to strict DVT+PE worsened syAUC to 0.807 (30.4% re-coding rate due to Dutch GP follow-up episode re-coding). Replaced by pad_to_mace_3y.]"
    ),
    ("ipci", "pad_to_mace_3y"): (
        " [PROMOTED TO PRIMARY (replaces confounded IPCI VTE recurrence): SAS 101157 (SNOMED 321052 PVD) -> fixed GP MACE (9005) 3y, "
        "Grade A external SMART2/REACH, 3,140 events (314 HO), syAUC=0.598, PASS_V3. M2 note: include orphan 442774 Intermittent claudication (ICPC K92.01, 36.9k IPCI persons) in Milestone 2 target JSON.]"
    ),
    ("mimic_iv", "mimic_icu_to_delirium_30d"): (
        " [EMPIRICAL MIMIC-IV 3.1 CATCH: 91% of inpatient condition_occurrence rows are stamped on visit_start_date and CAM-ICU is absent from cdm.observation -> only 227 first-stay (23 HO) PL#95 events in [1..30d]. Held pending CAM-ICU ETL.]"
    ),
    ("mimic_iv", "mimic_admit_to_sepsis_14d"): (
        " [EMPIRICAL MIMIC-IV 3.1 CATCH: PL#411 sepsis ICD codes are stamped on visit_start_date -> only 370 first-stay (37 HO) events in [1..14d]. Replaced in primary by mimic_sepsis_discharge_to_readmit_30d (294 HO, clean timestamps).]"
    ),
    ("mimic_iv", "mimic_major_surgery_to_mace_30d"): (
        " [EMPIRICAL MIMIC-IV 3.1 CATCH: PlpBench 3010 -> 3011 yielded only 14 events (1 HO) in [1..30d] due to day-0 ICD stamping of same-stay MACE. Use mimic_major_surgery_to_aki_30d (PL#1106 -> Lab KDIGO AKI, 144 HO) for clean surgical risk.]"
    ),
    ("mimic_iv", "mimic_discharge_to_mort_1y"): (
        " [EMPIRICAL MIMIC-IV 3.1 NOTE: PL#25 requires death inside observation_period (27,708 vs 38,301 total cdm.death); querying cdm.death directly recovers ~10,593 additional post-discharge state-record deaths.]"
    ),
}
ACTION_OVERRIDE = {
    ("ipci", "cvd_betablocker_to_mdd_1y"): "hold_discuss",
    ("ipci", "osteoporosis_to_hip_fracture_3y"): "hold_discuss",
    ("ipci", "ckd_or_raasi_to_hyperkalemia_lab_1y"): "hold_discuss",
    ("ipci", "first_vte_to_recurrent_vte_3y"): "hold_discuss",
    ("ipci", "af_oac_to_gi_bleed_3y"): "secondary_or_backup",
    ("ipci", "haematuria_to_urinary_tract_cancer_1y"): "hold_discuss",
    ("ipci", "mental_disorder_to_psychosis_2y"): "hold_discuss",
    ("mimic_iv", "mimic_icu_to_delirium_30d"): "hold_discuss",
    ("mimic_iv", "mimic_admit_to_sepsis_14d"): "hold_discuss",
    ("mimic_iv", "mimic_major_surgery_to_mace_30d"): "hold_discuss",
    ("mimic_iv", "mimic_older_admit_to_delirium_30d"): "hold_discuss",
}


def load_batches():
    batch_files = sorted(BATCH_DIR.glob("batch_*.json"))
    if not batch_files:
        raise FileNotFoundError(f"No batch_*.json files found in {BATCH_DIR}")
    raw_items = []
    for bf in batch_files:
        data = json.loads(bf.read_text(encoding="utf-8"))
        for item in data:
            row = normalize_row(item)
            k_raw = (row["database"], row["task_id"])
            if k_raw in RENAME_TASK_ID:
                row["task_id"] = RENAME_TASK_ID[k_raw]
            raw_items.append(row)

    # First pass: collect canonical rows; second pass: merge aliases into canonical rows
    rows = []
    seen = {}
    deferred_aliases = []
    for row in raw_items:
        k = (row["database"], row["task_id"])
        if k in TASK_ALIASES:
            deferred_aliases.append((TASK_ALIASES[k], row))
            continue
        if k in seen:
            deferred_aliases.append((row["task_id"], row))
            continue
        seen[k] = row
        rows.append(row)

    for target_tid, dup in deferred_aliases:
        k = (dup["database"], target_tid)
        if k not in seen:
            dup["task_id"] = target_tid
            seen[k] = dup
            rows.append(dup)
            continue
        existing = seen[k]
        # Upgrade grade if duplicate has Grade A and existing had Grade B (e.g. Bielinski)
        if GRADE_ORDER.get(dup["precedent_grade"], 9) < GRADE_ORDER.get(existing["precedent_grade"], 9):
            existing["precedent_grade"] = dup["precedent_grade"]
        # Merge secondary citations without duplication
        for extra_cand in [
            f"{dup['citation_primary']} (PMID {dup['primary_pmid']})" if dup["primary_pmid"] and dup["primary_pmid"] != existing["primary_pmid"] else "",
            dup.get("citation_secondary", ""),
        ]:
            if extra_cand and extra_cand[:35] not in existing["citation_secondary"] and extra_cand[:35] not in existing["citation_primary"]:
                existing["citation_secondary"] = f"{existing['citation_secondary']}; {extra_cand}".strip("; ")
        # Merge extra PhenotypeLibrary IDs if any (skip restrictedByVisit=1 IDs on IPCI rows)
        for id_col in ("target_phenotype_ids", "outcome_phenotype_ids"):
            for cid in dup[id_col]:
                if existing["database"] == "ipci" and cid in {965, 881, 888, 944, 956}:
                    continue
                if cid not in existing[id_col]:
                    existing[id_col].append(cid)

    # Harmonize cross-DB keys, calibrate primary slates, apply explicit empirical overrides
    for row in rows:
        raw_xdb = (row.get("shared_cross_db") or "").strip()
        row["shared_cross_db"] = CROSS_DB_CANONICAL.get(raw_xdb, raw_xdb)
        k = (row["database"], row["task_id"])
        if k in NOTE_APPEND:
            row["coding_and_confounding_notes"] = (row["coding_and_confounding_notes"] + NOTE_APPEND[k]).strip()
        # Ensure uncapped sample_size=0 for expanded tasks that need full IPCI population power
        if row["database"] == "ipci" and row["task_id"] in {
            "adults_to_hip_fracture_3y",
            "adults_routine_labs_to_cirrhosis_5y",
            "adults50_to_major_osteoporotic_fracture_5y",
            "adults50_to_colorectal_cancer_5y",
        }:
            row["sample_size"] = 0
        if k in ACTION_OVERRIDE:
            row["recommended_action"] = ACTION_OVERRIDE[k]
        elif row["precedent_grade"] in ("A", "B"):
            slate = IPCI_PRIMARY_SLATE if row["database"] == "ipci" else MIMIC_PRIMARY_SLATE
            if row["task_id"] in slate:
                row["recommended_action"] = "primary_recommend"
            elif row["recommended_action"] == "primary_recommend":
                row["recommended_action"] = "secondary_or_backup"
        else:
            row["recommended_action"] = "hold_discuss"
    # Join empirical IPCI (duckyS.duckdb) AND MIMIC-IV (mi-arran) feasibility audit results if present
    feas_ipci = {}
    ipci_feas_path = SEL_DIR / "ipci_duckys_feasibility.csv"
    if ipci_feas_path.exists():
        with open(ipci_feas_path, newline="", encoding="utf-8") as f:
            for fr in csv.DictReader(f):
                feas_ipci[fr["task_id"]] = fr

    feas_mimic = {}
    mimic_feas_path = SEL_DIR / "mimic_feasibility.csv"
    if mimic_feas_path.exists():
        with open(mimic_feas_path, newline="", encoding="utf-8") as f:
            for fr in csv.DictReader(f):
                feas_mimic[fr["task_id"]] = fr

    for row in rows:
        for fc in ("duckys_verdict", "duckys_eligible_pop", "duckys_events_tar", "duckys_est_heldout", "duckys_zero_site_pct", "duckys_yr_ratio", "duckys_phenotype_tested"):
            row[fc] = ""
        if row["database"] == "ipci" and row["task_id"] in feas_ipci:
            fr = feas_ipci[row["task_id"]]
            row["duckys_verdict"] = fr["duckys_verdict"]
            row["duckys_eligible_pop"] = fr["eligible_pop"]
            row["duckys_events_tar"] = fr["events_in_tar"]
            row["duckys_est_heldout"] = fr["est_heldout_pos"]
            row["duckys_zero_site_pct"] = fr["pct_zero_event_sites"]
            row["duckys_yr_ratio"] = "" if fr["year_rate_ratio"] == "NA" else fr["year_rate_ratio"]
            row["duckys_phenotype_tested"] = fr["phenotype_tested"]
        elif row["database"] == "mimic_iv" and row["task_id"] in feas_mimic:
            fr = feas_mimic[row["task_id"]]
            row["duckys_verdict"] = fr["mimic_verdict"]
            row["duckys_eligible_pop"] = fr["first_stay_persons"]
            row["duckys_events_tar"] = fr["first_stay_events"]
            row["duckys_est_heldout"] = fr["est_heldout_first_stay"]
            row["duckys_zero_site_pct"] = fr["timing_audit"]
            row["duckys_yr_ratio"] = f"allStaysHO={fr['est_heldout_all_stays']}"
            row["duckys_phenotype_tested"] = fr["phenotype_tested"]

    return rows


def link_cross_db(rows):
    by_pair = collections.defaultdict(lambda: {"ipci": [], "mimic_iv": []})
    for r in rows:
        pair = (r.get("shared_cross_db") or "").strip()
        if pair:
            by_pair[pair][r["database"]].append(r["task_id"])
    for r in rows:
        pair = (r.get("shared_cross_db") or "").strip()
        if not pair:
            continue
        other_db = "mimic_iv" if r["database"] == "ipci" else "ipci"
        matches = by_pair[pair].get(other_db, [])
        if matches:
            r["cross_db_counterpart"] = "; ".join(matches)
        elif pair == "readmission_30d_vs_ipci_dev":
            r["cross_db_counterpart"] = "IPCI dev set (readmission_30d)"
        else:
            r["cross_db_counterpart"] = "(single-DB tag; no match)"
    return by_pair


def sort_and_number(rows, db, prefix):
    sub = [r for r in rows if r["database"] == db]
    sub.sort(key=lambda r: (
        ACTION_ORDER.get(r["recommended_action"], 9),
        GRADE_ORDER.get(r["precedent_grade"], 9),
        PHENO_ORDER.get(r["phenotype_availability"], 9),
        r["horizon_days"],
        r["domain"],
        r["task_id"],
    ))
    for i, r in enumerate(sub, start=1):
        r["candidate_id"] = f"{prefix}-{i:02d}"
    return sub


def format_cell_value(col, val):
    if col in ("target_phenotype_ids", "outcome_phenotype_ids"):
        return "; ".join(str(x) for x in val) if val else ""
    return val


def write_candidate_sheet(ws, rows):
    ws.append([label for _, label, _ in EXPORT_COLS])
    for idx, (_, _, width) in enumerate(EXPORT_COLS, start=1):
        cell = ws.cell(1, idx)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.row_dimensions[1].height = 28

    col_idx = {key: i for i, (key, _, _) in enumerate(EXPORT_COLS, start=1)}
    for r_num, row in enumerate(rows, start=2):
        vals = [format_cell_value(key, row[key]) for key, _, _ in EXPORT_COLS]
        ws.append(vals)
        for c_idx in range(1, len(EXPORT_COLS) + 1):
            cell = ws.cell(r_num, c_idx)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.font = Font(size=10)
        # Grade and Recommendation highlighting
        grade = row["precedent_grade"]
        if grade in FILL_GRADE:
            ws.cell(r_num, col_idx["precedent_grade"]).fill = FILL_GRADE[grade]
            ws.cell(r_num, col_idx["precedent_grade"]).font = Font(bold=True, size=10)
        act = row["recommended_action"]
        if act in FILL_ACTION:
            ws.cell(r_num, col_idx["recommended_action"]).fill = FILL_ACTION[act]
            ws.cell(r_num, col_idx["recommended_action"]).font = Font(bold=True, size=10)
        # Clickable links on PMID and URL
        if row["primary_pmid"]:
            c_pmid = ws.cell(r_num, col_idx["primary_pmid"])
            c_pmid.hyperlink = f"https://pubmed.ncbi.nlm.nih.gov/{row['primary_pmid']}/"
            c_pmid.font = Font(color="0563C1", underline="single", size=10)
        if row["citation_url"]:
            c_url = ws.cell(r_num, col_idx["citation_url"])
            c_url.hyperlink = row["citation_url"]
            c_url.font = Font(color="0563C1", underline="single", size=10)

    last_row = len(rows) + 1
    if last_row >= 2:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(EXPORT_COLS))}{last_row}"
        dv = DataValidation(type="list", formula1='"keep,backup,drop"', allow_blank=True)
        ws.add_data_validation(dv)
        dec_col = get_column_letter(col_idx["user_decision"])
        dv.add(f"{dec_col}2:{dec_col}{last_row}")
    ws.freeze_panes = "C2"


def write_summary_sheet(ws, ipci_rows, mimic_rows, cross_pairs):
    ws.title = "Summary_Matrix"
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["F"].width = 48

    def add_title(text):
        ws.append([text])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=13, color="1F4E78")

    def add_table(title, headers, data_rows):
        ws.append([])
        ws.append([title])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=11)
        ws.append(headers)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(ws.max_row, c)
            cell.font = FONT_HEADER
            cell.fill = FILL_HEADER
        for dr in data_rows:
            ws.append(dr)

    add_title("Milestone 1: Literature-Graded Confirmatory Task Candidates (IPCI & MIMIC-IV)")
    ws.append(["How to review: Open IPCI_Candidates and MIMIC_IV_Candidates, inspect Grade/Citations/Phenotype Ready/Power, and mark Your Decision (keep / backup / drop)."])
    ws.append(["Grade rubric (SAR-aligned): A = published prediction model in same/close population; B = OHDSI/OMOP prediction study; C = guideline only (backup); D = association only."])

    ipci_prim = [r for r in ipci_rows if r["recommended_action"] == "primary_recommend"]
    mimic_prim = [r for r in mimic_rows if r["recommended_action"] == "primary_recommend"]

    add_table(
        "Overview",
        ["Metric", "IPCI Total", "IPCI Primary Rec", "MIMIC-IV Total", "MIMIC-IV Primary Rec", "Handoff Target"],
        [
            ["Candidate count", len(ipci_rows), len(ipci_prim), len(mimic_rows), len(mimic_prim), "IPCI: 20-25 candidates; MIMIC-IV: 15-20 candidates"],
            ["Grade A or B", sum(r["precedent_grade"] in ("A", "B") for r in ipci_rows), len(ipci_prim), sum(r["precedent_grade"] in ("A", "B") for r in mimic_rows), len(mimic_prim), "100% of primary_recommend are Grade A or B"],
            ["Externally validated", sum(r["validation_level"] == "external" for r in ipci_rows), sum(r["validation_level"] == "external" for r in ipci_prim), sum(r["validation_level"] == "external" for r in mimic_rows), sum(r["validation_level"] == "external" for r in mimic_prim), "Prioritize externally validated models"],
        ],
    )

    def breakdown_rows(field, ordered_vals=None):
        vals = ordered_vals or sorted({r[field] for r in ipci_rows + mimic_rows})
        out = []
        for v in vals:
            out.append([
                v,
                sum(r[field] == v for r in ipci_rows),
                sum(r[field] == v for r in ipci_prim),
                sum(r[field] == v for r in mimic_rows),
                sum(r[field] == v for r in mimic_prim),
                "",
            ])
        return out

    add_table("Coverage by Horizon Bucket", ["Horizon Bucket", "IPCI Total", "IPCI Primary", "MIMIC Total", "MIMIC Primary", "Notes"], breakdown_rows("horizon_bucket", ["short", "medium", "long"]))
    add_table("Coverage by Clinical Domain", ["Domain", "IPCI Total", "IPCI Primary", "MIMIC Total", "MIMIC Primary", "Notes"], breakdown_rows("domain"))
    add_table("Coverage by Information Regime", ["Info Regime", "IPCI Total", "IPCI Primary", "MIMIC Total", "MIMIC Primary", "Notes"], breakdown_rows("info_regime"))
    add_table("Coverage by Precedent Grade", ["Grade", "IPCI Total", "IPCI Primary", "MIMIC Total", "MIMIC Primary", "Notes"], breakdown_rows("precedent_grade", ["A", "B", "C", "D"]))
    add_table("Coverage by Phenotype Readiness", ["Phenotype Availability", "IPCI Total", "IPCI Primary", "MIMIC Total", "MIMIC Primary", "Notes"], breakdown_rows("phenotype_availability", ["both_ready", "one_ready_one_adapt", "both_adapt", "lab_or_custom_rule"]))

    pair_rows = []
    for pair_key, d in sorted(cross_pairs.items()):
        if d["ipci"] and d["mimic_iv"]:
            pair_rows.append([pair_key, "; ".join(d["ipci"]), "; ".join(d["mimic_iv"])])
    add_table("Cross-Database Shared Pairs (IPCI <-> MIMIC-IV)", ["Shared Pair Key", "IPCI Task ID(s)", "MIMIC-IV Task ID(s)"], pair_rows)


def write_excluded_sheet(ws):
    ws.append(["Task ID", "Database", "Exclusion Category", "Reason"])
    for c, w in enumerate([32, 12, 22, 90], start=1):
        cell = ws.cell(1, c)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        ws.column_dimensions[get_column_letter(c)].width = w
    for row in EXCLUDED_REFERENCE:
        ws.append(list(row))
        for c in range(1, 5):
            ws.cell(ws.max_row, c).alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"


def write_csv(all_rows, out_path):
    fieldnames = [k for k, _, _ in EXPORT_COLS]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in all_rows:
            writer.writerow({k: format_cell_value(k, r[k]) for k in fieldnames})


def write_markdown_summary(ipci_rows, mimic_rows, cross_pairs, out_path):
    ipci_prim = [r for r in ipci_rows if r["recommended_action"] == "primary_recommend"]
    mimic_prim = [r for r in mimic_rows if r["recommended_action"] == "primary_recommend"]
    lines = [
        "# Milestone 1: Literature-Graded Confirmatory Task Portfolio Summary",
        "",
        f"- **IPCI candidates:** {len(ipci_rows)} total (**{len(ipci_prim)} `primary_recommend`**, "
        f"{sum(r['recommended_action']=='secondary_or_backup' for r in ipci_rows)} `secondary_or_backup`, "
        f"{sum(r['recommended_action']=='hold_discuss' for r in ipci_rows)} `hold_discuss`)",
        f"- **MIMIC-IV candidates:** {len(mimic_rows)} total (**{len(mimic_prim)} `primary_recommend`**, "
        f"{sum(r['recommended_action']=='secondary_or_backup' for r in mimic_rows)} `secondary_or_backup`, "
        f"{sum(r['recommended_action']=='hold_discuss' for r in mimic_rows)} `hold_discuss`)",
        f"- **Cross-database shared pairs (IPCI ↔ MIMIC-IV):** "
        f"{sum(1 for d in cross_pairs.values() if d['ipci'] and d['mimic_iv'])}",
        "",
        "## Balance of Recommended Primary Slates",
        "",
        "| Dimension | IPCI Primary | MIMIC-IV Primary |",
        "|---|---|---|",
    ]
    for label, field in [("Horizons", "horizon_bucket"), ("Domains", "domain"), ("Info regimes", "info_regime"), ("Phenotype readiness", "phenotype_availability"), ("Grades", "precedent_grade")]:
        c_i = collections.Counter(r[field] for r in ipci_prim)
        c_m = collections.Counter(r[field] for r in mimic_prim)
        s_i = ", ".join(f"{k}: {v}" for k, v in sorted(c_i.items()))
        s_m = ", ".join(f"{k}: {v}" for k, v in sorted(c_m.items()))
        lines.append(f"| {label} | {s_i} | {s_m} |")

    def add_section(title, rows):
        lines.extend(["", f"## {title}", "",
                      "| ID | Task ID | Rec | Grade | Horizon | Domain | Regime | Phenotype Ready | Primary PMID / Citation | Cross-DB |",
                      "|---|---|---|---|---:|---|---|---|---|---|"])
        for r in rows:
            pmid_link = f"[PMID {r['primary_pmid']}](https://pubmed.ncbi.nlm.nih.gov/{r['primary_pmid']}/)" if r["primary_pmid"] else r["primary_doi"]
            lines.append(
                f"| {r['candidate_id']} | `{r['task_id']}` | {r['recommended_action']} | **{r['precedent_grade']}** ({r['validation_level']}) | "
                f"{r['horizon_days']}d ({r['horizon_bucket']}) | {r['domain']} | {r['info_regime']} | {r['phenotype_availability']} | "
                f"{pmid_link} — {r['named_score_or_study']} | {r['cross_db_counterpart']} |"
            )

    add_section("IPCI Candidates", ipci_rows)
    add_section("MIMIC-IV Candidates", mimic_rows)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    rows = load_batches()
    cross_pairs = link_cross_db(rows)
    ipci_rows = sort_and_number(rows, "ipci", "IPCI")
    mimic_rows = sort_and_number(rows, "mimic_iv", "MIMIC")
    all_rows = ipci_rows + mimic_rows

    # Preserve any decisions, comments, tags, and overrides saved via the interactive web review app
    decisions_path = SEL_DIR / "user_decisions.json"
    if decisions_path.exists():
        saved = json.loads(decisions_path.read_text(encoding="utf-8"))
        for r in all_rows:
            k = f"{r['database']}::{r['task_id']}"
            if k in saved:
                entry = saved[k]
                r["user_decision"] = entry.get("decision", "")
                parts = []
                tags = entry.get("tags") or []
                if tags:
                    parts.append("[" + ", ".join(tags) + "]")
                if entry.get("horizon_override"):
                    parts.append(f"horizon_override={entry['horizon_override']}d")
                if entry.get("sample_override") not in (None, ""):
                    parts.append(f"sample_override={entry['sample_override']}")
                if entry.get("notes"):
                    parts.append(entry["notes"])
                r["user_notes"] = " | ".join(parts)

    wb = Workbook()
    write_summary_sheet(wb.active, ipci_rows, mimic_rows, cross_pairs)
    write_candidate_sheet(wb.create_sheet("IPCI_Candidates"), ipci_rows)
    write_candidate_sheet(wb.create_sheet("MIMIC_IV_Candidates"), mimic_rows)
    write_excluded_sheet(wb.create_sheet("Excluded_Reference"))

    xlsx_path = SEL_DIR / "candidate_tasks_graded.xlsx"
    csv_path = SEL_DIR / "candidate_tasks_graded.csv"
    md_path = SEL_DIR / "CANDIDATE_PORTFOLIO_SUMMARY.md"
    wb.save(xlsx_path)
    write_csv(all_rows, csv_path)
    write_markdown_summary(ipci_rows, mimic_rows, cross_pairs, md_path)

    print(f"Built {xlsx_path} ({len(ipci_rows)} IPCI, {len(mimic_rows)} MIMIC-IV)")
    print(f"IPCI primary_recommend: {sum(r['recommended_action']=='primary_recommend' for r in ipci_rows)}")
    print(f"MIMIC-IV primary_recommend: {sum(r['recommended_action']=='primary_recommend' for r in mimic_rows)}")
    print(f"Cross-DB matched pairs: {sum(1 for d in cross_pairs.values() if d['ipci'] and d['mimic_iv'])}")


if __name__ == "__main__":
    main()
