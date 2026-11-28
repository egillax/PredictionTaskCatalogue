"""Interactive local web review environment + standalone HTML builder for Milestone 1.

Features:
- Serves a fast, single-page review UI at http://127.0.0.1:8765 (pure Python stdlib).
- Also writes a self-contained offline copy to data/confirmatory_selection/review_app.html.
- Live portfolio balance dashboard (IPCI vs 20-25 target, MIMIC-IV vs 15-20 target, horizons,
  domains, info regimes, phenotype readiness, and cross-DB pairs) updating as you click Keep/Backup/Drop.
- Auto-saves decisions & notes to data/confirmatory_selection/user_decisions.json and syncs them
  back into candidate_tasks_graded.csv and candidate_tasks_graded.xlsx on demand.

Usage:
  python3 src/confirmatory/review_server.py --build-only
  python3 src/confirmatory/review_server.py --port 8765
"""
import argparse
import csv
import http.server
import json
import pathlib
import socketserver
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SEL_DIR = ROOT / "data" / "confirmatory_selection"
CSV_PATH = SEL_DIR / "candidate_tasks_graded.csv"
XLSX_PATH = SEL_DIR / "candidate_tasks_graded.xlsx"
PL_PATH = SEL_DIR / "phenotype_library_index.csv"
DECISIONS_PATH = SEL_DIR / "user_decisions.json"
HTML_PATH = SEL_DIR / "review_app.html"
DIAG_V3_DIR = SEL_DIR / "diagnostics_v3"

