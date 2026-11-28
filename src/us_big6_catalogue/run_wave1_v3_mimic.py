"""Full TaskDiagnosticsV3 (Modules 1-7, aggregate-only, minCellCount=5) for all 60 Wave-1 PL44 tasks on MIMIC-IV v3.1 (mi-arran)."""
import argparse
import csv
import json
import math
import os
import random
import re
import time
import duckdb

MIMIC_DB = "/data/efridgeirsson/mimic-omop/data/mimic-iv-3.1-cdm.duckdb"
SCRATCH_DB = "/tmp/ptc_wave1_pl44_mimic.duckdb"
MIN_CELL = 5

STOPWORDS = {
    "of", "in", "to", "for", "the", "and", "or", "with", "without", "due", "by", "on", "at", "from",
    "disorder", "disease", "finding", "procedure", "measurement", "drug", "exposure", "unspecified",
    "other", "nos", "nec", "acute", "chronic", "primary", "secondary", "history", "initial", "subsequent",
    "stage", "type", "syndrome", "diagnosis", "episode", "patient", "patients", "adults", "adult", "persons",
    "recorded", "newly", "first", "new", "starting", "prior", "no", "non", "after", "visit", "hospital",
    "care", "requiring", "related", "associated", "induced", "left", "right", "bilateral", "general",
}


def suppress(x):
    if x is None:
        return ""
    xi = int(x)
    return -MIN_CELL if 0 < xi < MIN_CELL else xi


def build_kw_regex(items, fallback_desc):
    toks = []
    for it in (items or []):
        if it.get("is_excluded"):
            continue
        nm = (it.get("concept_name") or "").lower()
        words = [w for w in re.findall(r"[a-z]{5,}", nm) if w not in STOPWORDS]
        for w in words[:3]:
            if w not in toks:
                toks.append(w)
        if len(toks) >= 4:
            break
    if not toks and fallback_desc:
        words = [w for w in re.findall(r"[a-z]{5,}", fallback_desc.lower()) if w not in STOPWORDS]
        toks = list(dict.fromkeys(words))[:3]
    return "|".join(toks[:4])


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
    rng = random.Random(20261127)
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
                sc += logit((s_p[site] + m * p0) / (s_t[site] + m))
            if use_year:
                sc += logit((y_p[yr] + m * p0) / (y_t[yr] + m))
            if use_site and use_year:
                sc -= logit(p0)
            scores.append(sc)
        a = weighted_auc(scores, p_te, n_te)
        if a is not None:
            aucs.append(a)
    return round(sum(aucs) / len(aucs), 4) if aucs else None


def build_cs_ids(con, items):
    con.execute("DROP TABLE IF EXISTS cs_ids; DROP TABLE IF EXISTS cs_items;")
    if not items:
        con.execute("CREATE TEMP TABLE cs_ids (concept_id BIGINT, domain_id VARCHAR)")
        return []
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
    return [r[0] for r in con.execute("SELECT DISTINCT domain_id FROM cs_ids").fetchall()]


def compute_index_codes(con, task_id, role, cid, sample_tbl, items):
    doms = build_cs_ids(con, items)
    dom_map = {
        "Condition": ("condition_occurrence", "condition_concept_id", "condition_source_value", "condition_start_date"),
        "Drug": ("drug_exposure", "drug_concept_id", "drug_source_value", "drug_exposure_start_date"),
        "Procedure": ("procedure_occurrence", "procedure_concept_id", "procedure_source_value", "procedure_date"),
        "Measurement": ("measurement", "measurement_concept_id", "measurement_source_value", "measurement_date"),
        "Observation": ("observation", "observation_concept_id", "observation_source_value", "observation_date"),
        "Visit": ("visit_occurrence", "visit_concept_id", "visit_source_value", "visit_start_date"),
    }
    use_d = [d for d in doms if d in dom_map]
    if not use_d:
        return []
    n_tot = con.execute(f"SELECT COUNT(DISTINCT subject_id) FROM {sample_tbl}").fetchone()[0] or 0
    if n_tot == 0:
        return []
    parts = []
    for d in use_d:
        tbl, ccol, scol, dcol = dom_map[d]
        parts.append(f"""
            SELECT r.person_id AS subject_id, r.{ccol} AS concept_id, COALESCE(CAST(r.{scol} AS VARCHAR), '') AS sv
            FROM mimic.cdm.{tbl} r
            JOIN {sample_tbl} s ON s.subject_id = r.person_id AND r.{dcol} = s.event_dt
            JOIN cs_ids cs ON cs.concept_id = r.{ccol}
        """)
    q = f"""
        WITH hits AS ({' UNION ALL '.join(parts)})
        SELECT h.concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
               STRING_AGG(DISTINCT NULLIF(h.sv, ''), ', ') FILTER (WHERE h.sv != ''),
               COUNT(DISTINCT h.subject_id) AS n_p
        FROM hits h JOIN mimic.cdm.concept c ON c.concept_id = h.concept_id
        GROUP BY 1,2,3,4 ORDER BY n_p DESC LIMIT 8
    """
    out = []
    for r in con.execute(q).fetchall():
        out.append({
            "task_id": task_id, "role": role, "cohort_id": cid, "concept_id": r[0],
            "concept_name": r[1], "vocabulary_id": r[2], "domain_id": r[3],
            "sample_source_vals": (r[4] or "")[:80], "n_persons": suppress(r[5]),
            "pct_of_sample": round(100.0 * r[5] / n_tot, 2),
        })
    return out


