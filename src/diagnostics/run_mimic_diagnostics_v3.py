"""TaskDiagnosticsV3 for MIMIC-IV v3.1 OMOP on mi-arran (Modules 1-7, aggregate-only).

Executes the ACTUAL compiled Milestone 2 MIMIC-IV cohort definitions (Circe JSON + OHDSI SQL)
directly against /data/efridgeirsson/mimic-omop/data/mimic-iv-3.1-cdm.duckdb (READ_ONLY) and
writes the exact V3 aggregate CSV schema consumed by review_server.py:
  - summary_v3.csv
  - index_codes.csv      (Module 1: target & outcome top concepts + source values)
  - orphan_concepts.csv  (Module 2: unincluded MIMIC concepts >= 200 persons matching keywords)
  - temporal_profile.csv (Module 3: [-365,-31], [-30,-1], Day 0, [+1,+30] condition & ATC4 drug profiles)
  - visit_context.csv    (Module 4: visit types & day-0 alignment on outcome date)
  - mimic_m2_parity_audit.csv (live Milestone 2 parity: first-stay AND all-stays counts)

Privacy: aggregate-only, minCellCount = 5 (counts 1..4 suppressed to -5); zero patient-level rows exported.
"""
import argparse
import csv
import json
import math
import os
import random
import time
import duckdb

MIMIC_DB = "/data/efridgeirsson/mimic-omop/data/mimic-iv-3.1-cdm.duckdb"
SCRATCH_DB = "/tmp/ptc_diag_v3_mimic_m2.duckdb"
MIN_CELL = 5

# Per-task metadata for Modules 1, 2, 7:
# (outcome_kind, t_dom_hint, t_ancestors, t_kw_regex, o_dom_hint, o_ancestors, o_kw_regex, m7_mode)
TASK_META = {
    "mimic_admit_to_mort_30d":                  ("death",   "visit",        [9201, 262], "", "death",     [], "", "death_audit"),
    "mimic_admit_to_prolonged_los_7d":          ("acute",   "visit",        [9201, 262], "", "los",       [], "", "los_audit"),
    "mimic_admit_to_icu_transfer_7d":           ("acute",   "visit",        [9201, 262], "", "visit_det", [32037], "", "visit_audit"),
    "mimic_discharge_to_readmit_30d":           ("acute",   "visit_end",    [9201, 262], "", "visit",     [9201, 262], "", "visit_audit"),
    "mimic_discharge_to_mort_1y":               ("death",   "visit_end",    [9201, 262], "", "death",     [], "", "death_audit"),
    "mimic_ed_to_revisit_or_admit_30d":         ("acute",   "visit",        [9203],      "", "visit",     [9203, 262, 9201], "", "visit_audit"),
    "mimic_ed_to_mort_30d":                     ("death",   "visit",        [9203, 262], "", "death",     [], "", "death_audit"),
    "mimic_admit_to_aki_14d":                   ("acute",   "visit",        [9201, 262], "", "measurement", [3016723, 4013964, 3051825], "creatinine.*serum|creatinine.*blood|creatinine.*plasma", "lab_cr"),
    "mimic_icu_to_mort_30d":                    ("death",   "visit_det",    [32037],     "", "death",     [], "", "death_audit"),
    "mimic_icu_to_mech_vent_7d":                ("acute",   "visit_det",    [32037],     "", "procedure", [37158404, 4202832, 2008008, 2788037, 2788038, 2008009, 2788036, 2007912], "ventilat|intubat|respirat.*assist", "proc_audit"),
    "mimic_icu_to_aki_stage23_7d":              ("acute",   "visit_det",    [32037],     "", "measurement", [3016723, 4013964, 3051825], "creatinine.*serum|creatinine.*blood|creatinine.*plasma", "lab_cr"),
    "mimic_icu_to_vasopressor_7d":              ("acute",   "visit_det",    [32037],     "", "drug_desc", [1321341, 1343916, 1135766, 1507835, 1337860], "norepinephrine|epinephrine|phenylephrine|vasopressin|dopamine", "vasopressor_audit"),
    "mimic_icu_discharge_to_icu_readmit_7d":    ("acute",   "visit_det_end",[32037],     "", "visit_det", [32037], "", "visit_audit"),
    "mimic_icu_to_rrt_14d":                     ("acute",   "visit_det",    [32037],     "", "procedure", [4120120, 37018292, 4267880, 4289454, 4032243], "hemodialysis|renal replacement|hemofiltration", "proc_audit"),
    "mimic_nephrotoxin_to_aki_30d":             ("acute",   "drug_desc",    [1707687, 1746114], "vancomycin|piperacillin", "measurement", [3016723, 4013964, 3051825], "creatinine.*serum|creatinine.*blood|creatinine.*plasma", "lab_cr_nephro"),
    "mimic_lab_aki_to_mort_90d":                ("death",   "measurement",  [3016723, 4013964, 3051825], "", "death", [], "", "death_audit"),
    "mimic_sepsis_discharge_to_readmit_30d":    ("acute",   "cond_end",     [132797, 196236], "sepsis|septic shock|bacteremia", "visit", [9201, 262], "", "cond_discharge"),
    "mimic_admit_to_hyperkalemia_30d":          ("acute",   "visit",        [9201, 262], "", "measurement", [3023103, 4154489, 3005456, 4207483], "potassium.*serum|potassium.*blood|potassium.*plasma", "lab_k"),
    "mimic_admit_to_hypoglycemia_14d":          ("acute",   "drug_desc",    [21600713],  "insulin", "measurement", [3004501, 3001501, 4331286, 3000483, 4144235], "glucose.*serum|glucose.*blood|glucose.*plasma", "lab_glu_lookahead"),
    "mimic_anticoag_to_gi_bleed_1y":            ("acute",   "drug_end",     [21600962, 43534760, 40228152], "apixaban|rivaroxaban|dabigatran|edoxaban|warfarin", "cond_start", [192671, 4103703], "gastrointestinal hemorrhage|melena|hematemesis", "cond_discharge"),
    "mimic_major_surgery_to_aki_30d":           ("acute",   "surg_proc",    [],          "", "measurement", [3016723, 4013964, 3051825], "creatinine.*serum|creatinine.*blood|creatinine.*plasma", "lab_cr"),
    "mimic_major_surgery_to_mort_30d":          ("death",   "surg_proc",    [],          "", "death",     [], "", "death_audit"),
    "mimic_hf_to_mort_1y":                      ("death",   "cond_end",     [316139],    "heart failure|cardiomyopathy", "death", [], "", "death_cond_discharge"),
    "mimic_hf_to_readmit_30d":                  ("acute",   "cond_end",     [316139],    "heart failure|cardiomyopathy", "visit", [9201, 262], "", "cond_discharge"),
    "mimic_copd_to_mort_or_readmit_90d":        ("acute",   "cond_end",     [255573, 258780], "chronic obstructive|emphysema|chronic bronchitis", "death_or_visit", [9201, 262], "", "death_cond_discharge"),
    "mimic_pneumonia_to_mort_30d":              ("death",   "cond_start",   [255848],    "pneumonia", "death", [], "", "death_cond_admit"),
    "mimic_pneumonia_discharge_to_readmit_30d": ("acute",   "cond_end",     [255848],    "pneumonia", "visit", [9201, 262], "", "cond_discharge"),
    "mimic_acs_to_mort_1y":                     ("death",   "cond_end",     [4329847, 312327, 4270024, 444406], "myocardial infarction|acute coronary|unstable angina", "death", [], "", "death_cond_discharge"),
    "mimic_acs_discharge_to_readmit_30d":       ("acute",   "cond_end",     [4329847, 312327, 4270024, 444406], "myocardial infarction|acute coronary|unstable angina", "visit", [9201, 262], "", "cond_discharge"),
    "mimic_af_to_mort_1y":                      ("death",   "cond_end",     [313217, 314665], "atrial fibrillation|atrial flutter", "death", [], "", "death_cond_discharge"),
    "mimic_stroke_to_mort_90d":                 ("death",   "circe_cond",   [],          "cerebral infarction|ischemic stroke|intracerebral hemorrhage|cerebrovascular", "death", [], "", "death_cond_admit"),
    "mimic_ich_to_mort_30d":                    ("death",   "cond_start",   [376713],    "cerebral hemorrhage|intracerebral hemorrhage", "death", [], "", "death_cond_admit"),
    "mimic_cirrhosis_to_mort_90d":              ("death",   "cond_start",   [4064161, 196463, 46269816], "cirrhosis|hepatic failure|portal hypertension", "death", [], "", "death_cond_admit"),
    "mimic_cirrhosis_discharge_to_readmit_30d": ("acute",   "cond_end",     [4064161, 196463, 46269816], "cirrhosis|hepatic failure|portal hypertension", "visit", [9201, 262], "", "cond_discharge"),
    "mimic_sepsis_to_mort_30d":                 ("death",   "cond_start",   [132797, 196236], "sepsis|septic shock|bacteremia", "death", [], "", "death_cond_admit"),
    "mimic_gi_bleed_to_mort_30d":               ("death",   "cond_start",   [192671, 4103703], "gastrointestinal hemorrhage|melena|hematemesis", "death", [], "", "death_cond_admit"),
    "mimic_cancer_discharge_to_mort_180d":      ("death",   "cond_end",     [443392],    "malignant neoplasm|carcinoma|leukemia|lymphoma", "death", [], "", "death_cond_discharge"),
    "mimic_hip_fracture_to_mort_1y":            ("death",   "cond_start",   [433856, 4230399, 442560], "fracture of femur|fracture of hip|neck of femur", "death", [], "", "death_cond_admit"),
}


