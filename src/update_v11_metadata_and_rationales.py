#!/usr/bin/env python3
"""Update CohortsToCreate.csv, general_practice.csv, and hospital_icu.csv for v0.11.0.

Applies:
1. All Phase 1 (GP) and Phase 2 (Hospital & ICU) cohort ID, TAR, age, and RPO updates.
2. Verified replacement PubMed PMIDs for ICU #6 (11410097), #31 (27174894), #34 (28801674).
3. Exact live post-fix IPCI version S (35 GP tasks) and MIMIC-IV v3.1 (38 ICU tasks) metrics.
4. Phase 3 clean, clinically grounded targetDesc, outcomeDesc, and paperDeviations
   with zero circular excuses and zero internal jargon.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GP_CSV = ROOT / "pkg/inst/tasks/general_practice.csv"
ICU_CSV = ROOT / "pkg/inst/tasks/hospital_icu.csv"
COHORTS_CSV = ROOT / "pkg/inst/cohorts/CohortsToCreate.csv"

IPCI_MAIN = Path("/tmp/ipci_v11_verify/gp_v11_summary.csv")
IPCI_FIX11 = Path("/tmp/ipci_v11_verify/gp_v11_fix11.csv")
MIMIC_MAIN = Path("/tmp/ipci_v11_verify/mimic_v11_summary.csv")

BANNED_CIRCULAR = re.compile(
    r"reuses stock|reuses generic|reusing a generic|reuses an expanded|harmonizes with|"
    r"matches standardized adult|standard adult OMOP|standardized OMOP PLP|standardized PLP|"
    r"standardized catalogue|increase event counts|for automated EHR execution|"
    r"imported adult study cohort|imported study phenotype|solely to share|lazily|"
    r"legacy outcome-definition|matches standard PLP|aligns with unified PLP|"
    r"reuses shared|shared admission-day cohort",
    re.IGNORECASE,
)

FORBIDDEN_JARGON = re.compile(
    r"\b(duckyS|Wave-1C|ONE_IN_PL|Big-Six|Big Six|IpciBenchmark|IpciBench|SignalAdaptiveStudy|"
    r"CLEAN_TIMESTAMP|restrictedByVisit|SAR-\d+|Stream\s+[A-CX])\b|\(SAS\)|\(SAS\b|\bSAS\s+\d{4}|;\s*N\d+\)|\(N\d+\)",
    re.IGNORECASE,
)


def fmt_num(val: str, digits: int | None = None) -> str:
    if val is None or val == "" or val.upper() == "NA":
        return "NA"
    f = float(val)
    if digits is None:
        return str(int(round(f)))
    s = f"{f:.{digits}f}".rstrip("0").rstrip(".")
    return s if s else "0"


def load_live_metrics(paths: list[Path]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for p in paths:
        with p.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[r["task_id"]] = r
    return out


# ==============================================================================
# 1. GENERAL PRACTICE (35 tasks) — v0.11.0 Updates & Clean Clinical Rationales
# ==============================================================================
GP_UPDATES: dict[str, dict] = {
    "af_to_mortality_1y": {
        "paperDeviations": (
            "Includes atrial flutter (SNOMED 314665) alongside atrial fibrillation (SNOMED 313217) rather than AF alone "
            "(primary-care ICPC-1 K78.00 and unspecified ICD-10 I48 already combine AF and flutter into one source code mapped to 313217, "
            "ESC/AHA guidelines risk-stratify flutter under the same anticoagulation and mortality framework as AF, and 39.5% of flutter patients in IPCI also carry an AF code); "
            "Includes valvular AF and transient/reversible AF rather than excluding mechanical valves, severe valve disease, and reversible causes "
            "(routine primary-care EHR coding lacks reliable echocardiographic valve severity and clinical reversibility adjudication); "
            "Omits the investigator-judged stroke risk factor requirement and prospective follow-up intent exclusion "
            "(subjective clinician judgment and prospective enrollment intent are absent from retrospective EHRs); "
            "Indexes on first recorded AF/flutter code with 365-day prior observation across all database years rather than 2010-2015 registry enrollment within 6 weeks of diagnosis "
            "(retrospective observation-period indexing avoids calendar obsolescence while preserving baseline lookback); "
            "Ascertains 1-year mortality via the OMOP death table over days 1-365 rather than 4-monthly prospective registry interviews."
        ),
    },
    "dementia_to_mortality_1y": {
        "targetId": 96864,
        "targetProvenance": "Curated GP Circe JSON (derived from PL #864, Age 65-100)",
        "minAge": "65",
        "maxAge": "100",
        "targetDesc": "Older adults aged 65-100 years at first recorded neurodegenerative or vascular dementia diagnosis (SNOMED 4182210, 4043378, 380701, 378419, 443605 + descendants; excluding senility, amnestic disorder, history-of-dementia observations, juvenile neurosyphilis, and drug/toxin-induced dementias; 365-day prior observation)",
        "outcomeDesc": "All-cause mortality within 1 year (days 1-365)",
        "paperDeviations": (
            "Caps upper age at 100 years alongside the >=65-year threshold matching Deardorff 2022 to filter implausible EHR birth-year artifacts while retaining older primary-care adults; "
            "Does not exclude nursing home or institutional residents at baseline (residential care status is not reliably structured across international OMOP primary-care databases); "
            "Identifies dementia via recorded neurodegenerative and vascular dementia diagnosis codes rather than standardized longitudinal survey cognitive-testing algorithms in US HRS (1998-2016) and NHATS (2011-2019) "
            "(EHR diagnosis phenotypes replace survey cognitive batteries and ADL/IADL interviews); "
            "Evaluates 1-year binary mortality (days 1-365) rather than multi-horizon 1-, 5-, and 10-year Cox survival (1-year survival avoids heavy right-censoring in routine GP follow-up)."
        ),
    },
    "adults_to_incident_af_6m": {
        "targetProvenance": "Curated GP Circe JSON (derived from PL #1071, 2012-2030, Age 18-100)",
        "targetDesc": "Adults aged 18-100 years with recorded male or female sex observed on annual January 1 index dates (2012-2030) with >=365 days prior observation and no prior atrial fibrillation or flutter",
        "paperDeviations": (
            "Restricts age to 18-100 years with recorded male or female sex rather than including pediatric patients "
            "(pediatric AF reflects congenital heart disease rather than adult thromboembolic screening); "
            "Uses fixed annual January 1 index dates (2012-2030) with >=365 days prior observation in primary care rather than rolling 6-month encounter-based intervals in a 2011-2018 Colorado health system "
            "(calendar-date indexing avoids healthcare-utilization bias and extends coverage cleanly to post-2022 EHR data); "
            "Broadens outcome from ICD-9 427.31 / ICD-10 I48.91 (AF only) to SNOMED atrial fibrillation and atrial flutter descendants (313217, 314665) over days 1-180 "
            "(primary-care ICPC-1 K78.00 and unspecified ICD-10 I48 combine AF and flutter under one code, and clinical guidelines manage both under the same anticoagulation framework)."
        ),
    },
    "adults40_to_ascvd_mace_5y": {
        "minAge": "40",
        "maxAge": "69",
        "targetDesc": "Primary-prevention adults aged 40-69 years indexed at 365 days after observation period start, free of prior established ASCVD (MI, stroke, chronic IHD, angina, PAD, TIA, PCI/CABG) and diabetes mellitus",
        "outcomeDesc": "Major adverse cardiovascular event (acute myocardial infarction excluding old MI, ischemic or non-traumatic hemorrhagic stroke, or all-cause mortality) within 5 years",
        "paperDeviations": (
            "Shortens prediction horizon from 10 years to 5 years (days 1-1825) in a pooled-sex cohort rather than sex-specific 10-year competing-risk equations "
            "(a 5-year horizon substantially reduces loss to follow-up in routine primary-care EHRs while preserving primary-prevention alignment with SCORE2's exact 40-69 age range and ASCVD-free, diabetes-free eligibility); "
            "Replaces cause-specific cardiovascular mortality with all-cause mortality (OMOP death table) in the composite MACE endpoint "
            "(cause-of-death registries are absent or incomplete in most primary-care OMOP databases); "
            "Indexes at observation_period_start_date + 365 days across routine EHR data rather than prospective research-cohort enrollment with regional European recalibration."
        ),
    },
    "hf_to_mortality_1y": {
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 316139, Age >= 18)",
        "targetDesc": "Adults aged >=18 years at their first-ever recorded heart failure diagnosis (SNOMED 316139 + descendants; >=365 days prior observation)",
        "outcomeDesc": "All-cause mortality within 1 year (days 1-365)",
        "paperDeviations": (
            "Restricts target to incident first-recorded adult heart failure with >=365 days prior observation rather than predominantly prevalent chronic HF (including disease duration >=18 months) pooled across 24 cohorts and 6 RCTs "
            "(first-diagnosis indexing prevents left-truncation bias and ensures consistent baseline predictor lookback); "
            "Evaluates routine primary-care EHR patients without structured echocardiographic LVEF or NYHA functional class "
            "(LVEF percentages and NYHA classes are rarely populated as structured OMOP fields in primary care); "
            "Predicts 1-year all-cause mortality only (days 1-365) rather than both 1-year and 3-year horizons (limits right-censoring across shorter GP observation windows)."
        ),
    },
    "older_adults65_to_mortality_1y": {
        "minAge": "65",
        "maxAge": "100",
        "targetDesc": "Older adults aged 65-100 years indexed at 365 days after observation period start",
        "paperDeviations": (
            "Omits UK-specific exclusions for missing NHS number or postcode-linked Townsend deprivation score "
            "(national registry identifiers and UK deprivation indices do not exist across international OMOP databases); "
            "Indexes at observation_period_start_date + 365 days for patients aged 65-100 across all database years rather than QMortality's open-cohort entry on the latest of 65th birthday, registration+1y, EMIS install+1y, or 1 Jan 2012 "
            "(fixed observation-period offset ensures uniform 1-year baseline lookback across heterogeneous EHR start dates without UK calendar bounds, though it excludes patients turning 65 mid-observation); "
            "Evaluates a pooled-sex cohort using the OMOP death table rather than sex-specific equations linked to UK ONS mortality records."
        ),
    },
    "adults50_to_major_osteoporotic_fracture_5y": {
        "removePriorOutcome": "FALSE",
        "minAge": "50",
        "maxAge": "100",
        "targetDesc": "Adults aged 50-100 years indexed at 365 days after observation period start (retaining patients with prior fragility fracture as a clinical predictor, matching QFracture/FRAX)",
        "outcomeDesc": "Major osteoporotic fracture (femur/hip, thoracolumbar vertebral, radius/forearm, or proximal humerus fracture; excluding cervical spine, femoral shaft/distal femur, ulna, and distal humerus fractures) within 5 years",
        "paperDeviations": (
            "Focuses minimum age on 50-100 years rather than QFracture's 30-100 years and indexes at observation_period_start_date + 365 days rather than open-cohort entry on 30th birthday or registration+1y "
            "(fragility fracture incidence and osteoporosis preventive pharmacotherapy concentrate in adults aged >=50, and fixed observation-period indexing ensures 1-year baseline history); "
            "Shortens prediction horizon from 10 years to 5 years (days 1-1825) in a pooled-sex cohort to limit EHR right-censoring (prior fragility fracture is retained via removePriorOutcome=FALSE to preserve QFracture's #1 risk factor); "
            "Retains parent femur/vertebral/radius/humerus fracture codes (while excluding non-fragility cervical spine, femoral shaft/distal femur, ulna, and distal humerus sites) without linked cause-of-death fracture ascertainment "
            "(primary-care ICPC-1/ICD coding frequently omits sub-bone anatomical qualifiers and lacks cause-of-death linkage); "
            "Omits UK temporary-resident and Townsend deprivation exclusions (unavailable across international OMOP databases)."
        ),
    },
    "pad_to_mace_3y": {
        "removePriorOutcome": "FALSE",
        "minAge": "40",
        "maxAge": "100",
        "targetDesc": "Adults aged 40-100 years at first-ever recorded atherosclerotic peripheral artery disease or intermittent claudication (excluding Raynaud's disease/phenomenon and acrocyanosis; >=365 days prior observation; retaining prior MI/stroke per SMART2 polyvascular risk)",
        "outcomeDesc": "Major adverse cardiovascular event (acute myocardial infarction excluding old MI, ischemic or non-traumatic hemorrhagic stroke, or all-cause mortality) within 3 years",
        "paperDeviations": (
            "Focuses target on primary-care atherosclerotic PAD/claudication rather than all four established ASCVD territories (CAD, CeVD, PAD, AAA) and omits angiographic/ABI confirmation and clinician-judged terminal-illness exclusions "
            "(routine primary-care EHRs rarely record structured ankle-brachial indices or prospective prognosis assessments; prior MI and stroke are retained via removePriorOutcome=FALSE to preserve SMART2's polyvascular risk cohort); "
            "Extends upper age from 40-80 years to 40-100 years to retain octogenarian/nonagenarian primary-care PAD patients; "
            "Shortens prediction horizon from 10 years to 3 years (days 1-1095) and substitutes all-cause mortality for cause-specific cardiovascular death without Fine-Gray competing-risk modeling "
            "(a 3-year horizon avoids severe EHR attrition and cause-specific mortality is rarely populated in GP OMOP databases); "
            "Indexes on first GP-recorded PAD diagnosis (>=365d prior observation) rather than tertiary vascular-clinic referral (reflects routine primary-care presentation, akin to SMART2's CPRD validation)."
        ),
    },
    "copd_to_mortality_1y": {
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 255573, Age >= 40)",
        "minAge": "40",
        "maxAge": "NA",
        "targetDesc": "Adults aged >=40 years at first-ever recorded COPD diagnosis (SNOMED 255573 + descendants; >=365 days prior observation)",
        "outcomeDesc": "All-cause mortality within 1 year (days 1-365)",
        "paperDeviations": (
            "Raises minimum age slightly from >=35 years (BARC CPRD derivation) to >=40 years to match GOLD clinical COPD diagnostic criteria and reduce asthma misclassification in younger adults; "
            "Indexes on first-ever recorded COPD diagnosis (>=365d prior observation) rather than prevalent COPD patients indexed at their first UK QOF annual COPD review >=12 months post-eligibility "
            "(UK QOF annual review codes are absent from non-UK EHRs, and first-diagnosis indexing avoids left-truncation bias); "
            "Uses SNOMED Chronic obstructive pulmonary disease (255573 + descendants) without HES/IMD/ONS linkage requirements (enables cross-country OMOP execution without UK-specific national registry linkages)."
        ),
    },
    "women40_to_breast_cancer_5y": {
        "outcomeId": 94041,
        "outcomeProvenance": "Curated GP Circe JSON (Primary Breast Cancer, PriorDays=0)",
        "minAge": "40",
        "maxAge": "100",
        "targetDesc": "Women aged 40-100 years indexed at 365 days after observation period start with no prior primary breast cancer",
        "outcomeDesc": "Incident primary malignant neoplasm of breast (SNOMED 4112853 + descendants, excluding secondary metastasis to breast) within 5 years",
        "paperDeviations": (
            "Broadens age from 50-75 years (Dutch biennial mammography invitation band) to 40-100 years and includes unscreened primary-care women alongside high-risk women under hospital surveillance "
            "(routine primary-care EHRs lack mammography-consent flags and genetic-surveillance registries, and age >=40 aligns with clinical breast cancer risk-assessment guidelines); "
            "Indexes at observation_period_start_date + 365 days across all database years rather than 2014-2019 screening mammography attendance with questionnaires and Volpara breast density measurements "
            "(breast density imaging metadata and lifestyle questionnaires are unavailable in routine primary-care OMOP CDMs); "
            "Ascertains primary breast cancer via EHR diagnosis codes (excluding secondary metastases to breast) without distinguishing invasive carcinoma from DCIS via pathology-linked cancer registries "
            "(histology/stage cancer-registry linkage is typically absent from primary-care OMOP databases)."
        ),
    },
    "incident_t2dm_to_hf_5y": {
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 201826, Age >= 18)",
        "targetDesc": "Adults aged >=18 years at first-ever recorded type 2 diabetes mellitus diagnosis (SNOMED 201826 + descendants; >=365 days prior observation) without prior heart failure",
        "outcomeDesc": "Incident heart failure diagnosis (SNOMED 316139 + descendants) within 5 years",
        "paperDeviations": (
            "Broadens population from high-CV-risk ACCORD clinical-trial participants with established T2DM (aged 40-79y with CVD or 55-79y with CV risk factors, baseline HbA1c >=7.5%, <10% missingness) to all primary-care adults aged >=18 at first-ever recorded T2DM diagnosis "
            "(routine GP diabetes cohorts include younger, lower-risk, newly diagnosed patients without trial HbA1c or CV-enrichment gates); "
            "Indexes on first-ever recorded T2DM diagnosis (>=365d prior observation) rather than trial randomization among prevalent T2DM patients (avoids disease-duration confounding and immortal-time bias); "
            "Broadens outcome from adjudicated inpatient HF hospitalization to any recorded HF diagnosis across outpatient and inpatient settings over 5 years "
            "(primary-care OMOP databases primarily capture outpatient GP diagnoses and lack adjudicated trial hospitalization endpoints)."
        ),
    },
    "incident_t2dm_to_af_5y": {
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 201826, Age >= 18)",
        "targetDesc": "Adults aged >=18 years at first-ever recorded type 2 diabetes mellitus diagnosis (SNOMED 201826 + descendants; >=365 days prior observation) without prior atrial fibrillation",
        "outcomeDesc": "Incident atrial fibrillation diagnosis (SNOMED 313217 + descendants) within 5 years",
        "paperDeviations": (
            "Broadens population from high-CV-risk ACCORD clinical-trial participants with established T2DM (aged 40-79y with CVD or 55-79y with CV risk factors, baseline HbA1c >=7.5%) to all primary-care adults aged >=18 at first-ever recorded T2DM diagnosis "
            "(routine primary-care cohorts capture broader, newly diagnosed patients without trial risk-enrichment thresholds); "
            "Indexes on first-ever recorded T2DM diagnosis (>=365d prior observation) rather than trial randomization among prevalent T2DM patients (establishes a reproducible baseline timing in retrospective EHRs); "
            "Ascertains 5-year incident AF via routine clinical diagnosis codes rather than protocol-scheduled trial ECGs "
            "(routine EHRs capture clinically detected AF rather than systematic ECG-screened subclinical episodes)."
        ),
    },
    "copd_to_acute_exacerbation_180d": {
        "outcomeId": 94042,
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 255573, Age >= 40)",
        "outcomeProvenance": "Curated GP Circe JSON (Clean Oral Systemic Glucocorticoids + AECOPD dx)",
        "minAge": "40",
        "maxAge": "NA",
        "targetDesc": "Adults aged >=40 years at first-ever recorded COPD diagnosis (SNOMED 255573 + descendants; >=365 days prior observation)",
        "outcomeDesc": "Acute COPD exacerbation within days 14-180: coded acute exacerbation of COPD (SNOMED 257004 + descendants) or single-ingredient oral systemic glucocorticoid prescription/dispensing (excluding fludrocortisone, buccal/oral gels, lozenges, vamorolone, and non-steroid combos)",
        "paperDeviations": (
            "Broadens target from spirometry-confirmed trial COPD patients (>=40y with mandatory prior exacerbation history across MACRO/STATCOPE/OPTIMAL) to all primary-care adults aged >=40 at first-ever recorded COPD diagnosis without requiring spirometry or prior exacerbations "
            "(structured FEV1/FVC spirometry is inconsistently recorded at primary-care COPD onset, and first-diagnosis indexing avoids requiring trial enrichment history); "
            "Shortens horizon from 1-year exacerbation count/rate and severity modeling to binary occurrence over days 14-180 (14-day blanking prevents capturing acute treatment of an index-date exacerbation); "
            "Combines coded AECOPD diagnoses (SNOMED 257004) with cleaned single-ingredient oral systemic glucocorticoid bursts without requiring linked respiratory-antibiotic indications or inpatient discharge flags "
            "(primary-care EHRs rarely link antibiotic prescriptions to specific COPD indications or guarantee complete hospital-admission linkage, so oral steroid bursts plus AECOPD codes provide a high-sensitivity GP exacerbation definition)."
        ),
    },
    "adults_to_copd_3y": {
        "targetId": 94043,
        "targetProvenance": "Curated GP Circe JSON (Adults 40-100, ObservationPeriod +365d)",
        "outcomeProvenance": "Curated GP Circe JSON (SNOMED 255573 + descendants)",
        "minAge": "40",
        "maxAge": "100",
        "targetDesc": "Adults aged 40-100 years indexed at 365 days after observation period start without prior COPD",
        "outcomeDesc": "Incident COPD diagnosis (SNOMED 255573 + descendants) within 3 years",
        "paperDeviations": (
            "Uses age 40-100 years rather than Kotz's 35-74 years to align with GOLD diagnostic guidelines (>=40y reduces young-adult asthma miscoding) while retaining older adults >=75 who remain eligible for primary-care COPD diagnosis; "
            "Omits exclusion of patients with missing smoking status (smoking status has substantial missingness across routine OMOP primary-care EHRs, so complete-case filtering would induce selection bias); "
            "Shortens prediction horizon from 10 years to 3 years (days 1-1095) in a pooled-sex cohort (a 3-year horizon limits right-censoring in routine GP observation periods); "
            "Indexes at observation_period_start_date + 365 days across all database years rather than 1998-2008 Scottish open-cohort entry and maps COPD via SNOMED 255573 + descendants."
        ),
    },
    "adults50_to_colorectal_cancer_5y": {
        "minAge": "50",
        "maxAge": "100",
        "targetDesc": "Adults aged 50-100 years indexed at 365 days after observation period start with no prior colorectal malignancy",
        "outcomeDesc": "Incident primary colorectal malignancy (colon, rectosigmoid junction, rectum, or cecum; excluding appendiceal, anal/cloacogenic, and secondary/metastatic-to-colorectum codes) within 5 years",
        "paperDeviations": (
            "Focuses age range on 50-100 years rather than QCancer's 30-84 years to target screening-eligible older primary-care adults where colorectal cancer risk concentrates while blocking EHR birth-year artifacts above 100; "
            "Omits QCancer's 12-month baseline exclusion for red-flag GI symptoms (rectal bleeding, abdominal pain, appetite loss, weight loss) "
            "(symptom coding completeness varies widely across international primary-care EHRs, making symptom-exclusion cohorts non-portable); "
            "Extends horizon from 2 years (urgent symptomatic-cancer referral) to 5 years (days 1-1825) in a pooled-sex cohort to align with population CRC screening risk stratification; "
            "Indexes at observation_period_start_date + 365 days across routine EHR years rather than QResearch open-cohort entry."
        ),
    },
    "adults_to_t2dm_1y": {
        "targetId": 94044,
        "targetProvenance": "Curated GP Circe JSON (Diabetes-Free Adults 18-100, excl. T1DM & ATC A10)",
        "outcomeProvenance": "Curated GP Circe JSON (SNOMED 201826 + descendants)",
        "minAge": "18",
        "maxAge": "100",
        "targetDesc": "Diabetes-free adults aged 18-100 years indexed at 365 days after observation period start (excluding prior Type 1 diabetes, Type 2 diabetes, and prior antidiabetic or insulin therapy)",
        "outcomeDesc": "Incident type 2 diabetes mellitus diagnosis (SNOMED 201826 + descendants) within 1 year",
        "paperDeviations": (
            "Broadens age from QDiabetes-2018's 25-84 years to 18-100 years to cover all diabetes-free primary-care adults while blocking birth-year artifacts above 100; "
            "Omits exclusions for missing UK Townsend deprivation scores and unrecorded baseline hyperglycemia (FBG >=7.0 mmol/L or HbA1c >=48 mmol/mol), while explicitly excluding prior Type 1 diabetes, Type 2 diabetes, and prior antidiabetic/insulin therapy "
            "(UK deprivation indices do not exist internationally and routine baseline fasting glucose is unmeasured in most healthy primary-care adults); "
            "Shortens horizon from 10 years to 1 year (days 1-365) in a pooled-sex cohort to evaluate near-term T2DM detection without requiring decade-long continuous EHR follow-up; "
            "Indexes at observation_period_start_date + 365 days across all database years rather than 2005-2016 QResearch open-cohort entry."
        ),
    },
    "men50_to_prostate_cancer_5y": {
        "minAge": "50",
        "maxAge": "100",
        "targetDesc": "Men aged 50-100 years indexed at 365 days after observation period start with no prior prostate cancer",
        "outcomeDesc": "Incident primary malignant neoplasm of prostate (SNOMED 4163261 + descendants) within 5 years",
        "paperDeviations": (
            "Removes the mandatory baseline PSA test requirement and 28-day pre-PSA LUTS exclusion, converting a PSA-tested asymptomatic cohort into a general primary-care male screening cohort "
            "(PSA ordering patterns and structured urinary-symptom coding differ markedly across healthcare systems, and population indexing supports pre-PSA screening decisions); "
            "Focuses age on 50-100 years rather than 25-84 years and indexes at observation_period_start_date + 365 days across all database years rather than 1998-2018 PSA-test open-cohort entry "
            "(prostate cancer screening risk concentrates at age >=50 and fixed observation-period indexing ensures 1-year baseline history); "
            "Shortens prediction horizon from 10 years to 5 years (days 1-1825) to preserve non-censored follow-up in primary-care EHRs; "
            "Ascertains prostate cancer via EHR condition codes rather than linked UK hospital, cancer-registry, and cause-of-death records (cancer-registry linkage is unavailable in most primary-care OMOP CDMs)."
        ),
    },
    "incident_htn_to_hf_3y": {
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 316866 excl. gestational HTN, Age >= 18)",
        "targetDesc": "Adults aged >=18 years at first-ever recorded non-gestational hypertension diagnosis (SNOMED 316866 + descendants, excluding pregnancy-induced hypertension and pre-eclampsia/eclampsia; >=365 days prior observation) without prior heart failure",
        "outcomeDesc": "Incident heart failure diagnosis (SNOMED 316139 + descendants) within 3 years",
        "paperDeviations": (
            "Focuses target on primary-care adults aged >=18 at first-ever recorded non-gestational hypertension rather than HOMAGE's elderly non-HTN-restricted derivation cohorts (>65-70y, mean 74.5y) or prevalent hypertensive ASCOT trial participants (40-80y) "
            "(targets the primary-care incident hypertension management landmark across all adult ages without clinical-trial enrichment); "
            "Evaluates a fixed 3-year binary horizon (days 1-1095) across all available database years rather than median 3.5-year Cox survival across 1997-2010 trial cohorts "
            "(matches routine GP follow-up duration while approximating HOMAGE's 3.5-year median follow-up); "
            "Broadens outcome from adjudicated inpatient HF hospitalization to any recorded HF diagnosis across outpatient and inpatient settings "
            "(primary-care OMOP databases capture GP-recorded HF diagnoses without uniform inpatient or echocardiographic adjudication)."
        ),
    },
    "t2dm_to_stroke_5y": {
        "targetProvenance": "Curated GP Circe JSON (Primary-Care T2DM SNOMED 201826, Age >= 18)",
        "targetDesc": "Adults aged >=18 years with recorded type 2 diabetes mellitus (SNOMED 201826 + descendants; first T2DM visit after >=365 days prior observation, capturing newly diagnosed and established primary-care T2DM) and no prior stroke",
        "outcomeDesc": "Incident acute stroke (ischemic stroke, cerebrovascular accident, or non-traumatic intracerebral/subarachnoid hemorrhage; excluding multi-infarct dementia and traumatic brain injury) within 5 years",
        "paperDeviations": (
            "Shifts care setting from two Taiwanese tertiary hospitals (2012-2019) to portable primary-care OMOP EHRs without calendar bounds (supports multi-database primary-care prognosis); "
            "Indexes on a single qualifying T2DM visit after >=365 days prior observation without requiring a confirmatory second T2DM diagnosis within 1 year, mandatory pre-index HbA1c, or annual post-index visits "
            "(avoids post-index look-ahead bias, immortal-time conditioning, and selection bias against patients lacking pre-index HbA1c); "
            "Excludes prior stroke via removePriorOutcome=TRUE rather than modeling prior CVD as a predictor (focuses task on primary stroke prevention in T2DM); "
            "Uses a fixed 5-year binary risk window (days 1-1825) rather than variable ~4.3-4.5y mean survival follow-up."
        ),
    },
    "cap_to_mortality_30d": {
        "targetProvenance": "Curated GP Circe JSON (incident CAP SNOMED 255848 excl. HAP/VAP/aspiration & 14d IP)",
        "targetDesc": "Adults aged >=18 years at first-ever recorded community-acquired pneumonia diagnosis (SNOMED 255848 + descendants, excluding HAP, VAP, aspiration pneumonia, and any inpatient hospitalization in the prior 14 days; >=365 days prior observation)",
        "outcomeDesc": "All-cause mortality within 30 days (days 1-30)",
        "paperDeviations": (
            "Targets ambulatory/all-setting primary-care CAP (CRB-65 triage setting) rather than emergently hospitalized secondary-care CAP admissions in Lim 2003 "
            "(primary-care CDMs frequently lack hospital-admission linkage, and CRB-65 is specifically deployed at GP presentation); "
            "Excludes hospital-acquired pneumonia, ventilator-associated pneumonia, aspiration pneumonia, and hospitalizations within the prior 14 days, but omits Lim 2003's prospective chart exclusions for active malignancy, HIV/immunocompromise, TB, bronchiectasis, and expected terminal illness "
            "(those prospective exclusion criteria are inconsistently encoded across heterogeneous GP EHRs); "
            "Indexes on each patient's first-ever pneumonia diagnosis with >=365d prior observation rather than recurrent admission episodes (ensures clean baseline lookback and prevents duplicate-subject leakage); "
            "Starts TAR on day 1 (days 1-30) rather than day 0-30 to prevent same-day death-coding reverse causality in primary-care EHRs."
        ),
    },
    "adults_to_hip_fracture_3y": {
        "targetId": 94022,
        "targetProvenance": "Curated GP Circe JSON (Adults 50-100, ObservationPeriod +365d)",
        "outcomeProvenance": "Curated GP Circe JSON (SNOMED Proximal Femur / Hip Fracture)",
        "minAge": "50",
        "maxAge": "100",
        "targetDesc": "Adults aged 50-100 years indexed at 365 days after observation period start with no prior hip fracture",
        "outcomeDesc": "Incident hip or proximal femur fracture (SNOMED 4138412, 4230399, 4263628 + descendants) within 3 years",
        "paperDeviations": (
            "Focuses minimum age on 50-100 years rather than QFracture-2012's 30-100 years (fragility hip fracture risk and bone-protective intervention concentrate at age >=50, eliminating young-adult high-energy trauma); "
            "Evaluates a pooled-sex cohort over a 3-year binary horizon (days 1-1095) rather than sex-specific 10-year Cox models (limits right-censoring in routine primary-care EHR follow-up); "
            "Indexes at observation_period_start_date + 365 days across international primary-care CDMs without UK Townsend deprivation exclusions or linked ONS cause-of-death fracture records "
            "(UK deprivation scores and national cause-of-death tables are absent in most international OMOP databases)."
        ),
    },
    "asthma_to_severe_exacerbation_1y": {
        "outcomeId": 94045,
        "targetProvenance": "Curated GP Circe JSON (incident SNOMED 317009 excl. COPD, Age >= 18)",
        "outcomeProvenance": "Curated GP Circe JSON (Clean Oral Systemic Glucocorticoids + Acute Asthma dx)",
        "targetDesc": "Adults aged >=18 years at first-ever recorded asthma diagnosis (SNOMED 317009 + descendants; excluding prior or same-day COPD; >=365 days prior observation)",
        "outcomeDesc": "Severe asthma exacerbation within days 14-365: coded acute asthma / asthma exacerbation (SNOMED 257581, 1340255 + descendants) or single-ingredient oral systemic glucocorticoid prescription/dispensing",
        "paperDeviations": (
            "Broadens target from 18-50y Dutch RCT participants with >3 months prior ICS controller therapy (ACCURATE) to all primary-care adults aged >=18 at first-ever recorded asthma diagnosis (excluding comorbid COPD) without upper age cap or mandatory pre-index ICS "
            "(supports prognostic risk stratification at initial primary-care asthma management across all adult ages); "
            "Omits structured ACQ symptom questionnaires, FeNO, and spirometry required in ACCURATE (rarely captured as structured fields in routine OMOP primary-care CDMs); "
            "Operationalizes ATS/ERS severe exacerbation via coded acute asthma diagnoses or cleaned single-ingredient oral systemic glucocorticoid bursts without requiring >=3-day duration verification or linked ED/hospital admissions "
            "(GP prescription tables often lack exact days-supply durations and hospital-admission linkages, though non-respiratory steroid prescriptions remain a minor proxy limitation); "
            "Applies a 14-day blanking window (days 14-365) to avoid counting acute steroids prescribed at the index asthma encounter."
        ),
    },
    "incident_t2dm_to_mi_3y": {
        "targetProvenance": "Curated GP Circe JSON (Primary-Care T2DM SNOMED 201826, Age >= 18)",
        "outcomeProvenance": "Curated GP Circe JSON (Acute MI SNOMED 312327/4329847 excl. Old MI)",
        "targetDesc": "Adults aged >=18 years with recorded type 2 diabetes mellitus (SNOMED 201826 + descendants; first T2DM visit after >=365 days prior observation, capturing newly diagnosed and established primary-care T2DM) and no prior myocardial infarction",
        "outcomeDesc": "Incident acute myocardial infarction (SNOMED 312327, 4329847 + descendants, excluding old MI 314666) within 3 years",
        "paperDeviations": (
            "Broadens age from SCORE2-Diabetes's 40-69 years to all adults aged >=18 without requiring baseline HbA1c/eGFR completeness or excluding non-MI prior CVD (stroke, PAD, angina) "
            "(retains younger and older routine primary-care T2DM patients without dropping those missing same-day baseline labs); "
            "Evaluates incident acute MI alone in a pooled-sex 3-year binary cohort rather than sex-specific 10-year competing-risk composite fatal/non-fatal CVD (MI, stroke, CV death) "
            "(isolates acute MI as a GP-ascertainable coronary endpoint where cause-of-death linkage is unavailable and limits EHR right-censoring over 3 years)."
        ),
    },
    "oac_new_user_to_gi_bleed_3y": {
        "outcomeId": 94046,
        "removePriorOutcome": "FALSE",
        "outcomeProvenance": "Curated GP Circe JSON (derived from PL #417 excl. anal/hemorrhoidal bleeding)",
        "targetDesc": "Adults aged >=18 years initiating a first-ever oral anticoagulant (VKA, direct factor Xa inhibitor, or dabigatran; >=365 days prior observation; retaining prior GI bleed history per QBleed/HAS-BLED)",
        "outcomeDesc": "Gastrointestinal hemorrhage (upper or lower GI bleeding diagnosis or hemostatic GI procedure, excluding benign anal/hemorrhoidal bleeding; 30-day episode collapse) within 3 years",
        "paperDeviations": (
            "Focuses target specifically on first-ever oral anticoagulant initiators aged >=18 rather than QBleed's general primary-care population (aged 21-99y with and without anticoagulants) and omits UK Townsend deprivation exclusions "
            "(targets the actionable clinical decision point at OAC initiation and omits UK-specific deprivation scores; prior GI bleed history is retained via removePriorOutcome=FALSE to match QBleed and HAS-BLED); "
            "Captures upper or lower GI hemorrhage diagnoses and hemostatic GI procedures (excluding benign anal/hemorrhoidal bleeding) across primary care without linked UK HES/ONS hospital-mortality records "
            "(routine primary-care OMOP CDMs frequently lack hospital/ONS linkage and record unspecified GI hemorrhage codes without anatomical site); "
            "Uses a 3-year horizon (days 1-1095) in a pooled-sex cohort rather than 5-year sex-specific QBleed models (reduces EHR attrition and anticoagulant discontinuation over longer follow-up)."
        ),
    },
    "t2dm_to_diabetic_retinopathy_5y": {
        "targetProvenance": "Curated GP Circe JSON (Primary-Care T2DM SNOMED 201826, Age >= 18)",
        "outcomeProvenance": "Curated GP Circe JSON (Diabetic Retinopathy SNOMED 4174977 + descendants)",
        "targetDesc": "Adults aged >=18 years with recorded type 2 diabetes mellitus (SNOMED 201826 + descendants; first T2DM visit after >=365 days prior observation, capturing newly diagnosed and established primary-care T2DM) and no prior diabetic retinopathy",
        "outcomeDesc": "Incident diabetic retinopathy (SNOMED 4174977 + descendants; excluding diabetic cataract and non-retinopathy eye disorders) within 5 years",
        "paperDeviations": (
            "Replaces structured Dutch retinal-screening registry enrollment (requiring gradable baseline two-field fundus photographs and permitting baseline mild NPDR) with routine primary-care T2DM patients free of prior coded diabetic retinopathy "
            "(ophthalmic fundus-photo grading tables are unavailable in routine primary-care OMOP CDMs); "
            "Ascertains any coded diabetic retinopathy (SNOMED 4174977 + descendants) rather than strictly sight-threatening retinopathy (EURODIAB grades 3-5) "
            "(primary-care diagnosis coding rarely specifies ETDRS/EURODIAB severity grades); "
            "Evaluates a fixed 5-year binary horizon (days 1-1825) rather than personalized 6-month to 5-year screening intervals (mean 53-month follow-up in Aspelund)."
        ),
    },
    "t2dm_to_diabetic_neuropathy_5y": {
        "targetProvenance": "Curated GP Circe JSON (Primary-Care T2DM SNOMED 201826, Age >= 18)",
        "targetDesc": "Adults aged >=18 years with recorded type 2 diabetes mellitus (SNOMED 201826 + descendants; first T2DM visit after >=365 days prior observation, capturing newly diagnosed and established primary-care T2DM) and no prior diabetic neuropathy",
        "outcomeDesc": "Incident diabetic neuropathy (SNOMED 4044391 + descendants) within 5 years",
        "paperDeviations": (
            "Broadens population from high-CVD-risk ACCORD trial participants (aged 40-79y, HbA1c >=7.5%) to unselected primary-care T2DM adults aged >=18 without CVD-risk enrichment or baseline HbA1c cutoffs "
            "(captures real-world primary-care diabetes prognosis rather than trial-enriched cohorts); "
            "Ascertains diabetic neuropathy via clinical diagnosis codes (SNOMED 4044391 + descendants) rather than protocolized Michigan Neuropathy Screening Instrument (MNSI >2.0) physical exams "
            "(structured monofilament/vibration exam scores are absent from routine OMOP CDMs); "
            "Shortens prediction horizon from 10 years to 5 years (days 1-1825) to limit right-censoring in routine primary-care EHRs."
        ),
    },
    "adults_routine_labs_to_cirrhosis_5y": {
        "minAge": "40",
        "maxAge": "100",
        "targetDesc": "Adults aged 40-100 years at first qualifying blood/serum/plasma creatinine measurement (LOINC 40762887, 3016723, 3020564, 3051825) after >=365 days prior observation, free of prior liver cirrhosis, portal hypertension, esophageal varices, hepatic failure/encephalopathy, or liver transplantation",
        "outcomeDesc": "Incident liver cirrhosis diagnosis (SNOMED cirrhosis of liver, alcoholic cirrhosis, or ascites due to alcoholic cirrhosis) between days 30 and 1825",
        "paperDeviations": (
            "Extends upper age from Fibro-Predict's 40-75 years to 40-100 years so older primary-care adults undergoing routine blood testing remain eligible while preserving the >=40 lower bound; "
            "Indexes once per patient on a routine serum/plasma/blood creatinine measurement (covering SI and US LOINCs) rather than Fibro-Predict's repeated rolling calendar dates requiring prior-year CBC panels (Hb, PLT, WBC) "
            "(single-entry creatinine anchoring prevents duplicate-patient correlation across rolling origins while ensuring broad cross-CDM laboratory availability); "
            "Excludes prior cirrhosis, portal hypertension, esophageal varices, hepatic failure/encephalopathy, and liver transplant, while retaining routine asymptomatic non-cirrhotic liver conditions; "
            "Applies a 30-day blanking window (days 30-1825) on coded cirrhosis diagnoses without prospective transient-elastography screening (30-day blanking prevents diagnostic workup leakage; elastography is unavailable in routine OMOP CDMs)."
        ),
    },
    "t2dm_metformin_to_glycemic_failure_1y": {
        "targetDesc": "Adults aged >=18 years with type 2 diabetes mellitus (SNOMED 201826 + descendants) initiating first-line metformin monotherapy (excluding prior or concomitant non-metformin antidiabetics/insulins and recent pregnancy/gestational diabetes; >=365 days prior observation)",
        "outcomeDesc": "Glycemic failure or treatment intensification during days 91-365: follow-up HbA1c >= 64 mmol/mol (>= 8.0% across IFCC/DCCT/HPLC LOINCs) or initiation of any second-line antidiabetic class (ATC A10A insulins, A10BB sulfonylureas incl. gliclazide, A10BD combos, A10BF, A10BG TZDs, A10BH DPP-4i, A10BJ GLP-1 RA, A10BK SGLT2i, A10BX incl. tirzepatide)",
        "paperDeviations": (
            "Requires a recorded T2DM diagnosis on or before first metformin monotherapy initiation rather than Bielinski 2023's abnormal glycemic screening test (HbA1c >=5.7% or elevated glucose) "
            "(omitting mandatory baseline screening labs retains primary-care T2DM patients whose diagnostic labs were performed externally, while explicitly excluding prior/concomitant 2nd-line drugs, insulin, and pregnancy/GDM); "
            "Defines glycemic failure as HbA1c >= 64 mmol/mol (8.0%) or initiation of any second-line antidiabetic/insulin during days 91-365 rather than failure to achieve HbA1c <7.0% over 18 months "
            "(a positive >=8.0% threshold prevents misclassifying unmeasured patients as treatment failures, and the 90-day blanking window allows full metformin titration and HbA1c equilibration)."
        ),
    },
    "lab_ckd3_to_hyperkalemia_lab_3y": {
        "targetDesc": "Adults aged >=18 years at first recorded Stage 3 eGFR (30-59.99 mL/min/1.73m2 across 5 standard eGFR LOINCs; >=365 days prior observation), excluding prior eGFR < 30, ESRD, CKD Stage 5, dialysis, kidney transplant, or prior hyperkalemia >= 5.5 mmol/L",
        "outcomeDesc": "Incident laboratory-confirmed hyperkalemia (serum, plasma, or blood potassium 5.5-12.0 mmol/L across LOINCs 3023103 and 3005456) within 3 years",
        "paperDeviations": (
            "Targets primary-care adults at first Stage 3 eGFR (30-59.99 mL/min/1.73m2, excluding prior Stage 4-5 CKD and KRT) regardless of ACE-I/ARB initiation rather than SCREAM's new ACE-I/ARB initiators across all eGFRs with mandatory baseline creatinine and potassium "
            "(focuses hyperkalemia surveillance on the high-risk Stage 3 CKD primary-care subgroup without restricting exclusively to RAS-blocker initiators); "
            "Retains patients who die during follow-up rather than excluding 1-year deaths (eliminates immortal-time/future-outcome conditioning bias) and excludes prior K+ >=5.5 mmol/L to isolate incident hyperkalemia; "
            "Uses inclusive 5.5-12.0 mmol/L across serum/plasma/blood potassium LOINCs over 3 years (days 1-1095) rather than strictly >5.5 mmol/L over 1 year in SCREAM (captures incident events across non-ACE-I/ARB-restricted CKD Stage 3 follow-up)."
        ),
    },
    "t2dm_egfr60_to_lab_ckd_5y": {
        "targetDesc": "Adults aged >=18 years with type 2 diabetes mellitus (SNOMED 201826 + descendants) and baseline eGFR 60-200 mL/min/1.73m2 (>=365 days prior observation), excluding prior eGFR < 60, CKD Stages 3-5, ESRD, dialysis, or kidney transplantation",
        "outcomeDesc": "Incident sustained laboratory-defined CKD within 5 years: two eGFR measurements < 60 mL/min/1.73m2 spaced 90-730 days apart with no recovery eGFR >= 60 during the 89 days before confirmation",
        "paperDeviations": (
            "Restricts diabetes cohort specifically to Type 2 diabetes mellitus (SNOMED 201826 + descendants) rather than CKD-PC's pooled T1DM+T2DM research/VA cohorts (87% male) "
            "(aligns target with primary-care T2DM renal risk stratification while explicitly excluding prior low eGFR, CKD Stages 3-5, ESRD, dialysis, and kidney transplant); "
            "Requires KDIGO chronicity confirmation (two eGFR <60 measurements spaced 90-730 days apart without intervening recovery >=60 in the prior 89 days, indexed on confirmation) rather than CKD-PC's unconfirmed single-measurement primary endpoint "
            "(prevents acute kidney injury dips from masquerading as chronic kidney disease in routine EHRs, matching CKD-PC's confirmed-CKD sensitivity analysis)."
        ),
    },
    "lab_ckd3_to_ckd_progression_3y": {
        "targetDesc": "Adults aged >=18 years at first recorded Stage 3 eGFR (30-59.99 mL/min/1.73m2; >=365 days prior observation), excluding prior eGFR < 30, ESRD, CKD Stage 5, dialysis, or kidney transplantation",
        "outcomeDesc": "3-year CKD progression composite: sustained >=40% eGFR decline from baseline or eGFR < 15 mL/min/1.73m2 (confirmed on a repeat measurement 30-730 days later), ESRD/CKD Stage 5 diagnosis, or dialysis/kidney transplantation procedure",
        "paperDeviations": (
            "Uses a single pooled-diabetes cohort restricted to Stage 3 CKD (eGFR 30-59.99, excluding prior Stage 4-5 CKD and KRT) rather than Grams 2022's four separate competing-risk models stratified by diabetes and eGFR (>=60 vs <60 incl. Stage 4) "
            "(Stage 3 represents the primary-care nephrology-referral decision zone whereas Stage 4 is typically already under specialist care, and diabetes is modeled as a baseline predictor); "
            "Requires a confirmatory follow-up eGFR >=30 days later for >=40% decline or eGFR <15 alongside immediate ESRD/CKD-5 diagnoses and dialysis/transplant procedures (matches Grams 2022 sustained renal decline while preventing transient AKI spikes from firing); "
            "Evaluates a fixed 3-year binary horizon (days 1-1095) without Fine-Gray competing-risk mortality adjustment."
        ),
    },
    "depression_antidepressant_to_trd_1y": {
        "targetId": 94047,
        "outcomeId": 94048,
        "targetProvenance": "Curated GP Circe JSON (MDD + 1st-Line Antidepressant Initiator, Age >= 18)",
        "outcomeProvenance": "Curated GP Circe JSON (Cleaned TRD Proxy from PL #1009, DrugEra)",
        "targetDesc": "Adults aged >=18 years with major depressive disorder (excluding symptom-only depression codes) initiating a first-ever prescription first-line antidepressant (excluding OTC St. John's Wort and tryptophan; >=365 days prior observation; excluding prior bipolar, schizoaffective, schizophrenia, psychosis, dementia, and mania)",
        "outcomeDesc": "Treatment-resistant depression proxy within 1 year: >=3 distinct prescription first-line antidepressants within 365 days, atypical antipsychotic augmentation alongside an antidepressant, or esketamine after >=2 prior antidepressants (DrugEra)",
        "paperDeviations": (
            "Indexes on first-ever first-line antidepressant initiation nested in a prior/same-day MDD diagnosis (>=365d prior observation) without requiring Liberman 2020's >=2 MDD claims, >=1 adequate-dose duration course, or 30-month continuous US claims enrollment "
            "(avoids post-index look-ahead from requiring a second diagnosis or completed adequate-dose trial before indexing); "
            "Omits exclusions for Tourette syndrome and dissociative disorders while excluding bipolar, schizoaffective, schizophrenia, psychosis, dementia, and mania; "
            "Defines TRD via DrugEra switching (>=3 distinct prescription antidepressants), atypical antipsychotic augmentation, or esketamine without lithium/stimulant augmentation or TMS/ECT/VNS somatic procedures "
            "(neuromodulation procedures and dose-adequacy fields are inconsistently captured across primary-care OMOP CDMs); "
            "Shortens follow-up from 24 months (mean time to TRD 402 days in Liberman 2020) to 1 year (days 1-365) to evaluate early 1-year treatment non-response in primary care."
        ),
    },
    "systemic_steroids_to_bone_fracture_3y": {
        "outcomeId": 94049,
        "removePriorOutcome": "FALSE",
        "targetProvenance": "Curated GP Circe JSON (Clean Single-Ingredient Oral Systemic Glucocorticoids)",
        "outcomeProvenance": "Curated GP Circe JSON (Bone Fracture excl. Skull/Face/Finger/Toe)",
        "targetDesc": "Adults aged >=18 years initiating a first-ever single-ingredient oral systemic glucocorticoid (53 clean oral Clinical Drug Forms; excluding fludrocortisone, buccal/oral gels, lozenges, vamorolone, and non-steroid combos; >=365 days prior observation; retaining prior fracture history)",
        "outcomeDesc": "Bone fracture or ORIF (excluding non-osteoporotic skull, facial, finger, and toe trauma fractures; 90-day episode collapse) within 3 years",
        "paperDeviations": (
            "Restricts glucocorticoid exposure strictly to single-ingredient oral systemic glucocorticoids rather than FeederNet's combined oral and injected hospital steroids "
            "(isolates oral systemic glucocorticoid initiation typical of primary-care prescribing without mixing intra-articular or acute hospital bolus injections); "
            "Lowers minimum age from >=20y in two Korean tertiary hospitals (2001-2019) to >=18y across portable primary-care OMOP CDMs without calendar bounds; "
            "Omits FeederNet's post-index 90-day hospital-visit requirement (prevents immortal-time/post-baseline selection bias) while retaining prior fracture history via removePriorOutcome=FALSE to preserve the strongest clinical risk factor for glucocorticoid-induced fracture; "
            "Evaluates fragility-relevant bone fractures (excluding skull, facial, finger, and toe fractures) over a fixed 3-year binary window (days 1-1095) rather than variable-window multi-outcome fracture/osteonecrosis/osteoporosis survival."
        ),
    },
    "women_uti_to_recurrent_uti_180d": {
        "outcomeId": 94050,
        "targetProvenance": "Curated GP Circe JSON (Uncomplicated Women UTI excl. Pregnancy/Pyelonephritis/CAUTI)",
        "outcomeProvenance": "Curated GP Circe JSON (Uncomplicated UTI excl. Pregnancy/Pyelonephritis/CAUTI)",
        "targetDesc": "Non-pregnant adult women (aged >=18 years; no recorded pregnancy in prior 270 days) presenting with an acute uncomplicated urinary tract infection (excluding pregnancy UTI, pyelonephritis, chronic obstructive pyelonephritis, and catheter-associated UTI; >=365 days prior observation)",
        "outcomeDesc": "Recurrent uncomplicated urinary tract infection diagnosis recorded during days 29-180 post-index (excluding pregnancy UTI, pyelonephritis, and CAUTI; 14-day episode collapse)",
        "paperDeviations": (
            "Adapts LUTIRE's Italian hospital urology-clinic cohort (which required urine microbiological isolation and excluded structural urological abnormalities) to primary-care EHR uncomplicated female UTI episodes (explicitly excluding pregnancy, pregnancy UTI, pyelonephritis, and CAUTI) without requiring structured urine culture results "
            "(routine primary-care uncomplicated UTI is treated empirically without mandatory urine culture); "
            "Uses a 28-day blanking period (days 29-180) rather than microbiological test-of-cure confirmation to separate follow-up visits for the index UTI from true recurrent episodes; "
            "Evaluates 6-month (180-day) recurrence rather than 12-month recurrence in LUTIRE, matching standard clinical rUTI definitions (>=2 infections in 6 months)."
        ),
    },
    "herpes_zoster_to_phn_180d": {
        "outcomeId": 94051,
        "riskWindowStart": "90",
        "riskWindowEnd": "180",
        "removePriorOutcome": "FALSE",
        "targetProvenance": "Curated GP Circe JSON (Incident Herpes Zoster, Neuropathic-Pain-Naive)",
        "outcomeProvenance": "Curated GP Circe JSON (Forbes 2016 CPRD PHN: PHN dx or Neuropathic Pain Rx)",
        "targetDesc": "Adults aged >=18 years at first-ever recorded acute herpes zoster diagnosis (>=365 days prior observation; excluding prior PHN diagnosis and baseline neuropathic pain pharmacotherapy in days -365 to -1)",
        "outcomeDesc": "Postherpetic neuralgia at days 90-180 post-zoster (SNOMED 4071164 PHN diagnosis or new/ongoing neuropathic pain prescription for gabapentin, pregabalin, amitriptyline, nortriptyline, or duloxetine per Forbes 2016 CPRD)",
        "paperDeviations": (
            "Targets ambulatory primary-care herpes zoster patients (consistent with Forbes 2016 UK CPRD) rather than Yan 2026's hospitalized tertiary-dermatology shingles cohort (28.7% PHN rate) "
            "(reflects lower-acuity community presentation where antiviral and vaccination decisions occur); "
            "Omits Yan 2026's post-index exclusion of patients lost to 3-month follow-up (avoids post-baseline selection bias) and pregnancy exclusion; "
            "Ascertains persistent PHN strictly during the clinical >=90-day post-rash window (days 90-180) via either coded PHN diagnosis or new/ongoing neuropathic pain pharmacotherapy among baseline neuropathic-naive patients (Forbes 2016 CPRD algorithm) rather than patient-reported pain scales "
            "(structured numeric pain scores are absent from OMOP CDMs, and primary-care PHN diagnosis codes alone suffer >75% practice-level under-coding at days 90-180)."
        ),
    },
}

# ==============================================================================
# 2. HOSPITAL & ICU (38 tasks) — v0.11.0 Updates, Verified PMIDs & Clean Rationales
# ==============================================================================
ICU_UPDATES: dict[str, dict] = {
    "mimic_ed_to_revisit_or_admit_30d": {
        "cohortMode": "Circe JSON + OHDSI SQL",
        "targetProvenance": "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON",
        "targetDesc": "Adult patients (>=18y) discharged alive from a standalone Emergency Department visit (indexed on ED discharge date; excluding in-ED deaths and same-day/overlapping inpatient admissions)",
        "outcomeDesc": "Any Emergency Department revisit or inpatient hospital admission (planned or unplanned) within 1-30 days of ED discharge",
        "paperDeviations": (
            "Restricts target to adults >=18y rather than Hao 2014's all-age statewide ED cohort (pediatric ED utilization and return patterns differ fundamentally from adult emergency care); "
            "Broadens outcome to any ED revisit or direct inpatient admission (visit_concept_id 9203, 262, 9201) without unplanned-only filtering "
            "(captures high-acuity direct admissions alongside ED returns; OMOP visit_concept_id does not distinguish planned vs unplanned encounters); "
            "Retains patients who die after ED discharge and omits Hao 2014's 1-year prior EMR lookback (washoutDays=0) and primary-diagnosis completeness filter "
            "(excluding future deaths introduces immortal-time bias, and acute ED patients frequently present without 1-year prior local hospital history); "
            "Captures within-system revisits on a single-center OMOP hospital EHR rather than a statewide multi-facility health information exchange (out-of-network ED visits are unobserved in institutional CDMs)."
        ),
    },
    "mimic_admit_to_prolonged_los_7d": {
        "targetId": 95049,
        "riskWindowStart": "7",
        "riskWindowEnd": "7",
        "targetProvenance": "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON",
        "targetDesc": "Adult patients (>=18y) admitted to hospital with an inpatient or ED-to-inpatient stay lasting >=1 calendar day and alive past admission day 0",
        "outcomeDesc": "Prolonged hospital length of stay (>=7 days from index admission, anchored exactly at admission day + 7 to prevent cross-stay bleed)",
        "paperDeviations": (
            "Enforces a >=1 calendar-day stay and survival past admission day 0 at day-level OMOP granularity rather than Rajkomar 2018's exact 24-hour post-admission hourly landmark "
            "(OMOP visit_occurrence reliably stores calendar dates across sites whereas hourly admission timestamps vary in completeness; TAR=[7,7] eliminates cross-visit event bleed); "
            "Uses structured OMOP CDM tables without free-text clinical notes vs two-center FHIR records including unstructured notes in Rajkomar 2018 "
            "(structured CDM benchmarking preserves cross-institution reproducibility without site-specific NLP pipelines)."
        ),
    },
    "mimic_discharge_to_readmit_30d": {
        "paperDeviations": (
            "Restricts target to adults >=18y rather than Ryu 2021's all-age Korean cohort including pediatric discharges (pediatric readmission epidemiology differs markedly from adult internal medicine/surgery); "
            "Outcome #95002 captures all-cause hospital readmissions (planned and unplanned combined) rather than strictly unplanned readmissions "
            "(OMOP visit_concept_id 9201/262 does not separate elective/planned from unplanned readmissions across sites); "
            "Uses zero pre-admission washout (washoutDays=0) and institutional EHR capture rather than two-hospital Korean tertiary validation (retains first-time admissions without prior local hospital visits)."
        ),
    },
    "mimic_nephrotoxin_to_aki_30d": {
        "targetDesc": "Hospitalized adults (>=18y) initiated on parenteral/IV vancomycin or piperacillin (excluding oral/gastroenteral/topical/ophthalmic routes and non-IV dose forms, baseline ESRD/CKD Stage 5, prior dialysis/kidney transplant, and pre-drug same-stay AKI)",
        "outcomeDesc": "Laboratory-defined KDIGO Stage 1+ Acute Kidney Injury (unit-normalized mg/dL & SI umol/L creatinine rise >=0.3 mg/dL within 2 days or >=1.5x within 7 days) within 1-30 days",
        "paperDeviations": (
            "Focuses nephrotoxic exposure on parenteral/IV vancomycin or piperacillin (excluding oral vancomycin for C. difficile) rather than the 5-drug Korean panel (acetaminophen, vancomycin, naproxen, celecoxib, acyclovir) in PMID 39039992 "
            "(targets the highest-burden inpatient nephrotoxic antibiotic combination in acute hospital/ICU care); "
            "Omits mandatory >48h stay, >=30d prior visit history (washoutDays=0), and >=2 pre-index normal SCr (<=1.2 mg/dL) filters while excluding baseline ESRD/CKD-5, chronic dialysis/transplant, and pre-drug same-stay AKI "
            "(retains acute hospitalizations lacking prior outpatient creatinine history without leaking chronic dialysis patients); "
            "Evaluates KDIGO Stage 1+ creatinine AKI over 30 days (TAR=[1,30]) in the full un-matched cohort rather than propensity-matched 60-day KDIGO Stage 2 AKI (preserves true clinical incidence and model calibration for early inpatient nephrotoxicity)."
        ),
    },
    "mimic_admit_to_icu_transfer_7d": {
        "targetDesc": "Adult patients (>=18y) admitted to non-ICU hospital wards (no ICU stay on/before admission day 0, excluding day-0 deaths and same-day discharges)",
        "paperDeviations": (
            "Narrows outcome from eCART's 3-component deterioration composite (cardiac arrest, ICU transfer, or ward death) to any ICU transfer (visit_detail 32037) without unplanned-only filtering "
            "(OMOP visit_detail lacks reliable resuscitation/cardiac-arrest timestamps and planned-vs-unplanned transfer flags); "
            "Uses static single-index prediction at admission day 0 over days 1-7 rather than dynamic 8-hour discrete-time intervals predicting 24-hour deterioration throughout the stay "
            "(patient-level binary evaluation indexes once per admission; day-0 deaths and same-day discharges are excluded from the risk set); "
            "Includes all non-ICU inpatient services rather than strictly general medical-surgical wards (OMOP lacks uniform ward-specialty granularity across hospitals)."
        ),
    },
    "mimic_discharge_to_mort_1y": {
        "namedScore": "Walter 1-Year Post-Discharge Mortality Index (2001 JAMA) / HOMR (van Walraven 2015)",
        "primaryPmid": "11410097",
        "paperPopulation": "1,495 derivation (tertiary hospital) and 1,427 external validation (community teaching hospital) older adults (>=70y, mean 79-81y) discharged alive from general medical wards (1993-1997); 1-year post-discharge all-cause mortality.",
        "paperDeviations": (
            "Broadens target from older general-medical discharges aged >=70y (Walter 2001) to all adult medical and surgical inpatient discharges aged >=18y (alive at visit_end_date) "
            "(generalizes 1-year post-discharge survival and transitional-care risk stratification across all adult hospital services); "
            "Ascertains 1-year post-discharge mortality via the OMOP death table within observation periods (TAR=[1,365]) without Walter 2001's structured discharge ADL dependency questionnaire "
            "(functional ADL scores are rarely structured in hospital OMOP CDMs, and post-observation state-registry deaths beyond observation_period_end_date are censored under standard PLP follow-up)."
        ),
    },
    "mimic_icu_to_mort_30d": {
        "paperDeviations": (
            "Includes all adult ICU types (medical, surgical, cardiac, burn, trauma via visit_detail 32037) rather than SAPS II's exclusion of burn, coronary care, and cardiac surgery ICUs "
            "(OMOP visit_detail_concept_id 32037 pools all adult ICU specialties uniformly across institutions); "
            "Predicts fixed-horizon 30-day all-cause mortality (TAR=[0,30], capturing in-hospital and post-discharge deaths) rather than variable-duration vital status at hospital discharge "
            "(fixed 30-day mortality avoids discharge-practice and hospice-transfer confounding); "
            "Indexes at ICU admission day 0 without waiting for SAPS II's first-24-hour worst-physiology aggregation window (supports immediate ICU admission risk stratification without 24-hour immortal time)."
        ),
    },
    "mimic_ed_to_mort_30d": {
        "paperDeviations": (
            "Includes all adult ED presentations (both discharged ED visits 9203 and ED-to-inpatient admissions 262) rather than restricting to ED visits subsequently admitted to hospital in Xie 2021 "
            "(avoids conditioning an ED triage-time cohort on downstream admission decisions); "
            "Lowers minimum age from >=21y (Singapore legal adulthood) to >=18y and omits citizen-only filtering (citizenship status is absent from OMOP CDM); "
            "Ascertains 30-day mortality via the OMOP death table rather than Singapore's national death registry (reflects institutional hospital CDM vital-status linkage)."
        ),
    },
    "mimic_admit_to_mort_30d": {
        "paperDeviations": (
            "Enforces adult age >=18y with zero pre-admission observation washout (washoutDays=0) rather than Escobar 2008's 12-month prior integrated inpatient/outpatient lookback for COPS "
            "(acute hospital EHR CDMs typically lack continuous 12-month prior outpatient enrollment); "
            "Evaluates fixed-horizon 30-day all-cause mortality (TAR=[0,30]) rather than both inpatient and 30-day mortality, avoiding discharge-timing confounding across hospitals."
        ),
    },
    "mimic_icu_discharge_to_icu_readmit_7d": {
        "targetDesc": "Adult patients (>=18y) discharged alive from an ICU stay lasting >=1 day with continued post-ICU inpatient ward stay (step-down transfer, excluding direct ICU discharges to home/hospice)",
        "paperDeviations": (
            "Enforces a >=1 calendar-day ICU stay and continued post-ICU ward stay (visit_end_date > visit_detail_end_date) rather than Gajic 2008's exact >24-hour hourly cutoff across medical/mixed ICUs "
            "(calendar-day OMOP visit_detail dates approximate >24h stays portably while pooling all adult ICU specialties under concept 32037); "
            "Narrows outcome from SWIFT's composite of unplanned ICU readmission or unexpected ward death to any ICU readmission (#95012) within days 1-7 "
            "(OMOP lacks reliable flags distinguishing planned vs unplanned ICU returns or unexpected vs expected palliative ward deaths, and a fixed 7-day window standardizes post-step-down evaluation)."
        ),
    },
    "mimic_icu_to_vasopressor_7d": {
        "targetId": 95046,
        "removePriorOutcome": "FALSE",
        "targetProvenance": "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON",
        "outcomeProvenance": "Hospital/ICU Parenteral/IV OHDSI SQL + Circe Reference JSON",
        "targetDesc": "Adult patients (>=18y) admitted to an ICU with no same-stay or day-0 parenteral/IV vasopressor exposure (retaining patients with remote prior-hospitalization vasopressor history)",
        "outcomeDesc": "Parenteral/IV vasopressor initiation (norepinephrine, epinephrine, vasopressin, phenylephrine, or dopamine; excluding oral/nasal/ophthalmic/SC/IM/auto-injector routes and local-anesthetic or cold-medicine combos) within days 1-7 of ICU admission",
        "paperDeviations": (
            "Broadens target from septic ICU patients only (Zhou 2026) to all adult ICU admissions free of same-stay/day-0 IV vasopressors "
            "(generalizes hemodynamic-deterioration prediction across all ICU shock etiologies while retaining patients with remote prior-stay vasopressor exposure via removePriorOutcome=FALSE); "
            "Defines hemodynamic deterioration via parenteral/IV vasopressor initiation over days 1-7 rather than Sepsis-3 septic shock requiring synchronized MAP <65 mmHg, fluid resuscitation, and serum lactate >2 mmol/L "
            "(routine OMOP CDMs rarely preserve minute-level fluid-bolus and lactate synchronization across sites)."
        ),
    },
    "mimic_copd_to_mort_or_readmit_90d": {
        "paperDeviations": (
            "Uses minimum age >=40y rather than PEARL's >=35y to align with GOLD diagnostic guidelines and reduce young-adult asthma miscoding; "
            "Accepts any in-visit coded COPD or emphysematous bronchitis diagnosis (SNOMED 255573, 258780) without requiring primary AECOPD diagnosis position, spirometric FEV1/FVC confirmation, >=10 pack-year smoking history, or clinician-estimated <1-year non-COPD prognosis "
            "(structured spirometry, quantitative pack-years, principal-diagnosis flags, and subjective life-expectancy exclusions are rarely populated across hospital OMOP CDMs); "
            "Captures all-cause within-system hospital readmission (planned or unplanned) or death within days 1-90 via OMOP visit_occurrence and death tables."
        ),
    },
    "mimic_cancer_discharge_to_mort_180d": {
        "targetDesc": "Adults (>=18y) with malignant neoplastic disease (SNOMED 443392 + descendants, excluding non-melanoma basal and squamous cell skin cancers) discharged alive from an inpatient stay",
        "paperDeviations": (
            "Shifts care setting from outpatient medical oncology clinic encounters (Manz 2020, ~4% 180-day mortality) to alive inpatient hospital discharges with non-NMSC malignancy (~17% 180-day mortality) "
            "(inpatient oncology discharges carry much higher acuity and represent the inpatient goals-of-care and palliative-transition decision point); "
            "Identifies oncology patients via non-NMSC malignant neoplasm diagnosis codes without excluding palliative-care-only encounters via clinic service lines "
            "(hospital OMOP CDMs lack outpatient oncology clinic specialty filters); "
            "Indexes on hospital discharge date (TAR=[1,180]) rather than 4-8 days before a scheduled outpatient clinic visit."
        ),
    },
    "mimic_af_to_mort_1y": {
        "riskWindowStart": "0",
        "riskWindowEnd": "365",
        "targetDesc": "Adult patients (>=18y) admitted to hospital with atrial fibrillation or atrial flutter (SNOMED 313217, 314665 + descendants; excluding rheumatic mitral stenosis; indexed on hospital admission date including in-hospital deaths)",
        "outcomeDesc": "All-cause mortality within 0-365 days of hospital admission",
        "paperDeviations": (
            "Adapts GARFIELD-AF's prospective outpatient/inpatient registry (2010-2015, newly diagnosed <=6 weeks) to hospitalized inpatients with prevalent or incident AF/flutter indexed at admission (TAR=[0,365], capturing acute in-hospital mortality) "
            "(hospital EHRs with washoutDays=0 cannot verify <=6-week first-ever onset, and admission indexing captures acute in-hospital death); "
            "Includes atrial flutter alongside AF (ICD-10 I48/SNOMED coding and ESC/AHA anticoagulation guidelines stratify both together); "
            "Excludes rheumatic mitral stenosis (4313828 + descendants) but omits echocardiographic severe valve disease, transient reversible AF, and investigator-judged stroke risk factor gates "
            "(valve severity grading, reversibility adjudication, and non-prespecified investigator judgment are absent from structured OMOP tables)."
        ),
    },
    "mimic_hf_to_mort_1y": {
        "targetId": 95044,
        "riskWindowStart": "0",
        "riskWindowEnd": "365",
        "targetDesc": "Adult patients (>=18y) admitted to hospital with heart failure (SNOMED 316139 + descendants; indexed on hospital admission date including in-hospital deaths)",
        "outcomeDesc": "All-cause mortality within 0-365 days of hospital admission",
        "paperDeviations": (
            "Focuses on hospitalized adult HF admissions indexed at admission (TAR=[0,365], capturing both in-hospital and post-discharge 1-year deaths) rather than MAGGIC's pooled mixed ambulatory/inpatient observational cohorts and clinical trials "
            "(targets acute inpatient HF prognostic stratification from presentation); "
            "Identifies HF via in-visit SNOMED 316139 diagnosis codes without requiring structured LVEF measurements or NYHA functional class "
            "(echocardiographic LVEF and NYHA class are largely unstructured in routine hospital OMOP CDMs); "
            "Evaluates 1-year mortality only rather than both 1-year and 3-year horizons (hospital death-registry linkages typically provide reliable 1-year follow-up)."
        ),
    },
    "mimic_icu_to_mech_vent_7d": {
        "targetId": 95047,
        "removePriorOutcome": "FALSE",
        "targetProvenance": "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON",
        "targetDesc": "Adult patients (>=18y) admitted to an ICU with no same-stay or day-0 invasive mechanical ventilation or endotracheal intubation (retaining patients with remote prior-hospitalization intubation history)",
        "outcomeDesc": "Invasive mechanical ventilation or endotracheal intubation procedure (SNOMED/ICD10PCS/ICD9Proc with descendants, excluding non-invasive ventilation and CPAP) within days 1-7 of ICU admission",
        "paperDeviations": (
            "Widens prediction horizon from Liu 2024's 24-96 hours (days 1-4) to days 1-7 (TAR=[1,7]) indexed at ICU admission day 0 rather than a 24-hour landmark "
            "(calendar-day OMOP procedure dates support day 1-7 stratification without 24-hour hourly truncation); "
            "Omits Liu 2024's exclusions for ICU LOS <24h, extubation <24h after IMV, and missing arterial blood gases "
            "(conditioning on future LOS or extubation duration introduces look-ahead bias, and requiring ABGs introduces testing selection bias); "
            "Excludes only same-stay/day-0 invasive ventilation (retaining remote prior surgical intubations via removePriorOutcome=FALSE) and allows multiple ICU stays per patient rather than first ICU stay only; "
            "Captures invasive mechanical ventilation and endotracheal intubation procedures (excluding NIV/CPAP) across SNOMED, ICD10PCS, and ICD9Proc hierarchies."
        ),
    },
    "mimic_hf_to_readmit_30d": {
        "paperDeviations": (
            "Broadens target from US Medicare FFS beneficiaries >=65y (GWTG-HF) to all hospitalized adults >=18y discharged alive with HF (generalizes across all-payer adult hospital populations); "
            "Omits registry exclusions for acute-care transfers, hospice discharges, discharges against medical advice, and principal-diagnosis adjudication "
            "(OMOP discharge disposition and principal-diagnosis fields vary in completeness across hospital CDMs); "
            "Captures within-system hospital readmissions on an institutional EHR rather than nationwide Medicare claims (out-of-network readmissions are unobserved in single-center CDMs)."
        ),
    },
    "mimic_sepsis_to_mort_30d": {
        "paperDeviations": (
            "Identifies sepsis via coded inpatient sepsis or septic shock diagnoses (SNOMED 132797, 196236 + descendants) rather than Seymour 2016's broader suspected-infection criteria (paired blood cultures + antimicrobials across ED, ward, and ICU including non-admitted ED stays) "
            "(microbiology culture order timestamps are absent from many OMOP CDMs; explicit sepsis coding selects a higher-acuity admitted population); "
            "Indexes on hospital admission date (visit_start_date) using in-visit sepsis codes rather than exact hour of suspected-infection onset "
            "(diagnosis timestamps in hospital EHRs are frequently assigned at discharge rather than infection onset, so hospital-acquired sepsis is anchored to admission); "
            "Predicts fixed-horizon 30-day all-cause mortality (TAR=[0,30]) rather than variable-duration in-hospital mortality (eliminates discharge-practice confounding)."
        ),
    },
    "mimic_pneumonia_to_mort_30d": {
        "targetDesc": "Adult patients (>=18y) hospitalized with pneumonia (SNOMED 255848 + descendants, excluding visits with ventilator-associated pneumonia 259992 or hospital-acquired pneumonia 4143092)",
        "paperDeviations": (
            "Broadens target from radiographically confirmed primary community-acquired pneumonia (Lim 2003) to any in-visit coded pneumonia excluding visits with VAP (259992) or HAP (4143092) without chest-radiograph infiltrate verification "
            "(structured OMOP tables lack automated chest-radiography infiltrate confirmation and consistent principal-diagnosis separation); "
            "Omits Lim 2003's prospective clinical exclusions for severe immunosuppression, post-obstructive pneumonia, and expected terminal illness (rarely encoded reliably in structured inpatient EHRs); "
            "Evaluates 30-day all-cause mortality from admission (TAR=[0,30], matching Lim 2003) in retrospective single-center EHR data rather than three prospective multicenter cohorts."
        ),
    },
    "mimic_pneumonia_discharge_to_readmit_30d": {
        "targetDesc": "Adults (>=18y) discharged alive from an inpatient or ER-to-inpatient stay with pneumonia (SNOMED 255848 + descendants, excluding visits with VAP 259992 or HAP 4143092)",
        "paperDeviations": (
            "Broadens target from US Medicare FFS beneficiaries >=65y (Lindenauer 2011) to all adults >=18y discharged alive after a pneumonia stay (generalizes across all-payer adult hospitalizations); "
            "Accepts any in-visit pneumonia diagnosis (with visit-level exclusion of VAP and HAP) rather than principal ICD-9 discharge diagnosis (OMOP condition_occurrence lacks portable principal-diagnosis separation across EHRs); "
            "Omits CMS exclusions for inter-hospital transfers, discharges AMA, repeat pneumonia index stays within 30d, and 12-month prior FFS enrollment (single-center inpatient CDMs lack continuous payer enrollment and uniform transfer chaining); "
            "Captures within-system inpatient readmissions (planned and unplanned combined) rather than nationwide Medicare claims across 4,675 hospitals."
        ),
    },
    "mimic_acs_to_mort_1y": {
        "targetId": 95043,
        "riskWindowStart": "0",
        "riskWindowEnd": "365",
        "targetDesc": "Adults (>=18y) admitted to hospital with acute coronary syndrome (acute MI SNOMED 4329847/312327/4270024/444406 or unstable angina 315296 + descendants, excluding old MI 314666; indexed on hospital admission date including in-hospital deaths)",
        "outcomeDesc": "All-cause 1-year mortality from hospital admission (days 0-365 via OMOP death table)",
        "paperDeviations": (
            "Identifies acute coronary syndrome via in-visit myocardial infarction and unstable angina SNOMED codes (excluding old MI 314666) without prospective clinical symptom-onset, ECG ST-segment, or troponin adjudication "
            "(structured OMOP diagnosis tables replace prospective registry adjudication while preserving admission-day indexing TAR=[0,365] to capture GRACE 2.0's acute in-hospital and post-discharge 1-year deaths); "
            "Evaluates 1-year all-cause mortality only (omitting GRACE 2.0's 3-year horizon and composite death/MI endpoint) in a single-center hospital EHR rather than the 94-hospital multinational GRACE registry."
        ),
    },
    "mimic_sepsis_discharge_to_readmit_30d": {
        "paperDeviations": (
            "Identifies sepsis via SNOMED diagnosis codes (132797, 196236 + descendants) rather than clinical Sepsis-3 criteria (blood cultures + >=3 days nonprophylactic antimicrobials + >=2-point SOFA rise within 24h) "
            "(microbiology culture timestamps and hourly SOFA subscores are not consistently available across OMOP CDMs); "
            "Omits the All of Us paper's ED-presentation and >=48-hour inpatient LOS filters (retains all discharged-alive sepsis hospitalizations); "
            "Counts all-cause within-system hospital readmissions (planned and unplanned combined) without survey-based SDOH linkage or 35-hospital cross-facility readmission capture "
            "(OMOP visit_occurrence lacks standardized planned-readmission flags and single-center CDMs miss out-of-network returns)."
        ),
    },
    "mimic_acs_discharge_to_readmit_30d": {
        "targetDesc": "Adults (>=18y) discharged alive from an inpatient or ER-to-inpatient stay lasting >=1 day with acute myocardial infarction (SNOMED 4329847, 312327, 4270024, 444406 + descendants, excluding old MI 314666)",
        "paperDeviations": (
            "Broadens target from US Medicare beneficiaries >=65y (Krumholz 2011) to all adults >=18y discharged alive after an acute MI stay lasting >=1 day (excluding old MI 314666 and same-day discharges/transfers); "
            "Accepts any in-visit acute MI code rather than strictly principal discharge ICD-9 410.xx (OMOP condition_occurrence lacks portable principal-diagnosis separation across EHRs); "
            "Omits CMS exclusions for inter-hospital transfer chaining, 12-month prior FFS enrollment, and planned elective PCI/CABG readmissions "
            "(single-center hospital CDMs lack national payer claims linkage and CMS planned-revascularization exclusion logic)."
        ),
    },
    "mimic_stroke_to_mort_90d": {
        "paperDeviations": (
            "Evaluates 90-day mortality (TAR=[0,90]) rather than 30-day and 1-year mortality in Saposnik 2011 (iScore), matching the standard 90-day clinical acute stroke endpoint (with 30-day episode collapse preventing duplicate same-stay entries); "
            "Includes standalone ED visits (9203) alongside inpatient/ER-to-inpatient stays rather than admitted Ontario registry strokes only (captures hyper-acute fatal ED stroke presentations); "
            "Identifies ischemic stroke via SNOMED diagnosis codes without clinical NIHSS severity or neuroimaging adjudication (unstructured imaging reports and NIHSS scores are absent in most OMOP CDMs)."
        ),
    },
    "mimic_major_surgery_to_mort_30d": {
        "riskWindowStart": "0",
        "riskWindowEnd": "30",
        "targetDesc": "Adults (>=18y) undergoing major non-cardiac, non-neurosurgical, non-obstetric, non-transplant inpatient surgery (portable SNOMED/CPT4/ICD10PCS concept_ancestor hierarchy adapted from PhenotypeLibrary #865; excluding diagnostic/biopsy and transplant procedures)",
        "outcomeDesc": "All-cause 30-day postoperative mortality from surgery day 0 through day 30 (including day-0 intraoperative/same-day deaths; via OMOP death table)",
        "paperDeviations": (
            "Raises minimum age slightly from >=16y (SORT, Protopapa 2014) to >=18y to focus on adult surgical risk stratification; "
            "Identifies major non-cardiac, non-neurosurgical, non-obstetric, non-transplant inpatient surgery via portable SNOMED/CPT4/ICD10PCS concept hierarchies rather than anaesthetist-adjudicated operating-theatre severity grades (minor to complex major) across a 7-day UK NCEPOD snapshot "
            "(operating-room surgical severity grading and ASA physical status are rarely captured as structured OMOP fields, while TAR=[0,30] preserves day-0 intraoperative and postoperative mortality)."
        ),
    },
    "mimic_gi_bleed_to_mort_30d": {
        "targetDesc": "Adults (>=18y) hospitalized (inpatient or ER-to-inpatient stay) with upper or unspecified gastrointestinal hemorrhage or melena (SNOMED 192671, 4103703 + descendants; excluding explicitly coded lower GI hemorrhage 4338544 and bleeding hemorrhoids 4198840)",
        "paperDeviations": (
            "Retains unspecified GI hemorrhage codes (192671, which inpatient ICD-10 K92.2 frequently assigns to upper GI bleeds) alongside upper GI hemorrhage and melena while excluding explicitly coded lower GI hemorrhage and bleeding hemorrhoids "
            "(pure endoscopic UGIH adjudication is unavailable in structured OMOP diagnosis tables); "
            "Restricts to admitted inpatient/ER-to-inpatient stays indexed on admission date (omitting non-admitted ED discharges and anchoring inpatient-onset bleeds at admission) vs prospective UGIH enrollment across 3 US hospitals; "
            "Evaluates 30-day mortality (Abougergi 2016's secondary endpoint) as the primary fixed-horizon endpoint to avoid discharge-practice confounding."
        ),
    },
    "mimic_hip_fracture_to_mort_1y": {
        "minAge": "50",
        "maxAge": "NA",
        "targetDesc": "Adults aged >=50 years hospitalized (inpatient or ER-to-inpatient stay) with fragility hip or proximal femur fracture (SNOMED 4138412, 433856, 4230399, 4263628, 4133012, 4135748 + descendants; excluding femoral shaft and distal femur fractures)",
        "paperDeviations": (
            "Extends outcome horizon from Maxwell 2008's 30-day postoperative mortality to 1-year all-cause mortality from admission (TAR=[0,365], aligning with Wiles 2011 1-year NHFS validation) "
            "(captures both acute perioperative mortality and post-fracture 1-year geriatric decline); "
            "Includes both operatively and non-operatively managed hospitalized fragility hip/proximal-femur fractures aged >=50 indexed at admission rather than strictly surgical hip-fracture patients indexed preoperatively "
            "(retains frail non-operative hip fracture patients who carry the highest mortality risk while eliminating young-adult shaft/distal femur trauma)."
        ),
    },
    "mimic_ich_to_mort_30d": {
        "targetDesc": "Adults (>=18y) presenting to inpatient or Emergency Department care (9201, 262, 9203) with spontaneous non-traumatic intracerebral hemorrhage (SNOMED 376713 exact, 43530727, 43530674, 42535425 + descendants; excluding visits with traumatic brain injury 4132546)",
        "paperDeviations": (
            "Identifies spontaneous non-traumatic ICH via structured SNOMED diagnosis codes (with visit-level exclusion of traumatic brain injury across ED and inpatient encounters) without CT hematoma-volume, IVH, or GCS radiographic/clinical adjudication "
            "(CT imaging measurements and ICH-volume calculations are absent from structured OMOP CDM tables, while including ED visits 9203 captures hyper-acute fatal presentations)."
        ),
    },
    "mimic_cirrhosis_discharge_to_readmit_30d": {
        "targetDesc": "Adults (>=18y) with liver cirrhosis discharged alive from an inpatient stay (excluding patients with prior liver transplantation)",
        "paperDeviations": (
            "Shortens readmission horizon from NACSELD's 3-month (90-day) readmission to 30-day readmission (TAR=[1,30]) to focus on early post-discharge transitional care and hospital quality-metric alignment; "
            "Includes both elective and non-elective cirrhosis discharges and omits HIV and biopsy/radiology adjudication exclusions (while excluding prior liver transplantation) "
            "(OMOP visit_occurrence lacks elective-vs-emergent admission flags and liver-biopsy confirmation); "
            "Captures within-system inpatient readmissions in an institutional EHR rather than 14-center systematic telephone follow-up."
        ),
    },
    "mimic_anticoag_to_gi_bleed_1y": {
        "riskWindowStart": "1",
        "riskWindowEnd": "365",
        "removePriorOutcome": "FALSE",
        "targetDesc": "Adults (>=18y) with atrial fibrillation or flutter receiving oral anticoagulation (VKA, direct Xa inhibitor, or dabigatran) during an inpatient stay and discharged alive (excluding prior ESRD/CKD Stage 5/dialysis and active index-stay GI hemorrhage; retaining remote prior GI bleed history per HAS-BLED)",
        "outcomeDesc": "Subsequent hospital admission with gastrointestinal hemorrhage or melena (SNOMED 192671, 4103703 + descendants) during days 1-365 post-discharge",
        "paperDeviations": (
            "Broadens target from Qazi 2021's older (70-86y) Quebec new outpatient OAC initiators with 1-year OAC-free pharmacy coverage to all hospitalized adult AF patients (>=18y) receiving inpatient OAC therapy and discharged alive (excluding ESRD/dialysis and active index-stay GI bleeding, retaining remote prior GI bleed history via removePriorOutcome=FALSE per HAS-BLED) "
            "(acute hospital CDMs lack 1-year pre-admission outpatient pharmacy claims needed to verify new-user OAC washout); "
            "Focuses outcome on hospitalized GI hemorrhage/melena during days 1-365 (omitting non-GI bleeding and ICH subtypes) without Quebec provincial insurance-censoring linkage."
        ),
    },
    "mimic_admit_to_hyperkalemia_30d": {
        "targetId": 95048,
        "removePriorOutcome": "FALSE",
        "cohortMode": "Circe JSON + OHDSI SQL",
        "targetProvenance": "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON",
        "outcomeProvenance": "Inpatient Lab-Threshold OHDSI SQL + Circe Reference JSON",
        "namedScore": "Inpatient Hyperkalemia Prediction (Eschmann 2017 JAMIA) / Hospital Electrolyte ML",
        "primaryPmid": "27174894",
        "paperPopulation": "76,467 hospitalized adult patients (University Hospital Zurich) evaluating prediction of inpatient hyperkalemia (serum potassium >=5.5 mEq/L) among 8,413 severe potassium-increasing drug-drug interaction orders.",
        "targetDesc": "Hospitalized adult patients (>=18y; inpatient or ER-to-inpatient stay) free of baseline ESRD/CKD Stage 5, prior dialysis/kidney transplant, and admission day-0 hyperkalemia (retaining remote prior hyperkalemia history as a predictor)",
        "outcomeDesc": "Unit-verified laboratory-confirmed hyperkalemia (serum/blood potassium 5.5-12.0 mmol/L or mEq/L) on days 1-30 after admission",
        "paperDeviations": (
            "Broadens target from hospitalized patients ordered potassium-increasing drug-drug interactions (Eschmann 2017) to all renal-eligible adult hospital admissions free of baseline ESRD/dialysis and admission day-0 hyperkalemia "
            "(captures all inpatient hyperkalemia causes including AKI, acidosis, and single-agent medications alongside DDIs, while retaining historical hyperkalemia as a baseline predictor via removePriorOutcome=FALSE); "
            "Evaluates static admission-indexed 30-day risk (TAR=[1,30]) rather than continuous DDI-triggered real-time inpatient monitoring."
        ),
    },
    "mimic_admit_to_aki_14d": {
        "targetId": 95042,
        "removePriorOutcome": "FALSE",
        "targetProvenance": "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON",
        "targetDesc": "Renal-eligible hospitalized adults (>=18y) free of baseline ESRD/CKD Stage 5, prior dialysis/kidney transplant, admission SCr >= 3.0 mg/dL, and admission day-0 AKI (retaining remote prior AKI history)",
        "outcomeDesc": "Unit-normalized laboratory-defined KDIGO Stage >=1 acute kidney injury (mg/dL or SI umol/L creatinine rise >=0.3 mg/dL in 1-2 days or >=1.5x in 1-7 days) on days 1-14 after admission",
        "paperDeviations": (
            "Does not mandate an admission SCr measurement or exclude CKD Stage 4 (while explicitly excluding baseline ESRD/CKD Stage 5, prior dialysis/transplant, admission SCr >=3.0 mg/dL, and day-0 AKI) "
            "(retains admissions whose first laboratory draw occurs shortly after arrival); "
            "Evaluates any-stage KDIGO Stage >=1 creatinine AKI over a fixed admission-anchored 14-day window (TAR=[1,14], retaining remote prior AKI via removePriorOutcome=FALSE) rather than Churpek/Koyner 2020's rolling 48-hour prediction of Stage >=2 AKI "
            "(captures earlier actionable Stage 1 kidney injury in a single-index admission cohort across US mg/dL and European SI umol/L CDMs)."
        ),
    },
    "mimic_major_surgery_to_aki_30d": {
        "targetId": 95045,
        "removePriorOutcome": "FALSE",
        "targetDesc": "Renal-eligible adults (>=18y) undergoing major non-cardiac, non-neurosurgical, non-obstetric, non-transplant inpatient surgery (portable SNOMED/CPT4/ICD10PCS hierarchy; excluding baseline ESRD/CKD Stage 5, prior dialysis/kidney transplant, and pre-operative same-stay AKI)",
        "outcomeDesc": "Unit-normalized laboratory-defined KDIGO Stage >=1 postoperative acute kidney injury (mg/dL or SI umol/L creatinine rise >=0.3 mg/dL in 1-2 days or >=1.5x in 1-7 days) on days 1-30 after surgery",
        "paperDeviations": (
            "Broadens surgical scope from major gastrointestinal/colorectal/abdominal surgery (OAKS validation) to all major non-cardiac, non-neurosurgical, non-obstetric, non-transplant inpatient surgeries via portable SNOMED/CPT4/ICD10PCS hierarchies "
            "(evaluates postoperative AKI across general, orthopedic, thoracic, urologic, and gynecologic inpatient surgery while excluding baseline ESRD, dialysis, kidney transplant, and pre-operative AKI); "
            "Extends postoperative window from 7 days (OAKS) to 30 days (TAR=[1,30]) using rolling 1-2d/1-7d unit-normalized KDIGO creatinine criteria without unplanned-KRT ascertainment (captures both early and delayed postoperative AKI without requiring a structured preoperative baseline creatinine lab)."
        ),
    },
    "mimic_lab_aki_to_mort_90d": {
        "namedScore": "Hospitalized AKI 90-Day Mortality Score (Wang/Park 2017 Sci Rep; PLOS ONE 2024)",
        "primaryPmid": "28801674",
        "paperPopulation": "1,169 hospitalized adults with KDIGO acute kidney injury (731 derivation, 438 validation) evaluating predictors of 90-day all-cause mortality after AKI onset.",
        "targetDesc": "Hospitalized adults (>=18y) developing unit-normalized laboratory-defined KDIGO Stage >=1 Acute Kidney Injury (first KDIGO creatinine rise day per inpatient stay; excluding prior ESRD/CKD Stage 5 and prior dialysis/kidney transplantation)",
        "outcomeDesc": "All-cause mortality on days 1-90 after first lab-defined KDIGO AKI day (via OMOP death table)",
        "paperDeviations": (
            "Identifies hospitalized AKI purely from unit-normalized rolling 1-2d/1-7d laboratory creatinine trajectories (excluding baseline ESRD/CKD-5/dialysis/transplant) without urine-output criteria or clinical ATN-ISI etiologic scoring "
            "(hourly urine output and etiologic AKI subtyping are rarely populated outside specialized ICU flowsheets); "
            "Starts TAR on day 1 (days 1-90) after the AKI onset date to prevent same-day reverse causality from agonal terminal creatinine spikes."
        ),
    },
    "mimic_admit_to_hypoglycemia_14d": {
        "removePriorOutcome": "FALSE",
        "cohortMode": "Circe JSON + OHDSI SQL",
        "outcomeProvenance": "Inpatient Lab-Threshold OHDSI SQL + Circe Reference JSON",
        "targetDesc": "Hospitalized adults (>=18y) receiving subcutaneous/non-IV inpatient insulin therapy (indexed on first non-IV insulin date per stay; excluding IV insulin infusions and pre-insulin same-stay hypoglycemia; retaining remote prior hypoglycemia history per Mathioudakis 2021)",
        "outcomeDesc": "Unit-aware laboratory-confirmed hypoglycemia (blood/serum/capillary glucose <= 70.0 mg/dL [unit 8840] or <= 3.9 mmol/L [unit 8753]; zero mmol/L DKA misclassification) on days 1-14 after first inpatient insulin exposure",
        "paperDeviations": (
            "Omits Mathioudakis 2021's mandatory >=4 blood-glucose checks, LOS >=24h, and recorded body-weight filters (while excluding IV insulin drips and same-stay pre-insulin hypoglycemia and retaining remote prior hypoglycemia via removePriorOutcome=FALSE) "
            "(avoids conditioning cohort eligibility on future blood-glucose monitoring frequency or length of stay); "
            "Frames prediction as a fixed 14-day window (TAR=[1,14]) anchored on first inpatient non-IV insulin initiation rather than rolling 24-hour predictions after each glucose check, using unit-safe glucose <=70 mg/dL or <=3.9 mmol/L without requiring active pharmacologic insulin-duration alignment."
        ),
    },
    "mimic_icu_to_aki_stage23_7d": {
        "targetId": 95038,
        "targetDesc": "Renal-eligible adult ICU admissions (>=18y; visit_detail 32037) free of prior ESRD, CKD Stage 5, chronic dialysis, or kidney transplantation",
        "outcomeDesc": "Unit-normalized laboratory-defined KDIGO Stage 2-3 acute kidney injury within days 1-7: serum/blood creatinine >=2.0x 1-7d minimum, absolute SCr >=4.0 mg/dL with >=0.3 mg/dL rise, or acute RRT initiation (excluding peritoneal dialysis)",
        "paperDeviations": (
            "Indexes at ICU admission day 0 across retrospective ICU stays without mandatory daily creatinine surveillance or excluding prevalent Stage 1 AKI present at ICU screening (while excluding baseline ESRD, CKD Stage 5, chronic dialysis, and kidney transplant) "
            "(eliminates prospective screening-window selection while removing chronic dialysis confounders); "
            "Focuses outcome on severe KDIGO Stage 2-3 AKI (creatinine doubling, SCr >=4.0 mg/dL with acute rise, or acute RRT) over days 1-7 rather than Malhotra 2017's any-stage KDIGO AKI (targets severe renal failure requiring urgent nephrology intervention)."
        ),
    },
    "mimic_icu_to_rrt_14d": {
        "targetDesc": "Renal-eligible adult ICU admissions (>=18y; visit_detail 32037) free of prior ESRD, CKD Stage 5, kidney transplantation, and prior or day-0 dialysis/RRT procedures",
        "outcomeDesc": "Acute renal replacement therapy initiation within days 1-14 (CRRT, hemodialysis, acute dialysis procedures, and dialysis vascular access via SNOMED/ICD10PCS/CPT descendants; excluding peritoneal dialysis)",
        "paperDeviations": (
            "Simplifies Mamandipoor 2026's 12-hour post-ICU-admission landmark and hourly dynamic 24-hour rolling prediction to a fixed ICU admission day-0 anchored 14-day horizon (TAR=[1,14], excluding prior/day-0 RRT via removePriorOutcome=TRUE) "
            "(enables static admission-time prediction across OMOP CDMs lacking uniform hourly flowsheet timestamps); "
            "Omits Mamandipoor 2026's minimum 4h/12h ICU stay filter (while excluding prior ESRD, CKD Stage 5, chronic dialysis, and kidney transplantation); "
            "Ascertains acute RRT via descendant-enabled procedure codes (excluding peritoneal dialysis) rather than site-specific ICU machine flowsheet rows."
        ),
    },
    "mimic_cirrhosis_to_mort_90d": {
        "targetDesc": "Adult patients (>=18y) hospitalized (inpatient or ER-to-inpatient stay) with liver cirrhosis (SNOMED 4064161, 196463, 46269816 + descendants; excluding prior liver transplantation)",
        "paperDeviations": (
            "Includes all hospitalized adults with coded liver cirrhosis (compensated or decompensated, excluding prior liver transplantation) without requiring admission specifically for hepatic decompensation or complete baseline MELD labs (bilirubin, creatinine, INR) "
            "(broadens MELD prognosis to real-world inpatient cirrhosis hospitalizations without complete-case laboratory selection bias); "
            "Evaluates 90-day all-cause mortality from admission (TAR=[0,90]) without censoring at post-admission liver transplantation."
        ),
    },
}

# ==============================================================================
# 3. NEW COHORT REGISTRY ENTRIES (20 new cohorts: 96864, 94041..94051, 95042..95049)
# ==============================================================================
NEW_COHORT_ROWS = [
    (96864, "[GP] Older adults aged 65-100 at first neurodegenerative or vascular dementia diagnosis (excl. senility/amnestic/toxic)", "Curated GP Circe JSON (derived from PL #864, Age 65-100)", "general_practice"),
    (94041, "[GP] Incident primary malignant neoplasm of breast (PriorDays=0, excl. metastatic-to-breast)", "Curated GP Circe JSON (Primary Breast Cancer, PriorDays=0)", "general_practice"),
    (94042, "[GP] Acute COPD exacerbation (clean single-ingredient oral systemic glucocorticoids or SNOMED 257004 AECOPD)", "Curated GP Circe JSON (Clean Oral Systemic Glucocorticoids + AECOPD dx)", "general_practice"),
    (94043, "[GP] Primary-care adults aged 40-100 indexed at observation period start + 365 days (COPD screening)", "Curated GP Circe JSON (Adults 40-100, ObservationPeriod +365d)", "general_practice"),
    (94044, "[GP] Diabetes-free primary-care adults aged 18-100 (excl. prior T1DM & ATC A10 antidiabetics/insulins)", "Curated GP Circe JSON (Diabetes-Free Adults 18-100, excl. T1DM & ATC A10)", "general_practice"),
    (94045, "[GP] Severe asthma exacerbation (clean single-ingredient oral systemic glucocorticoids or acute asthma dx)", "Curated GP Circe JSON (Clean Oral Systemic Glucocorticoids + Acute Asthma dx)", "general_practice"),
    (94046, "[GP] Acute gastrointestinal hemorrhage (derived from PL #417 excl. anal & hemorrhoidal bleeding)", "Curated GP Circe JSON (derived from PL #417 excl. anal/hemorrhoidal bleeding)", "general_practice"),
    (94047, "[GP] Adults aged >=18 with MDD initiating first-line antidepressant (excl. bipolar/psychosis/dementia/mania & OTC)", "Curated GP Circe JSON (MDD + 1st-Line Antidepressant Initiator, Age >= 18)", "general_practice"),
    (94048, "[GP] Treatment-resistant depression proxy (cleaned from PL #1009, DrugEra esketamine, excl. OTC supplements)", "Curated GP Circe JSON (Cleaned TRD Proxy from PL #1009, DrugEra)", "general_practice"),
    (94049, "[GP] Fragility-relevant bone fracture (derived from PL #990 excl. skull/facial/finger/toe fractures)", "Curated GP Circe JSON (Bone Fracture excl. Skull/Face/Finger/Toe)", "general_practice"),
    (94050, "[GP] Uncomplicated urinary tract infection outcome (derived from PL #410 excl. pregnancy UTI, pyelonephritis, CAUTI)", "Curated GP Circe JSON (Uncomplicated UTI excl. Pregnancy/Pyelonephritis/CAUTI)", "general_practice"),
    (94051, "[GP] Postherpetic neuralgia composite (SNOMED 4071164 PHN or neuropathic pain Rx per Forbes 2016 CPRD)", "Curated GP Circe JSON (Forbes 2016 CPRD PHN: PHN dx or Neuropathic Pain Rx)", "general_practice"),
    (95042, "[Hospital/ICU] Renal-eligible adult hospital admissions (excl. ESRD/CKD-5, dialysis/transplant, day-0 SCr>=3.0 & AKI)", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95043, "[Hospital/ICU] Adult hospital admissions with acute coronary syndrome (AMI + unstable angina, excl. old MI; admission-indexed)", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95044, "[Hospital/ICU] Adult hospital admissions with heart failure (SNOMED 316139; admission-indexed)", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95045, "[Hospital/ICU] Renal-eligible adults undergoing major non-cardiac inpatient surgery (portable concept hierarchy, excl. ESRD/KRT/pre-op AKI)", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95046, "[Hospital/ICU] Adult ICU admissions without same-stay or day-0 parenteral/IV vasopressor exposure", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95047, "[Hospital/ICU] Adult ICU admissions without same-stay or day-0 invasive mechanical ventilation", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95048, "[Hospital/ICU] Adult hospital admissions free of baseline ESRD/dialysis and admission day-0 hyperkalemia", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
    (95049, "[Hospital/ICU] Adult hospital admissions lasting >=1 calendar day and alive past admission day 0", "Hospital/ICU Visit-Anchored OHDSI SQL + Circe Reference JSON", "hospital_icu"),
]


def main() -> None:
    ipci = load_live_metrics([IPCI_MAIN, IPCI_FIX11])
    mimic = load_live_metrics([MIMIC_MAIN])

    # --- 1. Update general_practice.csv ---
    with GP_CSV.open(newline="", encoding="utf-8") as f:
        gp_reader = csv.DictReader(f)
        gp_fields = list(gp_reader.fieldnames or [])
        gp_rows = list(gp_reader)

    assert len(gp_rows) == 35
    gp_used_cohorts: set[int] = set()
    for row in gp_rows:
        tid = row["taskId"]
        upd = GP_UPDATES[tid]
        for k, v in upd.items():
            row[k] = str(v)
        # Apply exact live IPCI version S post-fix metrics
        m = ipci[tid]
        assert m["v3_verdict"] == "PASS_V3", f"GP task {tid} did not PASS_V3: {m['v3_verdict']} {m['v3_flags']}"
        row["ipciVersionSPop"] = fmt_num(m["population"])
        row["ipciVersionSEvents"] = fmt_num(m["events"])
        row["ipciVersionSRatePct"] = fmt_num(m["event_rate_pct"], 2)
        row["ipciVersionSEarlyRatio"] = fmt_num(m["early_ratio"], 2)
        row["ipciVersionSSiteYearAuroc"] = fmt_num(m["auroc_site_plus_year"], 3)
        row["ipciVersionSZeroSitesPct"] = fmt_num(m["pct_zero_event_sites"], 1)
        gp_used_cohorts.add(int(row["targetId"]))
        gp_used_cohorts.add(int(row["outcomeId"]))

        # Clean legacy internal repo labels from provenance & namedScore
        for pcol in ("targetProvenance", "outcomeProvenance"):
            if "IpciBenchmark" in row[pcol] or "(SAS)" in row[pcol]:
                row[pcol] = "Curated GP Circe JSON (Erasmus MC OHDSI primary-care study)"
        row["namedScore"] = re.sub(r"\s*\(N\d+\)", "", row["namedScore"])

        # Lint checks on every updated text field
        for col in ("targetDesc", "outcomeDesc", "paperPopulation", "paperDeviations", "namedScore", "targetProvenance", "outcomeProvenance"):
            txt = row[col]
            m_circ = BANNED_CIRCULAR.search(txt)
            assert m_circ is None, f"Circular rationale '{m_circ.group(0)}' in GP/{tid}/{col}"
            m_jarg = FORBIDDEN_JARGON.search(txt)
            assert m_jarg is None, f"Forbidden jargon '{m_jarg.group(0)}' in GP/{tid}/{col}"

    with GP_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=gp_fields, quoting=csv.QUOTE_NONNUMERIC)
        # Write exact R-style CSV quoting: quote strings, unquote pure ints/floats/booleans/NA
        f.write(",".join(f'"{c}"' for c in gp_fields) + "\n")
        num_cols = {"recommendedRank", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "washoutDays",
                    "primaryPmid", "ipciVersionSPop", "ipciVersionSEvents", "ipciVersionSRatePct",
                    "ipciVersionSEarlyRatio", "ipciVersionSSiteYearAuroc", "ipciVersionSZeroSitesPct",
                    "minAge", "maxAge"}
        bool_cols = {"removePriorOutcome"}
        for r in gp_rows:
            vals = []
            for c in gp_fields:
                v = r[c]
                if c in num_cols or c in bool_cols:
                    vals.append("NA" if v in ("", "NA", None) else str(v))
                else:
                    vals.append('"' + str(v).replace('"', '""') + '"')
            f.write(",".join(vals) + "\n")

    # --- 2. Update hospital_icu.csv ---
    with ICU_CSV.open(newline="", encoding="utf-8") as f:
        icu_reader = csv.DictReader(f)
        icu_fields = list(icu_reader.fieldnames or [])
        icu_rows = list(icu_reader)

    assert len(icu_rows) == 38
    icu_used_cohorts: set[int] = set()
    for row in icu_rows:
        tid = row["taskId"]
        upd = ICU_UPDATES[tid]
        for k, v in upd.items():
            row[k] = str(v)
        # Clean legacy "(N13)" / "(SAR-108)" / "(SAR-045)" / "(SAR-265)" from namedScore if any remain
        row["namedScore"] = re.sub(r"\s*/\s*N\d+", "", row["namedScore"])
        row["namedScore"] = re.sub(r"\(SAR-\d+,\s*", "(", row["namedScore"])
        row["namedScore"] = re.sub(r",\s*SAR-\d+", "", row["namedScore"])
        row["namedScore"] = re.sub(r"SAR-\d+\s+", "", row["namedScore"])
        # Apply exact live MIMIC-IV v3.1 post-fix metrics
        m = mimic[tid]
        assert m["v3_verdict"] in ("PASS_V3", "REVIEW_FLAG"), f"Unexpected ICU verdict {tid}: {m['v3_verdict']}"
        row["mimicPop"] = fmt_num(m["population"])
        row["mimicEvents"] = fmt_num(m["events"])
        row["mimicRatePct"] = fmt_num(m["event_rate_pct"], 2)
        row["mimicEarlyRatio"] = fmt_num(m["early_ratio"], 2)
        row["mimicYearAuroc"] = fmt_num(m["auroc_year_only"], 3)
        icu_used_cohorts.add(int(row["targetId"]))
        icu_used_cohorts.add(int(row["outcomeId"]))

        for col in ("targetDesc", "outcomeDesc", "paperPopulation", "paperDeviations", "namedScore", "targetProvenance", "outcomeProvenance"):
            txt = row[col]
            m_circ = BANNED_CIRCULAR.search(txt)
            assert m_circ is None, f"Circular rationale '{m_circ.group(0)}' in ICU/{tid}/{col}"
            m_jarg = FORBIDDEN_JARGON.search(txt)
            assert m_jarg is None, f"Forbidden jargon '{m_jarg.group(0)}' in ICU/{tid}/{col}"

    with ICU_CSV.open("w", newline="", encoding="utf-8") as f:
        f.write(",".join(f'"{c}"' for c in icu_fields) + "\n")
        num_cols = {"recommendedRank", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "washoutDays",
                    "primaryPmid", "mimicPop", "mimicEvents", "mimicRatePct", "mimicEarlyRatio", "mimicYearAuroc",
                    "minAge", "maxAge"}
        bool_cols = {"removePriorOutcome"}
        for r in icu_rows:
            vals = []
            for c in icu_fields:
                v = r[c]
                if c in num_cols or c in bool_cols or (c == "sex" and v in ("", "NA", None)):
                    vals.append("NA" if v in ("", "NA", None) else str(v))
                else:
                    vals.append('"' + str(v).replace('"', '""') + '"')
            f.write(",".join(vals) + "\n")

    # --- 3. Update CohortsToCreate.csv ---
    with COHORTS_CSV.open(newline="", encoding="utf-8") as f:
        c_reader = csv.DictReader(f)
        c_fields = list(c_reader.fieldnames or [])
        c_rows = list(c_reader)

    existing_by_id = {int(r["cohortId"]): r for r in c_rows}
    for cid, cname, csrc, cwave in NEW_COHORT_ROWS:
        if cid in existing_by_id:
            existing_by_id[cid].update({"cohortName": cname, "source": csrc, "wave": cwave})
        else:
            row = {"cohortId": str(cid), "cohortName": cname, "source": csrc, "wave": cwave}
            c_rows.append(row)
            existing_by_id[cid] = row

    # Clean wave tags for general_practice and hospital_icu strictly from live task CSVs
    for r in c_rows:
        cid = int(r["cohortId"])
        waves = [w for w in r["wave"].split(";") if w]
        if cid in gp_used_cohorts and "general_practice" not in waves:
            waves.append("general_practice")
        elif cid not in gp_used_cohorts and "general_practice" in waves:
            waves = [w for w in waves if w != "general_practice"]
        if cid in icu_used_cohorts and "hospital_icu" not in waves:
            waves.append("hospital_icu")
        elif cid not in icu_used_cohorts and "hospital_icu" in waves:
            waves = [w for w in waves if w != "hospital_icu"]
        r["wave"] = ";".join(waves)

    # Sort numerically by cohortId
    c_rows.sort(key=lambda r: int(r["cohortId"]))

    # Verify every used GP/ICU cohort has JSON + SQL on disk!
    for cid in sorted(gp_used_cohorts | icu_used_cohorts):
        assert cid in existing_by_id, f"Missing #{cid} in CohortsToCreate.csv"
        assert (ROOT / f"pkg/inst/cohorts/json/{cid}.json").is_file(), f"Missing {cid}.json"
        assert (ROOT / f"pkg/inst/cohorts/sql/{cid}.sql").is_file(), f"Missing {cid}.sql"

    with COHORTS_CSV.open("w", newline="", encoding="utf-8") as f:
        f.write(",".join(f'"{c}"' for c in c_fields) + "\n")
        for r in c_rows:
            f.write(
                f'{int(r["cohortId"])},'
                f'"{r["cohortName"].replace(chr(34), chr(34)*2)}",'
                f'"{r["source"].replace(chr(34), chr(34)*2)}",'
                f'"{r["wave"].replace(chr(34), chr(34)*2)}"\n'
            )

    print(f"SUCCESS: Updated GP ({len(gp_rows)} tasks, {len(gp_used_cohorts)} unique cohorts), "
          f"ICU ({len(icu_rows)} tasks, {len(icu_used_cohorts)} unique cohorts), "
          f"CohortsToCreate.csv ({len(c_rows)} total cohorts). Zero circular rationales, zero forbidden jargon!")


if __name__ == "__main__":
    main()