def compute_orphans(con, task_id, role, cid, items, desc):
    kw = build_kw_regex(items, desc)
    if not kw:
        return []
    doms = build_cs_ids(con, items)
    doms = [d for d in doms if d in ("Condition", "Drug", "Procedure", "Measurement")]
    if not doms:
        return []
    d_in = ",".join(f"'{d}'" for d in doms)
    r = con.execute(f"""
        SELECT c.concept_id, c.concept_name, c.domain_id, c.vocabulary_id, cc.person_count
        FROM mimic_cc cc JOIN mimic.cdm.concept c ON c.concept_id = cc.concept_id
        WHERE cc.domain_id IN ({d_in}) AND c.standard_concept = 'S' AND cc.person_count >= 200
          AND REGEXP_MATCHES(LOWER(c.concept_name), '{kw}')
          AND c.concept_id NOT IN (SELECT concept_id FROM cs_ids)
        ORDER BY cc.person_count DESC LIMIT 6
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

    con.execute("""
        CREATE TABLE mimic_cc AS
        SELECT 'Condition' AS domain_id, condition_concept_id AS concept_id, COUNT(DISTINCT person_id) AS person_count FROM mimic.cdm.condition_occurrence GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
        UNION ALL
        SELECT 'Drug', drug_concept_id, COUNT(DISTINCT person_id) FROM mimic.cdm.drug_exposure GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
        UNION ALL
        SELECT 'Procedure', procedure_concept_id, COUNT(DISTINCT person_id) FROM mimic.cdm.procedure_occurrence GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
        UNION ALL
        SELECT 'Measurement', measurement_concept_id, COUNT(DISTINCT person_id) FROM mimic.cdm.measurement GROUP BY 1,2 HAVING COUNT(DISTINCT person_id) >= 200
    """)
    con.execute("CREATE TABLE vd_day_site AS SELECT person_id, visit_detail_start_date AS dt, MIN(care_site_id) AS care_site_id FROM mimic.cdm.visit_detail WHERE care_site_id IS NOT NULL GROUP BY 1,2")
    con.execute("CREATE TABLE op_max AS SELECT person_id, MAX(observation_period_end_date) AS op_end FROM mimic.cdm.observation_period GROUP BY 1")

    bundle = json.load(open(args.bundle_json, encoding="utf-8"))
    cohorts = bundle["cohorts"]
    tasks = bundle["tasks"]

    print(f"Materializing {len(cohorts)} unique Wave-1 PL44 cohorts on MIMIC-IV v3.1...", flush=True)
    t_mat = time.time()
    mat_err = {}
    for cid_s, coh in cohorts.items():
        sql_raw = coh.get("sql_duckdb", "")
        if not sql_raw or sql_raw.startswith("ERR"):
            mat_err[cid_s] = sql_raw[:120] or "empty_sql"
            continue
        sql_ren = (sql_raw
            .replace("@cdm_database_schema", "mimic.cdm")
            .replace("@vocabulary_database_schema", "mimic.cdm")
            .replace("@target_database_schema.@target_cohort_table", "work_cohorts")
            .replace("@results_database_schema", "main")
            .replace("@target_cohort_id", str(coh["cid"]))
        )
        try:
            for stmt in [x.strip() for x in sql_ren.split(";") if x.strip()]:
                con.execute(stmt)
        except Exception as e:
            mat_err[cid_s] = str(e)[:140]
    print(f"  Materialized {len(cohorts) - len(mat_err)}/{len(cohorts)} cohorts in {time.time() - t_mat:.1f}s (errors={len(mat_err)})", flush=True)
    if mat_err:
        for k, v in list(mat_err.items())[:10]:
            print(f"    ERR cid={k}: {v}", flush=True)

    summary_rows, code_rows, orphan_rows, temporal_rows, visit_rows = [], [], [], [], []
    print(f"=== RUNNING V3 (M1-M7) ON {len(tasks)} SAR TASKS ON MIMIC-IV v3.1 ===", flush=True)

    for t in tasks:
        tid = t["task_id"]
        tcid, ocid = int(t["pl_target_id"]), int(t["pl_outcome_id"])
        t_start, t_end = int(t["tar_start_days"]), int(t["tar_end_days"])
        okind = t["outcome_kind"]
        rm_prior = bool(t.get("remove_prior_outcome", True))
        t["priority"] = t.get("big6_tier", "")
        t0 = time.time()

        if str(tcid) in mat_err or str(ocid) in mat_err:
            err = f"T:{mat_err.get(str(tcid),'')} O:{mat_err.get(str(ocid),'')}".strip()
            summary_rows.append({
                "task_id": tid, "priority": t["priority"], "database": "mimic_iv", "outcome_kind": okind,
                "tar_start": t_start, "tar_end": t_end, "raw_target_persons": 0, "population": 0, "events": 0,
                "event_rate_pct": 0.0, "median_age": "", "pct_female": "", "early_d1_7_pct": "", "early_ratio": "",
                "pct_complete_noncase": "", "pct_true_ltfu": "", "pct_competing_death": "",
                "yr_auc": "", "unit_yr_auc": "", "pct_outcome_on_admit_day0": "",
                "top_target_code": "", "top_outcome_code": "", "n_orphan_candidates": 0,
                "m7_summary": err, "v3_flags": "cohort-sql-error", "v3_verdict": "SQL_ERROR",
            })
            continue

        con.execute("DROP TABLE IF EXISTS diag_ev; DROP TABLE IF EXISTS samp_t; DROP TABLE IF EXISTS samp_o;")
        # Note: MIMIC-IV has washout=0 (hospital EHR without continuous outpatient enrollment)
        con.execute(f"""
            CREATE TEMP TABLE diag_ev AS
            WITH t_first AS (
              SELECT subject_id, MIN(cohort_start_date) AS idx_dt
              FROM work_cohorts WHERE cohort_definition_id = {tcid} GROUP BY subject_id
            ),
            t_elig AS (
              SELECT t.subject_id, t.idx_dt, p.gender_concept_id,
                     (EXTRACT(YEAR FROM t.idx_dt) - p.year_of_birth)::INT AS age_at_idx,
                     EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr,
                     COALESCE(op.op_end, t.idx_dt) AS op_end
              FROM t_first t
              JOIN mimic.cdm.person p ON p.person_id = t.subject_id
              LEFT JOIN op_max op ON op.person_id = t.subject_id
              {("WHERE NOT EXISTS (SELECT 1 FROM work_cohorts ox WHERE ox.cohort_definition_id = " + str(ocid) + " AND ox.subject_id = t.subject_id AND ox.cohort_start_date < t.idx_dt + INTERVAL " + str(t_start) + " DAY)") if rm_prior else ""}
            ),
            o_first AS (
              SELECT e.subject_id, MIN(o.cohort_start_date) AS ev_dt
              FROM t_elig e JOIN work_cohorts o ON o.cohort_definition_id = {ocid} AND o.subject_id = e.subject_id
               AND o.cohort_start_date >= e.idx_dt + INTERVAL {t_start} DAY
               AND o.cohort_start_date <= e.idx_dt + INTERVAL {t_end} DAY
              GROUP BY e.subject_id
            )
            SELECT e.*, o.ev_dt,
                   CASE WHEN o.ev_dt IS NOT NULL THEN 1 ELSE 0 END AS has_event,
                   CASE WHEN o.ev_dt IS NOT NULL THEN DATE_DIFF('day', e.idx_dt + INTERVAL {t_start} DAY, o.ev_dt) + 1 ELSE NULL END AS tar_day,
                   COALESCE(vd.care_site_id, 0) AS care_site_id,
                   CASE WHEN d.death_date IS NOT NULL AND d.death_date >= e.idx_dt + INTERVAL 1 DAY AND d.death_date <= e.idx_dt + INTERVAL {t_end} DAY THEN 1 ELSE 0 END AS died_in_tar,
                   DATE_DIFF('day', e.idx_dt, e.op_end) AS follow_days
            FROM t_elig e LEFT JOIN o_first o ON e.subject_id = o.subject_id
            LEFT JOIN vd_day_site vd ON vd.person_id = e.subject_id AND vd.dt = e.idx_dt
            LEFT JOIN mimic.cdm.death d ON d.person_id = e.subject_id
        """)

        raw_t = con.execute(f"SELECT COUNT(DISTINCT subject_id) FROM work_cohorts WHERE cohort_definition_id = {tcid}").fetchone()[0] or 0
        s = con.execute(f"""
            SELECT COUNT(*) pop, SUM(has_event) ev, ROUND(MEDIAN(age_at_idx),1),
                   ROUND(100.0 * SUM(CASE WHEN gender_concept_id = 8532 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1),
                   SUM(CASE WHEN has_event=1 AND tar_day<=7 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN has_event=0 AND died_in_tar=1 THEN 1 ELSE 0 END),
                   SUM(CASE WHEN has_event=0 AND follow_days >= {t_end} THEN 1 ELSE 0 END),
                   SUM(CAST(CASE WHEN has_event=1 THEN GREATEST(1, tar_day) ELSE {max(1, t_end - t_start + 1)} END AS BIGINT))
            FROM diag_ev
        """).fetchone()
        pop, ev, med_age, pct_fem, d1_7, comp_d, comp_nc, p_days = s
        pop, ev = int(pop or 0), int(ev or 0)
        early_share = (d1_7 / ev) if ev > 0 else 0.0
        const_share = min(1.0, 7.0 * pop / max(1, p_days or 1)) if pop > 0 else 0.0
        early_ratio = round(early_share / const_share, 2) if (ev >= 10 and (t_end - t_start + 1) >= 31 and const_share > 0) else None

        con.execute("CREATE TEMP TABLE samp_t AS SELECT subject_id, idx_dt AS event_dt FROM diag_ev ORDER BY HASH(subject_id) LIMIT 20000")
        con.execute("CREATE TEMP TABLE samp_o AS SELECT subject_id, ev_dt AS event_dt, idx_dt FROM diag_ev WHERE has_event = 1 ORDER BY HASH(subject_id) LIMIT 5000")

        yr_auc = u_yr_auc = None
        if ev >= 20 and (pop - ev) >= 20:
            cells = con.execute("SELECT care_site_id, idx_yr, SUM(has_event)::INT, (COUNT(*) - SUM(has_event))::INT FROM diag_ev GROUP BY 1,2").fetchall()
            yr_auc = compute_grouped_auroc(cells, use_site=False, use_year=True)
            u_yr_auc = compute_grouped_auroc(cells, use_site=True, use_year=True)

        # Visit context & day-0 admission alignment (catches MIMIC discharge ICD day-0 stamping!)
        pct_vs_inpt = None
        if ev >= 5:
            vcs = con.execute("""
                WITH v AS (
                  SELECT s.subject_id, COALESCE(c.concept_name, 'Out_of_Hospital') AS vtype,
                         MAX(CASE WHEN vo.visit_start_date = s.event_dt THEN 1 ELSE 0 END) AS eq_vs
                  FROM samp_o s
                  LEFT JOIN mimic.cdm.visit_occurrence vo ON vo.person_id = s.subject_id AND s.event_dt BETWEEN vo.visit_start_date AND vo.visit_end_date
                  LEFT JOIN mimic.cdm.concept c ON c.concept_id = vo.visit_concept_id GROUP BY 1,2
                )
                SELECT vtype, COUNT(DISTINCT subject_id) n,
                       ROUND(100.0 * COUNT(DISTINCT subject_id) / NULLIF((SELECT COUNT(*) FROM samp_o),0), 1),
                       ROUND(100.0 * SUM(eq_vs) / NULLIF(COUNT(*),0), 1)
                FROM v GROUP BY 1 ORDER BY n DESC LIMIT 5
            """).fetchall()
            for vt, vn, vp, vvs in vcs:
                visit_rows.append({"task_id": tid, "visit_type": vt, "n_cases": suppress(vn), "pct_cases": vp, "pct_on_vstart": vvs})
            pct_vs_inpt = con.execute("""
                SELECT ROUND(100.0 * COUNT(DISTINCT CASE WHEN vo.visit_start_date = s.event_dt THEN s.subject_id END) / NULLIF(COUNT(DISTINCT s.subject_id), 0), 1)
                FROM samp_o s LEFT JOIN mimic.cdm.visit_occurrence vo ON vo.person_id = s.subject_id AND s.event_dt BETWEEN vo.visit_start_date AND vo.visit_end_date
                 AND vo.visit_concept_id IN (9201, 262)
            """).fetchone()[0]

        c_t = compute_index_codes(con, tid, "target", tcid, "samp_t", cohorts[str(tcid)]["concept_items"]) if pop >= 5 else []
        c_o = compute_index_codes(con, tid, "outcome", ocid, "samp_o", cohorts[str(ocid)]["concept_items"]) if ev >= 5 else []
        code_rows.extend(c_t)
        code_rows.extend(c_o)

        o_t = compute_orphans(con, tid, "target", tcid, cohorts[str(tcid)]["concept_items"], t["target_desc"])
        o_o = compute_orphans(con, tid, "outcome", ocid, cohorts[str(ocid)]["concept_items"], t["outcome_desc"])
        orphan_rows.extend(o_t)
        orphan_rows.extend(o_o)
        n_orph = len(o_t) + len(o_o)

        # Temporal profile (only for tasks with >= 25 events)
        if ev >= 25:
            n_samp = con.execute("SELECT COUNT(*) FROM samp_o").fetchone()[0]
            tp_c = con.execute(f"""
                WITH e AS (
                  SELECT s.subject_id, co.condition_concept_id AS cid,
                         CASE WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                              WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                              WHEN co.condition_start_date = s.event_dt THEN 'day0'
                              WHEN co.condition_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
                         END AS win
                  FROM samp_o s JOIN mimic.cdm.condition_occurrence co ON co.person_id = s.subject_id
                   AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
                )
                SELECT 'Condition', e.cid, c.concept_name,
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / {n_samp}, 1),
                       ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / {n_samp}, 1),
                       COUNT(DISTINCT subject_id)
                FROM e JOIN mimic.cdm.concept c ON c.concept_id = e.cid
                WHERE e.win IS NOT NULL GROUP BY 1,2,3 ORDER BY 6 DESC, 5 DESC, 8 DESC LIMIT 5
            """).fetchall()
            tp_d = con.execute(f"""
                WITH e AS (
                  SELECT s.subject_id, ca.ancestor_concept_id AS cid,
                         CASE WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                              WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                              WHEN d.drug_exposure_start_date = s.event_dt THEN 'day0'
                              WHEN d.drug_exposure_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
                         END AS win
                  FROM samp_o s JOIN mimic.cdm.drug_exposure d ON d.person_id = s.subject_id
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
                WHERE e.win IS NOT NULL GROUP BY 1,2,3 ORDER BY 6 DESC, 5 DESC, 8 DESC LIMIT 4
            """).fetchall()
            for row in tp_c + tp_d:
                temporal_rows.append({
                    "task_id": tid, "domain": row[0], "concept_id": row[1], "concept_name": row[2],
                    "pct_m365_m31": row[3], "pct_m30_m1": row[4], "pct_day0": row[5], "pct_p1_p30": row[6],
                    "any_n": suppress(row[7]),
                })

        flags = []
        if pop == 0 or ev == 0:
            flags.append("zero-events-in-mimic")
        elif ev < 100:
            flags.append("low-events(<100)")
        if yr_auc is not None and yr_auc >= 0.70:
            flags.append("year-auroc>=0.70")
        if early_ratio is not None and early_ratio > 5.0:
            flags.append("early-events-spike")
        if pct_vs_inpt is not None and pct_vs_inpt >= 85.0 and t_end <= 30 and "readmission" not in t["outcome_desc"].lower() and "hospital" not in t["outcome_desc"].lower():
            flags.append("mimic-day0-admit-icd")
        if n_orph > 0:
            flags.append(f"orphans({n_orph})")

        verdict = (
            "ZERO_OR_LOW" if ev < 100
            else "CONFOUNDING_FLAG" if (yr_auc is not None and yr_auc >= 0.70)
            else "REVIEW_FLAG" if any(f for f in flags if not f.startswith("orphans("))
            else "PASS_V3"
        )
        top_t = f"{c_t[0]['concept_name'][:32]} ({c_t[0]['pct_of_sample']:.0f}%)" if c_t else ""
        top_o = f"{c_o[0]['concept_name'][:32]} ({c_o[0]['pct_of_sample']:.0f}%)" if c_o else ""
        summary_rows.append({
            "task_id": tid, "priority": t["priority"], "database": "mimic_iv", "outcome_kind": okind,
            "tar_start": t_start, "tar_end": t_end, "raw_target_persons": suppress(raw_t),
            "population": suppress(pop), "events": suppress(ev),
            "event_rate_pct": round(100.0 * ev / max(1, pop), 3) if pop > 0 else 0.0,
            "median_age": med_age if pop > 0 else "", "pct_female": pct_fem if pop > 0 else "",
            "early_d1_7_pct": round(100.0 * early_share, 1) if ev > 0 else "",
            "early_ratio": early_ratio if early_ratio is not None else "",
            "pct_complete_noncase": round(100.0 * (comp_nc or 0) / max(1, pop), 1) if pop > 0 else "",
            "pct_true_ltfu": round(100.0 * max(0, pop - ev - (comp_nc or 0) - (comp_d or 0)) / max(1, pop), 1) if pop > 0 else "",
            "pct_competing_death": round(100.0 * (comp_d or 0) / max(1, pop), 1) if pop > 0 else "",
            "yr_auc": yr_auc if yr_auc is not None else "",
            "unit_yr_auc": u_yr_auc if u_yr_auc is not None else "",
            "pct_outcome_on_admit_day0": pct_vs_inpt if pct_vs_inpt is not None else "",
            "top_target_code": top_t, "top_outcome_code": top_o, "n_orphan_candidates": n_orph,
            "m7_summary": f"rawT={raw_t}; inptDay0={pct_vs_inpt}%; yrAUC={yr_auc}; u+yAUC={u_yr_auc}",
            "v3_flags": "; ".join(flags), "v3_verdict": verdict,
        })
        if ev >= 100:
            print(f"  {tid:10s} | {verdict:11s} | pop={pop:6d} ev={ev:5d} ({100*ev/max(1,pop):4.1f}%) | d1-7={100*early_share:4.1f}%(x{early_ratio or 0:.1f}) | yrAUC={yr_auc or -1:.3f} | inptD0={pct_vs_inpt or 0:4.1f}% | orph={n_orph} | {','.join(flags)}", flush=True)

    def dump(name, rows, fallback=None):
        cols = list(rows[0].keys()) if rows else (fallback or [])
        if not cols:
            return
        with open(os.path.join(args.out_dir, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    dump("summary_v3.csv", summary_rows)
    dump("index_codes.csv", code_rows, ["task_id","role","cohort_id","concept_id","concept_name","vocabulary_id","domain_id","sample_source_vals","n_persons","pct_of_sample"])
    dump("orphan_concepts.csv", orphan_rows, ["task_id","role","cohort_id","concept_id","concept_name","domain_id","vocabulary_id","person_count"])
    dump("temporal_profile.csv", temporal_rows, ["task_id","domain","concept_id","concept_name","pct_m365_m31","pct_m30_m1","pct_day0","pct_p1_p30","any_n"])
    dump("visit_context.csv", visit_rows, ["task_id","visit_type","n_cases","pct_cases","pct_on_vstart"])
    con.close()
    if os.path.exists(SCRATCH_DB):
        os.remove(SCRATCH_DB)
    print(f"\nDONE MIMIC-IV SAR-60 V3: {len(summary_rows)} tasks -> {args.out_dir}", flush=True)


if __name__ == "__main__":
    main()
