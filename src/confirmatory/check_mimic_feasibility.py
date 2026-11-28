"""Read-only MIMIC-IV v3.1 OMOP feasibility & phenotype audit runner (executes on mi-arran).

Reads:
  - /data/efridgeirsson/mimic-omop/data/mimic-iv-3.1-cdm.duckdb (READ_ONLY)
  - rendered CirceR DuckDB SQL JSON (passed via --rendered-json)

Writes aggregate-only CSVs (zero patient-level rows):
  - --out-csv (per-task feasibility across all 32 MIMIC-IV candidates)
  - --out-cohorts-csv (per-cohort row & person counts)
"""
import argparse
import csv
import json
import os
import time
import duckdb

MIMIC_DB = "/data/efridgeirsson/mimic-omop/data/mimic-iv-3.1-cdm.duckdb"
SCRATCH_DB = "/tmp/ptc_mimic_feas_scratch.duckdb"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rendered-json", required=True)
    ap.add_argument("--out-csv", required=True)
    ap.add_argument("--out-cohorts-csv", required=True)
    args = ap.parse_args()

    if os.path.exists(SCRATCH_DB):
        os.remove(SCRATCH_DB)
    con = duckdb.connect(SCRATCH_DB)
    con.execute("SET threads=16")
    con.execute("SET memory_limit='40GB'")
    con.execute(f"ATTACH '{MIMIC_DB}' AS mimic (READ_ONLY)")
    con.execute("CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

    cohort_audit = {}

    def record_audit(cid, label, status, err, dt):
        n_rows, n_persons = con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT subject_id) FROM work_cohorts WHERE cohort_definition_id = ?",
            [cid],
        ).fetchone()
        cohort_audit[cid] = {
            "cid": cid, "label": label, "status": status, "err": err,
            "n_rows": n_rows, "n_persons": n_persons, "secs": round(dt, 2),
        }
        print(f"  [CID {cid:5d}] {label[:44]:44s} | {status:6s} | rows={n_rows:8d} persons={n_persons:7d} ({dt:.1f}s) {err[:80]}", flush=True)

    # ------------------------------------------------------------------
    # PHASE 1: Materialize pre-rendered PhenotypeLibrary & local CirceR cohorts
    # ------------------------------------------------------------------
    print("=== PHASE 1: CIRCER PHENOTYPELIBRARY & LOCAL COHORTS ===", flush=True)
    rendered = json.load(open(args.rendered_json, encoding="utf-8"))
    for item in rendered:
        cid = int(item["cid"])
        label = item["label"]
        t0 = time.time()
        if item["error"]:
            record_audit(cid, label, "R_FAIL", item["error"], time.time() - t0)
            continue
        status, err = "OK", ""
        try:
            for stmt in item["statements"]:
                con.execute(stmt)
        except Exception as e:
            status, err = "FAIL", str(e).replace("\n", " ")[:200]
        record_audit(cid, label, status, err, time.time() - t0)

    # ------------------------------------------------------------------
    # PHASE 2: Materialize MIMIC-IV timestamped visit, ICU, lab, procedure & drug cohorts
    # ------------------------------------------------------------------
    print("\n=== PHASE 2: MIMIC-IV TIMESTAMPED VISIT / ICU / LAB / PROC / DRUG COHORTS ===", flush=True)

    def run_sql(cid, label, sql):
        t0 = time.time()
        status, err = "OK_SQL", ""
        try:
            con.execute("DELETE FROM work_cohorts WHERE cohort_definition_id = ?", [cid])
            con.execute(sql)
        except Exception as e:
            status, err = "FAIL", str(e).replace("\n", " ")[:200]
        record_audit(cid, label, status, err, time.time() - t0)

    # Visit anchors
    run_sql(8001, "Inpatient admit (9201/262)", """
        INSERT INTO work_cohorts
        SELECT 8001, person_id, visit_start_date, visit_end_date
        FROM mimic.cdm.visit_occurrence
        WHERE visit_concept_id IN (9201, 262) AND visit_start_date IS NOT NULL AND visit_end_date IS NOT NULL
    """)
    run_sql(8002, "Inpatient discharge alive (9201/262)", """
        INSERT INTO work_cohorts
        SELECT 8002, v.person_id, v.visit_end_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        LEFT JOIN mimic.cdm.death d ON v.person_id = d.person_id
        WHERE v.visit_concept_id IN (9201, 262) AND v.visit_end_date IS NOT NULL
          AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)
    """)
    run_sql(8003, "Prolonged LOS >7d (admit date)", """
        INSERT INTO work_cohorts
        SELECT 8003, person_id, visit_start_date, visit_end_date
        FROM mimic.cdm.visit_occurrence
        WHERE visit_concept_id IN (9201, 262)
          AND DATE_DIFF('day', visit_start_date, visit_end_date) > 7
    """)
    run_sql(8004, "General ward admit (no ICU day 0)", """
        INSERT INTO work_cohorts
        SELECT 8004, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        WHERE v.visit_concept_id IN (9201, 262) AND v.visit_start_date IS NOT NULL
          AND NOT EXISTS (
            SELECT 1 FROM mimic.cdm.visit_detail vd
            WHERE vd.visit_occurrence_id = v.visit_occurrence_id
              AND vd.visit_detail_concept_id = 32037
              AND vd.visit_detail_start_date <= v.visit_start_date
          )
    """)
    run_sql(8005, "ICU stay entry (visit_detail 32037)", """
        INSERT INTO work_cohorts
        SELECT 8005, person_id, visit_detail_start_date, visit_detail_end_date
        FROM mimic.cdm.visit_detail
        WHERE visit_detail_concept_id = 32037 AND visit_detail_start_date IS NOT NULL
    """)
    run_sql(8006, "ED visit (9203 treat-and-release)", """
        INSERT INTO work_cohorts
        SELECT 8006, person_id, visit_start_date, visit_end_date
        FROM mimic.cdm.visit_occurrence
        WHERE visit_concept_id = 9203 AND visit_start_date IS NOT NULL
    """)
    run_sql(8007, "ED or Inpatient visit (9203/262/9201)", """
        INSERT INTO work_cohorts
        SELECT 8007, person_id, visit_start_date, visit_end_date
        FROM mimic.cdm.visit_occurrence
        WHERE visit_concept_id IN (9203, 262, 9201) AND visit_start_date IS NOT NULL
    """)
    run_sql(8008, "Older inpatient admit (age>=65)", """
        INSERT INTO work_cohorts
        SELECT 8008, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN mimic.cdm.person p ON v.person_id = p.person_id
        WHERE v.visit_concept_id IN (9201, 262)
          AND (EXTRACT(YEAR FROM v.visit_start_date) - p.year_of_birth) >= 65
    """)

    # Timestamped procedures / drugs
    run_sql(8010, "Invasive mechanical ventilation proc", """
        INSERT INTO work_cohorts
        SELECT 8010, person_id, procedure_date, procedure_date
        FROM mimic.cdm.procedure_occurrence
        WHERE procedure_concept_id IN (37158404, 4202832, 2008008, 2788037, 2788038, 2008009, 2788036)
          AND procedure_date IS NOT NULL
    """)
    run_sql(8011, "Vasopressor drug exposure", """
        INSERT INTO work_cohorts
        SELECT 8011, d.person_id, d.drug_exposure_start_date, d.drug_exposure_start_date
        FROM mimic.cdm.drug_exposure d
        JOIN mimic.cdm.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id IN (1321341, 1343916, 1507835, 1337860)
          AND d.drug_exposure_start_date IS NOT NULL
    """)
    run_sql(8012, "Inpatient nephrotoxin start (Vanc/PipTazo)", """
        INSERT INTO work_cohorts
        SELECT 8012, d.person_id, d.drug_exposure_start_date, d.drug_exposure_start_date
        FROM mimic.cdm.drug_exposure d
        JOIN mimic.cdm.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        JOIN mimic.cdm.visit_occurrence v ON d.visit_occurrence_id = v.visit_occurrence_id
        WHERE ca.ancestor_concept_id IN (1707687, 1746114)
          AND v.visit_concept_id IN (9201, 262)
    """)
    run_sql(8013, "Inpatient insulin/diabetes admit", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8013, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN mimic.cdm.drug_exposure d ON v.visit_occurrence_id = d.visit_occurrence_id
        JOIN mimic.cdm.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE v.visit_concept_id IN (9201, 262) AND ca.ancestor_concept_id = 21600713
    """)
    run_sql(8014, "Anticoagulated AF inpatient", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8014, v.person_id, v.visit_end_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN work_cohorts af ON af.cohort_definition_id = 405 AND af.subject_id = v.person_id
          AND af.cohort_start_date BETWEEN v.visit_start_date AND v.visit_end_date
        JOIN mimic.cdm.drug_exposure d ON v.visit_occurrence_id = d.visit_occurrence_id
        JOIN mimic.cdm.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE v.visit_concept_id IN (9201, 262) AND ca.ancestor_concept_id IN (1310149, 40228152, 21600961)
    """)
    run_sql(8015, "RBC transfusion or Hb < 7.0 g/dL", """
        INSERT INTO work_cohorts
        SELECT 8015, person_id, procedure_date, procedure_date
        FROM mimic.cdm.procedure_occurrence WHERE procedure_concept_id = 4125928
        UNION ALL
        SELECT 8015, person_id, measurement_date, measurement_date
        FROM mimic.cdm.measurement
        WHERE measurement_concept_id IN (3000963, 4153000) AND value_as_number > 1 AND value_as_number < 7.0
    """)

    # Timestamped lab outcomes
    run_sql(8020, "Lab Hyperkalemia (K+ >= 5.5 mEq/L)", """
        INSERT INTO work_cohorts
        SELECT 8020, person_id, measurement_date, measurement_date
        FROM mimic.cdm.measurement
        WHERE measurement_concept_id IN (3023103, 4154489, 3005456, 4207483)
          AND value_as_number >= 5.5 AND value_as_number <= 12.0
    """)
    run_sql(8021, "Lab Hypoglycemia (Glucose < 70 mg/dL)", """
        INSERT INTO work_cohorts
        SELECT 8021, person_id, measurement_date, measurement_date
        FROM mimic.cdm.measurement
        WHERE measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235)
          AND value_as_number >= 10 AND value_as_number < 70.0
    """)

    # KDIGO creatinine AKI (daily min creatinine -> >=0.3 rise in 2d or >=1.5x in 7d; Stage 2-3 >=2.0x in 7d)
    con.execute("""
        CREATE TEMP TABLE daily_cr AS
        SELECT person_id, measurement_date AS dt, MIN(value_as_number) AS min_cr, MAX(value_as_number) AS max_cr
        FROM mimic.cdm.measurement
        WHERE measurement_concept_id IN (3016723, 4013964) AND value_as_number >= 0.2 AND value_as_number <= 25.0
        GROUP BY person_id, measurement_date
    """)
    run_sql(8022, "Lab KDIGO AKI Any (Cr +0.3/48h or 1.5x/7d)", """
        INSERT INTO work_cohorts
        WITH w AS (
          SELECT person_id, dt, max_cr,
                 MIN(min_cr) OVER (PARTITION BY person_id ORDER BY dt RANGE BETWEEN INTERVAL 2 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING) AS base_2d,
                 MIN(min_cr) OVER (PARTITION BY person_id ORDER BY dt RANGE BETWEEN INTERVAL 7 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING) AS base_7d
          FROM daily_cr
        )
        SELECT 8022, person_id, dt, dt FROM w
        WHERE (base_2d IS NOT NULL AND max_cr >= base_2d + 0.3)
           OR (base_7d IS NOT NULL AND max_cr >= 1.5 * base_7d)
    """)
    run_sql(8023, "Lab KDIGO AKI Stage 2-3 (Cr >= 2.0x/7d)", """
        INSERT INTO work_cohorts
        WITH w AS (
          SELECT person_id, dt, max_cr,
                 MIN(min_cr) OVER (PARTITION BY person_id ORDER BY dt RANGE BETWEEN INTERVAL 7 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING) AS base_7d
          FROM daily_cr
        )
        SELECT 8023, person_id, dt, dt FROM w
        WHERE base_7d IS NOT NULL AND max_cr >= 2.0 * base_7d
    """)
    con.execute("DROP TABLE daily_cr")

    # Disease-specific inpatient anchors (using visit_start_date or visit_end_date where appropriate)
    run_sql(8030, "Inpatient Pneumonia (SNOMED 255848 desc)", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8030, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN mimic.cdm.condition_occurrence co ON v.visit_occurrence_id = co.visit_occurrence_id
        JOIN mimic.cdm.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
        WHERE v.visit_concept_id IN (9201, 262) AND ca.ancestor_concept_id = 255848
    """)
    run_sql(8031, "Inpatient HF discharge alive (PL#938)", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8031, v.person_id, v.visit_end_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN work_cohorts hf ON hf.cohort_definition_id = 938 AND hf.subject_id = v.person_id
          AND hf.cohort_start_date BETWEEN v.visit_start_date AND v.visit_end_date
        LEFT JOIN mimic.cdm.death d ON v.person_id = d.person_id
        WHERE v.visit_concept_id IN (9201, 262) AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)
    """)
    run_sql(8032, "Inpatient COPD admit/discharge (PL#1271)", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8032, v.person_id, v.visit_end_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN work_cohorts c ON c.cohort_definition_id = 1271 AND c.subject_id = v.person_id
          AND c.cohort_start_date BETWEEN v.visit_start_date AND v.visit_end_date
        LEFT JOIN mimic.cdm.death d ON v.person_id = d.person_id
        WHERE v.visit_concept_id IN (9201, 262) AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)
    """)
    run_sql(8033, "Inpatient AF admit (PL#405 + 9201/262)", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8033, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN work_cohorts c ON c.cohort_definition_id = 405 AND c.subject_id = v.person_id
          AND c.cohort_start_date BETWEEN v.visit_start_date AND v.visit_end_date
        WHERE v.visit_concept_id IN (9201, 262)
    """)
    run_sql(8034, "Inpatient Cirrhosis admit (PL#710 + 9201/262)", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8034, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN work_cohorts c ON c.cohort_definition_id = 710 AND c.subject_id = v.person_id
          AND c.cohort_start_date BETWEEN v.visit_start_date AND v.visit_end_date
        WHERE v.visit_concept_id IN (9201, 262)
    """)
    run_sql(8035, "Sepsis discharge alive (PL#411 + 9201/262)", """
        INSERT INTO work_cohorts
        SELECT DISTINCT 8035, v.person_id, v.visit_end_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        JOIN work_cohorts c ON c.cohort_definition_id = 411 AND c.subject_id = v.person_id
          AND c.cohort_start_date BETWEEN v.visit_start_date AND v.visit_end_date
        LEFT JOIN mimic.cdm.death d ON v.person_id = d.person_id
        WHERE v.visit_concept_id IN (9201, 262) AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)
    """)
    run_sql(8036, "Death OR Readmission (PL#25 U Inpatient 8001)", """
        INSERT INTO work_cohorts
        SELECT 8036, subject_id, cohort_start_date, cohort_end_date
        FROM work_cohorts WHERE cohort_definition_id IN (25, 8001)
    """)
    run_sql(8037, "Inpatient admit w/o Day-0 Sepsis (PL#411)", """
        INSERT INTO work_cohorts
        SELECT 8037, v.person_id, v.visit_start_date, v.visit_end_date
        FROM mimic.cdm.visit_occurrence v
        WHERE v.visit_concept_id IN (9201, 262)
          AND NOT EXISTS (
            SELECT 1 FROM work_cohorts s
            WHERE s.cohort_definition_id = 411 AND s.subject_id = v.person_id
              AND s.cohort_start_date = v.visit_start_date
          )
    """)

    # ------------------------------------------------------------------
    # PHASE 3: Evaluate ALL 32 MIMIC-IV candidates (person-level first stay AND all-stay!)
    # ------------------------------------------------------------------
    print("\n=== PHASE 3: EVALUATING ALL 32 MIMIC-IV CANDIDATES ===", flush=True)

    # tuple: task_id, slate_group, t_cid, o_cid, tar_start, tar_end, same_stay_los_flag, timing_note, pheno_note
    tasks = [
        # 20 PRIMARY
        ("mimic_admit_to_mort_30d", "primary", 8001, 25, 0, 30, False, "CLEAN_TIMESTAMP", "Inpatient 9201/262 -> PL#25 Death [0..30d]"),
        ("mimic_admit_to_prolonged_los_7d", "primary", 8001, 8003, 0, 0, True, "CLEAN_TIMESTAMP", "Inpatient 9201/262 -> LOS > 7 days"),
        ("mimic_admit_to_icu_transfer_7d", "primary", 8004, 8005, 1, 7, False, "CLEAN_TIMESTAMP", "Ward admit (no day-0 ICU) -> visit_detail 32037 ICU [1..7d]"),
        ("mimic_discharge_to_readmit_30d", "primary", 8002, 8001, 1, 30, False, "CLEAN_TIMESTAMP", "Inpatient discharge alive -> next Inpatient 9201/262 [1..30d]"),
        ("mimic_discharge_to_mort_1y", "primary", 8002, 25, 1, 365, False, "CLEAN_TIMESTAMP", "Inpatient discharge alive -> PL#25 Death [1..365d]"),
        ("mimic_icu_to_mort_30d", "primary", 8005, 25, 0, 30, False, "CLEAN_TIMESTAMP", "ICU visit_detail 32037 -> PL#25 Death [0..30d]"),
        ("mimic_icu_to_mech_vent_7d", "primary", 8005, 8010, 1, 7, False, "CLEAN_TIMESTAMP", "ICU entry (no prior/day0 vent) -> Invasive vent proc [1..7d]"),
        ("mimic_icu_to_aki_stage23_7d", "primary", 8005, 8023, 1, 7, False, "CLEAN_TIMESTAMP", "ICU entry -> Lab KDIGO Stage 2-3 (Cr>=2x/7d) [1..7d]"),
        ("mimic_icu_to_delirium_30d", "primary", 8005, 95, 1, 30, False, "DAY0_ICD_CAUTION", "ICU entry -> PL#95 Delirium [1..30d] (check day-0 ICD stamp!)"),
        ("mimic_nephrotoxin_to_aki_30d", "primary", 8012, 8022, 1, 30, False, "CLEAN_TIMESTAMP", "Inpatient Vanc/PipTazo start -> Lab KDIGO AKI [1..30d]"),
        ("mimic_admit_to_sepsis_14d", "primary", 8037, 411, 1, 14, False, "DAY0_ICD_CAUTION", "Admit w/o day-0 sepsis -> PL#411 Sepsis [1..14d] (check day-0 ICD!)"),
        ("mimic_admit_to_hyperkalemia_30d", "primary", 8001, 8020, 1, 30, False, "CLEAN_TIMESTAMP", "Inpatient admit -> Lab K+ >= 5.5 mEq/L [1..30d]"),
        ("mimic_admit_to_hypoglycemia_14d", "primary", 8013, 8021, 1, 14, False, "CLEAN_TIMESTAMP", "Inpatient insulin/DM admit -> Lab Glucose < 70 mg/dL [1..14d]"),
        ("mimic_hf_to_mort_1y", "primary", 8031, 25, 1, 365, False, "CLEAN_TIMESTAMP", "Inpatient HF PL#938 discharge -> PL#25 Death [1..365d]"),
        ("mimic_copd_to_mort_or_readmit_90d", "primary", 8032, 8036, 1, 90, False, "CLEAN_TIMESTAMP", "Inpatient COPD PL#1271 discharge -> Death or Readmit [1..90d]"),
        ("mimic_pneumonia_to_mort_30d", "primary", 8030, 25, 0, 30, False, "CLEAN_TIMESTAMP", "Inpatient Pneumonia 255848 -> PL#25 Death [0..30d]"),
        ("mimic_acs_to_mort_1y", "primary", 881, 25, 1, 365, False, "CLEAN_TIMESTAMP", "PL#881 AMI -> PL#25 Death [1..365d]"),
        ("mimic_af_to_mort_1y", "primary", 8033, 25, 1, 365, False, "CLEAN_TIMESTAMP", "Inpatient AF PL#405 -> PL#25 Death [1..365d]"),
        ("mimic_major_surgery_to_mace_30d", "primary", 6010, 6011, 1, 30, False, "DAY0_ICD_CAUTION", "PlpBench 3010 MACEMNCS -> 3011 MACE [1..30d] (also check PL#1106)"),
        ("mimic_cirrhosis_to_mort_90d", "primary", 8034, 25, 0, 90, False, "CLEAN_TIMESTAMP", "Inpatient Cirrhosis PL#710 -> PL#25 Death [0..90d]"),
        # 12 BACKUPS
        ("mimic_ed_to_mort_2d", "backup", 8006, 25, 0, 2, False, "CLEAN_TIMESTAMP", "ED visit 9203 -> PL#25 Death [0..2d]"),
        ("mimic_sepsis_discharge_to_readmit_30d", "backup", 8035, 8001, 1, 30, False, "CLEAN_TIMESTAMP", "Sepsis PL#411 discharge alive -> Readmit 9201/262 [1..30d]"),
        ("mimic_stroke_to_mort_90d", "backup", 75, 25, 0, 90, False, "CLEAN_TIMESTAMP", "PL#75 Inpatient Ischemic Stroke -> PL#25 Death [0..90d]"),
        ("mimic_older_admit_to_delirium_30d", "backup", 8008, 95, 1, 30, False, "DAY0_ICD_CAUTION", "Inpatient age>=65 -> PL#95 Delirium [1..30d]"),
        ("mimic_major_surgery_to_aki_30d", "backup", 1106, 8022, 1, 30, False, "CLEAN_TIMESTAMP", "PL#1106 Major Non-Cardiac Surg -> Lab KDIGO AKI [1..30d]"),
        ("mimic_admit_to_vte_90d", "backup", 8001, 1005, 1, 90, False, "DAY0_ICD_CAUTION", "Inpatient admit -> PL#1005 VTE [1..90d] (post-admit/return)"),
        ("mimic_anticoag_to_gi_bleed_1y", "backup", 8014, 888, 1, 365, False, "CLEAN_TIMESTAMP", "AF+Antithrombotic discharge -> PL#888 GI Bleed [1..365d]"),
        ("mimic_hf_to_readmit_30d", "backup", 8031, 8001, 1, 30, False, "CLEAN_TIMESTAMP", "Inpatient HF PL#938 discharge -> Readmit [1..30d]"),
        ("mimic_ed_to_revisit_or_admit_30d", "backup", 8006, 8007, 1, 30, False, "CLEAN_TIMESTAMP", "ED visit 9203 -> ED/Inpatient return [1..30d]"),
        ("mimic_admit_to_aki_14d", "backup", 8001, 8022, 1, 14, False, "CLEAN_TIMESTAMP", "Inpatient admit -> Lab KDIGO AKI [1..14d]"),
        ("mimic_admit_to_rbc_transfusion_14d", "backup", 8001, 8015, 1, 14, False, "CLEAN_TIMESTAMP", "Inpatient admit -> RBC transfusion or Hb<7 [1..14d]"),
        ("mimic_icu_to_vasopressor_7d", "backup", 8005, 8011, 1, 7, False, "CLEAN_TIMESTAMP", "ICU entry (no day-0 vaso) -> Vasopressor start [1..7d]"),
    ]

    results = []
    for tid, grp, t_cid, o_cid, t_start, t_end, is_los, timing_note, pheno_note in tasks:
        if is_los:
            q = f"""
                WITH t_all AS (
                  SELECT subject_id, cohort_start_date AS idx_dt, cohort_end_date
                  FROM work_cohorts WHERE cohort_definition_id = {t_cid}
                ),
                t_first AS (
                  SELECT subject_id, idx_dt, cohort_end_date FROM (
                    SELECT *, ROW_NUMBER() OVER (PARTITION BY subject_id ORDER BY idx_dt) rn FROM t_all
                  ) WHERE rn = 1
                )
                SELECT
                  (SELECT COUNT(*) FROM t_all) AS all_stays,
                  (SELECT SUM(CASE WHEN DATE_DIFF('day', idx_dt, cohort_end_date) > 7 THEN 1 ELSE 0 END) FROM t_all) AS all_events,
                  COUNT(*) AS first_persons,
                  SUM(CASE WHEN DATE_DIFF('day', idx_dt, cohort_end_date) > 7 THEN 1 ELSE 0 END) AS first_events
                FROM t_first
            """
        else:
            # Exclude day-0/prior vent or vasopressor for ICU incident intervention tasks
            extra_excl = ""
            if tid in ("mimic_icu_to_mech_vent_7d", "mimic_icu_to_vasopressor_7d"):
                extra_excl = f"""
                  AND NOT EXISTS (
                    SELECT 1 FROM work_cohorts ox
                    WHERE ox.cohort_definition_id = {o_cid}
                      AND ox.subject_id = t.subject_id
                      AND ox.cohort_start_date BETWEEN t.idx_dt - INTERVAL 1 DAY AND t.idx_dt
                  )
                """
            q = f"""
                WITH t_all AS (
                  SELECT DISTINCT subject_id, cohort_start_date AS idx_dt
                  FROM work_cohorts WHERE cohort_definition_id = {t_cid}
                ),
                t_elig_all AS (
                  SELECT t.subject_id, t.idx_dt FROM t_all t WHERE 1=1 {extra_excl}
                ),
                t_first AS (
                  SELECT subject_id, MIN(idx_dt) AS idx_dt FROM t_elig_all GROUP BY subject_id
                ),
                ev_all AS (
                  SELECT t.subject_id, t.idx_dt,
                         CASE WHEN EXISTS (
                           SELECT 1 FROM work_cohorts o
                           WHERE o.cohort_definition_id = {o_cid}
                             AND o.subject_id = t.subject_id
                             AND o.cohort_start_date >= t.idx_dt + INTERVAL {t_start} DAY
                             AND o.cohort_start_date <= t.idx_dt + INTERVAL {t_end} DAY
                         ) THEN 1 ELSE 0 END AS y
                  FROM t_elig_all t
                ),
                ev_first AS (
                  SELECT t.subject_id, t.idx_dt,
                         CASE WHEN EXISTS (
                           SELECT 1 FROM work_cohorts o
                           WHERE o.cohort_definition_id = {o_cid}
                             AND o.subject_id = t.subject_id
                             AND o.cohort_start_date >= t.idx_dt + INTERVAL {t_start} DAY
                             AND o.cohort_start_date <= t.idx_dt + INTERVAL {t_end} DAY
                         ) THEN 1 ELSE 0 END AS y
                  FROM t_first t
                )
                SELECT
                  (SELECT COUNT(*) FROM ev_all) AS all_stays,
                  COALESCE((SELECT SUM(y) FROM ev_all), 0) AS all_events,
                  (SELECT COUNT(*) FROM ev_first) AS first_persons,
                  COALESCE((SELECT SUM(y) FROM ev_first), 0) AS first_events
                FROM (SELECT 1) dummy
            """
        all_stays, all_ev, first_p, first_ev = con.execute(q).fetchone()
        all_stays = int(all_stays or 0)
        all_ev = int(all_ev or 0)
        first_p = int(first_p or 0)
        first_ev = int(first_ev or 0)
        rate_first = round(100.0 * first_ev / first_p, 3) if first_p else 0.0
        rate_all = round(100.0 * all_ev / all_stays, 3) if all_stays else 0.0
        ho_first = round(first_ev * 0.10)
        ho_all = round(all_ev * 0.10)

        if first_p == 0 or all_ev == 0:
            verdict = "PHENOTYPE_EMPTY"
        elif timing_note == "DAY0_ICD_CAUTION" and ho_first < 100:
            verdict = "TIMING_OR_LOW"
        elif ho_first >= 200:
            verdict = "PASS_PRIMARY" if timing_note == "CLEAN_TIMESTAMP" else "PASS_TIMING_CHECK"
        elif ho_first >= 100 or ho_all >= 150:
            verdict = "PASS_SECONDARY" if timing_note == "CLEAN_TIMESTAMP" else "PASS_TIMING_CHECK"
        else:
            verdict = "UNDERPOWERED"

        print(f"  {tid:40s} | {verdict:17s} | 1st_p={first_p:6d} ev={first_ev:6d} (HO={ho_first:4d}, {rate_first:5.2f}%) | stays={all_stays:6d} ev={all_ev:6d} (HO={ho_all:4d})", flush=True)
        results.append({
            "task_id": tid,
            "slate_group": grp,
            "target_cid": t_cid,
            "outcome_cid": o_cid,
            "target_status": cohort_audit.get(t_cid, {}).get("status", ""),
            "outcome_status": cohort_audit.get(o_cid, {}).get("status", ""),
            "phenotype_tested": pheno_note,
            "timing_audit": timing_note,
            "tar_start": t_start,
            "tar_end": t_end,
            "first_stay_persons": first_p,
            "first_stay_events": first_ev,
            "est_heldout_first_stay": ho_first,
            "event_rate_first_pct": rate_first,
            "all_stays": all_stays,
            "all_stays_events": all_ev,
            "est_heldout_all_stays": ho_all,
            "event_rate_all_pct": rate_all,
            "mimic_verdict": verdict,
        })

    with open(args.out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)
    with open(args.out_cohorts_csv, "w", newline="", encoding="utf-8") as f:
        rows_c = list(cohort_audit.values())
        w = csv.DictWriter(f, fieldnames=list(rows_c[0].keys()))
        w.writeheader()
        w.writerows(rows_c)

    con.close()
    if os.path.exists(SCRATCH_DB):
        os.remove(SCRATCH_DB)
    print(f"\nWrote {len(results)} MIMIC-IV task feasibility results to {args.out_csv}")


if __name__ == "__main__":
    main()