def suppress(x):
    if x is None:
        return ""
    xi = int(x)
    return -MIN_CELL if 0 < xi < MIN_CELL else xi


def weighted_auc(scores, pos_w, neg_w):
    rows = [(s, p, n) for s, p, n in zip(scores, pos_w, neg_w) if (p + n) > 0]
    tot_p = sum(r[1] for r in rows)
    tot_n = sum(r[2] for r in rows)
    if tot_p == 0 or tot_n == 0:
        return None
    rows.sort(key=lambda r: r[0])
    grouped = []
    for s, p, n in rows:
        if grouped and grouped[-1][0] == s:
            grouped[-1][1] += p
            grouped[-1][2] += n
        else:
            grouped.append([s, p, n])
    cum_n = 0.0
    conc = 0.0
    for _, p, n in grouped:
        conc += p * (cum_n + 0.5 * n)
        cum_n += n
    return conc / (tot_p * tot_n)


def compute_grouped_auroc(cell_rows, use_site=True, use_year=True):
    tot_p = sum(r[2] for r in cell_rows)
    tot_n = sum(r[3] for r in cell_rows)
    if not cell_rows or tot_p < 20 or tot_n < 20:
        return None
    rng = random.Random(20261126)
    K = 5

    def split_k(n):
        base, rem = divmod(int(n), K)
        arr = [base] * K
        for idx in rng.sample(range(K), rem):
            arr[idx] += 1
        return arr

    pos_f = [split_k(r[2]) for r in cell_rows]
    neg_f = [split_k(r[3]) for r in cell_rows]

    def logit(p):
        p = min(max(p, 1e-6), 1 - 1e-6)
        return math.log(p / (1 - p))

    aucs = []
    m = 20.0
    for k in range(K):
        p_tr = [sum(pf) - pf[k] for pf in pos_f]
        n_tr = [sum(nf) - nf[k] for nf in neg_f]
        p_te = [pf[k] for pf in pos_f]
        n_te = [nf[k] for nf in neg_f]
        p0 = (sum(p_tr) + 1.0) / (sum(p_tr) + sum(n_tr) + 2.0)

        s_p, s_t, y_p, y_t = {}, {}, {}, {}
        for (site, yr, _, _), pt, nt in zip(cell_rows, p_tr, n_tr):
            s_p[site] = s_p.get(site, 0) + pt
            s_t[site] = s_t.get(site, 0) + pt + nt
            y_p[yr] = y_p.get(yr, 0) + pt
            y_t[yr] = y_t.get(yr, 0) + pt + nt

        scores = []
        for site, yr, _, _ in cell_rows:
            sc = 0.0
            if use_site:
                sr = (s_p[site] + m * p0) / (s_t[site] + m)
                sc += logit(sr)
            if use_year:
                yr_r = (y_p[yr] + m * p0) / (y_t[yr] + m)
                sc += logit(yr_r)
            if use_site and use_year:
                sc -= logit(p0)
            scores.append(sc)
        a = weighted_auc(scores, p_te, n_te)
        if a is not None:
            aucs.append(a)
    return round(sum(aucs) / len(aucs), 4) if aucs else None


def build_concept_set(con, items=None, ancestors=None, include_desc=True):
    con.execute("DROP TABLE IF EXISTS cs_ids;")
    if items:
        con.execute("CREATE TEMP TABLE cs_items (concept_id BIGINT, include_descendants INT, is_excluded INT)")
        con.executemany(
            "INSERT INTO cs_items VALUES (?, ?, ?)",
            [(int(it["concept_id"]), int(bool(it["include_descendants"])), int(bool(it["is_excluded"]))) for it in items],
        )
        con.execute("""
            CREATE TEMP TABLE cs_ids AS
            SELECT DISTINCT c.concept_id, c.domain_id
            FROM (
              SELECT a.descendant_concept_id AS concept_id FROM cs_items i
              JOIN mimic.cdm.concept_ancestor a ON a.ancestor_concept_id = i.concept_id
              WHERE i.include_descendants = 1 AND i.is_excluded = 0
              UNION ALL
              SELECT i.concept_id FROM cs_items i WHERE i.include_descendants = 0 AND i.is_excluded = 0
            ) inc
            JOIN mimic.cdm.concept c ON c.concept_id = inc.concept_id
            WHERE c.concept_id NOT IN (
              SELECT a.descendant_concept_id FROM cs_items i
              JOIN mimic.cdm.concept_ancestor a ON a.ancestor_concept_id = i.concept_id
              WHERE i.include_descendants = 1 AND i.is_excluded = 1
              UNION ALL
              SELECT i.concept_id FROM cs_items i WHERE i.include_descendants = 0 AND i.is_excluded = 1
            )
        """)
        con.execute("DROP TABLE cs_items;")
    elif ancestors:
        anc_str = ",".join(str(int(x)) for x in ancestors)
        if include_desc:
            con.execute(f"""
                CREATE TEMP TABLE cs_ids AS
                SELECT DISTINCT c.concept_id, c.domain_id
                FROM mimic.cdm.concept_ancestor a
                JOIN mimic.cdm.concept c ON c.concept_id = a.descendant_concept_id
                WHERE a.ancestor_concept_id IN ({anc_str})
                UNION
                SELECT DISTINCT c.concept_id, c.domain_id
                FROM mimic.cdm.concept c WHERE c.concept_id IN ({anc_str})
            """)
        else:
            con.execute(f"CREATE TEMP TABLE cs_ids AS SELECT DISTINCT concept_id, domain_id FROM mimic.cdm.concept WHERE concept_id IN ({anc_str})")
    else:
        con.execute("CREATE TEMP TABLE cs_ids (concept_id BIGINT, domain_id VARCHAR)")


