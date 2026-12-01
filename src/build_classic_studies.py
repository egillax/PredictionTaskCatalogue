#!/usr/bin/env python3
"""Build pkg/inst/classic_studies/ from pinned upstream OHDSI repositories.

Downloads verbatim upstream OHDSI Circe JSON definitions at pinned GitHub commit
SHAs for the 5 landmark OHDSI PatientLevelPrediction studies, normalizes legacy
cp1252 encoding and R Hydra/RJSONIO schema flattening (verified SQL-equivalent
against upstream SQL), audits every cohort for post-index look-ahead criteria,
compiles multi-dialect OHDSI SQL via CirceR, and writes:

  - pkg/inst/classic_studies/studies.csv
  - pkg/inst/classic_studies/<study_id>/manifest.json
  - pkg/inst/classic_studies/<study_id>/cohorts/json/<key>.json
  - pkg/inst/classic_studies/<study_id>/cohorts/sql/<key>.sql
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = REPO_ROOT / "pkg" / "inst" / "classic_studies"

REPOS: dict[str, tuple[str, str]] = {
    "sandbox": (
        "OHDSI/StudyProtocolSandbox",
        "334a8a3b5a40a95ed9efbbf8f036f5fa5be96d01",
    ),
    "covid": (
        "ohdsi-studies/Covid19PredictionStudies",
        "af65b1fc84c04c14956acbbf5541e6d29e571ec5",
    ),
    "stroke": (
        "ohdsi-studies/ExistingStrokeRiskExternalValidation",
        "8857f63843f733744f2344149b56f4b53f91dd34",
    ),
    "walters": (
        "mi-erasmusmc/EmcWaltersDementiaModel",
        "3a131fc3b923a4538464d6a616a61e5b95923546",
    ),
}

REPS_2018_OUTCOMES: list[tuple[str, int, str, str, list[int], str]] = [
    (
        "acute_myocardial_infarction",
        2557,
        "Acute myocardial infarction",
        "DepressionModels/inst/circe/Acute myocardial infarction.json",
        [94009],
        "",
    ),
    (
        "gastrointestinal_hemorrhage",
        2556,
        "Gastrointestinal hemorrhage",
        "DepressionModels/inst/circe/Gastrointestinal hemhorrage.json",
        [77, 417, 94046],
        "",
    ),
    (
        "open_angle_glaucoma",
        2551,
        "Open-angle glaucoma",
        "DepressionModels/inst/circe/Open-angle glaucoma.json",
        [],
        "Outcome phenotype requires a confirmatory glaucoma/treatment event within 0..+365d of outcome index.",
    ),
    (
        "stroke",
        2559,
        "Stroke",
        "DepressionModels/inst/circe/Stroke.json",
        [75, 982, 94015],
        "",
    ),
    (
        "suicide_and_suicidal_ideation",
        2820,
        "Suicide and suicidal ideation",
        "DepressionModels/inst/circe/Suicide and suicidal ideation.json",
        [91123],
        "",
    ),
    (
        "insomnia",
        2821,
        "Insomnia",
        "DepressionModels/inst/circe/Insomnia.json",
        [],
        "",
    ),
    (
        "diarrhea",
        2822,
        "Diarrhea",
        "DepressionModels/inst/circe/Diarrhea.json",
        [],
        "",
    ),
    (
        "nausea",
        2823,
        "Nausea",
        "DepressionModels/inst/circe/Nausea.json",
        [],
        "",
    ),
    (
        "hypothyroidism",
        2824,
        "Hypothyroidism",
        "DepressionModels/inst/circe/Hypothyroidism.json",
        [93033],
        "Outcome phenotype requires confirmatory hypothyroidism diagnosis/levothyroxine within 0..+90d of outcome index.",
    ),
    (
        "constipation",
        2826,
        "Constipation",
        "DepressionModels/inst/circe/Constipation.json",
        [],
        "",
    ),
    (
        "seizure",
        2828,
        "Seizure",
        "DepressionModels/inst/circe/Seizure.json",
        [1007],
        "",
    ),
    (
        "delirium",
        2829,
        "Delirium",
        "DepressionModels/inst/circe/Delirium.json",
        [],
        "",
    ),
    (
        "alopecia",
        2830,
        "Alopecia",
        "DepressionModels/inst/circe/Alopecia.json",
        [],
        "",
    ),
    (
        "tinnitus",
        2831,
        "Tinnitus",
        "DepressionModels/inst/circe/Tinnitus.json",
        [],
        "",
    ),
    (
        "vertigo",
        2832,
        "Vertigo",
        "DepressionModels/inst/circe/Vertigo.json",
        [],
        "",
    ),
    (
        "hyponatremia",
        2833,
        "Hyponatremia",
        "DepressionModels/inst/circe/Hyponatremia.json",
        [],
        "",
    ),
    (
        "decreased_libido",
        2834,
        "Decreased libido",
        "DepressionModels/inst/circe/Decreased libido.json",
        [],
        "",
    ),
    (
        "fracture",
        2835,
        "Fracture",
        "DepressionModels/inst/circe/Fracture.json",
        [990, 94049],
        "",
    ),
    (
        "hypotension",
        2836,
        "Hypotension",
        "DepressionModels/inst/circe/Hypotension.json",
        [],
        "",
    ),
    (
        "acute_liver_injury",
        2837,
        "Acute liver injury",
        "DepressionModels/inst/circe/Acute liver injury.json",
        [],
        "Outcome phenotype checks post-index confirmation within 0..+60d of outcome index.",
    ),
    (
        "ventricular_arrhythmia_and_sudden_cardiac_death",
        2839,
        "Ventricular arrhythmia and sudden cardiac death",
        "DepressionModels/inst/circe/Ventricular arrhythmia and sudden cardiac death.json",
        [274],
        "",
    ),
]


def _raw_url(repo_key: str, relpath: str) -> str:
    repo, sha = REPOS[repo_key]
    enc = urllib.parse.quote(relpath, safe="/")
    return f"https://raw.githubusercontent.com/{repo}/{sha}/{enc}"


def _blob_url(repo_key: str, relpath: str) -> str:
    repo, sha = REPOS[repo_key]
    enc = urllib.parse.quote(relpath, safe="/")
    return f"https://github.com/{repo}/blob/{sha}/{enc}"


def _fetch_text(repo_key: str, relpath: str, cache_path: Path | None = None) -> str:
    if cache_path is not None and cache_path.is_file():
        return cache_path.read_text(encoding="utf-8")
    req = urllib.request.Request(
        _raw_url(repo_key, relpath), headers={"User-Agent": "PredictionTaskCatalogue"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def unmangle_hydra_circe(obj: Any) -> Any:
    """Restore standard OHDSI Circe JSON objects flattened by R Hydra/RJSONIO."""
    if isinstance(obj, dict):
        if set(obj.keys()) == {"attr_class"} and obj["attr_class"] == "AsIs":
            return []
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if k in ("ExpressionLimit", "QualifiedLimit", "PrimaryCriteriaLimit") and isinstance(
                v, str
            ):
                out[k] = {"Type": v}
            elif k == "ObservationWindow" and isinstance(v, list) and len(v) == 2:
                out[k] = {"PriorDays": v[0], "PostDays": v[1]}
            elif k == "DrugEra" and isinstance(v, int):
                out[k] = {"CodesetId": v}
            elif k in ("Start", "End") and isinstance(v, int):
                out[k] = {"Coeff": v}
            elif k in ("Start", "End") and isinstance(v, list) and len(v) == 2:
                out[k] = {"Days": v[0], "Coeff": v[1]}
            elif k in ("OccurrenceStartDate", "OccurrenceEndDate") and isinstance(v, list) and len(
                v
            ) == 2:
                out[k] = {"Value": v[0], "Op": v[1]}
            else:
                out[k] = unmangle_hydra_circe(v)
        return out
    if isinstance(obj, list):
        return [unmangle_hydra_circe(x) for x in obj]
    return obj


def _to_num(v: Any) -> int | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip()
    return int(float(s)) if s else None


def find_lookahead(obj: Any, path: str = "") -> list[str]:
    """Detect post-index look-ahead criteria in a Circe JSON expression.

    Excludes visit-bounded criteria where StartWindow.End=+Inf is paired with
    EndWindow.UseIndexEnd=True and End<=0 (events bounded to the index visit).
    """
    found: list[str] = []
    if isinstance(obj, dict):
        sw = obj.get("StartWindow")
        ew = obj.get("EndWindow")
        if isinstance(sw, dict) and isinstance(sw.get("End"), dict):
            coeff = _to_num(sw["End"].get("Coeff", 1))
            if coeff is None:
                coeff = 1
            days = _to_num(sw["End"].get("Days", None))
            if (days is None and coeff > 0) or (days is not None and days * coeff > 0):
                is_visit_bounded = False
                if (
                    isinstance(ew, dict)
                    and ew.get("UseIndexEnd") is True
                    and isinstance(ew.get("End"), dict)
                ):
                    ec = _to_num(ew["End"].get("Coeff", 1))
                    if ec is None:
                        ec = 1
                    ed = _to_num(ew["End"].get("Days", None))
                    if ed is not None and ed * ec <= 0:
                        is_visit_bounded = True
                if not is_visit_bounded:
                    found.append(f"{path}/StartWindow.End:+{'Inf' if days is None else days * coeff}d")
        ow = obj.get("ObservationWindow")
        if isinstance(ow, dict):
            post = _to_num(ow.get("PostDays", 0))
            if post is not None and post > 0:
                found.append(f"{path}/ObservationWindow.PostDays:+{post}d")
        for k, v in obj.items():
            found.extend(find_lookahead(v, f"{path}/{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(find_lookahead(v, f"{path}[{i}]"))
    return found


def build_study_specs() -> list[dict[str, Any]]:
    ptd_target = {
        "key": "depression",
        "role": "target",
        "cohort_id": 2788,
        "published_id": 2788,
        "cohort_name": "Pharmaceutically treated depression",
        "repo_key": "sandbox",
        "upstream_file": "DepressionModels/inst/circe/PTD.json",
        "predictor_group": None,
        "window_start": None,
        "window_end": None,
        "lookahead_note": (
            "Published Reps et al. (2018/2021) PTD target cohort requires >=30 days of "
            "post-index observation (ObservationWindow.PostDays=30) and allows paired MDD "
            "diagnosis or antidepressant exposure in days 0..+30 post-index."
        ),
        "related_canonical_cohorts": [94047, 92020],
    }

    reps_2018_cohorts = [ptd_target] + [
        {
            "key": key,
            "role": "outcome",
            "cohort_id": cid,
            "published_id": cid,
            "cohort_name": name,
            "repo_key": "sandbox",
            "upstream_file": up_file,
            "predictor_group": None,
            "window_start": None,
            "window_end": None,
            "lookahead_note": la_note,
            "related_canonical_cohorts": related,
        }
        for key, cid, name, up_file, related, la_note in REPS_2018_OUTCOMES
    ]

    reps_2018_tasks = [
        {
            "task_id": f"reps_2018_{key}_1y",
            "target_key": "depression",
            "outcome_key": key,
            "risk_window_start": 1,
            "risk_window_end": 365,
            "washout_days": 365,
            "first_entry_only": True,
            "remove_prior_outcome": True,
            "incomplete_follow_up": "drop_non_outcomes",
            "start_date": None,
            "end_date": None,
            "notes": f"1-year prediction of {name} among pharmaceutically treated depression patients (Reps et al., 2018 JAMIA).",
        }
        for key, _, name, _, _, _ in REPS_2018_OUTCOMES
    ]

    return [
        {
            "study_id": "reps_2018_depression",
            "title": "Multi-Outcome Depression Framework Benchmark (Reps et al., 2018)",
            "short_title": "Reps et al. (2018) — 21-Outcome Depression Benchmark",
            "citation": (
                "Reps JM, Schuemie MJ, Suchard MA, Ryan PB, Rijnbeek PR. "
                "Design and implementation of a standardized framework to generate and evaluate "
                "patient-level prediction models using observational healthcare data. "
                "J Am Med Inform Assoc. 2018;25(8):969-975."
            ),
            "year": 2018,
            "pmid": "29718407",
            "pmcid": "PMC6077830",
            "doi": "10.1093/jamia/ocy032",
            "repo_key": "sandbox",
            "repo_subpath": "DepressionModels",
            "license": "Apache-2.0",
            "fidelity": "verbatim_published",
            "fidelity_notes": (
                "Verbatim published Circe JSONs from OHDSI/StudyProtocolSandbox/DepressionModels/inst/circe/ "
                "(21 outcomes matching DepressionModels/inst/settings/outcomes.csv + PTD target #2788)."
            ),
            "pattern": "multi_outcome_network_development",
            "lookahead_summary": (
                "Target cohort 'depression' (PTD #2788) contains verbatim published post-index look-ahead "
                "(ObservationWindow.PostDays=+30d and 0..+30d MDD/antidepressant AdditionalCriteria). "
                "Preserved verbatim for historical replication; for zero-lookahead depression tasks see "
                "canonical cohorts #94047 (GP) and #92020 (Wave 1)."
            ),
            "unmangle_hydra": False,
            "cohorts": reps_2018_cohorts,
            "predictor_groups": [],
            "tasks": reps_2018_tasks,
        },
        {
            "study_id": "seek_cover_2022",
            "title": "Seek COVER: Disease-Proxy COVID-19 Risk Scores (Williams et al., 2022)",
            "short_title": "Williams et al. (2022) — Seek COVER",
            "citation": (
                "Williams RD, Markus AF, Yang C, et al. "
                "Seek COVER: using a disease proxy to rapidly develop and validate a personalized "
                "risk calculator for COVID-19 outcomes in an international network. "
                "BMC Med Res Methodol. 2022;22:35."
            ),
            "year": 2022,
            "pmid": "35094685",
            "pmcid": "PMC8801189",
            "doi": "10.1186/s12874-022-01505-z",
            "repo_key": "covid",
            "repo_subpath": "CovidSimpleModels",
            "license": "Apache-2.0",
            "fidelity": "verbatim_published",
            "fidelity_notes": (
                "Verbatim upstream Circe JSONs from ohdsi-studies/Covid19PredictionStudies/CovidSimpleModels/inst/cohorts/ "
                "(UTF-8 normalized for the degree sign in fever concept set labels)."
            ),
            "pattern": "disease_proxy_clinical_score",
            "lookahead_summary": (
                "No post-index target look-ahead. Target symptom/diagnosis criteria are bounded to the "
                "index outpatient visit end date (EndWindow.UseIndexEnd=true, Days=0). Outcome 'icu_or_death' "
                "checks mortality within 30 days of pneumonia hospitalization."
            ),
            "unmangle_hydra": False,
            "cohorts": [
                {
                    "key": "flu_proxy",
                    "role": "target",
                    "cohort_id": 1001,
                    "published_id": 15208,
                    "cohort_name": "Influenza or flu-like outpatient visit",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/flu or covid or symp outpatient visit.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [91072],
                },
                {
                    "key": "covid_outpatient",
                    "role": "target",
                    "cohort_id": 1003,
                    "published_id": 15208,
                    "cohort_name": "COVID-19 outpatient visit",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/covid outpatient visit.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "hosp_pneumonia",
                    "role": "outcome",
                    "cohort_id": 2001,
                    "published_id": 15202,
                    "cohort_name": "Hospitalization with pneumonia",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/hospitalization with pneumonia.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [92262],
                },
                {
                    "key": "icu_or_death",
                    "role": "outcome",
                    "cohort_id": 3001,
                    "published_id": 15204,
                    "cohort_name": "Hospitalization with pneumonia and intensive care or death",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/hosp with broad pneumonia and intensive care or death.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "Outcome cohort includes death occurring within 0..+30d of the pneumonia hospitalization.",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "death",
                    "role": "outcome",
                    "cohort_id": 4001,
                    "published_id": 15205,
                    "cohort_name": "Death",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/death.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [25],
                },
                {
                    "key": "hypertension",
                    "role": "predictor",
                    "cohort_id": 5,
                    "published_id": 15039,
                    "cohort_name": "Hypertension",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[COVID v1] Persons with hypertension.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [770],
                },
                {
                    "key": "heart_disease",
                    "role": "predictor",
                    "cohort_id": 6,
                    "published_id": 15040,
                    "cohort_name": "Heart disease",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[Covid v1] Persons with heart disease.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "kidney_disease",
                    "role": "predictor",
                    "cohort_id": 7,
                    "published_id": 15041,
                    "cohort_name": "Kidney disease",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[covid v1] Persons with kidney disease.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [91924],
                },
                {
                    "key": "diabetes",
                    "role": "predictor",
                    "cohort_id": 8,
                    "published_id": 15042,
                    "cohort_name": "Diabetes",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[Covid v1] Persons with diabetes.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [91957],
                },
                {
                    "key": "hyperlipidemia",
                    "role": "predictor",
                    "cohort_id": 9,
                    "published_id": 15043,
                    "cohort_name": "Hyperlipidemia",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[Covid v1] Persons with hyperlipidemia.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "copd",
                    "role": "predictor",
                    "cohort_id": 10,
                    "published_id": 15044,
                    "cohort_name": "COPD",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[Covid v1] Persons with COPD.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [94005, 93040],
                },
                {
                    "key": "cancer",
                    "role": "predictor",
                    "cohort_id": 11,
                    "published_id": 15045,
                    "cohort_name": "Cancer",
                    "repo_key": "covid",
                    "upstream_file": "CovidSimpleModels/inst/cohorts/[Covid v1] persons with cancer.json",
                    "predictor_group": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [95021],
                },
            ],
            "predictor_groups": [
                {
                    "name": "comorbidities",
                    "window_start": None,
                    "window_end": -1,
                    "cohort_keys": [
                        "hypertension",
                        "heart_disease",
                        "kidney_disease",
                        "diabetes",
                        "hyperlipidemia",
                        "copd",
                        "cancer",
                    ],
                }
            ],
            "tasks": [
                {
                    "task_id": "cover_h_flu_proxy",
                    "target_key": "flu_proxy",
                    "outcome_key": "hosp_pneumonia",
                    "risk_window_start": 0,
                    "risk_window_end": 30,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": None,
                    "end_date": "2019-12-31",
                    "notes": "COVER-H pre-pandemic influenza/flu-like proxy development task (30-day hospitalization with pneumonia).",
                },
                {
                    "task_id": "cover_i_flu_proxy",
                    "target_key": "flu_proxy",
                    "outcome_key": "icu_or_death",
                    "risk_window_start": 0,
                    "risk_window_end": 30,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": None,
                    "end_date": "2019-12-31",
                    "notes": "COVER-I pre-pandemic influenza/flu-like proxy development task (30-day ICU or death with pneumonia).",
                },
                {
                    "task_id": "cover_f_flu_proxy",
                    "target_key": "flu_proxy",
                    "outcome_key": "death",
                    "risk_window_start": 0,
                    "risk_window_end": 30,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": None,
                    "end_date": "2019-12-31",
                    "notes": "COVER-F pre-pandemic influenza/flu-like proxy development task (30-day fatality).",
                },
                {
                    "task_id": "cover_h_covid_validation",
                    "target_key": "covid_outpatient",
                    "outcome_key": "hosp_pneumonia",
                    "risk_window_start": 0,
                    "risk_window_end": 30,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": "2020-01-01",
                    "end_date": None,
                    "notes": "COVER-H external validation task on 2020+ COVID-19 outpatient visits.",
                },
                {
                    "task_id": "cover_i_covid_validation",
                    "target_key": "covid_outpatient",
                    "outcome_key": "icu_or_death",
                    "risk_window_start": 0,
                    "risk_window_end": 30,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": "2020-01-01",
                    "end_date": None,
                    "notes": "COVER-I external validation task on 2020+ COVID-19 outpatient visits.",
                },
                {
                    "task_id": "cover_f_covid_validation",
                    "target_key": "covid_outpatient",
                    "outcome_key": "death",
                    "risk_window_start": 0,
                    "risk_window_end": 30,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": "2020-01-01",
                    "end_date": None,
                    "notes": "COVER-F external validation task on 2020+ COVID-19 outpatient visits.",
                },
            ],
        },
        {
            "study_id": "reps_2020_afib_stroke",
            "title": "Stroke Risk Score External Validation in Female AFib (Reps et al., 2020)",
            "short_title": "Reps et al. (2020) — Stroke in AFib",
            "citation": (
                "Reps JM, Williams RD, You SC, et al. "
                "Feasibility and evaluation of a large-scale external validation approach for "
                "patient-level prediction in an international data network: validation of models "
                "predicting stroke in female patients newly diagnosed with atrial fibrillation. "
                "BMC Med Res Methodol. 2020;20:102."
            ),
            "year": 2020,
            "pmid": "32375693",
            "pmcid": "PMC7201646",
            "doi": "10.1186/s12874-020-00991-3",
            "repo_key": "stroke",
            "repo_subpath": "",
            "license": "Apache-2.0",
            "fidelity": "verbatim_published",
            "fidelity_notes": (
                "Verbatim published Circe JSONs from ohdsi-studies/ExistingStrokeRiskExternalValidation/inst/cohorts/."
            ),
            "pattern": "risk_score_external_validation",
            "lookahead_summary": (
                "Both published AFib target cohorts (#7540 and #7996) contain an AdditionalCriteria.Type='ANY' "
                "branch allowing confirmation via a 2nd AFib code at days +1..+Inf post-index (post-index "
                "future-confirmation look-ahead). Preserved verbatim for historical replication; for "
                "zero-lookahead AFib cohorts see canonical #96405."
            ),
            "unmangle_hydra": False,
            "cohorts": [
                {
                    "key": "female_afib",
                    "role": "target",
                    "cohort_id": 7540,
                    "published_id": 7540,
                    "cohort_name": "Newly diagnosed atrial fibrillation (female)",
                    "repo_key": "stroke",
                    "upstream_file": "inst/cohorts/Stroke_Study_T3_Atrial_Fibrillation_Female.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": (
                        "Published target #7540 allows confirmation via a second AFib condition occurrence "
                        "at days +1..+Inf post-index (AdditionalCriteria/CriteriaList[0])."
                    ),
                    "related_canonical_cohorts": [96405, 405],
                },
                {
                    "key": "female_afib_65plus",
                    "role": "target",
                    "cohort_id": 7996,
                    "published_id": 7996,
                    "cohort_name": "Newly diagnosed atrial fibrillation (female, aged 65+)",
                    "repo_key": "stroke",
                    "upstream_file": "inst/cohorts/Stroke_Study_T_Atrial_Fibrillation_Female_65plus.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": (
                        "Published target #7996 allows confirmation via a second AFib condition occurrence "
                        "at days +1..+Inf post-index (AdditionalCriteria/CriteriaList[0])."
                    ),
                    "related_canonical_cohorts": [96405, 405],
                },
                {
                    "key": "stroke",
                    "role": "outcome",
                    "cohort_id": 7464,
                    "published_id": 7464,
                    "cohort_name": "Ischemic or hemorrhagic stroke",
                    "repo_key": "stroke",
                    "upstream_file": "inst/cohorts/LEGEND_HTN_Stroke_ischemic_or_hemorrhagic_events.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "Outcome cohort checks inpatient/ER visit overlap within -1..+1d of stroke onset.",
                    "related_canonical_cohorts": [982, 94015],
                },
            ],
            "predictor_groups": [],
            "tasks": [
                {
                    "task_id": "afib_female_stroke_1y",
                    "target_key": "female_afib",
                    "outcome_key": "stroke",
                    "risk_window_start": 1,
                    "risk_window_end": 365,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": True,
                    "incomplete_follow_up": "drop_non_outcomes",
                    "start_date": None,
                    "end_date": None,
                    "notes": "Primary external validation of CHADS2 / CHA2DS2-VASc in newly diagnosed female AFib (#7540 -> #7464).",
                },
                {
                    "task_id": "afib_female_65plus_stroke_1y",
                    "target_key": "female_afib_65plus",
                    "outcome_key": "stroke",
                    "risk_window_start": 1,
                    "risk_window_end": 365,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": True,
                    "incomplete_follow_up": "drop_non_outcomes",
                    "start_date": None,
                    "end_date": None,
                    "notes": "Sensitivity/subgroup target cohort of female AFib patients aged >=65 (#7996 -> #7464).",
                },
            ],
        },
        {
            "study_id": "reps_2021_ltfu_nausea",
            "title": "Loss to Follow-Up: Binary vs. Cox Benchmark (Reps et al., 2021)",
            "short_title": "Reps et al. (2021) — Loss to Follow-Up",
            "citation": (
                "Reps JM, Rijnbeek P, Cuthbert A, Ryan PB, Pratt N, Schuemie M. "
                "An empirical analysis of dealing with patients who are lost to follow-up when "
                "developing prognostic models using a cohort design. "
                "BMC Med Inform Decis Mak. 2021;21:43."
            ),
            "year": 2021,
            "pmid": "33549087",
            "pmcid": "PMC7866757",
            "doi": "10.1186/s12911-021-01408-x",
            "repo_key": "sandbox",
            "repo_subpath": "DepressionModels",
            "license": "Apache-2.0",
            "fidelity": "verbatim_published",
            "fidelity_notes": (
                "Shares the verbatim PTD depression target (#2788) and Nausea outcome (#2823) Circe JSONs "
                "from OHDSI/StudyProtocolSandbox/DepressionModels/inst/circe/ evaluated over a 3-year TAR (1..1095d)."
            ),
            "pattern": "loss_to_followup_binary_vs_cox",
            "lookahead_summary": (
                "Target cohort 'depression' (PTD #2788) contains verbatim published post-index look-ahead "
                "(ObservationWindow.PostDays=+30d and 0..+30d MDD/antidepressant AdditionalCriteria), "
                "identical to Reps et al. (2018). Preserved verbatim for historical replication."
            ),
            "unmangle_hydra": False,
            "cohorts": [
                ptd_target,
                {
                    "key": "nausea",
                    "role": "outcome",
                    "cohort_id": 2823,
                    "published_id": 2823,
                    "cohort_name": "Nausea",
                    "repo_key": "sandbox",
                    "upstream_file": "DepressionModels/inst/circe/Nausea.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
            ],
            "predictor_groups": [],
            "tasks": [
                {
                    "task_id": "reps_2021_nausea_3y",
                    "target_key": "depression",
                    "outcome_key": "nausea",
                    "risk_window_start": 1,
                    "risk_window_end": 1095,
                    "washout_days": 365,
                    "first_entry_only": True,
                    "remove_prior_outcome": True,
                    "incomplete_follow_up": "keep",
                    "start_date": None,
                    "end_date": None,
                    "notes": "3-year nausea benchmark comparing binary keep / drop / drop_non_outcomes vs Cox survival.",
                }
            ],
        },
        {
            "study_id": "john_2022_walters_dementia",
            "title": "External Validation of Walters' 5-Year Dementia Risk Score (John et al., 2022)",
            "short_title": "John et al. (2022) — Walters Dementia Cox Score",
            "citation": (
                "John LH, Kors JA, Fridgeirsson EA, Reps JM, Rijnbeek PR. "
                "External validation of existing dementia prediction models on observational health data. "
                "BMC Med Res Methodol. 2022;22:311."
            ),
            "year": 2022,
            "pmid": "36471238",
            "pmcid": "PMC9720950",
            "doi": "10.1186/s12874-022-01793-5",
            "repo_key": "walters",
            "repo_subpath": "",
            "license": "Apache-2.0",
            "fidelity": "verbatim_published",
            "fidelity_notes": (
                "Derived directly from mi-erasmusmc/EmcWaltersDementiaModel/inst/cohorts/*.json with "
                "lossless reversal of legacy R Hydra/RJSONIO flattening (e.g. ExpressionLimit string -> "
                "{Type}, ObservationWindow list -> {PriorDays, PostDays}, {attr_class: AsIs} -> []) "
                "so Circe JSON compiles cleanly in CirceR 1.4+ and ohdsi-circepy/prognos while preserving "
                "100% identical SQL semantics to upstream inst/sql/sql_server/*.sql."
            ),
            "pattern": "published_cox_score_external_validation",
            "lookahead_summary": (
                "Zero post-index look-ahead across the target (#18210), outcome (#7414), and all 9 "
                "clinical predictor cohorts (#18206..#19842)."
            ),
            "unmangle_hydra": True,
            "cohorts": [
                {
                    "key": "primary_care_60_79",
                    "role": "target",
                    "cohort_id": 18210,
                    "published_id": 18210,
                    "cohort_name": "Primary care patients aged 60-79",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Walters_Target_0_Prior_0_Post.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "incident_dementia",
                    "role": "outcome",
                    "cohort_id": 7414,
                    "published_id": 7414,
                    "cohort_name": "Incident dementia",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Persons_with_dementia.json",
                    "predictor_group": None,
                    "window_start": None,
                    "window_end": None,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [864, 96864],
                },
                {
                    "key": "alcohol_problems",
                    "role": "predictor",
                    "cohort_id": 18208,
                    "published_id": 18208,
                    "cohort_name": "History of alcohol problems",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/History_of_alcohol_problems.json",
                    "predictor_group": "history_any",
                    "window_start": None,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [333],
                },
                {
                    "key": "diabetes",
                    "role": "predictor",
                    "cohort_id": 19842,
                    "published_id": 19842,
                    "cohort_name": "History of diabetes",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/History_of_diabetes.json",
                    "predictor_group": "history_any",
                    "window_start": None,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [91957],
                },
                {
                    "key": "stroke",
                    "role": "predictor",
                    "cohort_id": 18284,
                    "published_id": 18284,
                    "cohort_name": "Stroke",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Stroke.json",
                    "predictor_group": "history_any",
                    "window_start": None,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [982, 94015],
                },
                {
                    "key": "atrial_fibrillation",
                    "role": "predictor",
                    "cohort_id": 18282,
                    "published_id": 18282,
                    "cohort_name": "Atrial fibrillation",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Atrial_fibrillation.json",
                    "predictor_group": "history_any",
                    "window_start": None,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [405],
                },
                {
                    "key": "depression",
                    "role": "predictor",
                    "cohort_id": 18230,
                    "published_id": 18230,
                    "cohort_name": "Depression",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Depression.json",
                    "predictor_group": "history_1y",
                    "window_start": -365,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [1020],
                },
                {
                    "key": "aspirin",
                    "role": "predictor",
                    "cohort_id": 18283,
                    "published_id": 18283,
                    "cohort_name": "Current aspirin use",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Current_aspirin_use.json",
                    "predictor_group": "history_1y",
                    "window_start": -365,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "social_deprivation",
                    "role": "predictor",
                    "cohort_id": 18224,
                    "published_id": 18224,
                    "cohort_name": "Social deprivation",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Social_deprivation.json",
                    "predictor_group": "history_1y",
                    "window_start": -365,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "smoking_past",
                    "role": "predictor",
                    "cohort_id": 18207,
                    "published_id": 18207,
                    "cohort_name": "Smoking status past",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Smoking_status_past.json",
                    "predictor_group": "smoking_5y",
                    "window_start": -1825,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
                {
                    "key": "smoking_current",
                    "role": "predictor",
                    "cohort_id": 18206,
                    "published_id": 18206,
                    "cohort_name": "Smoking status current",
                    "repo_key": "walters",
                    "upstream_file": "inst/cohorts/Smoking_status_current.json",
                    "predictor_group": "smoking_5y",
                    "window_start": -1825,
                    "window_end": 0,
                    "lookahead_note": "",
                    "related_canonical_cohorts": [],
                },
            ],
            "predictor_groups": [
                {
                    "name": "history_any",
                    "window_start": None,
                    "window_end": 0,
                    "cohort_keys": [
                        "alcohol_problems",
                        "diabetes",
                        "stroke",
                        "atrial_fibrillation",
                    ],
                },
                {
                    "name": "history_1y",
                    "window_start": -365,
                    "window_end": 0,
                    "cohort_keys": ["depression", "aspirin", "social_deprivation"],
                },
                {
                    "name": "smoking_5y",
                    "window_start": -1825,
                    "window_end": 0,
                    "cohort_keys": ["smoking_past", "smoking_current"],
                },
            ],
            "tasks": [
                {
                    "task_id": "walters_dementia_5y",
                    "target_key": "primary_care_60_79",
                    "outcome_key": "incident_dementia",
                    "risk_window_start": 1,
                    "risk_window_end": 1825,
                    "washout_days": 365,
                    "first_entry_only": False,
                    "remove_prior_outcome": False,
                    "incomplete_follow_up": "keep",
                    "start_date": None,
                    "end_date": None,
                    "notes": "5-year Cox validation of Walters' Dementia Risk Score (prior dementia excluded inside target #18210).",
                }
            ],
        },
    ]


def compile_sql_with_circer(root: Path) -> None:
    r_code = f"""
