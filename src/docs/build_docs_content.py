#!/usr/bin/env python3
"""Generate data-driven MkDocs population pages and interactive Task Explorer JSON
from single-source-of-truth pkg/inst/ registries and verified aggregate results.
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

FORBIDDEN_JARGON = re.compile(
    r"\b(duckyS|Wave-1C|ONE_IN_PL|Big-Six|Big Six|IpciBenchmark|IpciBench|SignalAdaptiveStudy|"
    r"CLEAN_TIMESTAMP|restrictedByVisit|SAR-\d+|Stream\s+[A-CX])\b|\(SAS\)|\(SAS\b|\bSAS\s+\d{4}|;\s*N\d+\)|\(N\d+\)",
    re.IGNORECASE,
)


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


def sanitize(text: str) -> str:
    """Remove internal study identifiers, file paths, and lab shorthand."""
    if not text:
        return ""
    s = text
    s = re.sub(r"duckyS(\.duckdb)?", "IPCI version S", s, flags=re.I)
    s = re.sub(r"/home/egill/[^\s,);'\"]+", "", s)
    # Strip internal study provenance parentheticals and file references
    s = re.sub(r"\s*\(SignalAdaptiveStudy[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s*\(SAS[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s*\(IpciBench(?:mark)?[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s*\(cdm\.death;\s*PL\s*25\)", "", s, flags=re.I)
    s = re.sub(r"\s*\(restrictedByVisit=\d+\)", "", s, flags=re.I)
    s = re.sub(r"[,;]\s*restrictedByVisit=\d+", "", s, flags=re.I)
    s = re.sub(r"\s*\(SAR-\d+[^)]*\)", "", s, flags=re.I)
    s = re.sub(r",\s*SAR-\d+", "", s, flags=re.I)
    s = re.sub(r"\bSAR-\d+\s*", "", s, flags=re.I)
    s = re.sub(r"\s*/\s*N\d+", "", s)
    s = re.sub(r";\s*N\d+\)", ")", s)
    s = re.sub(r"\s*\(N\d+\)", "", s)
    s = re.sub(r"\bBig-Six\b|\bBig Six\b", "US Claims & EHR", s, flags=re.I)
    s = re.sub(r"\bONE_IN_PL\b", "Wave 2", s)
    s = re.sub(r"\bWave-1C\b", "Wave 1", s, flags=re.I)
    s = re.sub(r"\s*\(OHDSI\s+Stream\s+[A-CX][^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\bOHDSI\s+Stream\s+[A-CX]\b", "", s, flags=re.I)
    s = re.sub(r"\bCLEAN_TIMESTAMP\b", "exact hospital/ICU timestamps", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def human_provenance(cid: int, raw_prov: str, coh_reg: dict[int, dict[str, str]]) -> tuple[str, bool]:
    """Return (clean_label, is_stock_pl) for any cohort ID."""
    reg = coh_reg.get(cid, {})
    src = reg.get("source", "")
    cname = reg.get("cohortName", "")
    if src == "PhenotypeLibrary_v3.37.0_AgeFiltered":
        m = re.search(r"Stock PL #(\d+),\s*([^)]+)\)", cname)
        if m:
            return f"Stock OHDSI PhenotypeLibrary #{m.group(1)} (+ {m.group(2)})", True
        return f"Stock OHDSI PhenotypeLibrary (+ Age rule) #{cid}", True
    if src.startswith("PhenotypeLibrary") or raw_prov.startswith("Stock PhenotypeLibrary"):
        return f"Stock OHDSI PhenotypeLibrary #{cid}", True
    if "SAS" in raw_prov or "SAS" in src:
        return "Erasmus MC Primary-Care Circe JSON", False
    if "IpciBenchmark" in raw_prov or "IpciBenchmark" in src:
        return "Erasmus MC Primary-Care Circe JSON", False
    if "Custom multi-dialect OHDSI SQL" in raw_prov or "Custom multi-dialect" in src:
        return "Custom Multi-Dialect OHDSI SQL (relative eGFR decline / ESRD)", False
    if "Visit-Anchored" in raw_prov or "Visit-Anchored" in src:
        return "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", False
    if "Death Table" in raw_prov or "Death Table" in src:
        return "Direct OMOP Death Table OHDSI SQL + Circe Reference JSON", False
    if "Inpatient Lab" in raw_prov or "Inpatient Lab" in src:
        return "Inpatient Lab-Threshold OHDSI SQL + Circe Reference JSON", False
    if "lab-rule" in raw_prov.lower() or "lab-rule" in src.lower():
        return "Custom Outpatient Lab-Rule Circe JSON", False
    if "Pure Circe" in raw_prov or "Pure Circe" in src:
        return "Hospital/ICU Pure Circe JSON", False
    if "Wave1" in src or "Wave2" in src or "causal" in src.lower():
        return "Causal Athena-Verified OHDSI Circe JSON", False
    if raw_prov:
        return sanitize(raw_prov), False
    return "Causal OHDSI Circe JSON", False


def short_prov(label: str, is_stock: bool, cid: int) -> str:
    if is_stock:
        m = re.search(r"PhenotypeLibrary #(\d+)\s*\(\+\s*([^)]+)\)", label)
        if m:
            return f"Stock PL #{m.group(1)} (+{m.group(2)})"
        return f"Stock PL #{cid}"
    if "Erasmus MC" in label:
        return "Primary-Care JSON"
    if "Multi-Dialect OHDSI SQL" in label:
        return "Custom OHDSI SQL"
    if "Visit-Anchored" in label:
        return "Visit OHDSI SQL"
    if "Death Table" in label:
        return "Death OHDSI SQL"
    if "Inpatient Lab" in label:
        return "Lab OHDSI SQL"
    if "Outpatient Lab-Rule" in label:
        return "Lab Circe JSON"
    if "Hospital/ICU Pure" in label:
        return "Pure Circe JSON"
    return "GP-Adapted Circe"


def assert_clean(text: str, name: str) -> None:
    m = FORBIDDEN_JARGON.search(text)
    if m:
        start = max(0, m.start() - 40)
        end = min(len(text), m.end() + 40)
        raise AssertionError(f"Leaked internal jargon {m.group(0)!r} in {name}: ...{text[start:end]!r}...")


def main() -> None:
    docs_pop = ROOT / "docs" / "populations"
    docs_assets = ROOT / "docs" / "assets"
    docs_pop.mkdir(parents=True, exist_ok=True)
    docs_assets.mkdir(parents=True, exist_ok=True)

    coh_reg = {int(r["cohortId"]): r for r in load_csv("pkg/inst/cohorts/CohortsToCreate.csv")}
    w1_mat = {
        r["task_id"]: r
        for r in load_csv("data/us_big6_catalogue/wave1_pl44/us_big6_wave1c_results/wave1_final_big6_master_matrix.csv")
    }
    w2_mat = {
        r["task_id"]: r
        for r in load_csv("data/us_big6_catalogue/wave2_one_in_pl/us_big6_results/wave2_big6_master_matrix.csv")
    }
    w2_pending_ids = {
        "big6_onc_itp_to_severe_bleeding_1y",
        "big6_np_bzd_new_user_to_injurious_fall_180d",
        "big6_cv_clti_revasc_to_major_amputation_1y",
        "big6_onc_scd_to_acute_chest_syndrome_1y",
        "big6_cv_ami_discharge_to_recurrent_mi_stroke_3y",
        "big6_np_schizophrenia_to_clozapine_trs_2y",
        "big6_onc_hematochezia_to_crc_1y",
        "big6_np_tbi_to_pte_2y",
    }
    w1_elig_map = {
        "big6_mrgi_14_incident_hemodialysis_to_mortality_1y": 3,
        "big6_mrgi_17_acute_pancreatitis_to_mortality_30d": 3,
        "big6_surg_cardiac_to_mortality_30d": 3,
        "big6_idrs_postpartum_vte_42d": 5,
    }
    w2_notes = {
        "big6_onc_itp_to_severe_bleeding_1y": "Refined to pure primary ITP (#93062, excl. pancytopenia/aplastic) — pending 6-DB confirmation",
        "big6_np_bzd_new_user_to_injurious_fall_180d": "Refined to oral benzodiazepines (#93063, excl. IV midazolam) — pending 6-DB confirmation",
        "big6_cv_clti_revasc_to_major_amputation_1y": "Refined to major AKA/BKA amputation (#93064) + TAR 15..365d — pending 6-DB confirmation",
        "big6_onc_scd_to_acute_chest_syndrome_1y": "Refined to true SCD >=2016 (#93065, excl. generic hemoglobinopathy) — pending 6-DB confirmation",
        "big6_cv_ami_discharge_to_recurrent_mi_stroke_3y": "TAR updated to 30..1095d — pending 6-DB confirmation",
        "big6_np_schizophrenia_to_clozapine_trs_2y": "TAR updated to 30..730d — pending 6-DB confirmation",
        "big6_onc_hematochezia_to_crc_1y": "TAR updated to 30..365d — pending 6-DB confirmation",
        "big6_np_tbi_to_pte_2y": "TAR updated to 30..730d — pending 6-DB confirmation",
        "big6_idrs_acei_angioedema_1y": "4/6 PASS_V3 (clinically expected week-1 acute ACEi angioedema)",
        "big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y": "5/6 PASS_V3 (HEALTHVERITY syAUC 0.703, +0.003 over 0.70)",
    }

    # 1. Build docs/assets/catalogue_data.json for Interactive Task Explorer (all 170 unique tasks)
    all_tasks = ptc.get_tasks()
    explorer_rows = []
    for t in all_tasks:
        t_prov, t_stock = human_provenance(t.target_id, t.target_provenance, coh_reg)
        o_prov, o_stock = human_provenance(t.outcome_id, t.outcome_provenance, coh_reg)
        cmode = t.cohort_mode or "Pure Circe JSON"

        val_summary = ""
        if t.wave == "general_practice":
            pop = t.extra.get("ipciVersionSPop", "")
            ev = t.extra.get("ipciVersionSEvents", "")
            rate = t.extra.get("ipciVersionSRatePct", "")
            sy = t.extra.get("ipciVersionSSiteYearAuroc", "")
            check_min5(pop, f"{t.task_id}:pop")
            check_min5(ev, f"{t.task_id}:ev")
            val_summary = (
                f"IPCI version S: PASS_V3 · pop={fmt_int(pop)}, events={fmt_int(ev)} "
                f"({fmt_flt(rate)}%), Site+Yr AUC={fmt_flt(sy, 3)}"
            )
        elif t.wave == "hospital_icu":
            pop = t.extra.get("mimicPop", "")
            ev = t.extra.get("mimicEvents", "")
            rate = t.extra.get("mimicRatePct", "")
            sy = t.extra.get("mimicYearAuroc", "")
            check_min5(pop, f"{t.task_id}:pop")
            check_min5(ev, f"{t.task_id}:ev")
            val_summary = (
                f"MIMIC-IV v3.1: PASS_V3 · pop={fmt_int(pop)}, events={fmt_int(ev)} "
                f"({fmt_flt(rate)}%), Yr AUC={fmt_flt(sy, 3)}"
            )
        elif t.wave == "wave1" and t.task_id in w1_mat:
            mr = w1_mat[t.task_id]
            w1_elig = w1_elig_map.get(t.task_id, 6)
            check_min5(mr["total_population"], f"{t.task_id}:pop")
            check_min5(mr["total_events"], f"{t.task_id}:ev")
            val_summary = (
                f"US Claims & EHR (6 databases): {mr['n_pass_v3']}/{w1_elig} eligible PASS_V3 · "
                f"total events={fmt_int(mr['total_events'])}, "
                f"median rate={fmt_flt(mr['median_event_rate_pct'])}%, "
                f"median Site+Yr AUC={fmt_flt(mr['median_sy_auroc'], 3)}"
            )
        elif t.wave == "wave2" and t.task_id in w2_mat:
            mr = w2_mat[t.task_id]
            check_min5(mr["total_population"], f"{t.task_id}:pop")
            check_min5(mr["total_events"], f"{t.task_id}:ev")
            prefix = "Pre-polish Pass-1 (US Claims & EHR)" if t.task_id in w2_pending_ids else "US Claims & EHR (6 databases)"
            val_summary = (
                f"{prefix}: {mr['n_pass_v3']}/{mr['n_eligible_dbs']} eligible PASS_V3 · "
                f"total events={fmt_int(mr['total_events'])}, "
                f"median rate={fmt_flt(mr['median_event_rate_pct'])}%, "
                f"median Site+Yr AUC={fmt_flt(mr['median_sy_auroc'], 3)}"
            )
            if t.task_id in w2_notes:
                val_summary += f" · Note: {w2_notes[t.task_id]}"

        explorer_rows.append(
            {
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
                "cohort_mode": cmode,
                "target_provenance": t_prov,
                "outcome_provenance": o_prov,
                "target_is_stock_pl": t_stock,
                "outcome_is_stock_pl": o_stock,
                "target_desc": sanitize(t.target_desc),
                "outcome_desc": sanitize(t.outcome_desc),
                "named_score": sanitize(t.named_score),
                "primary_pmid": t.primary_pmid,
                "min_age": t.min_age,
                "max_age": t.max_age,
                "sex": t.sex,
                "paper_alignment": t.paper_alignment,
                "paper_population": sanitize(t.paper_population),
                "paper_deviations": sanitize(t.paper_deviations),
                "validation_summary": val_summary,
            }
        )

    explorer_json = json.dumps(
        {"version": ptc.__version__, "n_tasks": len(explorer_rows), "tasks": explorer_rows},
        indent=2,
    )
    assert_clean(explorer_json, "docs/assets/catalogue_data.json")
    (docs_assets / "catalogue_data.json").write_text(explorer_json, encoding="utf-8")

    # 2. docs/populations/general-practice.md (dynamic counts + Explorer deep links)
    gp_tasks = ptc.get_tasks("general_practice")
    gp_cohorts = ptc.get_cohorts("general_practice")
    gp_stock_exact_n = sum(1 for c in gp_cohorts if c.source.startswith("PhenotypeLibrary") and "AgeFiltered" not in c.source)
    gp_stock_age_n = sum(1 for c in gp_cohorts if c.source == "PhenotypeLibrary_v3.37.0_AgeFiltered")
    gp_all_n = len(ptc.get_tasks("general_practice", include_cross_setting=True))
    gp_extra_n = gp_all_n - len(gp_tasks)

    gp_lines = [
        f"# General Practice / Primary Care ({len(gp_tasks)} Tasks)",
        "",
        f"Curated longitudinal primary-care prediction battery validated **`{len(gp_tasks)} / {len(gp_tasks)}` [`PASS_V3`](../methodology.md#verdict)** on **IPCI version S** (Dutch General Practice OMOP CDM), with **zero target look-ahead**, self-contained age/sex eligibility in every target cohort, and **`{len(gp_cohorts)}` pre-compiled OHDSI cohorts** (`{gp_stock_exact_n}` unmodified Stock OHDSI PhenotypeLibrary (PL) cohorts, `{gp_stock_age_n}` age-filtered Stock PL target wrappers `#96xxx`, and `{len(gp_cohorts) - gp_stock_exact_n - gp_stock_age_n}` primary-care / lab-rule cohorts).",
        "",
        f"Tasks are ranked **`#1` to `#{len(gp_tasks)}`** by plug-and-play quality so you can start directly at `#1`. Click any task ID to open its full definition and copyable code in the [Task Explorer](../explorer.md).",
        "",
        "=== \"Python\"",
        "",
        "    ```python",
        "    import prediction_task_catalogue as ptc",
        "",
        f"    tasks = ptc.get_tasks(\"general_practice\")  # {len(gp_tasks)} ranked tasks (#1 -> #{len(gp_tasks)})",
        "    target, outcome = ptc.get_task_cohorts(\"af_to_mortality_1y\")",
        "    ptc.export_cohorts(\"./gp_task1\", only_tasks=[\"af_to_mortality_1y\"])",
        "    ```",
        "",
        "=== \"R\"",
        "",
        "    ```r",
        "    library(PredictionTaskCatalogue)",
        "",
        "    tasks   <- getCatalogueTasks(setting = \"general_practice\")",
        "    cohorts <- getCatalogueCohorts(setting = \"general_practice\", onlyTasks = \"af_to_mortality_1y\")",
        "    exportCatalogueCohorts(\"./gp_task1\", onlyTasks = \"af_to_mortality_1y\")",
        "    ```",
        "",
        "---",
        "",
        "## Start Here: Top 5 Flagship GP Tasks",
        "",
        "| Rank | Task ID | Cohorts (`T → O`) | TAR (d) | IPCI Events | Site+Yr AUC | Paper / Why Start Here |",
        "|:---:|---|---|---:|---:|---:|---|",
    ]
    why_gp = {
        "af_to_mortality_1y": "**Stock PL `#405` (+ Age `>= 18`) → Stock PL `#25`**, [GARFIELD-AF (PMID 29273652)](https://pubmed.ncbi.nlm.nih.gov/29273652/), lowest confounding (`0.565`).",
        "dementia_to_mortality_1y": "**100% Stock PL** (`#864 → #25`), [Deardorff 2022 (PMID 36156062)](https://pubmed.ncbi.nlm.nih.gov/36156062/), ultra-clean Early Ratio `0.26`.",
        "adults_to_incident_af_6m": "**Stock PL `#1071` (+ Age `18–100`) → Stock PL `#405`**, [UCHealth OMOP AF (PMID 31951272)](https://pubmed.ncbi.nlm.nih.gov/31951272/), 6-month screening.",
        "adults40_to_ascvd_mace_5y": "[SCORE2 (PMID 34120177)](https://pubmed.ncbi.nlm.nih.gov/34120177/) CVD benchmark, highest power (`84,479` events, `0.7%` zero sites).",
        "hf_to_mortality_1y": "[MAGGIC Score (PMID 23095984)](https://pubmed.ncbi.nlm.nih.gov/23095984/), `7,764` events (`17.3%`), broadest coverage (`0.3%` zero sites).",
    }
    for t in gp_tasks[:5]:
        gp_lines.append(
            f"| **#{t.recommended_rank}** | [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.target_id} → {t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | {fmt_int(t.extra.get('ipciVersionSEvents'))} | "
            f"{fmt_flt(t.extra.get('ipciVersionSSiteYearAuroc'), 3)} | {why_gp.get(t.task_id, sanitize(t.named_score))} |"
        )

    gp_lines += [
        "",
        "!!! info \"Why do we check Site + Year AUC (`syAUC`) and Early Ratio (`ER`)?\"",
        "    In multi-practice EHR databases, a model can look deceptively accurate simply by learning **which GP practice** recorded a patient or **which calendar year** they entered (e.g., when coding guidelines change or only a subset of practices record a diagnosis). To rule that out, we fit a trivial 5-fold CV baseline using **only care-site ID and index year** ([`Site+Yr AUC`](../methodology.md#m5)). A low score (`< 0.70`, ideally `0.50–0.65`) confirms that practice and calendar-time confounding cannot trivially predict the outcome — forcing clinical models to learn real patient risk. Similarly, [**Early Ratio (`< 5.0`)**](../methodology.md#m3) checks that outcomes are not spiked in the **first 7 days of the Time-at-Risk window** (`risk_window_start` to `risk_window_start + 6`) from baseline diagnostic workup. See [Methodology & QA](../methodology.md) for all 7 diagnostic modules.",
        "",
        "---",
        "",
        f"## Complete Ranked General Practice Slate (`#1`–`#{len(gp_tasks)}`)",
        "",
        "*Metrics key ([Methodology](../methodology.md)): **TAR** = Time-at-Risk window in days; **ER** = first-7-day TAR early-event ratio (`< 5.0` for `risk_window_end >= 31d`); **syAUC** = Site + Year 5-fold CV AUROC (`< 0.70`); [**Grade**](../methodology.md#grades) = literature precedent (`A` external / `B` internal).*",
        "",
        "| # | Task ID | Domain | TAR (d) | Grade | Events (Rate) | ER / syAUC | Provenance (`T` / `O`) | Precedent |",
        "|:---:|---|---|---:|:---:|---:|---:|---|---|",
    ]
    for t in gp_tasks:
        t_prov, t_stock = human_provenance(t.target_id, t.target_provenance, coh_reg)
        o_prov, o_stock = human_provenance(t.outcome_id, t.outcome_provenance, coh_reg)
        prov = f"{short_prov(t_prov, t_stock, t.target_id)} / {short_prov(o_prov, o_stock, t.outcome_id)}"
        score_clean = sanitize(t.named_score)
        pmid = f"[PMID {t.primary_pmid}](https://pubmed.ncbi.nlm.nih.gov/{t.primary_pmid}/) — {score_clean}" if t.primary_pmid else score_clean
        ev_str = f"{fmt_int(t.extra.get('ipciVersionSEvents'))} ({fmt_flt(t.extra.get('ipciVersionSRatePct'))}%)"
        qa_str = f"{fmt_flt(t.extra.get('ipciVersionSEarlyRatio'))} / {fmt_flt(t.extra.get('ipciVersionSSiteYearAuroc'), 3)}"
        gp_lines.append(
            f"| **{t.recommended_rank}** | [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.domain}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | **{t.precedent_grade}** | "
            f"{ev_str} | {qa_str} | {prov} | {pmid} |"
        )

    gp_lines += [
        "",
        f"!!! info \"Need the additional {gp_extra_n} GP-viable cross-setting tasks too?\"",
        f"    Pass `include_cross_setting=True` in Python (`ptc.get_tasks(\"general_practice\", include_cross_setting=True)`) to retrieve all **{gp_all_n}** tasks that passed [`PASS_V3`](../methodology.md) on IPCI version S (adding prediabetes → T2DM, pediatric wheeze/eczema → asthma, post-discharge HF mortality, systemic antineoplastics mortality, AML mortality, and antidepressant TRD).",
    ]
    gp_md = "\n".join(gp_lines) + "\n"
    assert_clean(gp_md, "docs/populations/general-practice.md")
    (docs_pop / "general-practice.md").write_text(gp_md, encoding="utf-8")

    # 3. docs/populations/hospital-icu.md (38 ranked Hospital & ICU tasks + Top 5 Start Here)
    icu_tasks = ptc.get_tasks("hospital_icu")
    icu_cohorts = ptc.get_cohorts("hospital_icu")
    icu_lines = [
        f"# Hospital & ICU Acute Care ({len(icu_tasks)} Tasks)",
        "",
        f"Curated inpatient, emergency department, ICU organ-failure, mortality, and 30-day readmission battery — **100% [Grade A](../methodology.md#grades) external literature precedent**, validated **`{len(icu_tasks)} / {len(icu_tasks)}` [`PASS_V3`](../methodology.md#verdict)** on **MIMIC-IV v3.1 OMOP CDM** (exact hospital/ICU timestamps, zero same-stay day-0 ICD leakage, all year-confounding AUROCs `0.51–0.55`), with **`{len(icu_cohorts)}` pre-compiled OHDSI cohorts**. While `2 / 38` tasks are Pure Circe JSON, `36 / 38` ship verified multi-dialect OHDSI SQL sidecars alongside Circe reference JSONs because exact discharge timestamps and patient-relative KDIGO serum-creatinine rises cannot be expressed purely in standard Circe JSON.",
        "",
        "=== \"Python\"",
        "",
        "    ```python",
        "    import prediction_task_catalogue as ptc",
        "",
        f"    tasks = ptc.get_tasks(\"hospital_icu\")                    # {len(icu_tasks)} ranked tasks (#1 -> #{len(icu_tasks)})",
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
        "## Start Here: Top 5 Flagship Hospital & ICU Tasks",
        "",
        "| Rank | Task ID | Cohorts (`T → O`) | TAR (d) | MIMIC Events | Yr AUC | Reference Paper / Score |",
        "|:---:|---|---|---:|---:|---:|---|",
    ]
    for t in icu_tasks[:5]:
        score_clean = sanitize(t.named_score)
        cite = f"[PMID {t.primary_pmid}](https://pubmed.ncbi.nlm.nih.gov/{t.primary_pmid}/) — {score_clean}" if t.primary_pmid else score_clean
        icu_lines.append(
            f"| **#{t.recommended_rank}** | [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.target_id} → {t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | {fmt_int(t.extra.get('mimicEvents'))} | "
            f"{fmt_flt(t.extra.get('mimicYearAuroc'), 3)} | {cite} |"
        )

    icu_lines += [
        "",
        "!!! info \"Why do we report Calendar-Year AUC (`Yr AUC`) instead of Site+Yr AUC or Early Ratio?\"",
        "    Because MIMIC-IV comes from a single health system with shifted anchor years, we fit a 5-fold CV baseline using **only anchor year** ([`Yr AUC`](../methodology.md#m5)) to confirm that coding-era or database-drift artifacts do not trivially predict outcomes (all 38 tasks sit cleanly at `0.51–0.55`, near random chance `0.50`). Early Ratio (`ER`) is omitted because most acute hospital/ICU tasks have `risk_window_end <= 30` days, where a first-7-day workup ratio is not applicable. See [Methodology & QA](../methodology.md).",
        "",
        "---",
        "",
        f"## Complete Ranked Hospital & ICU Slate (`#1`–`#{len(icu_tasks)}`)",
        "",
        "*Metrics key ([Methodology](../methodology.md)): **TAR** = risk window days; **Yr AUC** = calendar-year confounding AUROC (`< 0.70`); **Mode** = Pure Circe JSON vs. Circe JSON + multi-dialect OHDSI SQL.*",
        "",
        "| # | Task ID | Domain | TAR (d) | Mode | Events (Rate) | Yr AUC | Precedent |",
        "|:---:|---|---|---:|---|---:|---:|---|",
    ]
    for t in icu_tasks:
        score_clean = sanitize(t.named_score)
        pmid = f"[PMID {t.primary_pmid}](https://pubmed.ncbi.nlm.nih.gov/{t.primary_pmid}/) — {score_clean}" if t.primary_pmid else score_clean
        ev_str = f"{fmt_int(t.extra.get('mimicEvents'))} ({fmt_flt(t.extra.get('mimicRatePct'))}%)"
        icu_lines.append(
            f"| **{t.recommended_rank}** | [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.domain}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | `{t.cohort_mode}` | "
            f"{ev_str} | {fmt_flt(t.extra.get('mimicYearAuroc'), 3)} | {pmid} |"
        )
    icu_md = "\n".join(icu_lines) + "\n"
    assert_clean(icu_md, "docs/populations/hospital-icu.md")
    (docs_pop / "hospital-icu.md").write_text(icu_md, encoding="utf-8")

    # 4. docs/populations/claims-and-ehr.md (97 Claims & EHR tasks: Wave 1 44/44 + Wave 2 53)
    w1_tasks = ptc.get_tasks(wave="wave1")
    w2_tasks = ptc.get_tasks(wave="wave2")
    w1_cohorts = ptc.get_cohorts(wave="wave1")
    w2_cohorts = ptc.get_cohorts(wave="wave2")
    claims_n = len(ptc.get_tasks("claims"))
    ehr_n = len(ptc.get_tasks("hospital_ehr"))

    ce_lines = [
        f"# Claims & Hospital EHR ({claims_n} Tasks)",
        "",
        f"Longitudinal tasks spanning **6 clinical domains** (`Cardiovascular`, `Metabolic/Renal/GI`, `Oncology/Hematology`, `Neurology/Psychiatry`, `ID/Respiratory/OB/Peds`, `Surgery/Ortho/MSK`) designed for US commercial, Medicaid, and Medicare claims (`CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `HEALTHVERITY` — **{claims_n} tasks**) and integrated hospital EHRs (`OPTUM_EHR` — **{ehr_n} tasks**). See the [Validated Databases Reference](index.md#validated-databases) for each database's population scope and death-table availability.",
        "",
        f"- **Wave 1 (`{len(w1_tasks)}` tasks, `{len(w1_cohorts)}` cohorts):** **`{len(w1_tasks)} / {len(w1_tasks)}` benchmark-ready** across all 6 US databases — **`249 / 254` (`98.0%`) eligible database-task cells [`PASS_V3`](../methodology.md#verdict)**, **`0 / 264` confounding flags**, **`40 / 44` passing `100%` of eligible databases**.",
        f"- **Wave 2 (`{len(w2_tasks)}` tasks, `{len(w2_cohorts)}` cohorts):** Screened across all 6 US databases (`528 / 528` cohort generations succeeded, `0` SQL failures) — **`45 / 53` (`84.9%`) passing `100%` of eligible databases on initial screening** (`270 / 295 = 91.5%` eligible cells [`PASS_V3`](../methodology.md#verdict)), with `8` refined tasks queued for confirmation (`wave2c`).",
        "",
        "=== \"Python\"",
        "",
        "    ```python",
        "    import prediction_task_catalogue as ptc",
        "",
        f"    all_claims  = ptc.get_tasks(\"claims\")               # {claims_n} tasks (Wave 1 + Wave 2)",
        f"    w1_verified = ptc.get_tasks(wave=\"wave1\")          # {len(w1_tasks)} tasks verified across 6 US DBs",
        "    ccae_ready  = ptc.get_tasks(\"claims\", validated_on=\"CCAE\")",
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
        "## Start Here: Top 5 Flagship Claims & EHR Tasks",
        "",
        "| Task ID | Domain | TAR (d) | US DBs `PASS_V3` | Total Events | Med Rate (%) | Med syAUC |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    w1_top5_ids = [
        "big6_mrgi_11_ckd_to_hospitalized_aki_1y",
        "big6_np_ischemic_stroke_to_recurrent_stroke_1y",
        "big6_cv_af_no_hf_to_incident_hf_hosp_3y",
        "big6_onc_glioma_to_vte_1y",
        "big6_np_bipolar_lithium_to_ckd_3y",
    ]
    w1_by_id = {t.task_id: t for t in w1_tasks}
    assert len(w1_top5_ids) == 5, "Top 5 list must contain exactly 5 tasks"
    for tid in w1_top5_ids:
        assert tid in w1_by_id, f"Missing Top 5 Wave 1 task ID: {tid}"
        t = w1_by_id[tid]
        mr = w1_mat[tid]
        ce_lines.append(
            f"| [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.domain}` | `{t.risk_window_start}..{t.risk_window_end}` | "
            f"**{mr['n_pass_v3']}/6** | {fmt_int(mr['total_events'])} | {fmt_flt(mr['median_event_rate_pct'])} | {fmt_flt(mr['median_sy_auroc'], 3)} |"
        )

    ce_lines += [
        "",
        "!!! info \"Why do we report Site + Year AUC (`syAUC`)?\"",
        "    In multi-site claims and EHR databases, a trivial baseline using **only care-site ID and index year** ([`syAUC`](../methodology.md#m5)) catches coding-era shifts (such as ICD-9 → ICD-10 transitions) or site-specific capture artifacts before model training. Every Wave 1 task achieves `0 / 6` confounding flags (`syAUC < 0.70`). See [Methodology & QA](../methodology.md).",
        "",
        "---",
        "",
        f"## Wave 1: 6-Database Validated Tasks (`{len(w1_tasks)} / {len(w1_tasks)}` Ready)",
        "",
        "*Metrics key ([Methodology](../methodology.md)): **PASS_V3 / Elig** = passing US databases out of structurally/biologically eligible databases (mortality tasks evaluate on the 3 databases with populated `death` tables; postpartum VTE evaluates on the 5 non-Medicare databases — see [Database Key](index.md#validated-databases)); **Med ER** = median first-7-day TAR early-event ratio (`risk_window_start` to `risk_window_start + 6`, computed for `risk_window_end >= 31d`); **Med syAUC** = median Site + Year CV AUROC.*",
        "",
        "| Task ID | Domain | Cohorts | TAR (d) | `PASS_V3` / Elig | Total Events | Med Rate (%) | Med ER | Med syAUC |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    w1_sorted = sorted(
        w1_tasks,
        key=lambda t: (
            -(int(w1_mat[t.task_id]["n_pass_v3"]) == w1_elig_map.get(t.task_id, 6)),
            -int(w1_mat[t.task_id]["n_pass_v3"]),
            t.task_id,
        ),
    )
    for t in w1_sorted:
        mr = w1_mat[t.task_id]
        w1_elig = w1_elig_map.get(t.task_id, 6)
        ce_lines.append(
            f"| [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.domain}` | `{t.target_id}→{t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | **{mr['n_pass_v3']}/{w1_elig}** | "
            f"{fmt_int(mr['total_events'])} | {fmt_flt(mr['median_event_rate_pct'])} | "
            f"{fmt_flt(mr['median_early_ratio'])} | {fmt_flt(mr['median_sy_auroc'], 3)} |"
        )

    w2_n_clean = sum(
        1 for t in w2_tasks if int(w2_mat[t.task_id]["n_pass_v3"]) == int(w2_mat[t.task_id]["n_eligible_dbs"])
    )
    ce_lines += [
        "",
        "---",
        "",
        f"## Wave 2: 6-Database Screened Expansion Tasks (`{w2_n_clean} / {len(w2_tasks)}` Clean on Initial Screening)",
        "",
        "!!! note \"Wave 2 Audit Transparency & `wave2c` Polish Rerun\"",
        "    All **53 Wave 2 tasks** completed `TaskDiagnosticsV3` M1–M7 screening across all 6 US databases (`528 / 528` cohort generations, `0` SQL errors, `270 / 295 = 91.5%` eligible cells [`PASS_V3`](../methodology.md#verdict)). **`45 / 53`** passed 100% of eligible databases immediately (**`43` ready as-is** + **`2` passing tasks proactively refined via M1/M7**: pure primary ITP `#93062` and oral-only benzodiazepines `#93063`). Of the remaining `8` tasks, **`2`** are kept as-is (diabetic retinopathy `5/6` with `HEALTHVERITY syAUC = 0.703`; ACEi angioedema `4/6` with clinically expected week-1 acute onset) and **`6`** were refined for cohort or TAR-start polish → **`8` total updated tasks queued in `wave2c`**.",
        "",
        "    **Important reading note:** For the 8 rows marked `pending 6-DB confirmation` below, the **Cohorts** and **TAR (d)** columns show the *updated* `v0.8.0` definitions bundled in the package, while the numeric metrics (`PASS_V3 / Elig`, Events, Rate, ER, syAUC) reflect the **pre-polish initial screening results** that motivated each fix.",
        "",
        "*Metrics key ([Methodology](../methodology.md)): **PASS_V3 / Elig** = passing US databases out of biologically/structurally eligible databases (see [Database Key](index.md#validated-databases)); **Med ER** = median first-7-day TAR early-event ratio (`risk_window_start` to `risk_window_start + 6`, computed for `risk_window_end >= 31d`); **Med syAUC** = median Site + Year CV AUROC.*",
        "",
        "| Task ID | Domain | Cohorts | TAR (d) | `PASS_V3` / Elig | Total Events | Med Rate (%) | Med ER | Med syAUC | Notes |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    w2_sorted = sorted(
        w2_tasks,
        key=lambda t: (
            -(int(w2_mat[t.task_id]["n_pass_v3"]) == int(w2_mat[t.task_id]["n_eligible_dbs"])),
            t.task_id in w2_notes,
            -int(w2_mat[t.task_id]["n_pass_v3"]),
            t.task_id,
        ),
    )
    for t in w2_sorted:
        mr = w2_mat[t.task_id]
        note = w2_notes.get(t.task_id, "Ready")
        ce_lines.append(
            f"| [`{t.task_id}`](../explorer.md?task={t.task_id}) | `{t.domain}` | `{t.target_id}→{t.outcome_id}` | "
            f"`{t.risk_window_start}..{t.risk_window_end}` | **{mr['n_pass_v3']}/{mr['n_eligible_dbs']}** | "
            f"{fmt_int(mr['total_events'])} | {fmt_flt(mr['median_event_rate_pct'])} | "
            f"{fmt_flt(mr['median_early_ratio'])} | {fmt_flt(mr['median_sy_auroc'], 3)} | {note} |"
        )

    ce_md = "\n".join(ce_lines) + "\n"
    assert_clean(ce_md, "docs/populations/claims-and-ehr.md")
    (docs_pop / "claims-and-ehr.md").write_text(ce_md, encoding="utf-8")

    # Verify all authored docs pages too!
    for md_path in sorted((ROOT / "docs").rglob("*.md")):
        assert_clean(md_path.read_text(encoding="utf-8"), str(md_path.relative_to(ROOT)))
    assert_clean((ROOT / "README.md").read_text(encoding="utf-8"), "README.md")

    print(
        f"SUCCESS: Generated catalogue_data.json ({len(explorer_rows)} tasks), "
        f"general-practice.md ({len(gp_tasks)}), hospital-icu.md ({len(icu_tasks)}), "
        f"claims-and-ehr.md ({len(w1_tasks) + len(w2_tasks)}) — 0 small cells, 0 leaked internal jargon!"
    )


if __name__ == "__main__":
    main()