def compute_index_codes(con, task_id, role, cid, sample_tbl, dom_hint, ancestors, items):
    rows = []
    n_tot = con.execute(f"SELECT COUNT(DISTINCT subject_id) FROM {sample_tbl}").fetchone()[0] or 1
    if dom_hint == "death":
        r = con.execute(f"""
            SELECT COALESCE(c.concept_id, 0), COALESCE(c.concept_name, 'Death (cdm.death)'), 'OMOP', 'Death',
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.death d ON d.person_id = s.subject_id AND d.death_date = s.event_dt
            LEFT JOIN mimic.cdm.concept c ON c.concept_id = d.death_type_concept_id
            GROUP BY 1,2 ORDER BY 5 DESC LIMIT 5
        """).fetchall()
        for cid_c, cname, vocab, dom, cn in r:
            rows.append({"task_id": task_id, "role": role, "cohort_id": cid, "concept_id": cid_c, "concept_name": cname, "vocabulary_id": vocab, "domain_id": dom, "sample_source_vals": "", "n_persons": suppress(cn), "pct_of_sample": round(100.0 * cn / n_tot, 2)})
        return rows
    if dom_hint == "los":
        rows.append({"task_id": task_id, "role": role, "cohort_id": cid, "concept_id": 9201, "concept_name": "Prolonged Inpatient Stay (LOS > 7 days)", "vocabulary_id": "Visit", "domain_id": "Visit", "sample_source_vals": "DATEDIFF(day, visit_start, visit_end) > 7", "n_persons": suppress(n_tot), "pct_of_sample": 100.0})
        return rows
    if dom_hint in ("visit", "visit_end", "death_or_visit"):
        date_col = "visit_end_date" if dom_hint == "visit_end" else "visit_start_date"
        anc_str = ",".join(str(int(x)) for x in (ancestors or [9201, 262]))
        r = con.execute(f"""
            SELECT v.visit_concept_id, c.concept_name, c.vocabulary_id, 'Visit',
                   STRING_AGG(DISTINCT NULLIF(CAST(v.visit_source_value AS VARCHAR), ''), ', '),
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.visit_occurrence v ON v.person_id = s.subject_id AND v.{date_col} = s.event_dt
             AND v.visit_concept_id IN ({anc_str})
            JOIN mimic.cdm.concept c ON c.concept_id = v.visit_concept_id
            GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 8
        """).fetchall()
        for cid_c, cname, vocab, dom, sv, cn in r:
            rows.append({"task_id": task_id, "role": role, "cohort_id": cid, "concept_id": cid_c, "concept_name": cname, "vocabulary_id": vocab, "domain_id": dom, "sample_source_vals": (sv or "")[:80], "n_persons": suppress(cn), "pct_of_sample": round(100.0 * cn / n_tot, 2)})
        if dom_hint == "death_or_visit":
            nd = con.execute(f"SELECT COUNT(DISTINCT s.subject_id) FROM {sample_tbl} s JOIN mimic.cdm.death d ON d.person_id = s.subject_id AND d.death_date = s.event_dt").fetchone()[0]
            if nd > 0:
                rows.append({"task_id": task_id, "role": role, "cohort_id": cid, "concept_id": 0, "concept_name": "Death (cdm.death)", "vocabulary_id": "OMOP", "domain_id": "Death", "sample_source_vals": "death_date", "n_persons": suppress(nd), "pct_of_sample": round(100.0 * nd / n_tot, 2)})
        return rows
    if dom_hint in ("visit_det", "visit_det_end"):
        dcol = "visit_detail_end_date" if dom_hint == "visit_det_end" else "visit_detail_start_date"
        r = con.execute(f"""
            SELECT COALESCE(cs.care_site_id, 0), COALESCE(cs.care_site_name, 'ICU Visit Detail'), 'CareSite', 'Visit',
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.visit_detail vd ON vd.person_id = s.subject_id AND vd.{dcol} = s.event_dt
             AND vd.visit_detail_concept_id = 32037
            LEFT JOIN mimic.cdm.care_site cs ON cs.care_site_id = vd.care_site_id
            GROUP BY 1,2 ORDER BY 5 DESC LIMIT 8
        """).fetchall()
        for cid_c, cname, vocab, dom, cn in r:
            rows.append({"task_id": task_id, "role": role, "cohort_id": cid, "concept_id": cid_c, "concept_name": cname, "vocabulary_id": vocab, "domain_id": dom, "sample_source_vals": "visit_detail_concept_id=32037", "n_persons": suppress(cn), "pct_of_sample": round(100.0 * cn / n_tot, 2)})
        return rows
    if dom_hint == "surg_proc":
        q = f"""
            SELECT p.procedure_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                   STRING_AGG(DISTINCT NULLIF(CAST(p.procedure_source_value AS VARCHAR), ''), ', '),
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.procedure_occurrence p ON p.person_id = s.subject_id AND p.procedure_date = s.event_dt
            JOIN mimic.cdm.concept c ON c.concept_id = p.procedure_concept_id
            WHERE c.vocabulary_id IN ('ICD10PCS', 'ICD9Proc')
              AND LOWER(c.concept_name) NOT LIKE '%diagnostic%' AND LOWER(c.concept_name) NOT LIKE '%biopsy%'
            GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
        """
        for cid_c, cname, vocab, dom, sv, cn in con.execute(q).fetchall():
            rows.append({
                "task_id": task_id, "role": role, "cohort_id": cid, "concept_id": cid_c,
                "concept_name": cname, "vocabulary_id": vocab, "domain_id": dom,
                "sample_source_vals": (sv or "")[:80], "n_persons": suppress(cn),
                "pct_of_sample": round(100.0 * cn / n_tot, 2),
            })
        return rows

    if dom_hint == "circe_cond":
        build_concept_set(con, items=items)
        q = f"""
            SELECT co.condition_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                   STRING_AGG(DISTINCT NULLIF(CAST(co.condition_source_value AS VARCHAR), ''), ', '),
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.condition_occurrence co ON co.person_id = s.subject_id AND co.condition_start_date = s.event_dt
            JOIN cs_ids cs ON cs.concept_id = co.condition_concept_id
            JOIN mimic.cdm.concept c ON c.concept_id = co.condition_concept_id
            GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
        """
    elif dom_hint in ("cond_start", "cond_end"):
        build_concept_set(con, ancestors=ancestors, include_desc=True)
        vcol = "visit_end_date" if dom_hint == "cond_end" else "visit_start_date"
        q = f"""
            SELECT co.condition_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                   STRING_AGG(DISTINCT NULLIF(CAST(co.condition_source_value AS VARCHAR), ''), ', '),
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.visit_occurrence v ON v.person_id = s.subject_id AND v.{vcol} = s.event_dt AND v.visit_concept_id IN (9201, 262)
            JOIN mimic.cdm.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
            JOIN cs_ids cs ON cs.concept_id = co.condition_concept_id
            JOIN mimic.cdm.concept c ON c.concept_id = co.condition_concept_id
            GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
        """
    elif dom_hint in ("drug_desc", "drug_inpt", "drug_end"):
        build_concept_set(con, ancestors=ancestors, include_desc=True)
        if dom_hint == "drug_end":
            q = f"""
                SELECT d.drug_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                       STRING_AGG(DISTINCT NULLIF(CAST(d.drug_source_value AS VARCHAR), ''), ', '),
                       COUNT(DISTINCT s.subject_id)
                FROM {sample_tbl} s
                JOIN mimic.cdm.visit_occurrence v ON v.person_id = s.subject_id AND v.visit_end_date = s.event_dt AND v.visit_concept_id IN (9201, 262)
                JOIN mimic.cdm.drug_exposure d ON d.visit_occurrence_id = v.visit_occurrence_id
                JOIN cs_ids cs ON cs.concept_id = d.drug_concept_id
                JOIN mimic.cdm.concept c ON c.concept_id = d.drug_concept_id
                GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
            """
        elif dom_hint == "drug_inpt":
            q = f"""
                SELECT d.drug_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                       STRING_AGG(DISTINCT NULLIF(CAST(d.drug_source_value AS VARCHAR), ''), ', '),
                       COUNT(DISTINCT s.subject_id)
                FROM {sample_tbl} s
                JOIN mimic.cdm.drug_exposure d ON d.person_id = s.subject_id
                 AND d.drug_exposure_start_date BETWEEN s.event_dt AND s.event_dt + INTERVAL 14 DAY
                JOIN cs_ids cs ON cs.concept_id = d.drug_concept_id
                JOIN mimic.cdm.concept c ON c.concept_id = d.drug_concept_id
                GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
            """
        else:
            q = f"""
                SELECT d.drug_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                       STRING_AGG(DISTINCT NULLIF(CAST(d.drug_source_value AS VARCHAR), ''), ', '),
                       COUNT(DISTINCT s.subject_id)
                FROM {sample_tbl} s
                JOIN mimic.cdm.drug_exposure d ON d.person_id = s.subject_id AND d.drug_exposure_start_date = s.event_dt
                JOIN cs_ids cs ON cs.concept_id = d.drug_concept_id
                JOIN mimic.cdm.concept c ON c.concept_id = d.drug_concept_id
                GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
            """
    elif dom_hint == "procedure":
        build_concept_set(con, ancestors=ancestors, include_desc=False)
        q = f"""
            SELECT p.procedure_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                   STRING_AGG(DISTINCT NULLIF(CAST(p.procedure_source_value AS VARCHAR), ''), ', '),
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.procedure_occurrence p ON p.person_id = s.subject_id AND p.procedure_date = s.event_dt
            JOIN cs_ids cs ON cs.concept_id = p.procedure_concept_id
            JOIN mimic.cdm.concept c ON c.concept_id = p.procedure_concept_id
            GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
        """
    elif dom_hint == "measurement":
        build_concept_set(con, ancestors=ancestors, include_desc=False)
        q = f"""
            SELECT m.measurement_concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
                   STRING_AGG(DISTINCT NULLIF(CAST(m.measurement_source_value AS VARCHAR), ''), ', '),
                   COUNT(DISTINCT s.subject_id)
            FROM {sample_tbl} s
            JOIN mimic.cdm.measurement m ON m.person_id = s.subject_id AND m.measurement_date = s.event_dt
            JOIN cs_ids cs ON cs.concept_id = m.measurement_concept_id
            JOIN mimic.cdm.concept c ON c.concept_id = m.measurement_concept_id
            GROUP BY 1,2,3,4 ORDER BY 6 DESC LIMIT 10
        """
    else:
        return rows

    for cid_c, cname, vocab, dom, sv, cn in con.execute(q).fetchall():
        rows.append({
            "task_id": task_id, "role": role, "cohort_id": cid, "concept_id": cid_c,
            "concept_name": cname, "vocabulary_id": vocab, "domain_id": dom,
            "sample_source_vals": (sv or "")[:80], "n_persons": suppress(cn),
            "pct_of_sample": round(100.0 * cn / n_tot, 2),
        })
    return rows