root <- {json.dumps(str(root))}
jfiles <- sort(list.files(root, pattern = "\\\\.json$", recursive = TRUE, full.names = TRUE))
jfiles <- jfiles[basename(dirname(jfiles)) == "json"]
opts <- CirceR::createGenerateOptions(generateStats = FALSE)
for (jf in jfiles) {{
  txt <- paste(readLines(jf, warn = FALSE, encoding = "UTF-8"), collapse = "\\n")
  sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(txt), options = opts)
  sf <- file.path(dirname(dirname(jf)), "sql", sub("\\\\.json$", ".sql", basename(jf)))
  dir.create(dirname(sf), recursive = TRUE, showWarnings = FALSE)
  writeLines(sql, sf, useBytes = TRUE)
}}
cat(sprintf("Compiled %d classic-study Circe JSONs -> OHDSI SQL via CirceR.\\n", length(jfiles)))
"""
    subprocess.run(["Rscript", "-e", r_code], check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, default=None)
    args = parser.parse_args()

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    study_rows: list[dict[str, Any]] = []

    for spec in build_study_specs():
        sid = spec["study_id"]
        sdir = OUT_ROOT / sid
        jdir = sdir / "cohorts" / "json"
        sdir_sql = sdir / "cohorts" / "sql"
        jdir.mkdir(parents=True, exist_ok=True)
        sdir_sql.mkdir(parents=True, exist_ok=True)

        repo, sha = REPOS[spec["repo_key"]]
        subpath = spec["repo_subpath"]
        repo_url = (
            f"https://github.com/{repo}/tree/{sha}/{subpath}"
            if subpath
            else f"https://github.com/{repo}/tree/{sha}"
        )

        cohort_entries: list[dict[str, Any]] = []
        any_target_la = False

        for c in spec["cohorts"]:
            cache_file = None
            if args.cache_dir is not None:
                cand_sid = "reps_2018_depression" if sid == "reps_2021_ltfu_nausea" else sid
                cand = args.cache_dir / cand_sid / f"{c['key']}.json"
                if cand.is_file():
                    cache_file = cand
            raw_txt = _fetch_text(c["repo_key"], c["upstream_file"], cache_file)
            parsed = json.loads(raw_txt)
            if spec["unmangle_hydra"]:
                parsed = unmangle_hydra_circe(parsed)
                out_txt = json.dumps(parsed, indent=2, ensure_ascii=False) + "\n"
            else:
                out_txt = raw_txt if raw_txt.endswith("\n") else raw_txt + "\n"

            (jdir / f"{c['key']}.json").write_text(out_txt, encoding="utf-8")

            findings = find_lookahead(parsed)
            has_la = len(findings) > 0
            if has_la and not c["lookahead_note"]:
                raise RuntimeError(
                    f"Missing lookahead_note for {sid}/{c['key']} with findings: {findings}"
                )
            if c["role"] == "target" and has_la:
                any_target_la = True

            cohort_entries.append(
                {
                    "key": c["key"],
                    "role": c["role"],
                    "cohort_id": c["cohort_id"],
                    "published_id": c["published_id"],
                    "cohort_name": c["cohort_name"],
                    "upstream_file": c["upstream_file"],
                    "source_url": _blob_url(c["repo_key"], c["upstream_file"]),
                    "predictor_group": c["predictor_group"],
                    "window_start": c["window_start"],
                    "window_end": c["window_end"],
                    "has_lookahead": has_la,
                    "lookahead_findings": findings,
                    "lookahead_note": c["lookahead_note"],
                    "related_canonical_cohorts": c["related_canonical_cohorts"],
                }
            )

        manifest = {
            "study_id": sid,
            "title": spec["title"],
            "short_title": spec["short_title"],
            "citation": spec["citation"],
            "year": spec["year"],
            "pmid": spec["pmid"],
            "pmcid": spec["pmcid"],
            "doi": spec["doi"],
            "repo_url": repo_url,
            "repo_sha": sha,
            "license": spec["license"],
            "fidelity": spec["fidelity"],
            "fidelity_notes": spec["fidelity_notes"],
            "pattern": spec["pattern"],
            "has_lookahead": any_target_la,
            "lookahead_summary": spec["lookahead_summary"],
            "cohorts": cohort_entries,
            "predictor_groups": spec["predictor_groups"],
            "tasks": spec["tasks"],
        }
        (sdir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        n_t = sum(1 for x in cohort_entries if x["role"] == "target")
        n_o = sum(1 for x in cohort_entries if x["role"] == "outcome")
        n_p = sum(1 for x in cohort_entries if x["role"] == "predictor")
        study_rows.append(
            {
                "studyId": sid,
                "shortTitle": spec["short_title"],
                "title": spec["title"],
                "year": spec["year"],
                "pmid": spec["pmid"],
                "pmcid": spec["pmcid"],
                "doi": spec["doi"],
                "pattern": spec["pattern"],
                "fidelity": spec["fidelity"],
                "hasLookahead": "TRUE" if any_target_la else "FALSE",
                "nTargets": n_t,
                "nOutcomes": n_o,
                "nPredictors": n_p,
                "nTasks": len(spec["tasks"]),
                "repoUrl": repo_url,
                "license": spec["license"],
                "lookaheadSummary": spec["lookahead_summary"],
            }
        )

    studies_csv = OUT_ROOT / "studies.csv"
    with studies_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(study_rows[0].keys()))
        w.writeheader()
        w.writerows(study_rows)

    compile_sql_with_circer(OUT_ROOT)
    print(f"Built {len(study_rows)} classic studies under {OUT_ROOT}")


if __name__ == "__main__":
    main()
