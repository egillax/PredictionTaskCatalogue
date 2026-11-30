#!/usr/bin/env python3
"""Generate data-driven MkDocs population pages and interactive Task Explorer JSON
from single-source-of-truth pkg/inst/tasks/ and verified aggregate screening results.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

import prediction_task_catalogue as ptc  # noqa: E402


def load_csv(rel: str) -> list[dict[str, str]]:
    with (ROOT / rel).open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def fmt_int(v) -> str:
    if v in ("", None, "NA"):
        return "—"
    return f"{int(round(float(v))):,d}"


def fmt_flt(v, d: int = 2) -> str:
    if v in ("", None, "NA"):
        return "—"
    return f"{float(v):.{d}f}"


def check_min5(v, ctx: str) -> None:
    if v in ("", None, "NA"):
        return
    fv = float(v)
    if 0 < fv < 5:
        raise ValueError(f"Small cell {fv} detected in {ctx}")


def short_prov(p: str) -> str:
    if not p:
        return "Bundled OHDSI"
    if p.startswith("Stock PhenotypeLibrary"):
        return p.replace("Stock PhenotypeLibrary ", "Stock PL ")
    if "SAS" in p:
        return "Erasmus MC OHDSI JSON"
    if "IpciBenchmark" in p:
        return "Erasmus MC GP JSON"
    if "Custom multi-dialect OHDSI SQL" in p:
        return "Custom OHDSI SQL"
    if "lab-rule" in p:
        return "Custom Lab Circe JSON"
    if "Visit-Anchored" in p:
        return "Visit-Anchored OHDSI SQL"
    if "Death Table" in p:
        return "OMOP Death OHDSI SQL"
    if "Inpatient Lab" in p:
        return "Inpatient Lab OHDSI SQL"
    if "Pure Circe" in p:
        return "Pure Circe JSON"
    return "GP-Adapted Circe JSON"


def sanitize(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"duckyS(\.duckdb)?", "IPCI version S", text, flags=re.I)
    s = re.sub(r"/home/egill/[^\s,);'\"]+", "", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def main() -> None:
    docs_pop = ROOT / "docs" / "populations"
    docs_assets = ROOT / "docs" / "assets"
    docs_pop.mkdir(parents=True, exist_ok=True)
    docs_assets.mkdir(parents=True, exist_ok=True)

    w1_mat = {r["task_id"]: r for r in load_csv("data/us_big6_catalogue/wave1_pl44/us_big6_wave1c_results/wave1_final_big6_master_matrix.csv")}
    w2_ipci = {r["task_id"]: r for r in load_csv("data/us_big6_catalogue/wave2_one_in_pl/diagnostics_v3_ipci/taskDiagnosticsV3/ipci_wave2/summary_v3.csv")}

    # 1. Build docs/assets/catalogue_data.json for Interactive Task Explorer (all 170 unique tasks)
    all_tasks = ptc.get_tasks()
    explorer_rows = []
    for t in all_tasks:
        val_summary = ""
        if t.wave == "general_practice":
            pop = t.extra.get("ipciVersionSPop", "")
            ev = t.extra.get("ipciVersionSEvents", "")
            rate = t.extra.get("ipciVersionSRatePct", "")
            sy = t.extra.get("ipciVersionSSiteYearAuroc", "")
            check_min5(pop, f"{t.task_id}:pop")
            check_min5(ev, f"{t.task_id}:ev")
            val_summary = f"IPCI version S: PASS_V3 · pop={fmt_int(pop)}, events={fmt_int(ev)} ({fmt_flt(rate)}%), Site+Yr AUC={fmt_flt(sy, 3)}"
        elif t.wave == "hospital_icu":
            pop = t.extra.get("mimicPop", "")
            ev = t.extra.get("mimicEvents", "")
            rate = t.extra.get("mimicRatePct", "")
            sy = t.extra.get("mimicYearAuroc", "")
            check_min5(pop, f"{t.task_id}:pop")
            check_min5(ev, f"{t.task_id}:ev")
            val_summary = f"MIMIC-IV v3.1: PASS_V3 · pop={fmt_int(pop)}, events={fmt_int(ev)} ({fmt_flt(rate)}%), Yr AUC={fmt_flt(sy, 3)}"
        elif t.wave == "wave1" and t.task_id in w1_mat:
            mr = w1_mat[t.task_id]
            check_min5(mr["total_population"], f"{t.task_id}:pop")
            check_min5(mr["total_events"], f"{t.task_id}:ev")
            val_summary = (
                f"US Big Six: {mr['n_pass_v3']}/6 PASS_V3 · total events={fmt_int(mr['total_events'])}, "
                f"med rate={mr['median_event_rate_pct']}%, med syAUC={mr['median_sy_auroc']}"
            )
        elif t.wave == "wave2":
            if t.task_id in w2_ipci and w2_ipci[t.task_id]["v3_verdict"] == "PASS_V3":
                wr = w2_ipci[t.task_id]
                val_summary = f"IPCI version S sanity check: PASS_V3 (events={fmt_int(wr['events'])}); queued for US Big-Six Wave-2 screening"
            else:
                val_summary = "Zero-lookahead & 8-dialect verified; queued for US Big-Six Wave-2 production screening"

        explorer_rows.append({
            "task_id": t.task_id,
            "wave": t.wave,
            "settings": list(t.settings),
            "validated_databases": list(t.validated_databases),
            "domain": t.domain,
            "risk_window_start": t.risk_window_start,
            "risk_window_end": t.risk_window_end,
            "target_id": t.target_id,
            "outcome_id": t.outcome_id,
            "recommended_rank": t.recommended_rank,
            "quality_tier": t.quality_tier,
            "precedent_grade": t.precedent_grade,
            "cohort_mode": t.cohort_mode,
            "target_provenance": t.target_provenance,
            "outcome_provenance": t.outcome_provenance,
            "target_desc": sanitize(t.target_desc),
            "outcome_desc": sanitize(t.outcome_desc),
            "named_score": t.named_score,
            "primary_pmid": t.primary_pmid,
            "validation_summary": val_summary,
        })

    explorer_json = json.dumps({"version": ptc.__version__, "n_tasks": len(explorer_rows), "tasks": explorer_rows}, indent=2)
    assert "duckys" not in explorer_json.lower()
    (docs_assets / "catalogue_data.json").write_text(explorer_json, encoding="utf-8")

    # 2. docs/populations/general-practice.md (35 ranked GP tasks + mirror colleague doc)
    gp_tasks = ptc.get_tasks("general_practice")
    gp_lines = [
        "# General Practice / Primary Care (35 Tasks)",
        "",
        "Curated longitudinal primary-care prediction battery validated **`35 / 35 PASS_V3`** on **IPCI version S** (Dutch General Practice OMOP CDM), with **zero target look-ahead** and **`52` pre-compiled OHDSI cohorts** (`12` unmodified Stock PhenotypeLibrary cohorts + `40` GP-adapted / Erasmus MC / lab-rule cohorts).",
        "",
        "Tasks are ranked **`#1` to `#35`** by plug-and-play quality so you can start directly at `#1`.",
        "",
        "=== \"Python\"",
        "",
        "    ```python",
        "    import prediction_task_catalogue as ptc",
        "",
        "    tasks = ptc.get_tasks(\"general_practice\")             # 35 ranked tasks (#1 -> #35)",
        "    target, outcome = ptc.get_task_cohorts(\"af_to_mortality_1y\")",
        "    ptc.export_cohorts(\"./gp_task1\", setting=\"general_practice\", only_tasks=[\"af_to_mortality_1y\"])",
        "    ```",
        "",
        "=== \"R\"",
        "",
        "    ```r",
        "    library(PredictionTaskCatalogue)",
        "",
        "    tasks   <- getCatalogueTasks(setting = \"general_practice\")",
        "    cohorts <- getCatalogueCohorts(setting = \"general_practice\", onlyTasks = \"af_to_mortality_1y\")",
        "    exportCatalogueCohorts(\"./gp_task1\", setting = \"general_practice\", onlyTasks = \"af_to_mortality_1y\")",
        "    ```",
        "",
        "---",
        "",
        "## Start Here: Top 5 Flagship GP Tasks",
        "",
        "| Rank | Task ID | Cohorts (`T → O`) | TAR (d) | IPCI Events | Site+Yr AUC | Why Start Here |",
        "|:---:|---|---|---:|---:|---:|---|",
    ]
    why_gp = {
        "af_to_mortality_1y": "**100% Stock PhenotypeLibrary** (`#405 → #25`), GARFIELD-AF (Grade A), lowest confounding (`0.569`).",
        "dementia_to_mortality_1y": "**100% Stock PhenotypeLibrary** (`#864 → #25`), Deardorff model (Grade A), ultra-clean `Early Ratio = 0.26`.",
        "adults_to_incident_af_6m": "**100% Stock PhenotypeLibrary** (`#1071 → #405`), UCHealth OMOP AF benchmark (Grade A), 6-month screening.",
        "adults40_to_ascvd_mace_5y": "SCORE2 landmark CVD prevention benchmark (Grade A), highest power (`84,479` events, `0.7%` zero sites).",
        "hf_to_mortality_1y": "MAGGIC Heart Failure Score (Grade A), `7,764` events (`17.3%`), broadest practice coverage (`0.3%` zero sites).",
    }
    for t in gp_tasks[:5]:
        gp_lines.append(
            f"| **#{t.recommended_rank}** | `{t.task_id}` | `{t.target_id} → {t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | {fmt_int(t.extra.get('ipciVersionSEvents'))} | "
            f"{fmt_flt(t.extra.get('ipciVersionSSiteYearAuroc'), 3)} | {why_gp.get(t.task_id, t.named_score)} |"
        )

    gp_lines += [
        "",
        "---",
        "",
        "## Complete Ranked General Practice Slate (`#1`–`#35`)",
        "",
        "| Rank | Tier | Task ID | Domain | Cohorts | TAR (d) | Grade | IPCI Pop | IPCI Events | Rate (%) | Early Ratio | Site+Yr AUC | Provenance (`T` / `O`) | Precedent |",
        "|:---:|---|---|---|---:|---:|:---:|---:|---:|---:|---:|---:|---|---|",
    ]
    tshort = {
        "Tier 1: Flagship Start-Here": "T1 Flagship",
        "Tier 2: Strong Core GP": "T2 Core",
        "Tier 3: Lab-Defined GP": "T3 Lab",
        "Tier 4: Grade-B Real-World GP": "T4 Grade-B",
    }
    for t in gp_tasks:
        pmid = f"[PMID {t.primary_pmid}](https://pubmed.ncbi.nlm.nih.gov/{t.primary_pmid}/) — {t.named_score}" if t.primary_pmid else t.named_score
        prov = f"{short_prov(t.target_provenance)} / {short_prov(t.outcome_provenance)}"
        gp_lines.append(
            f"| **{t.recommended_rank}** | {tshort.get(t.quality_tier, t.quality_tier)} | `{t.task_id}` | `{t.domain}` | "
            f"`{t.target_id}→{t.outcome_id}` | `{t.risk_window_start}..{t.risk_window_end}` | **{t.precedent_grade}** | "
            f"{fmt_int(t.extra.get('ipciVersionSPop'))} | {fmt_int(t.extra.get('ipciVersionSEvents'))} | "
            f"{fmt_flt(t.extra.get('ipciVersionSRatePct'))} | {fmt_flt(t.extra.get('ipciVersionSEarlyRatio'))} | "
            f"{fmt_flt(t.extra.get('ipciVersionSSiteYearAuroc'), 3)} | {prov} | {pmid} |"
        )

    gp_lines += [
        "",
        "!!! info \"Need the additional 6 GP-viable Big-Six tasks too?\"",
        "    Pass `include_cross_setting=True` in Python (`ptc.get_tasks(\"general_practice\", include_cross_setting=True)`) to retrieve all **41** tasks that passed `PASS_V3` on IPCI version S (adding prediabetes → T2DM, pediatric wheeze/eczema → asthma, post-discharge HF mortality, systemic antineoplastics mortality, AML mortality, and Big-Six TRD).",
    ]
    gp_md = "\n".join(gp_lines) + "\n"
    assert "duckys" not in gp_md.lower()
    (docs_pop / "general-practice.md").write_text(gp_md, encoding="utf-8")

    # 3. docs/populations/hospital-icu.md (38 ranked Hospital & ICU tasks)
    icu_tasks = ptc.get_tasks("hospital_icu")
    icu_lines = [
        "# Hospital & ICU Acute Care (38 Tasks)",
        "",
        "Curated inpatient, emergency department, ICU organ-failure, mortality, and 30-day readmission battery — **100% Grade A external literature precedent**, validated **`38 / 38 PASS_V3`** on **MIMIC-IV v3.1 OMOP CDM** (`CLEAN_TIMESTAMP`, zero same-stay day-0 ICD leakage, all year-confounding AUROCs `0.51–0.55`), with **`41` pre-compiled OHDSI cohorts**.",
        "",
        "=== \"Python\"",
        "",
        "    ```python",
        "    import prediction_task_catalogue as ptc",
        "",
        "    tasks = ptc.get_tasks(\"hospital_icu\")                    # 38 ranked tasks (#1 -> #38)",
        "    short = ptc.get_tasks(\"hospital_icu\", max_horizon_days=30)",
        "    target, outcome = ptc.get_task_cohorts(\"mimic_admit_to_mort_30d\")",
        "    ```",
        "",
        "=== \"R\"",
        "",
        "    ```r",
        "    library(PredictionTaskCatalogue)",
        "",
        "    tasks   <- getCatalogueTasks(setting = \"hospital_icu\")",
        "    cohorts <- getCatalogueCohorts(setting = \"hospital_icu\", onlyTasks = \"mimic_admit_to_mort_30d\")",
        "    ```",
        "",
        "---",
        "",
        "## Complete Ranked Hospital & ICU Slate (`#1`–`#38`)",
        "",
        "| Rank | Tier | Task ID | Domain | Cohorts | TAR (d) | Mode | MIMIC Pop | MIMIC Events | Rate (%) | Yr AUC | Precedent |",
        "|:---:|---|---|---|---:|---:|---|---:|---:|---:|---:|---|",
    ]
    icu_tshort = {
        "Tier 1: Flagship Hospital/ICU": "T1 Flagship",
        "Tier 2: Core Hospital/ICU": "T2 Core",
        "Tier 3: Lab & Organ-Failure ICU": "T3 Lab/ICU",
    }
    for t in icu_tasks:
        pmid = f"[PMID {t.primary_pmid}](https://pubmed.ncbi.nlm.nih.gov/{t.primary_pmid}/) — {t.named_score}" if t.primary_pmid else t.named_score
        icu_lines.append(
            f"| **{t.recommended_rank}** | {icu_tshort.get(t.quality_tier, t.quality_tier)} | `{t.task_id}` | `{t.domain}` | "
            f"`{t.target_id}→{t.outcome_id}` | `{t.risk_window_start}..{t.risk_window_end}` | `{t.cohort_mode}` | "
            f"{fmt_int(t.extra.get('mimicPop'))} | {fmt_int(t.extra.get('mimicEvents'))} | "
            f"{fmt_flt(t.extra.get('mimicRatePct'))} | {fmt_flt(t.extra.get('mimicYearAuroc'), 3)} | {pmid} |"
        )
    icu_md = "\n".join(icu_lines) + "\n"
    assert "duckys" not in icu_md.lower()
    (docs_pop / "hospital-icu.md").write_text(icu_md, encoding="utf-8")

    # 4. docs/populations/claims-and-ehr.md (97 US Big-Six tasks: Wave 1 44/44 + Wave 2 53)
    w1_tasks = ptc.get_tasks(wave="wave1")
    w2_tasks = ptc.get_tasks(wave="wave2")
    ce_lines = [
        "# US Claims & Hospital EHR (97 Tasks)",
        "",
        "Longitudinal tasks spanning **6 clinical domains** (`Cardiovascular`, `Metabolic/Renal/GI`, `Oncology/Hematology`, `Neurology/Psychiatry`, `ID/Respiratory/OB/Peds`, `Surgery/Ortho/MSK`) designed for US commercial, Medicaid, Medicare claims (`CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `HEALTHVERITY`) and integrated hospital EHRs (`OPTUM_EHR`).",
        "",
        "- **Wave 1 (`44` tasks, `62` cohorts):** **`44 / 44` benchmark-ready** across all 6 US databases — **`249 / 254` (`98.0%`) eligible cells `PASS_V3`**, **`0 / 264` confounding flags**, **`36 / 44` passing `6/6` databases**.",
        "- **Wave 2 (`53` tasks, `88` cohorts):** `61` new Athena-verified causal cohorts (0 look-ahead, dual CPT4+SNOMED procedures, systemic oral drug routes, pre-production vocabulary hierarchy audit completed).",
        "",
        "=== \"Python\"",
        "",
        "    ```python",
        "    import prediction_task_catalogue as ptc",
        "",
        "    all_claims = ptc.get_tasks(\"claims\")               # 97 tasks (Wave 1 + Wave 2)",
        "    w1_verified = ptc.get_tasks(wave=\"wave1\")          # 44 tasks verified across 6 US DBs",
        "    ccae_ready = ptc.get_tasks(\"claims\", validated_on=\"CCAE\")",
        "    ```",
        "",
        "=== \"R\"",
        "",
        "    ```r",
        "    library(PredictionTaskCatalogue)",
        "",
        "    w1 <- getCatalogueTasks(wave = \"wave1\")",
        "    w2 <- getCatalogueTasks(wave = \"wave2\")",
        "    cohorts <- getCatalogueCohorts(wave = \"wave1\", onlyTasks = \"big6_mrgi_11_ckd_to_hospitalized_aki_1y\")",
        "    ```",
        "",
        "---",
        "",
        "## Wave 1: 6-Database Validated Tasks (`44 / 44` Ready)",
        "",
        "| Task ID | Domain | Cohorts | TAR (d) | `PASS_V3` (6 US DBs) | Total Events | Med Rate (%) | Med ER | Med syAUC |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    w1_sorted = sorted(w1_tasks, key=lambda t: (-int(w1_mat[t.task_id]["n_pass_v3"]), t.task_id))
    for t in w1_sorted:
        mr = w1_mat[t.task_id]
        ce_lines.append(
            f"| `{t.task_id}` | `{t.domain}` | `{t.target_id}→{t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | **{mr['n_pass_v3']}/6** | "
            f"{fmt_int(mr['total_events'])} | {mr['median_event_rate_pct']} | {mr['median_early_ratio']} | {mr['median_sy_auroc']} |"
        )

    ce_lines += [
        "",
        "---",
        "",
        "## Wave 2: Causal Expansion Tasks (`53` Tasks)",
        "",
        "| Task ID | Domain | Cohorts | TAR (d) | Target | Outcome |",
        "|---|---|---:|---:|---|---|",
    ]
    for t in sorted(w2_tasks, key=lambda x: (x.domain, x.task_id)):
        ce_lines.append(
            f"| `{t.task_id}` | `{t.domain}` | `{t.target_id}→{t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | {sanitize(t.target_desc)} | {sanitize(t.outcome_desc)} |"
        )

    ce_md = "\n".join(ce_lines) + "\n"
    assert "duckys" not in ce_md.lower()
    (docs_pop / "claims-and-ehr.md").write_text(ce_md, encoding="utf-8")

    print(
        f"SUCCESS: Generated catalogue_data.json ({len(explorer_rows)} tasks), "
        f"general-practice.md ({len(gp_tasks)} tasks), hospital-icu.md ({len(icu_tasks)} tasks), "
        f"claims-and-ehr.md ({len(w1_tasks) + len(w2_tasks)} tasks) — 0 small cells, 0 duckyS!"
    )


if __name__ == "__main__":
    main()