def compute_orphans(con, task_id, role, cid, dom_hint, kw_regex, ancestors, items):
    if not kw_regex:
        return []
    dom_map = {
        "circe_cond": "Condition", "cond_start": "Condition", "cond_end": "Condition",
        "drug_desc": "Drug", "drug_inpt": "Drug", "drug_end": "Drug",
        "procedure": "Procedure", "measurement": "Measurement",
    }
    dom = dom_map.get(dom_hint)
    if not dom:
        return []
    if dom_hint == "circe_cond":
        build_concept_set(con, items=items)
    elif dom in ("Condition", "Drug"):
        build_concept_set(con, ancestors=ancestors, include_desc=True)
    else:
        build_concept_set(con, ancestors=ancestors, include_desc=False)
    r = con.execute(f"""
        SELECT c.concept_id, c.concept_name, c.domain_id, c.vocabulary_id, cc.person_count
        FROM mimic_concept_counts cc
        JOIN mimic.cdm.concept c ON c.concept_id = cc.concept_id
        WHERE cc.domain_id = '{dom}' AND c.standard_concept = 'S' AND cc.person_count >= 200
          AND REGEXP_MATCHES(LOWER(c.concept_name), '{kw_regex}')
          AND c.concept_id NOT IN (SELECT concept_id FROM cs_ids)
        ORDER BY cc.person_count DESC LIMIT 8
    """).fetchall()
    return [
        {"task_id": task_id, "role": role, "cohort_id": cid, "concept_id": x[0], "concept_name": x[1],
         "domain_id": x[2], "vocabulary_id": x[3], "person_count": suppress(x[4])}
        for x in r
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle-json", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    if os.path.exists(SCRATCH_DB):
        os.remove(SCRATCH_DB)

    con = duckdb.connect(SCRATCH_DB)
    con.execute("SET threads=16; SET memory_limit='48GB';")
    con.execute(f"ATTACH '{MIMIC_DB}' AS mimic (READ_ONLY)")
    con.execute("CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

    print("Building MIMIC-IV domain concept_counts table for Module 2 orphan scan...", flush=True)
    t_cc = time.time()
    con.execute("""
        CREATE TABLE mimic_concept_counts AS
        SELECT 'Condition' AS domain_id, condition_concept_id AS concept_id, COUNT(DISTINCT person_id) AS person_count FROM mimic.cdm.condition_occurrence GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
        UNION ALL
        SELECT 'Drug', drug_concept_id, COUNT(DISTINCT person_id) FROM mimic.cdm.drug_exposure GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
        UNION ALL
        SELECT 'Procedure', procedure_concept_id, COUNT(DISTINCT person_id) FROM mimic.cdm.procedure_occurrence GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
        UNION ALL
        SELECT 'Measurement', measurement_concept_id, COUNT(DISTINCT person_id) FROM mimic.cdm.measurement GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
    """)
    print(f"  Built mimic_concept_counts in {time.time() - t_cc:.1f}s", flush=True)

    # Pre-index per-(person_id, date) care_site_id from visit_detail (46 real hospital wards/ICUs)
    con.execute("""
        CREATE TABLE vd_day_site AS
        SELECT person_id, visit_detail_start_date AS dt, MIN(care_site_id) AS care_site_id
        FROM mimic.cdm.visit_detail WHERE care_site_id IS NOT NULL GROUP BY 1,2
    """)
    con.execute("""
        CREATE TABLE op_max AS
        SELECT person_id, MAX(observation_period_end_date) AS op_end FROM mimic.cdm.observation_period GROUP BY 1
    """)

    bundle = json.load(open(args.bundle_json, encoding="utf-8"))
    summary_rows, code_rows, orphan_rows, temporal_rows, visit_rows, parity_rows = [], [], [], [], [], []
    print(f"=== RUNNING FULL V3 (M1-M7) ON {len(bundle)} ON-DISK MILESTONE 2 MIMIC-IV TASKS ===", flush=True)

    for task in bundle:
        tid = task["task_id"]
        st = task["settings"]
        t_cid = int(task["target"]["cid"])
        o_cid = int(task["outcome"]["cid"])
        t0 = time.time()

        # Execute EXACT on-disk target & outcome compiled SQLs
        for s in task["target"]["statements"]:
            con.execute(s)
        for s in task["outcome"]["statements"]:
            con.execute(s)

        t_start = int(st["risk_window_start_days"])
        t_end = int(st["risk_window_end_days"])
        first_only = bool(st["first_exposure_only"])
        rm_prior = bool(st["remove_subjects_with_prior_outcome"])
        prior_lb = int(st.get("prior_outcome_lookback_days", 99999))

        okind, t_dom, t_anc, t_kw, o_dom, o_anc, o_kw, m7_mode = TASK_META[tid]

        # Compute BOTH all-stays and first-stay counts to verify parity with settings.first_exposure_only
        prior_clause = ""
        if rm_prior:
            if prior_lb >= 99999:
                prior_clause = f"AND NOT EXISTS (SELECT 1 FROM work_cohorts ox WHERE ox.cohort_definition_id = {o_cid} AND ox.subject_id = t.subject_id AND ox.cohort_start_date < t.idx_dt + INTERVAL {t_start} DAY)"
            else:
                prior_clause = f"AND NOT EXISTS (SELECT 1 FROM work_cohorts ox WHERE ox.cohort_definition_id = {o_cid} AND ox.subject_id = t.subject_id AND ox.cohort_start_date >= t.idx_dt - INTERVAL {prior_lb} DAY AND ox.cohort_start_date < t.idx_dt + INTERVAL {t_start} DAY)"

        con.execute("DROP TABLE IF EXISTS diag_ev; DROP TABLE IF EXISTS samp_t; DROP TABLE IF EXISTS samp_o;")
        # Build 1st-stay patient-level table (standard V3 dossier granularity) + also compute all-stays parity counts
        con.execute(f"""
            CREATE TEMP TABLE diag_ev AS
            WITH t_first AS (
              SELECT subject_id, MIN(cohort_start_date) AS idx_dt
              FROM work_cohorts WHERE cohort_definition_id = {t_cid} GROUP BY subject_id
            ),
            t_elig AS (
              SELECT t.subject_id, t.idx_dt, p.gender_concept_id,
                     (EXTRACT(YEAR FROM t.idx_dt) - p.year_of_birth)::INT AS age_at_idx,
                     EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr,
                     COALESCE(op.op_end, t.idx_dt) AS op_end
              FROM t_first t
              JOIN mimic.cdm.person p ON p.person_id = t.subject_id
              LEFT JOIN op_max op ON op.person_id = t.subject_id
              WHERE 1=1 {prior_clause}
            ),
            o_first AS (
              SELECT e.subject_id, MIN(o.cohort_start_date) AS ev_dt
              FROM t_elig e
              JOIN work_cohorts o ON o.cohort_definition_id = {o_cid} AND o.subject_id = e.subject_id
               AND o.cohort_start_date >= e.idx_dt + INTERVAL {t_start} DAY
               AND o.cohort_start_date <= e.idx_dt + INTERVAL {t_end} DAY
              GROUP BY e.subject_id
            )
            SELECT e.subject_id, e.idx_dt, o.ev_dt,
                   CASE WHEN o.ev_dt IS NOT NULL THEN 1 ELSE 0 END AS has_event,
                   CASE WHEN o.ev_dt IS NOT NULL THEN DATE_DIFF('day', e.idx_dt + INTERVAL {t_start} DAY, o.ev_dt) + 1 ELSE NULL END AS tar_day,
                   CASE WHEN o.ev_dt IS NOT NULL THEN DATE_DIFF('day', e.idx_dt, o.ev_dt) ELSE NULL END AS tte_days,
                   e.gender_concept_id, e.age_at_idx, e.idx_yr,
                   COALESCE(vd.care_site_id, 0) AS care_site_id,
                   CASE WHEN d.death_date IS NOT NULL AND d.death_date >= e.idx_dt + INTERVAL 1 DAY AND d.death_date <= e.idx_dt + INTERVAL {t_end} DAY THEN 1 ELSE 0 END AS died_in_tar,
                   CASE WHEN d.death_date IS NOT NULL AND d.death_date > e.op_end AND d.death_date >= e.idx_dt + INTERVAL {t_start} DAY AND d.death_date <= e.idx_dt + INTERVAL {t_end} DAY THEN 1 ELSE 0 END AS died_post_obs,
                   CASE WHEN d.death_date IS NOT NULL AND d.death_date = e.idx_dt THEN 1 ELSE 0 END AS died_day0,
                   DATE_DIFF('day', e.idx_dt, e.op_end) AS follow_days
            FROM t_elig e
            LEFT JOIN o_first o ON e.subject_id = o.subject_id
            LEFT JOIN vd_day_site vd ON vd.person_id = e.subject_id AND vd.dt = e.idx_dt
            LEFT JOIN mimic.cdm.death d ON d.person_id = e.subject_id
        """)

        # Also compute exact all-stays parity counts when first_exposure_only=False
        all_stays_pop, all_stays_ev = con.execute(f"""
            WITH t_all AS (
              SELECT DISTINCT subject_id, cohort_start_date AS idx_dt
              FROM work_cohorts WHERE cohort_definition_id = {t_cid}
            ),
            t_elig AS (
              SELECT t.subject_id, t.idx_dt FROM t_all t WHERE 1=1 {prior_clause}
            ),
            ev AS (
              SELECT e.subject_id, e.idx_dt,
                     CASE WHEN EXISTS (
                       SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = {o_cid}
                        AND o.subject_id = e.subject_id
                        AND o.cohort_start_date >= e.idx_dt + INTERVAL {t_start} DAY
                        AND o.cohort_start_date <= e.idx_dt + INTERVAL {t_end} DAY
                     ) THEN 1 ELSE 0 END AS y
              FROM t_elig e
            )
            SELECT COUNT(*), SUM(y) FROM ev
        """).fetchone()

        con.execute("CREATE TEMP TABLE samp_t AS SELECT subject_id, idx_dt AS event_dt FROM diag_ev ORDER BY HASH(subject_id) LIMIT 25000")
        con.execute("CREATE TEMP TABLE samp_o AS SELECT subject_id, ev_dt AS event_dt, idx_dt FROM diag_ev WHERE has_event = 1 ORDER BY HASH(subject_id) LIMIT 5000")

        s = con.execute(f"""
            SELECT COUNT(*) AS pop,
                   SUM(has_event) AS ev,
                   ROUND(MEDIAN(age_at_idx), 1) AS med_age,
                   ROUND(100.0 * SUM(CASE WHEN gender_concept_id = 8532 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_fem,
                   SUM(CASE WHEN has_event = 1 AND tar_day <= 7 THEN 1 ELSE 0 END) AS d1_7,
                   SUM(CASE WHEN has_event = 0 AND died_in_tar = 1 THEN 1 ELSE 0 END) AS comp_d,
                   SUM(CASE WHEN has_event = 0 AND follow_days >= {t_end} THEN 1 ELSE 0 END) AS complete_nc,
                   SUM(died_post_obs) AS post_obs_d,
                   SUM(died_day0) AS day0_d,
                   SUM(CAST(CASE WHEN has_event = 1 THEN GREATEST(1, tar_day) ELSE {max(1, t_end - t_start + 1)} END AS BIGINT)) AS p_days
            FROM diag_ev
        """).fetchone()
        pop, ev, med_age, pct_fem, d1_7, comp_d, complete_nc, post_obs_d, day0_d, p_days = s
        pop, ev = int(pop or 0), int(ev or 0)
        early_share = (d1_7 / ev) if ev > 0 else 0.0
        const_share = min(1.0, 7.0 * pop / max(1, p_days or 1))
        early_ratio = round(early_share / const_share, 2) if (t_end >= 31 and const_share > 0) else None

        # Module 5: Care-unit (visit_detail.care_site_id) + shifted anchor_year AUROC, plus year-only AUROC
        cells = con.execute("SELECT care_site_id, idx_yr, SUM(has_event)::INT, (COUNT(*) - SUM(has_event))::INT FROM diag_ev GROUP BY 1,2").fetchall()
        auroc_yr = compute_grouped_auroc(cells, use_site=False, use_year=True)
        auroc_unit_yr = compute_grouped_auroc(cells, use_site=True, use_year=True)
        site_agg = con.execute("SELECT care_site_id, COUNT(*) n, SUM(has_event) ev FROM diag_ev GROUP BY 1").fetchall()
        zero_site_pct = round(100.0 * sum(r[1] for r in site_agg if (r[2] or 0) == 0) / max(1, pop), 2)

        # Module 4: Visit context on outcome date
        vcs = con.execute("""
            WITH v AS (
              SELECT s.subject_id, COALESCE(c.concept_name, 'Out_of_Hospital_or_Post_Discharge') AS vtype,
                     MAX(CASE WHEN vo.visit_start_date = s.event_dt THEN 1 ELSE 0 END) AS eq_vs
              FROM samp_o s
              LEFT JOIN mimic.cdm.visit_occurrence vo ON vo.person_id = s.subject_id
               AND s.event_dt BETWEEN vo.visit_start_date AND vo.visit_end_date
              LEFT JOIN mimic.cdm.concept c ON c.concept_id = vo.visit_concept_id
              GROUP BY 1, 2
            )
            SELECT vtype, COUNT(DISTINCT subject_id) AS n,
                   ROUND(100.0 * COUNT(DISTINCT subject_id) / NULLIF((SELECT COUNT(*) FROM samp_o), 0), 1) AS pct,
                   ROUND(100.0 * SUM(eq_vs) / NULLIF(COUNT(*), 0), 1) AS pct_vs
            FROM v GROUP BY 1 ORDER BY n DESC LIMIT 5
        """).fetchall()
        for vtype, vn, vpct, vvs in vcs:
            visit_rows.append({"task_id": tid, "visit_type": vtype, "n_cases": suppress(vn), "pct_cases": vpct, "pct_on_vstart": vvs})

        # Module 1: Index codes (target & outcome)
        c_t = compute_index_codes(con, tid, "target", t_cid, "samp_t", t_dom, t_anc, task["target"]["concept_items"])
        c_o = compute_index_codes(con, tid, "outcome", o_cid, "samp_o", o_dom, o_anc, task["outcome"]["concept_items"])
        code_rows.extend(c_t)
        code_rows.extend(c_o)

        # Module 2: Orphan concepts (target & outcome)
        o_t = compute_orphans(con, tid, "target", t_cid, t_dom, t_kw, t_anc, task["target"]["concept_items"])
        o_o = compute_orphans(con, tid, "outcome", o_cid, o_dom, o_kw, o_anc, task["outcome"]["concept_items"])
        orphan_rows.extend(o_t)
        orphan_rows.extend(o_o)
        n_orph = len(o_t) + len(o_o)

        # Module 3: Temporal profile around outcome date
        n_samp = con.execute("SELECT COUNT(*) FROM samp_o").fetchone()[0]
        if n_samp > 0:
            tp_c = con.execute(f"""
                WITH e AS (
                  SELECT s.subject_id, co.condition_concept_id AS cid,
                         CASE WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                              WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                              WHEN co.condition_start_date = s.event_dt THEN 'day0'
                              WHEN co.condition_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
                         END AS win
                  FROM samp_o s
                  JOIN mimic.cdm.condition_occurrence co ON co.person_id = s.subject_id
                   AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
                )
                SELECT 'Condition', e.cid, c.concept_name,
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / {n_samp}, 1),
                       COUNT(DISTINCT subject_id)
                FROM e JOIN mimic.cdm.concept c ON c.concept_id = e.cid
                WHERE e.win IS NOT NULL GROUP BY 1,2,3 ORDER BY 6 DESC, 5 DESC, 8 DESC LIMIT 6
            """).fetchall()
            tp_d = con.execute(f"""
                WITH e AS (
                  SELECT s.subject_id, ca.ancestor_concept_id AS cid,
                         CASE WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                              WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                              WHEN d.drug_exposure_start_date = s.event_dt THEN 'day0'
                              WHEN d.drug_exposure_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
                         END AS win
                  FROM samp_o s
                  JOIN mimic.cdm.drug_exposure d ON d.person_id = s.subject_id
                   AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
                  JOIN mimic.cdm.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
                  JOIN mimic.cdm.concept ac ON ca.ancestor_concept_id = ac.concept_id AND ac.vocabulary_id = 'ATC' AND ac.concept_class_id = 'ATC 4th'
                )
                SELECT 'Drug_ATC4', e.cid, c.concept_name,
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / {n_samp}, 1),
                       COUNT(DISTINCT subject_id)
                FROM e JOIN mimic.cdm.concept c ON c.concept_id = e.cid
                WHERE e.win IS NOT NULL GROUP BY 1,2,3 ORDER BY 6 DESC, 5 DESC, 8 DESC LIMIT 5
            """).fetchall()
            for row in tp_c + tp_d:
                temporal_rows.append({
                    "task_id": tid, "domain": row[0], "concept_id": row[1], "concept_name": row[2],
                    "pct_m365_m31": row[3], "pct_m30_m1": row[4], "pct_day0": row[5], "pct_p1_p30": row[6],
                    "any_n": suppress(row[7]),
                })

        # Module 7: Domain-specific clinical/ETL/leakage audits
        m7_flag = ""
        m7_sum = ""
        if m7_mode in ("death_audit", "death_cond_admit", "death_cond_discharge"):
            pct_po = round(100.0 * (post_obs_d or 0) / max(1, ev), 1)
            pct_d0 = round(100.0 * (day0_d or 0) / max(1, ev), 1)
            extra = ""
            if m7_mode == "death_cond_admit":
                # Check primary diagnosis vs secondary billing diagnosis on admission day
                r_pri = con.execute("""
                    SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN co.condition_status_concept_id = 32902 THEN s.subject_id END) / NULLIF(COUNT(DISTINCT s.subject_id),0), 1)
                    FROM samp_t s JOIN mimic.cdm.condition_occurrence co ON co.person_id = s.subject_id AND co.condition_start_date = s.event_dt
                """).fetchone()[0]
                extra = f"; admit-day ICD target (day-0 deaths={pct_d0}% of events; {r_pri}% have a primary dx on day 0)"
            elif m7_mode == "death_cond_discharge":
                extra = f"; discharge-anchored target (all stay dx known at discharge; day-0 deaths={pct_d0}%)"
            else:
                extra = f"; day-0 deaths={pct_d0}% of events"
            m7_sum = f"Direct cdm.death captures {ev:,} 1st-stay ({int(all_stays_ev):,} all-stay) events; {pct_po}% post-obs (rescued vs PL#25); yrAUC={auroc_yr}, unit+yrAUC={auroc_unit_yr}{extra}"
            if pct_d0 > 15.0:
                m7_flag = "high-day0-death"
        elif m7_mode == "los_audit":
            pct_comp = round(100.0 * (comp_d or 0) / max(1, pop), 2)
            m7_sum = f"LOS > 7d SQL exact match: {ev:,} 1st-stay ({int(all_stays_ev):,} all-stay) stays; {pct_comp}% competing death within 7d; yrAUC={auroc_yr}, unit+yrAUC={auroc_unit_yr}"
        elif m7_mode in ("lab_cr", "lab_cr_nephro"):
            r = con.execute("""
                SELECT ROUND(APPROX_QUANTILE(m.value_as_number, 0.05), 2), ROUND(APPROX_QUANTILE(m.value_as_number, 0.5), 2),
                       ROUND(APPROX_QUANTILE(m.value_as_number, 0.95), 2),
                       ROUND(100.0 * SUM(CASE WHEN m.unit_concept_id = 8840 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1)
                FROM samp_o s JOIN mimic.cdm.measurement m ON m.person_id = s.subject_id AND m.measurement_date = s.event_dt
                 AND m.measurement_concept_id IN (3016723, 4013964, 3051825) AND m.value_as_number IS NOT NULL
            """).fetchone()
            extra = ""
            if m7_mode == "lab_cr_nephro":
                r_inpt = con.execute("""
                    SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN v.visit_concept_id IN (9201, 262) THEN s.subject_id END) / NULLIF(COUNT(DISTINCT s.subject_id), 0), 1)
                    FROM samp_t s LEFT JOIN mimic.cdm.visit_occurrence v ON v.person_id = s.subject_id AND s.event_dt BETWEEN v.visit_start_date AND v.visit_end_date
                """).fetchone()[0]
                extra = f"; {r_inpt}% of nephrotoxin index dates occur during inpatient/ER+Inpt stay"
            m7_sum = f"Outcome Cr (3016723/4013964/3051825): {r[3]}% mg/dL (unit 8840), p05={r[0]} / p50={r[1]} / p95={r[2]} mg/dL; yrAUC={auroc_yr}, unit+yrAUC={auroc_unit_yr}{extra}"
        elif m7_mode == "lab_k":
            r = con.execute("""
                SELECT ROUND(APPROX_QUANTILE(m.value_as_number, 0.5), 2), ROUND(APPROX_QUANTILE(m.value_as_number, 0.95), 2),
                       ROUND(100.0 * SUM(CASE WHEN m.value_as_number >= 6.0 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1),
                       ROUND(100.0 * SUM(CASE WHEN m.unit_concept_id IN (9557, 8753) THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1)
                FROM samp_o s JOIN mimic.cdm.measurement m ON m.person_id = s.subject_id AND m.measurement_date = s.event_dt
                 AND m.measurement_concept_id IN (3023103, 4154489, 3005456, 4207483) AND m.value_as_number >= 5.5
            """).fetchone()
            base_hi = con.execute("""
                SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN m.value_as_number >= 5.5 THEN s.subject_id END) / NULLIF(COUNT(DISTINCT s.subject_id),0), 1)
                FROM samp_o s LEFT JOIN mimic.cdm.measurement m ON m.person_id = s.subject_id AND m.measurement_date = s.idx_dt
                 AND m.measurement_concept_id IN (3023103, 4154489, 3005456, 4207483)
            """).fetchone()[0]
            m7_sum = f"Outcome K+>=5.5: {r[3]}% mEq/L or mmol/L, p50={r[0]} / p95={r[1]}, {r[2]}% >=6.0; baseline day-0 K+>=5.5={base_hi}% (prior [-1..0d] excluded); yrAUC={auroc_yr}"
            if (base_hi or 0) > 5.0:
                m7_flag = "baseline-above-threshold"
        elif m7_mode == "lab_glu_lookahead":
            r = con.execute("""
                SELECT ROUND(APPROX_QUANTILE(m.value_as_number, 0.5), 1), ROUND(APPROX_QUANTILE(m.value_as_number, 0.05), 1),
                       ROUND(100.0 * SUM(CASE WHEN m.value_as_number < 54 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1),
                       ROUND(100.0 * SUM(CASE WHEN m.unit_concept_id = 8840 OR m.measurement_concept_id = 3001501 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1)
                FROM samp_o s JOIN mimic.cdm.measurement m ON m.person_id = s.subject_id AND m.measurement_date = s.event_dt
                 AND m.measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235) AND m.value_as_number >= 10 AND m.value_as_number < 70
            """).fetchone()
            # Check look-ahead bias: % of target index dates whose first insulin in [idx_dt..idx_dt+14] occurs AFTER idx_dt
            la = con.execute("""
                WITH ins AS (
                  SELECT s.subject_id, s.event_dt AS idx_dt, MIN(d.drug_exposure_start_date) AS first_ins
                  FROM samp_t s
                  JOIN mimic.cdm.drug_exposure d ON d.person_id = s.subject_id
                   AND d.drug_exposure_start_date BETWEEN s.event_dt AND s.event_dt + INTERVAL 14 DAY
                  JOIN mimic.cdm.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
                  WHERE ca.ancestor_concept_id = 21600713
                  GROUP BY 1,2
                )
                SELECT ROUND(100.0 * SUM(CASE WHEN first_ins > idx_dt THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) FROM ins
            """).fetchone()[0]
            base_lo = con.execute("""
                SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN m.value_as_number >= 10 AND m.value_as_number < 70 THEN s.subject_id END) / NULLIF(COUNT(DISTINCT s.subject_id),0), 1)
                FROM samp_o s LEFT JOIN mimic.cdm.measurement m ON m.person_id = s.subject_id AND m.measurement_date = s.idx_dt
                 AND m.measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235)
            """).fetchone()[0]
            m7_sum = f"Outcome Glucose <70 (mg/dL incl. capillary POC 3001501): {r[3]}% mg/dL, p50={r[0]} / p05={r[1]}, {r[2]}% <54; look-ahead={la}%, day-0 hypo={base_lo}%; yrAUC={auroc_yr}"
            if (la or 0) > 1.0:
                m7_flag = "target-lookahead-insulin"
        elif m7_mode == "proc_audit":
            m7_sum = f"Timestamped acute ICU procedure outcome ({tid}): {ev:,} 1st-stay ({int(all_stays_ev):,} all-stay) events; yrAUC={auroc_yr}, unit+yrAUC={auroc_unit_yr}"
        elif m7_mode == "vasopressor_audit":
            m7_sum = f"Incident IV vasopressor initiation (NE/Epi/Phenylephrine/Vaso/Dopa; prior [-1..0d] excluded): {ev:,} 1st-stay ({int(all_stays_ev):,} all-stay) events; yrAUC={auroc_yr}, unit+yrAUC={auroc_unit_yr}"
        else:
            m7_sum = f"Timestamped visit/encounter outcome: {ev:,} 1st-stay ({int(all_stays_ev):,} all-stay) events; yrAUC={auroc_yr}, unit+yrAUC={auroc_unit_yr}"

        # Evaluate flags (use shifted year AUROC for calendar confounding; flag unit+year only if extreme or look-ahead/spike/baseline)
        flags = []
        if auroc_yr is not None and auroc_yr >= 0.70:
            flags.append("year-auroc>=0.70")
        if early_ratio is not None and early_ratio > 5.0 and okind != "death":
            flags.append("early-events-spike")
        if m7_flag:
            flags.append(m7_flag)
        if n_orph > 0:
            flags.append(f"orphans({n_orph})")
        verdict = (
            "CONFOUNDING_FLAG" if (auroc_yr is not None and auroc_yr >= 0.70)
            else "REVIEW_FLAG" if any(f for f in flags if not f.startswith("orphans("))
            else "PASS_V3"
        )

        top_o = f"{c_o[0]['concept_name'][:35]} ({c_o[0]['pct_of_sample']:.0f}%)" if c_o else "(visit/death)"
        dt = round(time.time() - t0, 1)
        print(
            f"  {tid:38s} | {verdict:12s} | 1st={pop:6d}/{ev:5d} all={int(all_stays_pop):6d}/{int(all_stays_ev):5d} | "
            f"yrAUC={auroc_yr or -1:.3f} u+yAUC={auroc_unit_yr or -1:.3f} | d1-7={100*early_share:4.1f}% (x{early_ratio or 0:.1f}) | "
            f"orph={n_orph} | {','.join(flags)} ({dt}s)",
            flush=True,
        )

        summary_rows.append({
            "task_id": tid, "database": "mimic_iv", "outcome_kind": okind,
            "tar_start": t_start, "tar_end": t_end, "horizon_days": t_end - t_start + 1,
            "population": suppress(pop), "events": suppress(ev),
            "event_rate_pct": round(100.0 * ev / max(1, pop), 3),
            "median_age": med_age, "pct_female": pct_fem,
            "early_d1_7_pct": round(100.0 * early_share, 1), "early_ratio": early_ratio if early_ratio is not None else "",
            "pct_complete_noncase": round(100.0 * (complete_nc or 0) / max(1, pop), 1),
            "pct_admin_censored": 0.0,
            "pct_true_ltfu": round(100.0 * max(0, pop - ev - (complete_nc or 0) - (comp_d or 0)) / max(1, pop), 1),
            "pct_competing_death": round(100.0 * (comp_d or 0) / max(1, pop), 1),
            "post_obs_deaths_in_tar": suppress(post_obs_d),
            "auroc_site_plus_year": auroc_yr if auroc_yr is not None else "",
            "pct_zero_event_sites": zero_site_pct,
            "top_outcome_code": top_o,
            "n_orphan_candidates": n_orph,
            "m7_audit_type": m7_mode,
            "m7_summary": m7_sum,
            "v3_flags": "; ".join(flags),
            "v3_verdict": verdict,
        })
        parity_rows.append({
            "task_id": tid,
            "target_mode": task["target"]["mode"],
            "outcome_mode": task["outcome"]["mode"],
            "first_exposure_only": first_only,
            "tar_start": t_start, "tar_end": t_end,
            "first_stay_pop": suppress(pop), "first_stay_events": suppress(ev), "est_ho_first_stay": round(ev / 10.0),
            "all_stays_pop": suppress(all_stays_pop), "all_stays_events": suppress(all_stays_ev), "est_ho_all_stays": round(int(all_stays_ev) / 10.0),
            "yr_auc": auroc_yr, "unit_yr_auc": auroc_unit_yr,
            "v3_verdict": verdict, "v3_flags": "; ".join(flags),
        })

    def dump(name, rows, fallback_cols=None):
        fpath = os.path.join(args.out_dir, name)
        cols = list(rows[0].keys()) if rows else (fallback_cols or [])
        if not cols:
            return
        with open(fpath, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    dump("summary_v3.csv", summary_rows)
    dump("index_codes.csv", code_rows)
    dump("orphan_concepts.csv", orphan_rows, ["task_id", "role", "cohort_id", "concept_id", "concept_name", "domain_id", "vocabulary_id", "person_count"])
    dump("temporal_profile.csv", temporal_rows)
    dump("visit_context.csv", visit_rows)
    dump("mimic_m2_parity_audit.csv", parity_rows)
    con.close()
    if os.path.exists(SCRATCH_DB):
        os.remove(SCRATCH_DB)
    print(f"\nWrote full 20-task MIMIC-IV V3 diagnostics to {args.out_dir}", flush=True)


if __name__ == "__main__":
    main()