EXCLUDED_REF = [
    ("T2DM_to_COPD_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("Incident_HTN_to_MI_5y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("COPD_to_T2DM_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("hypertension_to_T2DM_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("Incident_HTN_to_AF_3y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("Incident_COPD_to_HF_5y", "ipci", "dev_set", "Already iterated on in campaigns v1-v5; strictly excluded from confirmatory."),
    ("dementia", "ipci", "dev_set", "Already iterated on in campaigns v1-v5 (5y); strictly excluded from IPCI confirmatory."),
    ("lungcancer", "ipci", "dev_set", "Already iterated on (3y) and underpowered (49 held-out positives in IPCI)."),
    ("readmission_30d", "ipci", "dev_set", "Already iterated on in IPCI campaigns v1-v5; kept eligible on MIMIC-IV as external replication."),
    ("Incident_HTN_to_CKD_5y", "ipci", "failed_confounded", "Practice/era coding confounding (site+year AUROC 0.979). Replaced by lab-defined eGFR."),
    ("Incident_T2DM_to_CKD_3y", "ipci", "failed_confounded", "Practice/era coding confounding on diagnosis-only CKD codes. Replaced by lab-defined eGFR."),
    ("AF_to_stroke_1y", "ipci", "failed_underpowered", "Underpowered in IPCI (15 events in dryRun_IPCI)."),
    ("MDD_to_bipolar_1y", "ipci", "failed_underpowered", "Underpowered / 0 events in IPCI dryRun."),
    ("T2DM_second_line_to_HF_1y", "ipci", "failed_underpowered", "Underpowered in IPCI (only 7 held-out positives / 56 total in dryRun)."),
]


def load_payload():
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        tasks = list(csv.DictReader(f))
    pl_lookup = {}
    if PL_PATH.exists():
        with open(PL_PATH, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                pl_lookup[str(r["cohortId"])] = {
                    "name": r.get("cohortName", ""),
                    "desc": (r.get("logicDescription", "") or "")[:240],
                    "visit": str(r.get("restrictedByVisit", "")),
                }
    decisions = {}
    if DECISIONS_PATH.exists():
        try:
            decisions = json.loads(DECISIONS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            decisions = {}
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

    # Load TaskDiagnosticsV3 (Modules 1-7) outputs per database if available
    v3_by_db = {}
    v3_meta = {"ipci_count": 0, "mimic_iv_count": 0}
    for db in ("ipci", "mimic_iv"):
        ddir = DIAG_V3_DIR / db
        sum_path = ddir / "summary_v3.csv"
        if not sum_path.exists():
            v3_by_db[db] = {}
            continue
        db_map = {}
        with open(sum_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                db_map[r["task_id"]] = {
                    "summary": r,
                    "index_codes": {"target": [], "outcome": []},
                    "orphans": [],
                    "temporal": {"Condition": [], "Drug_ATC4": []},
                    "visits": [],
                }
        idx_path = ddir / "index_codes.csv"
        if idx_path.exists():
            with open(idx_path, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    tid = r.get("task_id", "")
                    role = r.get("role", "")
                    if tid in db_map and role in ("target", "outcome"):
                        db_map[tid]["index_codes"][role].append(r)
        orp_path = ddir / "orphan_concepts.csv"
        if orp_path.exists():
            with open(orp_path, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    tid = r.get("task_id", "")
                    if tid in db_map:
                        db_map[tid]["orphans"].append(r)
        tmp_path = ddir / "temporal_profile.csv"
        if tmp_path.exists():
            with open(tmp_path, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    tid = r.get("task_id", "")
                    dom = r.get("domain", "")
                    if tid in db_map and dom in ("Condition", "Drug_ATC4"):
                        db_map[tid]["temporal"][dom].append(r)
        vis_path = ddir / "visit_context.csv"
        if vis_path.exists():
            with open(vis_path, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    tid = r.get("task_id", "")
                    if tid in db_map:
                        db_map[tid]["visits"].append(r)
        v3_by_db[db] = db_map
        v3_meta[f"{db}_count"] = len(db_map)

    for t in tasks:
        if t["database"] == "ipci" and t["task_id"] in feas_ipci:
            t["duckys_detail"] = {"kind": "ipci", **feas_ipci[t["task_id"]]}
        elif t["database"] == "mimic_iv" and t["task_id"] in feas_mimic:
            t["duckys_detail"] = {"kind": "mimic_iv", **feas_mimic[t["task_id"]]}
        else:
            t["duckys_detail"] = None
        t["v3"] = v3_by_db.get(t["database"], {}).get(t["task_id"])
        key = f"{t['database']}::{t['task_id']}"
        if key in decisions:
            entry = decisions[key]
            t["user_decision"] = entry.get("decision", "")
            t["user_notes"] = entry.get("notes", "")
            t["user_tags"] = entry.get("tags", [])
            t["user_horizon_override"] = entry.get("horizon_override", "")
            t["user_sample_override"] = entry.get("sample_override", "")
        else:
            t["user_tags"] = []
            t["user_horizon_override"] = ""
            t["user_sample_override"] = ""
    return {
        "tasks": tasks,
        "pl_lookup": pl_lookup,
        "v3_meta": v3_meta,
        "excluded": [
            {"task_id": a, "database": b, "category": c, "reason": d}
            for a, b, c, d in EXCLUDED_REF
        ],
    }


def format_notes_for_export(entry):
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
    return " | ".join(parts)


def save_decisions(decisions_dict, sync_files=False):
    DECISIONS_PATH.write_text(json.dumps(decisions_dict, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    sync_msg = "Saved user_decisions.json"
    if sync_files:
        # Update CSV directly
        with open(CSV_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            rows = list(reader)
        for r in rows:
            k = f"{r['database']}::{r['task_id']}"
            if k in decisions_dict:
                r["user_decision"] = decisions_dict[k].get("decision", "")
                r["user_notes"] = format_notes_for_export(decisions_dict[k])
        with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
        # Rebuild Excel cleanly preserving user_decisions.json
        res = subprocess.run(
            ["uv", "run", "--no-project", "--with", "openpyxl", "python3", str(ROOT / "src/confirmatory/build_graded_workbook.py")],
            capture_output=True, text=True, timeout=60,
        )
        if res.returncode == 0:
            sync_msg = "Saved & synced user_decisions.json, candidate_tasks_graded.csv, and candidate_tasks_graded.xlsx"
        else:
            sync_msg = f"Saved JSON + CSV; Excel sync error: {res.stderr.strip()[:200]}"
    return sync_msg


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Confirmatory Task Battery Reviewer — IPCI & MIMIC-IV</title>
<style>
  :root {
    --bg: #f6f7f9;
    --card: #ffffff;
    --border: #dfe3ea;
    --ink: #1b2430;
    --muted: #5c6878;
    --accent: #1f4e78;
    --accent-soft: #e8f0f8;
    --green: #1d7a46;
    --green-bg: #e4f4ea;
    --blue: #23599c;
    --blue-bg: #e7f0fb;
    --amber: #9a5b00;
    --amber-bg: #fff4dd;
    --red: #b42318;
    --red-bg: #fdeceb;
    --purple: #6938ef;
    --purple-bg: #f1ebfe;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: var(--bg); color: var(--ink); line-height: 1.45;
  }
  a { color: #175cd3; text-decoration: none; }
  a:hover { text-decoration: underline; }

  /* Sticky Top Bar */
  .topbar {
    position: sticky; top: 0; z-index: 50;
    background: #ffffff; border-bottom: 1px solid var(--border);
    padding: 10px 20px; box-shadow: 0 2px 8px rgba(15,23,42,.05);
  }
  .topbar-row {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
  }
  .title-block h1 { margin: 0; font-size: 17px; color: var(--accent); letter-spacing: -0.01em; }
  .title-block .sub { font-size: 12px; color: var(--muted); }

  .kpi-strip { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .kpi {
    background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
    padding: 6px 11px; font-size: 12px; display: flex; flex-direction: column; min-width: 155px;
  }
  .kpi strong { font-size: 15px; }
  .kpi.ok { background: var(--green-bg); border-color: #b5dfc6; }
  .kpi.ok strong { color: var(--green); }
  .kpi.warn { background: var(--amber-bg); border-color: #f3d28c; }
  .kpi.warn strong { color: var(--amber); }
  .kpi .mini { font-size: 11px; color: var(--muted); margin-top: 1px; }

  .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .btn {
    border: 1px solid var(--border); background: #fff; color: var(--ink);
    padding: 7px 12px; border-radius: 7px; font-size: 12px; font-weight: 600;
    cursor: pointer; transition: all .12s;
  }
  .btn:hover { background: #f0f3f7; }
  .btn.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  .btn.primary:hover { background: #173d5e; }
  .btn.soft { background: var(--accent-soft); color: var(--accent); border-color: #c2d7ec; }
  .status-pill {
    font-size: 11px; padding: 4px 8px; border-radius: 999px;
    background: var(--green-bg); color: var(--green); font-weight: 600;
  }
  .status-pill.offline { background: var(--amber-bg); color: var(--amber); }

  /* Tabs & Filters */
  .container { max-width: 1440px; margin: 0 auto; padding: 14px 20px 60px; }
  .tabs { display: flex; gap: 6px; border-bottom: 1px solid var(--border); margin-bottom: 12px; flex-wrap: wrap; }
  .tab {
    padding: 9px 15px; font-size: 13px; font-weight: 600; cursor: pointer;
    border: 1px solid transparent; border-bottom: none; border-radius: 8px 8px 0 0;
    color: var(--muted); background: transparent;
  }
  .tab.active {
    background: var(--card); color: var(--accent); border-color: var(--border);
    margin-bottom: -1px; padding-bottom: 10px;
  }

  .filter-bar {
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 12px; margin-bottom: 12px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
  }
  .filter-bar input[type="search"] {
    flex: 1 1 240px; padding: 7px 10px; border: 1px solid var(--border); border-radius: 7px; font-size: 13px;
  }
  .filter-bar select {
    padding: 7px 8px; border: 1px solid var(--border); border-radius: 7px; font-size: 12px; background: #fff;
  }
  .count-note { font-size: 12px; color: var(--muted); margin-left: auto; }

  /* Task Cards */
  .task-list { display: flex; flex-direction: column; gap: 8px; }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 10px;
    transition: border-color .12s, box-shadow .12s;
  }
  .card.dec-keep { border-left: 5px solid var(--green); }
  .card.dec-backup { border-left: 5px solid var(--blue); }
  .card.dec-drop { border-left: 5px solid #cbd5e1; opacity: 0.72; }
  .card.selected-focus { box-shadow: 0 0 0 2px #4c8bf5; }

  .card-head {
    display: grid; grid-template-columns: 1fr auto; gap: 12px;
    padding: 11px 14px; cursor: pointer; align-items: start;
  }
  .card-head:hover { background: #fafbfd; border-radius: 10px; }
  .head-top { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 4px; }
  .cid { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; font-weight: 700; color: var(--muted); }
  .tid { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; font-weight: 700; color: var(--ink); }
  .headline { font-size: 13.5px; color: #243040; margin: 2px 0 4px; }
  .headline .arrow { color: var(--accent); font-weight: 700; margin: 0 4px; }
  .meta-line { display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--muted); }

  /* Badges */
  .badge {
    display: inline-flex; align-items: center; padding: 2px 7px; border-radius: 999px;
    font-size: 11px; font-weight: 700; white-space: nowrap;
  }
  .g-A { background: var(--green-bg); color: var(--green); }
  .g-B { background: var(--blue-bg); color: var(--blue); }
  .g-C { background: var(--amber-bg); color: var(--amber); }
  .g-D { background: var(--red-bg); color: var(--red); }
  .rec-primary_recommend { background: #d6f1df; color: #135d34; }
  .rec-secondary_or_backup { background: #e8eef7; color: #2d4c77; }
  .rec-hold_discuss { background: #ffecc7; color: #8a4f00; }
  .h-short { background: #feece8; color: #a52d14; }
  .h-medium { background: #e6f2ff; color: #185190; }
  .h-long { background: #efe8ff; color: #5628b8; }
  .b-neutral { background: #eef1f5; color: #394657; font-weight: 600; }
  .b-xdb { background: var(--purple-bg); color: var(--purple); cursor: pointer; }
  .b-lab { background: #dff4f7; color: #0e6273; }
  .p-both_ready { background: #e2f3ea; color: #166534; }
  .p-one_ready_one_adapt { background: #e9f1fc; color: #1e4d8a; }
  .p-both_adapt { background: #fff3da; color: #8f5400; }
  .p-lab_or_custom_rule { background: #e6f4f7; color: #0e6273; }
  .dv-PASS_PRIMARY { background: #d1fae5; color: #065f46; border: 1px solid #6ee7b7; }
  .dv-PASS_SECONDARY { background: #dbeafe; color: #1e40af; border: 1px solid #93c5fd; }
  .dv-CONFOUNDING_FLAG { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
  .dv-UNDERPOWERED { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
  .dv-PHENOTYPE_EMPTY { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
  .dv-TIMING_OR_LOW { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
  .dv-PASS_TIMING_CHECK { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
  .feas-box {
    background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; padding: 9px 12px;
    font-size: 12.5px; margin-top: 10px; color: #14532d;
  }
  .feas-box.bad { background: #fef2f2; border-color: #fecaca; color: #7f1d1d; }
  .feas-box.sec { background: #eff6ff; border-color: #bfdbfe; color: #1e3a8a; }

  /* TaskDiagnosticsV3 Module 8 Dossier */
  .v3-PASS_V3 { background: #ecfdf5; color: #047857; border: 1px solid #6ee7b7; }
  .v3-REVIEW_FLAG { background: #fffbeb; color: #b45309; border: 1px solid #fcd34d; }
  .v3-CONFOUNDING_FLAG { background: #fef2f2; color: #b91c1c; border: 1px solid #fca5a5; }
  .v3-box {
    margin-top: 10px; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 9px;
    padding: 11px 13px; font-size: 12px;
  }
  .v3-box.flag-review { border-left: 4px solid #d97706; }
  .v3-box.flag-confound { border-left: 4px solid #dc2626; }
  .v3-box.flag-pass { border-left: 4px solid #059669; }
  .v3-top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
  .v3-kpis { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 8px; }
  .v3-kpi {
    background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 5px 9px; font-size: 11.5px;
  }
  .v3-kpi strong { font-size: 12.5px; color: var(--ink); }
  .v3-kpi.bad strong { color: var(--red); }
  .v3-kpi.warn strong { color: var(--amber); }
  .v3-kpi.ok strong { color: var(--green); }
  .v3-m7 {
    background: #eef6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 7px 10px;
    margin: 7px 0; color: #1e3a8a; font-size: 12px;
  }
  .censor-wrap { margin: 6px 0 9px; }
  .censor-bar {
    display: flex; height: 11px; border-radius: 999px; overflow: hidden; background: #e2e8f0;
    border: 1px solid #cbd5e1; min-width: 120px;
  }
  .cb-ev { background: #0f766e; }
  .cb-comp { background: #22c55e; }
  .cb-admin { background: #60a5fa; }
  .cb-ltfu { background: #f59e0b; }
  .cb-death { background: #64748b; }
  .censor-legend { display: flex; flex-wrap: wrap; gap: 10px; font-size: 11px; color: var(--muted); margin-top: 3px; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; vertical-align: middle; }
  .v3-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 10px; margin-top: 8px; }
  .v3-sub { background: #f9fbfd; border: 1px solid #e2e8f0; border-radius: 7px; padding: 8px 10px; }
  .v3-sub h5 { margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--accent); }
  .v3-scroll { max-height: 210px; overflow-y: auto; }
  table.mini-tbl { width: 100%; border-collapse: collapse; font-size: 11.3px; }
  table.mini-tbl th, table.mini-tbl td { padding: 4px 6px; border-bottom: 1px solid #e6ecf2; text-align: left; }
  table.mini-tbl th { background: #eef3f8; color: var(--accent); font-weight: 700; position: sticky; top: 0; }
  .src-code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 10.5px; color: #475569; }
  .num { text-align: right !important; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .heat-hi { background: #dbeafe; font-weight: 700; color: #1e3a8a; }
  .heat-med { background: #eff6ff; color: #1d4ed8; }
  .v3-pill-bar { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; align-items: center; }
  .v3-findings {
    background: #fffbeb; border: 1px solid #fde68a; border-radius: 9px; padding: 10px 14px;
    margin-bottom: 12px; font-size: 12.5px; color: #78350f;
  }
  .v3-findings ul { margin: 6px 0 0 18px; padding: 0; }
  .v3-findings li { margin: 3px 0; }

  /* Segmented Keep/Backup/Drop */
  .seg { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: #fff; }
  .seg button {
    border: none; border-right: 1px solid var(--border); background: transparent;
    padding: 6px 11px; font-size: 12px; font-weight: 600; cursor: pointer; color: var(--muted);
  }
  .seg button:last-child { border-right: none; }
  .seg button:hover { background: #f3f5f8; }
  .seg button.active-keep { background: var(--green); color: #fff; }
  .seg button.active-backup { background: var(--blue); color: #fff; }
  .seg button.active-drop { background: #64748b; color: #fff; }

  /* Expanded Body */
  .card-body {
    display: none; border-top: 1px solid var(--border); padding: 12px 16px 14px;
    background: #fbfcfd; border-radius: 0 0 10px 10px;
  }
  .card.open .card-body { display: block; }
  .detail-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 12px; }
  .detail-box {
    background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; font-size: 12.5px;
  }
  .detail-box h4 { margin: 0 0 6px; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
  .detail-box p { margin: 4px 0; }
  .warn-box {
    background: #fffaf0; border: 1px solid #f2d399; border-radius: 8px; padding: 9px 12px;
    font-size: 12.5px; margin-top: 10px; color: #5c3a00;
  }
  .pl-chip {
    display: inline-block; background: #f1f5f9; border: 1px solid #d7e0ea; border-radius: 5px;
    padding: 1px 6px; margin: 2px 4px 2px 0; font-size: 11.5px;
  }
  .notes-row { margin-top: 10px; display: flex; gap: 8px; align-items: center; }
  .notes-row input {
    flex: 1; padding: 7px 10px; border: 1px solid var(--border); border-radius: 7px; font-size: 12.5px;
  }
  .head-controls { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
  .cmt-toggle {
    border: 1px solid var(--border); background: #fff; color: var(--muted);
    padding: 4px 9px; border-radius: 7px; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }
  .cmt-toggle:hover { background: #f0f4fa; color: var(--accent); }
  .cmt-toggle.has-cmt { background: var(--accent-soft); color: var(--accent); border-color: #b7d0ea; }
  .cmt-preview {
    margin-top: 6px; padding: 5px 9px; background: #f3f7fc; border-left: 3px solid var(--accent);
    border-radius: 4px; font-size: 12px; color: #1e3a5f;
  }
  .cmt-drawer {
    display: none; border-top: 1px dashed var(--border); padding: 10px 16px 12px;
    background: #f8fafd;
  }
  .card.cmt-open .cmt-drawer, .card.open .cmt-drawer { display: block; }
  .cmt-drawer textarea {
    width: 100%; min-height: 62px; padding: 8px 10px; border: 1px solid #cbd5e1;
    border-radius: 7px; font-family: inherit; font-size: 12.5px; resize: vertical; background: #fff;
  }
  .cmt-drawer textarea:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 2px rgba(31,78,120,.12); }
  .tag-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 8px; }
  .tag-pill {
    border: 1px solid var(--border); background: #fff; color: var(--muted);
    padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer;
  }
  .tag-pill:hover { background: #eef3f9; }
  .tag-pill.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .override-row { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 8px; font-size: 12px; color: var(--muted); }
  .override-row input {
    width: 110px; padding: 4px 8px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 12px; background: #fff;
  }

  /* Tables & Balance Charts */
  table.clean { width: 100%; border-collapse: collapse; background: var(--card); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; font-size: 12.5px; }
  table.clean th, table.clean td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }
  table.clean th { background: #f1f4f9; font-weight: 700; color: var(--accent); }
  .balance-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; }
  .panel { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
  .panel h3 { margin: 0 0 10px; font-size: 14px; color: var(--accent); }
  .bar-row { display: grid; grid-template-columns: 160px 1fr 42px; gap: 8px; align-items: center; margin: 5px 0; font-size: 12px; }
  .bar-track { background: #edf1f7; border-radius: 999px; height: 10px; overflow: hidden; }
  .bar-fill { height: 100%; background: var(--accent); border-radius: 999px; }
  .bar-fill.mimic { background: #0f766e; }
  .kbd { font-family: monospace; font-size: 11px; background: #eef1f5; border: 1px solid #d1d8e0; border-radius: 4px; padding: 1px 5px; }
</style>
</head>
<body>

<div class="topbar">
  <div class="topbar-row">
    <div class="title-block">
      <h1>Confirmatory Prediction Task Reviewer</h1>
      <div class="sub">Milestone 1 — Literature-graded IPCI & MIMIC-IV battery &middot; Shortcuts: <span class="kbd">j</span>/<span class="kbd">k</span> move, <span class="kbd">1</span> keep, <span class="kbd">2</span> backup, <span class="kbd">3</span> drop, <span class="kbd">c</span> comment, <span class="kbd">Enter</span> expand</div>
    </div>
    <div class="kpi-strip" id="kpiStrip"></div>
    <div class="actions">
      <button class="btn soft" onclick="applyRecommendedDefaults()">Fill Recommended Defaults</button>
      <button class="btn" onclick="toggleExpandAll()">Expand / Collapse All</button>
      <button class="btn primary" onclick="syncToDisk()">Save & Sync Excel / CSV</button>
      <button class="btn" onclick="downloadJson()">Export JSON</button>
      <span class="status-pill" id="saveStatus">Ready</span>
    </div>
  </div>
</div>

<div class="container">
  <div class="tabs" id="tabs">
    <button class="tab active" data-tab="ipci" onclick="switchTab('ipci')">IPCI Candidates (<span id="cntIpci">0</span>)</button>
    <button class="tab" data-tab="mimic_iv" onclick="switchTab('mimic_iv')">MIMIC-IV Candidates (<span id="cntMimic">0</span>)</button>
    <button class="tab" data-tab="diagv3" onclick="switchTab('diagv3')">Phenotype Diagnostics V3 (<span id="cntV3">0</span>)</button>
    <button class="tab" data-tab="crossdb" onclick="switchTab('crossdb')">Cross-DB Shared Pairs (<span id="cntXdb">0</span>)</button>
    <button class="tab" data-tab="balance" onclick="switchTab('balance')">Live Portfolio Balance</button>
    <button class="tab" data-tab="comments" onclick="switchTab('comments')">My Comments & Overrides (<span id="cntComments">0</span>)</button>
    <button class="tab" data-tab="excluded" onclick="switchTab('excluded')">Excluded Dev / Failed (14)</button>
  </div>

  <div id="filterBar" class="filter-bar">
    <input type="search" id="q" placeholder="Search task_id, target, outcome, score, PMID, notes..." oninput="render()">
    <select id="fRec" onchange="render()">
      <option value="">All recommendations</option>
      <option value="primary_recommend">Primary recommend</option>
      <option value="secondary_or_backup">Secondary / backup</option>
      <option value="hold_discuss">Hold / discuss</option>
    </select>
    <select id="fGrade" onchange="render()">
      <option value="">All grades</option>
      <option value="AB">Grade A or B</option>
      <option value="A">Grade A only</option>
      <option value="B">Grade B only</option>
      <option value="CD">Grade C or D</option>
    </select>
    <select id="fHorizon" onchange="render()">
      <option value="">All horizons</option>
      <option value="short">Short (&le;180d)</option>
      <option value="medium">Medium (181-365d)</option>
      <option value="long">Long (&gt;365d)</option>
    </select>
    <select id="fDomain" onchange="render()"><option value="">All domains</option></select>
    <select id="fRegime" onchange="render()"><option value="">All info regimes</option></select>
    <select id="fPheno" onchange="render()">
      <option value="">All phenotype readiness</option>
      <option value="both_ready">Both ready</option>
      <option value="one_ready_one_adapt">One ready, one adapt</option>
      <option value="both_adapt">Both adapt</option>
      <option value="lab_or_custom_rule">Lab / custom rule</option>
    </select>
    <select id="fDuckys" onchange="render()">
      <option value="">All empirical feasibility</option>
      <option value="PASS_PRIMARY">Empirical: PASS PRIMARY (&ge;200 HO)</option>
      <option value="PASS_ANY">Empirical: Any PASS (&ge;100 HO)</option>
      <option value="FAIL_ANY">Empirical: Flagged / Timing / Low / Empty</option>
      <option value="UNTESTED">Not tested empirically</option>
    </select>
    <select id="fV3" onchange="render()">
      <option value="">All V3 diagnostics</option>
      <option value="PASS_V3">V3: PASS_V3</option>
      <option value="FLAGGED">V3: Review / Confounding flag</option>
      <option value="ORPHANS">V3: Has orphan candidates</option>
      <option value="HAS_V3">V3: Diagnostics available</option>
      <option value="NO_V3">V3: Not run yet</option>
    </select>
    <select id="fDec" onchange="render()">
      <option value="">All my decisions</option>
      <option value="keep">Kept</option>
      <option value="backup">Backup</option>
      <option value="drop">Dropped</option>
      <option value="undecided">Undecided</option>
      <option value="has_comment">Has comment / override</option>
    </select>
    <span class="count-note" id="shownCount"></span>
  </div>

  <div id="mainView"></div>
</div>

<script>
const BOOTSTRAP = __BOOTSTRAP_JSON__;
const IS_SERVER = window.location.protocol.startsWith("http");
const LS_KEY = "ptc_confirmatory_decisions_v1";
const QUICK_TAGS = [
  "Change horizon",
  "Check phenotype",
  "Check IPCI power",
  "Use lab definition",
  "Discuss w/ Jenna",
  "Needs SQL fallback",
];

let state = {
  tab: "ipci",
  tasks: BOOTSTRAP.tasks,
  pl: BOOTSTRAP.pl_lookup,
  v3Meta: BOOTSTRAP.v3_meta || { ipci_count: 0, mimic_iv_count: 0 },
  excluded: BOOTSTRAP.excluded,
  decisions: {}, // key: `${db}::${task_id}` -> {decision, notes, tags, horizon_override, sample_override}
  expanded: new Set(),
  commentOpen: new Set(),
  v3Filter: "all",
  focusIdx: -1,
  allExpanded: false,
};

function taskKey(t) { return `${t.database}::${t.task_id}`; }

function ensureEntry(key) {
  if (!state.decisions[key]) {
    state.decisions[key] = { decision: "", notes: "", tags: [], horizon_override: "", sample_override: "" };
  }
  const e = state.decisions[key];
  if (!Array.isArray(e.tags)) e.tags = [];
  if (e.notes == null) e.notes = "";
  if (e.horizon_override == null) e.horizon_override = "";
  if (e.sample_override == null) e.sample_override = "";
  return e;
}

function hasAnnotation(dec) {
  return Boolean((dec.notes && dec.notes.trim()) || (dec.tags && dec.tags.length) || dec.horizon_override || dec.sample_override !== "");
}

function formatAnnotationSummary(dec) {
  const parts = [];
  if (dec.tags && dec.tags.length) parts.push("[" + dec.tags.join(", ") + "]");
  if (dec.horizon_override) parts.push("Horizon → " + dec.horizon_override + "d");
  if (dec.sample_override !== "" && dec.sample_override != null) parts.push("Cap → " + dec.sample_override);
  if (dec.notes && dec.notes.trim()) parts.push(dec.notes.trim());
  return parts.join(" · ");
}

function initDecisions() {
  for (const t of state.tasks) {
    const k = taskKey(t);
    if (t.user_decision || t.user_notes || (t.user_tags && t.user_tags.length) || t.user_horizon_override || t.user_sample_override !== "") {
      state.decisions[k] = {
        decision: t.user_decision || "",
        notes: t.user_notes || "",
        tags: t.user_tags || [],
        horizon_override: t.user_horizon_override || "",
        sample_override: t.user_sample_override ?? "",
      };
    }
  }
  if (!IS_SERVER) {
    try {
      const saved = JSON.parse(localStorage.getItem(LS_KEY) || "{}");
      for (const [k, v] of Object.entries(saved)) {
        state.decisions[k] = Object.assign(ensureEntry(k), v);
      }
    } catch {}
    setStatus("Offline HTML mode (localStorage)", true);
  }
}

function getDec(t) {
  const k = taskKey(t);
  return state.decisions[k] || { decision: "", notes: "", tags: [], horizon_override: "", sample_override: "" };
}

let saveTimer = null;
function scheduleSave() {
  updateCommentBadgeCount();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => persistDecisions(false), 300);
}

function persistDecisions(syncFiles = false) {
  try { localStorage.setItem(LS_KEY, JSON.stringify(state.decisions)); } catch {}
  if (!IS_SERVER) {
    setStatus(syncFiles ? "Offline mode: use Export JSON" : "Saved in browser", true);
    return;
  }
  setStatus(syncFiles ? "Syncing Excel & CSV..." : "Saving...", false);
  fetch(syncFiles ? "/api/sync" : "/api/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(state.decisions),
  })
    .then(r => r.json())
    .then(d => setStatus(d.message || "Saved", false))
    .catch(() => setStatus("Save failed (server offline?)", true));
}

function setStatus(msg, offline) {
  const el = document.getElementById("saveStatus");
  el.textContent = msg;
  el.className = "status-pill" + (offline ? " offline" : "");
}

function setDecision(key, val, evt) {
  if (evt) evt.stopPropagation();
  const cur = ensureEntry(key);
  cur.decision = cur.decision === val ? "" : val;
  renderKPIs();
  render();
  scheduleSave();
}

function toggleTag(key, tag, evt) {
  if (evt) evt.stopPropagation();
  const cur = ensureEntry(key);
  const idx = cur.tags.indexOf(tag);
  if (idx >= 0) cur.tags.splice(idx, 1);
  else cur.tags.push(tag);
  render();
  scheduleSave();
}

function setFieldNoRerender(key, field, val) {
  const cur = ensureEntry(key);
  cur[field] = val;
  // Update inline preview & button state in-place without losing cursor focus
  const card = document.querySelector(`.card[data-key="${CSS.escape(key)}"]`);
  if (card) {
    const btn = card.querySelector(".cmt-toggle");
    const prev = card.querySelector(".cmt-preview");
    const has = hasAnnotation(cur);
    if (btn) {
      btn.classList.toggle("has-cmt", has);
      btn.textContent = has ? "💬 Edit comment" : "💬 Comment";
    }
    const txt = formatAnnotationSummary(cur);
    if (prev) {
      prev.textContent = txt;
      prev.style.display = txt ? "block" : "none";
    }
  }
  scheduleSave();
}

function toggleCommentDrawer(key, evt) {
  if (evt) evt.stopPropagation();
  if (state.commentOpen.has(key)) state.commentOpen.delete(key);
  else state.commentOpen.add(key);
  render();
  if (state.commentOpen.has(key)) {
    const ta = document.querySelector(`.card[data-key="${CSS.escape(key)}"] textarea`);
    if (ta) ta.focus();
  }
}

function updateCommentBadgeCount() {
  const cnt = state.tasks.filter(t => hasAnnotation(getDec(t))).length;
  const el = document.getElementById("cntComments");
  if (el) el.textContent = cnt;
}

function applyRecommendedDefaults() {
  const map = { primary_recommend: "keep", secondary_or_backup: "backup", hold_discuss: "drop" };
  let filled = 0;
  for (const t of state.tasks) {
    const cur = ensureEntry(taskKey(t));
    if (!cur.decision) {
      cur.decision = map[t.recommended_action] || "backup";
      filled++;
    }
  }
  if (filled === 0) {
    if (!confirm("All tasks already have a decision. Reset decisions to recommended defaults? (Your comments & tags will be kept.)")) return;
    for (const t of state.tasks) {
      const cur = ensureEntry(taskKey(t));
      cur.decision = map[t.recommended_action] || "backup";
    }
  }
  renderKPIs();
  render();
  persistDecisions(false);
}

function syncToDisk() { persistDecisions(true); }

function downloadJson() {
  const blob = new Blob([JSON.stringify(state.decisions, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "user_decisions.json";
  a.click();
}

function copyCommentsMarkdown() {
  const lines = ["# My Milestone 1 Review Notes & Overrides", ""];
  for (const db of ["ipci", "mimic_iv"]) {
    const sub = state.tasks.filter(t => t.database === db && hasAnnotation(getDec(t)));
    if (!sub.length) continue;
    lines.push(`## ${db.toUpperCase()}`);
    for (const t of sub) {
      const d = getDec(t);
      lines.push(`- \`${t.task_id}\` (${d.decision || "undecided"}): ${formatAnnotationSummary(d)}`);
    }
    lines.push("");
  }
  navigator.clipboard?.writeText(lines.join("\n")).then(
    () => setStatus("Copied Markdown summary!", !IS_SERVER),
    () => alert(lines.join("\n"))
  );
}

function toggleExpand(key) {
  if (state.expanded.has(key)) state.expanded.delete(key);
  else state.expanded.add(key);
  render();
}

function toggleExpandAll() {
  state.allExpanded = !state.allExpanded;
  const visible = getFilteredTasks();
  if (state.allExpanded) visible.forEach(t => state.expanded.add(taskKey(t)));
  else state.expanded.clear();
  render();
}

function jumpToTask(db, tid) {
  state.tab = db;
  document.getElementById("q").value = tid;
  for (const id of ["fRec","fGrade","fHorizon","fDomain","fRegime","fPheno","fDuckys","fV3","fDec"]) document.getElementById(id).value = "";
  state.expanded.add(`${db}::${tid}`);
  updateTabButtons();
  render();
}

function switchTab(tab) {
  state.tab = tab;
  state.focusIdx = -1;
  updateTabButtons();
  render();
}

function updateTabButtons() {
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === state.tab));
  const showFilters = state.tab === "ipci" || state.tab === "mimic_iv";
  document.getElementById("filterBar").style.display = showFilters ? "flex" : "none";
}

function populateDropdowns() {
  const domains = [...new Set(state.tasks.map(t => t.domain))].sort();
  const regimes = [...new Set(state.tasks.map(t => t.info_regime))].sort();
  const dSel = document.getElementById("fDomain");
  domains.forEach(d => { const o = document.createElement("option"); o.value = d; o.textContent = d; dSel.appendChild(o); });
  const rSel = document.getElementById("fRegime");
  regimes.forEach(r => { const o = document.createElement("option"); o.value = r; o.textContent = r; rSel.appendChild(o); });
  document.getElementById("cntIpci").textContent = state.tasks.filter(t => t.database === "ipci").length;
  document.getElementById("cntMimic").textContent = state.tasks.filter(t => t.database === "mimic_iv").length;
  document.getElementById("cntV3").textContent = state.tasks.filter(t => t.v3).length;
  document.getElementById("cntXdb").textContent = getCrossDbPairs().length;
  updateCommentBadgeCount();
}

function getCrossDbPairs() {
  const byKey = {};
  for (const t of state.tasks) {
    if (!t.shared_cross_db) continue;
    if (!byKey[t.shared_cross_db]) byKey[t.shared_cross_db] = { key: t.shared_cross_db, ipci: [], mimic_iv: [] };
    byKey[t.shared_cross_db][t.database].push(t);
  }
  return Object.values(byKey).filter(p => p.ipci.length && p.mimic_iv.length).sort((a,b) => a.key.localeCompare(b.key));
}

function getFilteredTasks() {
  const q = document.getElementById("q").value.trim().toLowerCase();
  const fRec = document.getElementById("fRec").value;
  const fGrade = document.getElementById("fGrade").value;
  const fHorizon = document.getElementById("fHorizon").value;
  const fDomain = document.getElementById("fDomain").value;
  const fRegime = document.getElementById("fRegime").value;
  const fPheno = document.getElementById("fPheno").value;
  const fDuckys = document.getElementById("fDuckys").value;
  const fV3 = document.getElementById("fV3").value;
  const fDec = document.getElementById("fDec").value;

  return state.tasks.filter(t => {
    if (t.database !== state.tab) return false;
    if (fRec && t.recommended_action !== fRec) return false;
    if (fGrade === "AB" && !["A","B"].includes(t.precedent_grade)) return false;
    if (fGrade === "CD" && !["C","D"].includes(t.precedent_grade)) return false;
    if ((fGrade === "A" || fGrade === "B") && t.precedent_grade !== fGrade) return false;
    if (fHorizon && t.horizon_bucket !== fHorizon) return false;
    if (fDomain && t.domain !== fDomain) return false;
    if (fRegime && t.info_regime !== fRegime) return false;
    if (fPheno && t.phenotype_availability !== fPheno) return false;
    const dv = t.duckys_verdict || "";
    if (fDuckys === "PASS_PRIMARY" && dv !== "PASS_PRIMARY") return false;
    if (fDuckys === "PASS_ANY" && !["PASS_PRIMARY","PASS_SECONDARY","PASS_TIMING_CHECK"].includes(dv)) return false;
    if (fDuckys === "FAIL_ANY" && !["CONFOUNDING_FLAG","UNDERPOWERED","PHENOTYPE_EMPTY","TIMING_OR_LOW","PASS_TIMING_CHECK"].includes(dv)) return false;
    if (fDuckys === "UNTESTED" && dv) return false;
    const v3s = t.v3 ? t.v3.summary : null;
    if (fV3 === "PASS_V3" && (!v3s || v3s.v3_verdict !== "PASS_V3")) return false;
    if (fV3 === "FLAGGED" && (!v3s || v3s.v3_verdict === "PASS_V3")) return false;
    if (fV3 === "ORPHANS" && (!v3s || Number(v3s.n_orphan_candidates || 0) <= 0)) return false;
    if (fV3 === "HAS_V3" && !v3s) return false;
    if (fV3 === "NO_V3" && v3s) return false;
    const decObj = getDec(t);
    const dec = decObj.decision;
    if (fDec === "undecided" && dec) return false;
    if (fDec === "has_comment" && !hasAnnotation(decObj)) return false;
    if (fDec && fDec !== "undecided" && fDec !== "has_comment" && dec !== fDec) return false;
    if (q) {
      const hay = [
        t.candidate_id, t.task_id, t.target_population, t.outcome, t.named_score_or_study,
        t.citation_primary, t.primary_pmid, t.domain, t.shared_cross_db,
        t.target_phenotype_source, t.outcome_phenotype_source, t.coding_and_confounding_notes,
        formatAnnotationSummary(decObj)
      ].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderKPIs() {
  const ipciKept = state.tasks.filter(t => t.database === "ipci" && getDec(t).decision === "keep");
  const mimicKept = state.tasks.filter(t => t.database === "mimic_iv" && getDec(t).decision === "keep");
  const anyDecided = Object.values(state.decisions).some(d => d.decision);
  const iList = anyDecided ? ipciKept : state.tasks.filter(t => t.database === "ipci" && t.recommended_action === "primary_recommend");
  const mList = anyDecided ? mimicKept : state.tasks.filter(t => t.database === "mimic_iv" && t.recommended_action === "primary_recommend");
  const modeLabel = anyDecided ? "Kept" : "Rec preview";

  const iShort = iList.filter(t => t.horizon_bucket === "short").length;
  const iMed = iList.filter(t => t.horizon_bucket === "medium").length;
  const iLong = iList.filter(t => t.horizon_bucket === "long").length;
  const iLab = iList.filter(t => t.info_regime === "lab_threshold_heavy").length;

  const mShort = mList.filter(t => t.horizon_bucket === "short").length;
  const mMed = mList.filter(t => t.horizon_bucket === "medium").length;
  const mLab = mList.filter(t => t.info_regime === "lab_threshold_heavy").length;

  const pairsKept = getCrossDbPairs().filter(p =>
    p.ipci.some(t => (anyDecided ? getDec(t).decision === "keep" : t.recommended_action === "primary_recommend")) &&
    p.mimic_iv.some(t => (anyDecided ? getDec(t).decision === "keep" : t.recommended_action === "primary_recommend"))
  ).length;

  const iCls = anyDecided ? (iList.length >= 20 && iList.length <= 25 ? "ok" : "warn") : "";
  const mCls = anyDecided ? (mList.length >= 15 && mList.length <= 20 ? "ok" : "warn") : "";

  document.getElementById("kpiStrip").innerHTML = `
    <div class="kpi ${iCls}">
      <span>IPCI ${modeLabel}: <strong>${iList.length}</strong> / 20–25</span>
      <span class="mini">S:${iShort} M:${iMed} L:${iLong} &middot; Lab:${iLab}</span>
    </div>
    <div class="kpi ${mCls}">
      <span>MIMIC-IV ${modeLabel}: <strong>${mList.length}</strong> / 15–20</span>
      <span class="mini">S:${mShort} M:${mMed} &middot; Lab:${mLab}</span>
    </div>
    <div class="kpi">
      <span>Cross-DB Pairs: <strong>${pairsKept}</strong> / ${getCrossDbPairs().length}</span>
      <span class="mini">${anyDecided ? `${Object.values(state.decisions).filter(d=>d.decision).length}/77 decided` : "Click 'Fill Recommended' to start"}</span>
    </div>
  `;
}

function esc(s) {
  return String(s || "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
}

function renderPlChips(idStr) {
  if (!idStr) return "";
  return idStr.split(";").map(s => s.trim()).filter(Boolean).map(id => {
    const info = state.pl[id];
    const label = info ? `#${id} ${info.name}` : `#${id}`;
    const title = info ? `${info.desc} (restrictedByVisit=${info.visit})` : "";
    return `<span class="pl-chip" title="${esc(title)}">${esc(label)}</span>`;
  }).join("");
}

function fmtSuppressed(v) {
  if (v === "" || v == null || v === "NA") return "—";
  const n = Number(v);
  if (Number.isNaN(n)) return esc(v);
  if (n === -5) return "<5";
  return n.toLocaleString();
}

function heatCls(pct) {
  const n = Number(pct);
  if (Number.isNaN(n) || n < 10) return "";
  return n >= 30 ? "heat-hi" : "heat-med";
}

function renderCensorBar(s, compact = false) {
  const ev = Math.max(0, Number(s.event_rate_pct || 0));
  const comp = Math.max(0, Number(s.pct_complete_noncase || 0));
  const adm = Math.max(0, Number(s.pct_admin_censored || 0));
  const ltfu = Math.max(0, Number(s.pct_true_ltfu || 0));
  const cd = Math.max(0, Number(s.pct_competing_death || 0));
  const tot = Math.max(1, ev + comp + adm + ltfu + cd);
  const w = x => ((x / tot) * 100).toFixed(1);
  const title = `Events ${ev}% | Complete non-cases ${comp}% | Admin censored ${adm}% | True LTFU ${ltfu}% | Competing death ${cd}% | Post-obs deaths in TAR: ${fmtSuppressed(s.post_obs_deaths_in_tar)}`;
  const bar = `<div class="censor-bar" title="${esc(title)}">
    <div class="cb-ev" style="width:${w(ev)}%"></div>
    <div class="cb-comp" style="width:${w(comp)}%"></div>
    <div class="cb-admin" style="width:${w(adm)}%"></div>
    <div class="cb-ltfu" style="width:${w(ltfu)}%"></div>
    <div class="cb-death" style="width:${w(cd)}%"></div>
  </div>`;
  if (compact) {
    return `${bar}<div style="font-size:10.5px;color:var(--muted);margin-top:2px">Comp ${comp}% · Adm ${adm}% · LTFU ${ltfu}% · Death ${cd}%</div>`;
  }
  return `<div class="censor-wrap">
    ${bar}
    <div class="censor-legend">
      <span><span class="dot cb-ev"></span>Events ${ev}%</span>
      <span><span class="dot cb-comp"></span>Complete non-cases ${comp}%</span>
      <span><span class="dot cb-admin"></span>Admin censored ${adm}%</span>
      <span><span class="dot cb-ltfu"></span>True LTFU ${ltfu}%</span>
      <span><span class="dot cb-death"></span>Competing death ${cd}%</span>
      <span><strong>Post-obs deaths in TAR:</strong> ${fmtSuppressed(s.post_obs_deaths_in_tar)}</span>
    </div>
  </div>`;
}

function renderV3Dossier(v3) {
  if (!v3 || !v3.summary) return "";
  const s = v3.summary;
  const sy = Number(s.auroc_site_plus_year);
  const syCls = Number.isNaN(sy) ? "" : (sy >= 0.70 ? "bad" : (sy >= 0.65 ? "warn" : "ok"));
  const er = Number(s.early_ratio);
  const erCls = (!Number.isNaN(er) && er >= 5.0 && Number(s.early_d1_7_pct) >= 10) ? "warn" : "";
  const boxCls = s.v3_verdict === "CONFOUNDING_FLAG" ? "flag-confound" : (s.v3_verdict === "REVIEW_FLAG" ? "flag-review" : "flag-pass");

  const mkIndexRows = rows => rows.length
    ? rows.slice(0, 8).map(r => `<tr>
        <td><strong>${esc(r.concept_name)}</strong> <span class="src-code">(${esc(r.concept_id)})</span><br><span class="src-code">${esc((r.sample_source_vals || "").slice(0, 72))}</span></td>
        <td class="num">${fmtSuppressed(r.n_persons)}</td>
        <td class="num">${esc(r.pct_of_sample)}%</td>
      </tr>`).join("")
    : `<tr><td colspan="3" style="color:var(--muted)">Event/death/demographics cohort (no separate condition/drug code list)</td></tr>`;

  const mkOrphanRows = rows => rows.length
    ? rows.slice(0, 10).map(r => `<tr>
        <td><span class="badge b-neutral">${esc(r.role)}</span></td>
        <td><strong>${esc(r.concept_name)}</strong> <span class="src-code">(${esc(r.concept_id)} · ${esc(r.vocabulary_id)})</span></td>
        <td class="num">${fmtSuppressed(r.person_count)}</td>
      </tr>`).join("")
    : `<tr><td colspan="3" style="color:var(--green)">No unincluded high-frequency orphan concepts detected.</td></tr>`;

  const mkTempRows = (rows, label) => rows.length
    ? rows.slice(0, 7).map(r => `<tr>
        <td>${esc(r.concept_name)}</td>
        <td class="num ${heatCls(r.pct_m365_m31)}">${esc(r.pct_m365_m31)}%</td>
        <td class="num ${heatCls(r.pct_m30_m1)}">${esc(r.pct_m30_m1)}%</td>
        <td class="num ${heatCls(r.pct_day0)}">${esc(r.pct_day0)}%</td>
        <td class="num ${heatCls(r.pct_p1_p30)}">${esc(r.pct_p1_p30)}%</td>
      </tr>`).join("")
    : `<tr><td colspan="5" style="color:var(--muted)">No ${esc(label)} temporal rows</td></tr>`;

  const mkVisitRows = rows => rows.length
    ? rows.map(r => `<tr>
        <td>${esc(r.visit_type)}</td>
        <td class="num">${fmtSuppressed(r.n_cases)}</td>
        <td class="num">${esc(r.pct_cases)}%</td>
        <td class="num">${esc(r.pct_on_vstart)}%</td>
      </tr>`).join("")
    : `<tr><td colspan="4" style="color:var(--muted)">No visit context rows</td></tr>`;

  const m7Html = s.m7_summary
    ? `<div class="v3-m7"><strong>M7 ${esc((s.m7_audit_type || "Audit").replace(/_/g," ").toUpperCase())}:</strong> ${esc(s.m7_summary)}</div>`
    : "";

  return `
    <div class="v3-box ${boxCls}">
      <div class="v3-top">
        <div>
          <strong>TaskDiagnosticsV3 Phenotype Dossier (Modules 1–7, Aggregate-Only)</strong>
          &nbsp;<span class="badge v3-${esc(s.v3_verdict)}">${esc(s.v3_verdict)}</span>
          ${s.v3_flags ? `&nbsp;<span style="color:var(--amber);font-weight:600">Flags: ${esc(s.v3_flags)}</span>` : ""}
        </div>
        <span style="font-size:11px;color:var(--muted)">Median age ${esc(s.median_age)}y &middot; ${esc(s.pct_female)}% female &middot; minCellCount=5</span>
      </div>
      <div class="v3-kpis">
        <div class="v3-kpi ${syCls}">M6 Site+Year 5-fold AUROC: <strong>${esc(s.auroc_site_plus_year || "NA")}</strong> (${esc(s.pct_zero_event_sites)}% 0-ev sites)</div>
        <div class="v3-kpi ${erCls}">M4 Early Events [d1–7]: <strong>${esc(s.early_d1_7_pct)}%</strong> (ratio vs d8–30: ${esc(s.early_ratio || "NA")}x)</div>
        <div class="v3-kpi">M1 Top Outcome: <strong>${esc(s.top_outcome_code)}</strong></div>
        <div class="v3-kpi ${Number(s.n_orphan_candidates) > 0 ? "warn" : "ok"}">M2 Orphan Candidates: <strong>${esc(s.n_orphan_candidates)}</strong></div>
      </div>
      ${renderCensorBar(s, false)}
      ${m7Html}
      <div class="v3-grid">
        <div class="v3-sub">
          <h5>M1a. Target Index Codes & Source Values</h5>
          <div class="v3-scroll"><table class="mini-tbl"><thead><tr><th>Standard Concept & Sample Source</th><th class="num">N</th><th class="num">%</th></tr></thead><tbody>${mkIndexRows(v3.index_codes.target)}</tbody></table></div>
        </div>
        <div class="v3-sub">
          <h5>M1b. Outcome Index Codes & Source Values</h5>
          <div class="v3-scroll"><table class="mini-tbl"><thead><tr><th>Standard Concept & Sample Source</th><th class="num">N</th><th class="num">%</th></tr></thead><tbody>${mkIndexRows(v3.index_codes.outcome)}</tbody></table></div>
        </div>
        <div class="v3-sub">
          <h5>M3a. Temporal Profile Around Outcome — Conditions (%)</h5>
          <div class="v3-scroll"><table class="mini-tbl"><thead><tr><th>Condition</th><th class="num">-365..-31</th><th class="num">-30..-1</th><th class="num">Day 0</th><th class="num">+1..+30</th></tr></thead><tbody>${mkTempRows(v3.temporal.Condition, "condition")}</tbody></table></div>
        </div>
        <div class="v3-sub">
          <h5>M3b. Temporal Profile Around Outcome — ATC4 Drugs (%)</h5>
          <div class="v3-scroll"><table class="mini-tbl"><thead><tr><th>Drug Class (ATC4)</th><th class="num">-365..-31</th><th class="num">-30..-1</th><th class="num">Day 0</th><th class="num">+1..+30</th></tr></thead><tbody>${mkTempRows(v3.temporal.Drug_ATC4, "drug")}</tbody></table></div>
        </div>
        <div class="v3-sub">
          <h5>M2. Orphan Concept Scan (Unincluded Concepts)</h5>
          <div class="v3-scroll"><table class="mini-tbl"><thead><tr><th>Role</th><th>Candidate Concept</th><th class="num">DB Persons</th></tr></thead><tbody>${mkOrphanRows(v3.orphans)}</tbody></table></div>
        </div>
        <div class="v3-sub">
          <h5>M4. Visit Context on Outcome Date</h5>
          <div class="v3-scroll"><table class="mini-tbl"><thead><tr><th>Visit Type</th><th class="num">Cases</th><th class="num">%</th><th class="num">% On V-Start</th></tr></thead><tbody>${mkVisitRows(v3.visits)}</tbody></table></div>
        </div>
      </div>
    </div>`;
}

function renderTaskList() {
  const rows = getFilteredTasks();
  document.getElementById("shownCount").textContent = `Showing ${rows.length} tasks`;
  if (!rows.length) {
    document.getElementById("mainView").innerHTML = `<div class="panel">No tasks match the current filters.</div>`;
    return;
  }
  const html = rows.map((t, idx) => {
    const k = taskKey(t);
    const dec = getDec(t);
    const open = state.expanded.has(k);
    const cmtOpen = state.commentOpen.has(k);
    const hasCmt = hasAnnotation(dec);
    const cmtSummary = formatAnnotationSummary(dec);
    const focus = idx === state.focusIdx ? "selected-focus" : "";
    const otherDb = t.database === "ipci" ? "mimic_iv" : "ipci";
    const firstCounterpart = (t.cross_db_counterpart || "").split(";")[0].trim();
    const xdbChip = t.shared_cross_db
      ? (firstCounterpart && !firstCounterpart.startsWith("IPCI dev") && !firstCounterpart.startsWith("(")
        ? `<span class="badge b-xdb" title="Jump to ${esc(otherDb)}: ${esc(firstCounterpart)}" onclick="event.stopPropagation(); jumpToTask('${otherDb}','${esc(firstCounterpart)}')">↔ ${esc(t.shared_cross_db)}</span>`
        : `<span class="badge b-xdb" title="${esc(t.cross_db_counterpart)}">↔ ${esc(t.shared_cross_db)}</span>`)
      : "";
    const labChip = t.info_regime === "lab_threshold_heavy" ? `<span class="badge b-lab">Lab-heavy</span>` : "";
    const dd = t.duckys_detail;
    const isMimic = dd && dd.kind === "mimic_iv";
    const duckChip = t.duckys_verdict
      ? (isMimic
        ? `<span class="badge dv-${esc(t.duckys_verdict)}" title="${esc(t.duckys_phenotype_tested || "")}">MIMIC 3.1: ${esc(t.duckys_verdict.replace(/_/g," "))} (${esc(dd.est_heldout_first_stay)} 1st-HO · ${esc(dd.est_heldout_all_stays)} all-HO)</span>`
        : `<span class="badge dv-${esc(t.duckys_verdict)}" title="${esc(t.duckys_phenotype_tested || "")}">IPCI duckyS: ${esc(t.duckys_verdict.replace(/_/g," "))} (${esc(t.duckys_est_heldout)} HO · ${esc(t.duckys_zero_site_pct)}% 0-site)</span>`)
      : "";
    const v3s = t.v3 ? t.v3.summary : null;
    const v3Chip = v3s
      ? `<span class="badge v3-${esc(v3s.v3_verdict)}" title="TaskDiagnosticsV3: syAUC=${esc(v3s.auroc_site_plus_year)}, flags=${esc(v3s.v3_flags || "none")}">V3: ${esc(v3s.v3_verdict.replace(/_/g," "))} (syAUC ${esc(v3s.auroc_site_plus_year)})</span>`
      : "";
    const v3DossierHtml = renderV3Dossier(t.v3);
    const feasBoxHtml = dd
      ? (isMimic
        ? `<div class="feas-box ${dd.mimic_verdict === "PASS_PRIMARY" ? "" : (dd.mimic_verdict === "PASS_SECONDARY" ? "sec" : "bad")}">
             <strong>Empirical MIMIC-IV v3.1 Feasibility (mi-arran):</strong>
             <strong>${esc(dd.mimic_verdict)}</strong> (${esc(dd.timing_audit)}) &mdash;
             First-stay persons = <strong>${Number(dd.first_stay_persons).toLocaleString()}</strong>,
             events = <strong>${Number(dd.first_stay_events).toLocaleString()}</strong>
             (est <strong>${esc(dd.est_heldout_first_stay)} HO</strong>, rate ${esc(dd.event_rate_first_pct)}%);
             All stays = <strong>${Number(dd.all_stays).toLocaleString()}</strong>,
             events = <strong>${Number(dd.all_stays_events).toLocaleString()}</strong>
             (est <strong>${esc(dd.est_heldout_all_stays)} HO</strong>, rate ${esc(dd.event_rate_all_pct)}%).<br>
             <strong>Phenotype tested:</strong> ${esc(dd.phenotype_tested)} (target=${esc(dd.target_status)}, outcome=${esc(dd.outcome_status)}).
           </div>`
        : `<div class="feas-box ${dd.duckys_verdict === "PASS_PRIMARY" ? "" : (dd.duckys_verdict === "PASS_SECONDARY" ? "sec" : "bad")}">
             <strong>Empirical IPCI Feasibility (duckyS.duckdb, ${esc(dd.active_years || "n/a")}):</strong>
             <strong>${esc(dd.duckys_verdict)}</strong> &mdash;
             Eligible N = <strong>${Number(dd.eligible_pop).toLocaleString()}</strong>,
             TAR events = <strong>${Number(dd.events_in_tar).toLocaleString()}</strong>
             (after cap: <strong>${Number(dd.events_after_cap).toLocaleString()}</strong> &rarr; est <strong>${esc(dd.est_heldout_pos)} held-out pos</strong>),
             event rate ${esc(dd.event_rate_pct)}%, competing death ${esc(dd.competing_death_pct)}%, censored ${esc(dd.censored_noncase_pct)}%,
             zero-event practices ${esc(dd.pct_zero_event_sites)}% (${esc(dd.n_sites_with_ev)}/${esc(dd.n_sites_total)} sites),
             year rate ratio ${esc(dd.year_rate_ratio)}.<br>
             <strong>Phenotype tested:</strong> ${esc(dd.phenotype_tested)} (target=${esc(dd.target_status)}, outcome=${esc(dd.outcome_status)}).
           </div>`)
      : "";
    const pmidLink = t.primary_pmid
      ? `<a href="https://pubmed.ncbi.nlm.nih.gov/${esc(t.primary_pmid)}/" target="_blank" onclick="event.stopPropagation()">PMID ${esc(t.primary_pmid)}</a>`
      : (t.citation_url ? `<a href="${esc(t.citation_url)}" target="_blank" onclick="event.stopPropagation()">Link</a>` : "");
    const doiLink = t.primary_doi
      ? ` &middot; <a href="https://doi.org/${esc(t.primary_doi)}" target="_blank" onclick="event.stopPropagation()">DOI ${esc(t.primary_doi)}</a>` : "";
    const tagsHtml = QUICK_TAGS.map(tag => {
      const act = (dec.tags || []).includes(tag) ? "active" : "";
      return `<button type="button" class="tag-pill ${act}" onclick="toggleTag('${esc(k)}','${esc(tag)}',event)">${esc(tag)}</button>`;
    }).join("");

    return `
      <div class="card dec-${esc(dec.decision)} ${open ? "open" : ""} ${cmtOpen ? "cmt-open" : ""} ${focus}" data-key="${esc(k)}">
        <div class="card-head" onclick="toggleExpand('${esc(k)}')">
          <div>
            <div class="head-top">
              <span class="cid">${esc(t.candidate_id)}</span>
              <span class="tid">${esc(t.task_id)}</span>
              <span class="badge rec-${esc(t.recommended_action)}">${esc(t.recommended_action.replace(/_/g," "))}</span>
              <span class="badge g-${esc(t.precedent_grade)}">Grade ${esc(t.precedent_grade)} (${esc(t.validation_level)})</span>
              <span class="badge h-${esc(t.horizon_bucket)}">${esc(t.horizon_days)}d &middot; ${esc(t.horizon_bucket)}</span>
              <span class="badge b-neutral">${esc(t.domain)}</span>
              <span class="badge p-${esc(t.phenotype_availability)}">${esc(t.phenotype_availability.replace(/_/g," "))}</span>
              ${labChip}
              ${duckChip}
              ${v3Chip}
              ${xdbChip}
            </div>
            <div class="headline">
              <strong>${esc(t.target_population)}</strong>
              <span class="arrow">&rarr;</span>
              <strong>${esc(t.outcome)}</strong>
            </div>
            <div class="meta-line">
              <span><strong>Score/Model:</strong> ${esc(t.named_score_or_study)} (${pmidLink})</span>
              <span><strong>Power:</strong> ${esc(t.expected_power_and_tier.slice(0, 95))}${t.expected_power_and_tier.length > 95 ? "…" : ""}</span>
            </div>
            <div class="cmt-preview" style="display:${cmtSummary ? "block" : "none"}">${esc(cmtSummary)}</div>
          </div>
          <div class="head-controls" onclick="event.stopPropagation()">
            <div class="seg">
              <button class="${dec.decision === "keep" ? "active-keep" : ""}" onclick="setDecision('${esc(k)}','keep',event)">Keep</button>
              <button class="${dec.decision === "backup" ? "active-backup" : ""}" onclick="setDecision('${esc(k)}','backup',event)">Backup</button>
              <button class="${dec.decision === "drop" ? "active-drop" : ""}" onclick="setDecision('${esc(k)}','drop',event)">Drop</button>
            </div>
            <button type="button" class="cmt-toggle ${hasCmt ? "has-cmt" : ""}" onclick="toggleCommentDrawer('${esc(k)}',event)">${hasCmt ? "💬 Edit comment" : "💬 Comment"}</button>
          </div>
        </div>
        <div class="cmt-drawer" onclick="event.stopPropagation()">
          <div class="tag-row">
            <span style="font-size:11.5px;font-weight:700;color:var(--muted)">Quick tags:</span>
            ${tagsHtml}
          </div>
          <textarea placeholder="Write your comment about this task (clinical relevance, cohort tweak, horizon preference, caveats)..." oninput="setFieldNoRerender('${esc(k)}','notes',this.value)">${esc(dec.notes)}</textarea>
          <div class="override-row">
            <label>Horizon override (days): <input type="number" min="1" placeholder="${esc(t.horizon_days)}" value="${esc(dec.horizon_override)}" oninput="setFieldNoRerender('${esc(k)}','horizon_override',this.value)"></label>
            <label>Sample cap override: <input type="number" min="0" placeholder="${esc(t.sample_size)}" value="${esc(dec.sample_override)}" oninput="setFieldNoRerender('${esc(k)}','sample_override',this.value)"></label>
            <span style="font-size:11.5px;color:var(--muted)">Auto-saves to <code>user_decisions.json</code></span>
          </div>
        </div>
        <div class="card-body">
          <div class="detail-grid">
            <div class="detail-box">
              <h4>Clinical & Task Design</h4>
              <p><strong>Prediction moment:</strong> ${esc(t.prediction_moment)}</p>
              <p><strong>Info regime:</strong> ${esc(t.info_regime)} &middot; <strong>Source pool:</strong> ${esc(t.source_pool)} &middot; <strong>Sample cap:</strong> ${esc(t.sample_size)}</p>
              <p><strong>Target match:</strong> ${esc(t.target_match)} &middot; <strong>Horizon match:</strong> ${esc(t.horizon_match)}</p>
              ${t.cross_db_counterpart ? `<p><strong>Cross-DB counterpart:</strong> ${esc(t.cross_db_counterpart)}</p>` : ""}
            </div>
            <div class="detail-box">
              <h4>Literature Evidence (Confidence: ${esc(t.evidence_confidence)})</h4>
              <p><strong>Primary:</strong> ${esc(t.citation_primary)} (${pmidLink}${doiLink})</p>
              ${t.citation_secondary ? `<p><strong>Secondary / OHDSI:</strong> ${esc(t.citation_secondary)}</p>` : ""}
              <p><strong>Reported risk & AUROC:</strong> ${esc(t.reported_risk_and_auc)}</p>
            </div>
            <div class="detail-box">
              <h4>Phenotypes & Circe Readiness (${esc(t.circe_complexity)})</h4>
              <p><strong>Target:</strong> ${esc(t.target_phenotype_source)}</p>
              <div>${renderPlChips(t.target_phenotype_ids)}</div>
              <p style="margin-top:6px"><strong>Outcome:</strong> ${esc(t.outcome_phenotype_source)}</p>
              <div>${renderPlChips(t.outcome_phenotype_ids)}</div>
              <p style="margin-top:6px"><strong>Power & tier:</strong> ${esc(t.expected_power_and_tier)}</p>
            </div>
          </div>
          ${feasBoxHtml}
          ${v3DossierHtml}
          <div class="warn-box">
            <strong>Coding, Confounding & Censoring Caveats:</strong> ${esc(t.coding_and_confounding_notes)}
          </div>
        </div>
      </div>`;
  }).join("");
  document.getElementById("mainView").innerHTML = `<div class="task-list">${html}</div>`;
}

function renderCommentsTab() {
  const annotated = state.tasks.filter(t => hasAnnotation(getDec(t)));
  if (!annotated.length) {
    document.getElementById("mainView").innerHTML = `
      <div class="panel">
        <h3>My Comments & Overrides</h3>
        <p style="font-size:13px;color:var(--muted)">No comments, tags, or overrides added yet. Click <strong>💬 Comment</strong> (or press <span class="kbd">c</span>) on any task card to add notes.</p>
      </div>`;
    return;
  }
  const rows = annotated.map(t => {
    const d = getDec(t);
    return `<tr>
      <td><a href="#" onclick="event.preventDefault(); jumpToTask('${esc(t.database)}','${esc(t.task_id)}')"><code>${esc(t.task_id)}</code></a></td>
      <td>${esc(t.database)}</td>
      <td><strong>${esc(d.decision || "undecided")}</strong></td>
      <td>${(d.tags || []).map(tag => `<span class="pl-chip">${esc(tag)}</span>`).join("")}</td>
      <td>${d.horizon_override ? esc(d.horizon_override) + "d" : ""}${d.sample_override !== "" ? (d.horizon_override ? " / " : "") + "cap=" + esc(d.sample_override) : ""}</td>
      <td>${esc(d.notes)}</td>
    </tr>`;
  }).join("");
  document.getElementById("mainView").innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:10px;flex-wrap:wrap">
        <h3 style="margin:0">My Comments, Tags & Overrides (${annotated.length})</h3>
        <button class="btn soft" onclick="copyCommentsMarkdown()">Copy Markdown Summary</button>
      </div>
      <table class="clean">
        <thead><tr><th>Task ID</th><th>DB</th><th>Decision</th><th>Tags</th><th>Overrides</th><th>Comment</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function renderCrossDb() {
  const pairs = getCrossDbPairs();
  const rows = pairs.map(p => {
    const fmt = (arr, db) => arr.map(t => {
      const dec = getDec(t).decision || t.recommended_action.replace("_recommend"," (rec)");
      return `<div><a href="#" onclick="event.preventDefault(); jumpToTask('${db}','${esc(t.task_id)}')"><code>${esc(t.task_id)}</code></a> (${esc(t.horizon_days)}d, Grade ${esc(t.precedent_grade)}, <em>${esc(dec)}</em>)</div>`;
    }).join("");
    return `<tr><td><strong>${esc(p.key)}</strong></td><td>${fmt(p.ipci,"ipci")}</td><td>${fmt(p.mimic_iv,"mimic_iv")}</td></tr>`;
  }).join("");
  document.getElementById("mainView").innerHTML = `
    <div class="panel">
      <h3>Matched Cross-Database Pairs (IPCI Primary Care &harr; MIMIC-IV Hospital/ICU)</h3>
      <p style="font-size:12.5px;color:var(--muted)">Click any task ID to open its full card. Note: <code>mimic_discharge_to_readmit_30d</code> additionally replicates IPCI dev-set <code>readmission_30d</code>.</p>
      <table class="clean">
        <thead><tr><th>Shared Clinical Theme</th><th>IPCI Task(s)</th><th>MIMIC-IV Task(s)</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function renderBalance() {
  const anyDecided = Object.values(state.decisions).some(d => d.decision);
  const ipciSel = state.tasks.filter(t => t.database === "ipci" && (anyDecided ? getDec(t).decision === "keep" : t.recommended_action === "primary_recommend"));
  const mimicSel = state.tasks.filter(t => t.database === "mimic_iv" && (anyDecided ? getDec(t).decision === "keep" : t.recommended_action === "primary_recommend"));

  const makePanel = (title, field, fixedKeys) => {
    const keys = fixedKeys || [...new Set([...ipciSel, ...mimicSel].map(t => t[field]))].sort();
    const maxVal = Math.max(1, ...keys.map(k => Math.max(
      ipciSel.filter(t => t[field] === k).length,
      mimicSel.filter(t => t[field] === k).length
    )));
    const rowsHtml = keys.map(k => {
      const ci = ipciSel.filter(t => t[field] === k).length;
      const cm = mimicSel.filter(t => t[field] === k).length;
      return `
        <div class="bar-row"><span>${esc(k)} (IPCI)</span><div class="bar-track"><div class="bar-fill" style="width:${(ci/maxVal)*100}%"></div></div><strong>${ci}</strong></div>
        <div class="bar-row" style="margin-bottom:8px"><span style="color:#0f766e">${esc(k)} (MIMIC)</span><div class="bar-track"><div class="bar-fill mimic" style="width:${(cm/maxVal)*100}%"></div></div><strong style="color:#0f766e">${cm}</strong></div>`;
    }).join("");
    return `<div class="panel"><h3>${esc(title)}</h3>${rowsHtml}</div>`;
  };

  document.getElementById("mainView").innerHTML = `
    <p style="font-size:13px;color:var(--muted);margin-top:0">
      Showing live counts for <strong>${anyDecided ? "your Kept tasks" : "Recommended primary slate (preview — click 'Fill Recommended Defaults' or mark Keep/Backup/Drop to customize)"}</strong>:
      IPCI = <strong>${ipciSel.length}</strong> (target 20–25), MIMIC-IV = <strong>${mimicSel.length}</strong> (target 15–20).
    </p>
    <div class="balance-grid">
      ${makePanel("Horizon Buckets", "horizon_bucket", ["short","medium","long"])}
      ${makePanel("Information Regimes", "info_regime")}
      ${makePanel("Phenotype Readiness", "phenotype_availability", ["both_ready","one_ready_one_adapt","both_adapt","lab_or_custom_rule"])}
      ${makePanel("Precedent Grades", "precedent_grade", ["A","B","C","D"])}
      ${makePanel("Clinical Domains", "domain")}
    </div>`;
}

function renderExcluded() {
  const rows = state.excluded.map(e =>
    `<tr><td><code>${esc(e.task_id)}</code></td><td>${esc(e.database)}</td><td><span class="badge g-D">${esc(e.category)}</span></td><td>${esc(e.reason)}</td></tr>`
  ).join("");
  document.getElementById("mainView").innerHTML = `
    <div class="panel">
      <h3>Excluded IPCI Development & Known Failed Tasks (14)</h3>
      <table class="clean">
        <thead><tr><th>Task ID</th><th>Database</th><th>Category</th><th>Reason</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function setV3Filter(f) {
  state.v3Filter = f;
  render();
}

function renderDiagV3() {
  const allV3 = state.tasks.filter(t => t.v3 && t.v3.summary);
  const ipciCnt = allV3.filter(t => t.database === "ipci").length;
  const mimicCnt = allV3.filter(t => t.database === "mimic_iv").length;
  const passCnt = allV3.filter(t => t.v3.summary.v3_verdict === "PASS_V3").length;
  const revCnt = allV3.filter(t => t.v3.summary.v3_verdict === "REVIEW_FLAG").length;
  const confCnt = allV3.filter(t => t.v3.summary.v3_verdict === "CONFOUNDING_FLAG").length;

  const filtered = allV3.filter(t => {
    if (state.v3Filter === "ipci") return t.database === "ipci";
    if (state.v3Filter === "mimic_iv") return t.database === "mimic_iv";
    if (state.v3Filter === "flagged") return t.v3.summary.v3_verdict !== "PASS_V3" || Number(t.v3.summary.n_orphan_candidates) > 0;
    return true;
  });

  const rowsHtml = filtered.map(t => {
    const s = t.v3.summary;
    const sy = Number(s.auroc_site_plus_year);
    const syStyle = Number.isNaN(sy) ? "" : (sy >= 0.70 ? "color:var(--red);font-weight:700" : (sy >= 0.65 ? "color:var(--amber);font-weight:700" : "color:var(--green);font-weight:600"));
    return `<tr>
      <td>
        <a href="#" onclick="event.preventDefault(); jumpToTask('${esc(t.database)}','${esc(t.task_id)}')"><code>${esc(t.task_id)}</code></a>
        <div style="font-size:11px;color:var(--muted)">${esc(t.database.toUpperCase())} &middot; ${esc(s.horizon_days)}d &middot; age ${esc(s.median_age)}y</div>
      </td>
      <td><span class="badge v3-${esc(s.v3_verdict)}">${esc(s.v3_verdict)}</span>${s.v3_flags ? `<div style="font-size:10.5px;color:var(--amber);margin-top:3px">${esc(s.v3_flags)}</div>` : ""}</td>
      <td class="num"><strong>${Number(s.events).toLocaleString()}</strong> / ${Number(s.population).toLocaleString()}<div style="font-size:11px;color:var(--muted)">${esc(s.event_rate_pct)}%</div></td>
      <td class="num" style="${syStyle}">${esc(s.auroc_site_plus_year || "NA")}<div style="font-size:10.5px;color:var(--muted);font-weight:400">${esc(s.pct_zero_event_sites)}% 0-site</div></td>
      <td class="num">${esc(s.early_d1_7_pct)}%<div style="font-size:10.5px;color:var(--muted)">${esc(s.early_ratio || "NA")}x</div></td>
      <td style="min-width:190px">${renderCensorBar(s, true)}<div style="font-size:10.5px;color:var(--muted)">Post-obs deaths: ${fmtSuppressed(s.post_obs_deaths_in_tar)}</div></td>
      <td>${esc(s.top_outcome_code)}${Number(s.n_orphan_candidates) > 0 ? `<div style="font-size:10.5px;color:var(--amber)">Orphans: ${esc(s.n_orphan_candidates)}</div>` : ""}</td>
      <td style="max-width:290px;font-size:11.5px">${s.m7_summary ? esc(s.m7_summary) : "<span style='color:var(--muted)'>—</span>"}</td>
    </tr>`;
  }).join("");

  const pill = (id, label) => `<button class="tag-pill ${state.v3Filter === id ? "active" : ""}" onclick="setV3Filter('${id}')">${label}</button>`;
  const mimicNote = mimicCnt === 0
    ? `<span class="badge g-C">MIMIC-IV V3: awaiting mi-arran VPN (auto-loads once run_mimic_diagnostics_v3.py finishes)</span>`
    : `<span class="badge v3-PASS_V3">MIMIC-IV V3 loaded: ${mimicCnt} tasks</span>`;

  document.getElementById("mainView").innerHTML = `
    <div class="panel" style="margin-bottom:12px">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;margin-bottom:10px">
        <h3 style="margin:0">TaskDiagnosticsV3 — Aggregate Phenotype Validation Suite (Modules 1–7)</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <span class="badge v3-PASS_V3">PASS_V3: ${passCnt}</span>
          <span class="badge v3-REVIEW_FLAG">REVIEW_FLAG: ${revCnt}</span>
          <span class="badge v3-CONFOUNDING_FLAG">CONFOUNDING_FLAG: ${confCnt}</span>
          ${mimicNote}
        </div>
      </div>
      <div class="v3-findings" style="background:#f0fdf4;border-color:#bbf7d0;color:#14532d">
        <strong>Applied &amp; Verified Post-V3 Phenotype Refinements (all 25 IPCI primary tasks re-audited):</strong>
        <ul>
          <li><code>systemic_steroids_to_bone_fracture_3y</code>: Replaced topical-polluted <code>SAS 101181</code> with <strong>1st oral ATC <code>H02AB</code></strong> (median age 46&rarr;60, 506 est. HO, <code>syAUC=0.605</code>).</li>
          <li><code>first_vte_to_recurrent_vte_3y</code> &rarr; <strong>swapped out for <code>pad_to_mace_3y</code></strong>: VTE recurrence had <code>syAUC=0.714</code> (worsened to <code>0.807</code> when tightened to DVT+PE due to GP follow-up re-coding). Promoted Grade A external <code>pad_to_mace_3y</code> (<code>SAS 101157</code> PVD &rarr; fixed MACE 3y, 321 est. HO).</li>
          <li><code>t2dm_metformin_to_glycemic_failure_1y</code>: Added <strong>90d post-start blanking</strong> (<code>TAR [91..455d]</code>) + LOINC <code>3004410</code> (clears early-spike flag, 586 est. HO, <code>syAUC=0.624</code>).</li>
          <li><code>copd_to_acute_exacerbation_180d</code> &amp; <code>asthma_to_severe_exacerbation_1y</code>: Restricted steroid burst to <strong>oral-only <code>H02AB</code></strong> (dropping <code>Kenacort-A</code> injections) + <strong>14d blanking</strong>; restricted asthma target to diagnosis-confirmed <code>SNOMED 317009</code> (dropping Salbutamol-only entries &rarr; 494 est. HO, 81.8% resp. corroborated).</li>
          <li><code>adults40_to_ascvd_mace_5y</code> &amp; lab CKD tasks: Added orphan <code>443454</code> (Cerebral infarction) &amp; dropped multi-infarct dementia from GP MACE; added newer CKD-EPI LOINCs <code>36660257</code> &amp; <code>1619025</code> to lab eGFR cohorts.</li>
        </ul>
      </div>
      <div class="v3-pill-bar">
        <span style="font-size:12px;font-weight:600;color:var(--muted)">Filter V3 table:</span>
        ${pill("all", `All (${allV3.length})`)}
        ${pill("ipci", `IPCI (${ipciCnt})`)}
        ${pill("mimic_iv", `MIMIC-IV (${mimicCnt})`)}
        ${pill("flagged", `Flags / Orphans (${allV3.filter(t => t.v3.summary.v3_verdict !== "PASS_V3" || Number(t.v3.summary.n_orphan_candidates) > 0).length})`)}
        <span style="font-size:11.5px;color:var(--muted);margin-left:auto">Click any Task ID to inspect its full M1–M7 dossier inline.</span>
      </div>
      <div style="overflow-x:auto">
        <table class="clean">
          <thead>
            <tr>
              <th>Task ID</th>
              <th>V3 Verdict &amp; Flags</th>
              <th class="num">Events / Pop</th>
              <th class="num">syAUC (5-fold)</th>
              <th class="num">Early d1–7</th>
              <th>3-Way Censoring &amp; Competing Death</th>
              <th>Top Outcome &amp; Orphans</th>
              <th>M7 Lab / Corroboration Audit</th>
            </tr>
          </thead>
          <tbody>${rowsHtml || '<tr><td colspan="8" style="color:var(--muted)">No V3 diagnostics rows match this filter.</td></tr>'}</tbody>
        </table>
      </div>
    </div>`;
}

function render() {
  if (state.tab === "ipci" || state.tab === "mimic_iv") renderTaskList();
  else if (state.tab === "diagv3") renderDiagV3();
  else if (state.tab === "crossdb") renderCrossDb();
  else if (state.tab === "balance") renderBalance();
  else if (state.tab === "comments") renderCommentsTab();
  else if (state.tab === "excluded") renderExcluded();
}

// Keyboard triage shortcuts (disabled while typing in inputs)
document.addEventListener("keydown", e => {
  if (["INPUT","TEXTAREA","SELECT"].includes(document.activeElement.tagName)) return;
  if (state.tab !== "ipci" && state.tab !== "mimic_iv") return;
  const rows = getFilteredTasks();
  if (!rows.length) return;
  if (e.key === "j" || e.key === "ArrowDown") {
    e.preventDefault(); state.focusIdx = Math.min(rows.length - 1, state.focusIdx + 1); render();
    document.querySelector(".selected-focus")?.scrollIntoView({ block: "nearest" });
  } else if (e.key === "k" || e.key === "ArrowUp") {
    e.preventDefault(); state.focusIdx = Math.max(0, state.focusIdx - 1); render();
    document.querySelector(".selected-focus")?.scrollIntoView({ block: "nearest" });
  } else if (state.focusIdx >= 0 && state.focusIdx < rows.length) {
    const k = taskKey(rows[state.focusIdx]);
    if (e.key === "1") setDecision(k, "keep");
    else if (e.key === "2") setDecision(k, "backup");
    else if (e.key === "3") setDecision(k, "drop");
    else if (e.key === "c") { e.preventDefault(); toggleCommentDrawer(k); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleExpand(k); }
  }
});

initDecisions();
populateDropdowns();
updateTabButtons();
renderKPIs();
render();
</script>
</body>
</html>
"""


def build_html():
    payload = load_payload()
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__BOOTSTRAP_JSON__", blob)
    HTML_PATH.write_text(html, encoding="utf-8")
    return html


class ReviewHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # keep daemon output clean

    def _send_json(self, obj, code=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html", "/review_app.html"):
            html = build_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
        elif self.path == "/api/state":
            self._send_json(load_payload())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path not in ("/api/save", "/api/sync"):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        try:
            decisions = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json({"ok": False, "message": "Invalid JSON"}, 400)
            return
        msg = save_decisions(decisions, sync_files=(self.path == "/api/sync"))
        build_html()  # keep standalone HTML refreshed too
        self._send_json({"ok": True, "message": msg})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-only", action="store_true", help="Write standalone review_app.html and exit.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    build_html()
    print(f"Built standalone HTML: {HTML_PATH}", flush=True)
    if args.build_only:
        return

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((args.host, args.port), ReviewHandler) as httpd:
        print(f"Serving Confirmatory Task Reviewer at http://{args.host}:{args.port}/", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
