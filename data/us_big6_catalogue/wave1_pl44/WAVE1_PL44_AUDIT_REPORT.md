# Wave-1 Big-Six Catalogue (`44 BOTH_IN_PL` Tasks) — Static + Live IPCI V3 Audit & Production Screening Bundle

**Date:** 2026-11-28  
**Scope:** All **44 `BOTH_IN_PL` tasks** (`57` unique PhenotypeLibrary `v3.37.0` cohorts; `38` `6/6` Claims-Universal, `3` `5/6`, `3` `3/6` DOD-mortality) from [us_big6_prediction_task_catalogue.csv](file:///home/egill/github/PredictionTaskCatalogue/data/us_big6_catalogue/us_big6_prediction_task_catalogue.csv).
**Checks Executed:**
1. **CirceR compilation:** `57 / 57` verbatim PhenotypeLibrary cohorts compiled (`0` compile errors).
2. **Exhaustive Static Circe + Future-Window (`+days` & `+Inf`) + Athena Vocabulary & Drug-Route Audit** across all `57` cohorts.
3. **Live `TaskDiagnosticsV3` (M1–M7, aggregate-only `minCellCount = 5`) on IPCI (`duckyS.duckdb`)** via [TaskDiagnosticsV3_SAR.R](file:///home/egill/github/PredictionTaskCatalogue/src/sar_audit/TaskDiagnosticsV3_SAR.R). *(Note: `mi-arran` was unreachable on the current network; [run_wave1_v3_mimic.py](file:///home/egill/github/PredictionTaskCatalogue/src/us_big6_catalogue/run_wave1_v3_mimic.py) is ready to run on MIMIC-IV once VPN is connected.)*

## 1. Executive Triage — Why Auditing Verbatim PhenotypeLibrary Cohorts Matters

| Readiness Bucket | Tasks | Meaning & Action |
|---|---:|---|
| **`WAVE1A_READY_VERBATIM_PL`** | **17** | **Strictly causal `t <= 0` PL Target + valid PL Outcome (0 look-ahead, 0 missing visit/drug/discharge anchor).** Packaged in `production_bundle/` and ready to screen on the Big Six US DBs immediately! |
| **`WAVE1B_NEEDS_OUTCOME_VISIT_FILTER`** | **3** | Target is causal, but verbatim Outcome PL lacks Inpatient/ED visit restriction (`PL#931`, `#123`, `#1330`, `#1261`). Simple 1-rule surgical fix. |
| **`WAVE1B_NEEDS_VISIT_OR_DISCHARGE_FIX`** | **6** | Acute hospital survivor or outpatient-triage Target PL needs `DateAdjustment(StartWith='END_DATE')` discharge-alive anchor (`PL#411`, `#1350`, `#362`, `#75` post-stroke AF) OR outpatient-only filter excluding concurrent inpatient stays (`PL#1261` CAP, `#1301` UTI). |
| **`WAVE1B_NEEDS_TARGET_REBUILD`** | **18** | **DO NOT USE VERBATIM:** Target PL has **`+30d` to `+Inf` future look-ahead leakage** (**10 PL cohorts**, including CirceR `End.Days=None` unbounded rules!), missing drug-start wrapper (4 PL cohorts), or `PL#805` `Limit=First` self-recurrence (`0` events). |
| **Total** | **44** | **IPCI live V3 (`>= 100` ev): 10 tasks (`1` `PASS_V3`)** |

> [!WARNING]
> **Critical Scientific Finding — 10 Verbatim PhenotypeLibrary Target Cohorts Contain Future Look-Ahead Leakage (`+30d` to `+Inf`):**  
> PhenotypeLibrary cohorts are often designed for retrospective descriptive epidemiology (confirming or excluding diagnoses *after* index date). Used verbatim as `t = 0` prediction **Targets**, they leak future outcomes and induce immortal-time bias (note `PL#730` uses Circe JSON `End: {Coeff:-1}` with `Days=null`, which CirceR compiles with **no SQL upper date bound**):
> - **`PL#36`**: `+Inf (AdditionalCriteria requires 2nd HIV dx anytime after index)`
> - **`PL#54`**: `+42d (InclusionRules requires febrile seizure confirmation within [0..+42d])`
> - **`PL#730`**: `+Inf & +1d (InclusionRules[3] excludes Hereditary Pancreatitis with End.Days=None -> NO SQL date bound; Inc[1] +1d AP dx)`
> - **`PL#748`**: `+60d (PrimaryCriteria CorrelatedCriteria peeks [-60..+60d])`
> - **`PL#813`**: `+30d (InclusionRules allows CRC dx [-365..+30d] post-resection)`
> - **`PL#923`**: `+Inf (AdditionalCriteria requires 2nd CKD dx/eGFR anytime after index)`
> - **`PL#930`**: `+90d (AdditionalCriteria requires 2nd ESRD dx [+1..+90d] -> 90d immortal time)`
> - **`PL#957`**: `+Inf (AdditionalCriteria requires 2nd T2DM dx/drug/HbA1c anytime after index)`
> - **`PL#1021`**: `+365d & +60d (PrimaryCriteria CorrelatedCriteria peeks up to +365d)`
> - **`PL#1433`**: `+301d (Pregnancy episode anchors on LMP/conception, NOT live birth date! 1,227 future windows)`

> [!IMPORTANT]
> **Live IPCI `TaskDiagnosticsV3` Empirical Catches (Static Audit Alone Would Have Missed Several of These!):**
> - **`PL#72` (Influenza):** `15.6%` of index events in IPCI (`3,891` persons) are **SARS-CoV-2 / COVID-19 rapid antigen & PCR LOINC tests (`757685`, `706163`)**!
> - **`PL#1330` (Acute Overdose):** `100%` of events in IPCI are **Alcohol intoxication (`4104431`)**, with `<5` ED/Inpatient visits.
> - **`PL#254` (Drug-Resistant Epilepsy Outcome):** Back-dates outcome to 1st ASM start (`49% Levetiracetam`, `early_ratio = 11.34x`, `16.1%` in days 1–7) because of `+Inf` look-ahead from first prescription.
> - **`PL#75 -> PL#405` (Post-Stroke AF, TAR `1..730d`):** Empirically confirms inpatient telemetry bleed (`28.6%` of all 2-year AF events occur in days 1–7, `early_ratio = 22.66x`).
> - **`PL#805 -> PL#805` (Recurrent SBO):** Empirically confirms `Limit=First` self-recurrence bug (`pop = 3,910`, `events = 0`).
> - **`PL#748` (Psoriatic arthritis):** Mixes `39%` Rheumatoid arthritis + `34%` Ankylosing spondylitis alongside `59%` PsA; **`PL#1350`** mixes `20%` panic/stress, `17%` exhaustion, `10%` ADHD, `4%` dementia, `2%` Alzheimer's.
> - **Wave-1A Core Validated Clean on IPCI:** `PL#405` (`94.5%` AF / `5.8%` flutter), `PL#1031` (`34%` AMI / `32%` angina), `PL#770` (`100%` HTN), `PL#571` (`87%` Schizophrenia + subtypes), `PL#858` (`100%` RA), `PL#1066` (**100% injectable/IV TNFa biologics** — adalimumab/etanercept/golimumab/certolizumab/infliximab, zero route contamination), `PL#249` (`100%` cerebral infarction), `PL#1007` (`100%` epilepsy), `PL#990` (all-age bone fracture recurrence, `pop = 173,569`, `ev = 20,170`, `early_ratio = 0.69x`; note `mean_age = 44.7` includes fingers/toes unless restricted to age `>= 50` MOF sites).

## 2. Wave-1A — Ready Verbatim for Immediate US Big-Six Production Screening (17 Tasks)

Packaged in [production_bundle/](file:///home/egill/github/PredictionTaskCatalogue/data/us_big6_catalogue/wave1_pl44/production_bundle) (`tasks_wave1a_verbatim_clean.csv` + `cohorts_wave1a_verbatim_clean.rds` + `run_wave1a_big6_screening.R` + `TaskDiagnosticsV3_SAR.R`):

| Task ID | Tier | Domain | TAR (rmP) | PL T → O | IPCI Pop/Ev (V3) | Static / Live Notes |
|---|---|---|---|---|---|---|
| `big6_mrgi_17_acute_pancreatitis_to_mortality_30d` | `3/6` | `gi_hepatic` | 0..30d (T) | `#986`→`#25` | 0/0 (LOW_) | Vocab/Circe hygiene: T:non-standard(1), T:missing-descendants(4/5) |
| `big6_surg_cardiac_to_mortality_30d` | `3/6` | `surgery_periop` | 1*..30d (T) | `#875`→`#25` | 0/0 (LOW_) | PL#875 requires overnight inpatient stay (EndWindow >= +1d), excluding day-0 intraoperative deaths (use TAR 1..30d verbatim, or strip EW>=+1d for 0..30d) |
| `big6_cv_af_no_hf_to_incident_hf_hosp_3y` | `6/6` | `cardiology_vascular` | 30..1095d (T) | `#405`→`#938` | 49,634/258 (CONF) | IPCI V3 site-year confounding (syAUC=0.7844, 0site=71%, expected for IPCI GP inpatient linkage |
| `big6_cv_cad_no_hf_to_incident_hf_hosp_3y` | `6/6` | `cardiology_vascular` | 30..1095d (T) | `#1031`→`#938` | 44,835/109 (CONF) | Vocab/Circe hygiene: T:invalid/missing(1/0), T:non-standard(4) |
| `big6_cv_htn_to_ischemic_stroke_3y` | `6/6` | `cardiology_vascular` | 30..1095d (T) | `#770`→`#75` | 156,853/61 (LOW_) | Vocab/Circe hygiene: T:missing-descendants(1/2), O:missing-descendants(3/4) |
| `big6_surg_ra_bdmard_to_serious_inf_1y` | `6/6` | `msk_rheumatology` | 1..365d (F) | `#1066`→`#1074` | 1,121/<5 (LOW_) | Vocab/Circe hygiene: O:invalid/missing(2/0), O:non-standard(2) |
| `big6_surg_ra_to_ild_3y` | `6/6` | `msk_rheumatology` | 1..1095d (T) | `#858`→`#1272` | 10,979/0 (LOW_) | Clean causal PL target & outcome (0 structural stoppers) |
| `big6_surg_sentinel_fx_to_imminent_mof_2y` | `6/6` | `msk_rheumatology` | 90..730d (F) | `#990`→`#990` | 173,569/20,170 (CONF) | PL#990 is all-age/all-bone fracture (IPCI mean_age=44.7, early_ratio=0.69x) |
| `big6_np_ich_to_late_seizure_2y` | `6/6` | `neurology` | 8..730d (T) | `#74`→`#1007` | 466/17 (LOW_) | PL#74 anchors on admission date (mitigated by 8d TAR blanking |
| `big6_np_ischemic_stroke_to_recurrent_stroke_1y` | `6/6` | `neurology` | 15..365d (F) | `#249`→`#249` | 931/0 (LOW_) | PL#249 anchors on admission date (mitigated by 15d TAR blanking |
| `big6_onc_glioma_to_vte_1y` | `6/6` | `oncology_hematology` | 1..365d (T) | `#789`→`#1005` | 0/0 (LOW_) | Vocab/Circe hygiene: T:invalid/missing(3/0), T:non-standard(3), T:missing-descendants(89/89), O:non-standard(1), O:missing-descendants(1/4) |
| `big6_np_schizophrenia_to_relapse_hosp_1y` | `6/6` | `psychiatry` | 1..365d (F) | `#571`→`#23` | 3,090/108 (CONF) | Clean causal PL target & outcome (0 structural stoppers) |
| `big6_np_aud_to_alcoholic_cirrhosis_3y` | `6/6` | `substance_use` | 1..1095d (T) | `#333`→`#1334` | 26,907/0 (LOW_) | PL#333 includes Measurement/Observation paths (works in EHR+claims via Condition OR-path |
| `big6_surg_abdom_surg_to_vte_30d` | `6/6` | `surgery_periop` | 1..30d (F) | `#865`→`#1005` | 0/0 (LOW_) | PL#865 requires overnight inpatient stay (EndWindow >= +1d, excluding ambulatory/day-0 discharges |
| `big6_surg_cabg_to_poaf_30d` | `6/6` | `surgery_periop` | 1..30d (T) | `#875`→`#405` | 0/0 (LOW_) | PL#875 requires overnight inpatient stay (EndWindow >= +1d, excluding ambulatory/day-0 discharges |
| `big6_surg_cea_to_stroke_30d` | `6/6` | `surgery_periop` | 1..30d (F) | `#868`→`#982` | 0/0 (LOW_) | PL#868 requires overnight inpatient stay (EndWindow >= +1d, excluding ambulatory/day-0 discharges |
| `big6_surg_mncs_to_resp_failure_30d` | `6/6` | `surgery_periop` | 1..30d (T) | `#865`→`#403` | 0/0 (LOW_) | PL#865 requires overnight inpatient stay (EndWindow >= +1d, excluding ambulatory/day-0 discharges |

*`*` `big6_surg_cardiac_to_mortality_30d` uses `riskWindowStart = 1` in `tasks_wave1a_verbatim_clean.csv` because verbatim `PL#875` requires an overnight inpatient stay (`EndWindow >= +1d`), which excludes day-0 intraoperative deaths.*

## 3. Wave-1B — Require Targeted Surgical Cohort Fixes Before US Screening (27 Tasks)

| Task ID | Bucket | Tier | PL T → O | IPCI Pop/Ev | Primary Verified Issue & Exact Surgical Fix |
|---|---|---|---|---|---|
| `big6_np_stimulant_ud_to_overdose_1y` | `OUTCOME_VISIT_FILTER` | `5/6` | `#1367`→`#1330` | 1,672/20 | LIVE IPCI M1 CONTAMINATION: PL#1330 (Acute Overdose) is 100% Alcohol intoxication (4104431) in IPCI!. **Fix:** Exclude alcohol intoxication from PL#1330 to isolate drug/stimulant overdose + add ED/Inpatient filter |
| `big6_surg_htn_adults_to_injurious_fall_1y` | `OUTCOME_VISIT_FILTER` | `6/6` | `#770`→`#931` | 158,573/0 | Outcome PL#931 lacks mandatory Inpatient/ED visit restriction (and PL#931 is Observation-only). **Fix:** Add Inpatient/ED VisitOccurrence restriction (9201/262/9203) to PL#931 and add Condition fall codes |
| `big6_np_mh_outpatient_to_suicide_attempt_90d` | `OUTCOME_VISIT_FILTER` | `6/6` | `#1350`→`#123` | 345,477/500 | Outcome PL#123 lacks mandatory Inpatient/ED visit restriction. **Fix:** Add Inpatient/ED VisitOccurrence restriction (9201/262/9203) to PL#123 |
| `big6_cv_post_stroke_no_af_to_incident_af_2y` | `VISIT_OR_DISCHARGE_FIX` | `6/6` | `#75`→`#405` | 1,014/70 | PL#75 anchors on diagnosis/visit start rather than hospital discharge alive (visit_end_date) (+1d inpatient admit lag in PL#75. **Fix:** Add Circe DateAdjustment StartWith=END_DATE (discharge alive) to PL#75 (or require >=14d blanking after visit end) |
| `big6_idrs_cap_outpt_hosp_30d` | `VISIT_OR_DISCHARGE_FIX` | `6/6` | `#1261`→`#23` | 0/0 | PL#1261 lacks outpatient-only visit filter (includes inpatient-diagnosed CAP/UTI -> contaminates 30d hospitalization outcome PL#23). **Fix:** Add exclusion rule to PL#1261: 0 Inpatient/ER-IP visits (9201/262) overlapping day 0 (or restrict PrimaryCriteria to Outpatient/ER 9202/9203) |
| `big6_idrs_sepsis_survivor_readmit_1y` | `VISIT_OR_DISCHARGE_FIX` | `6/6` | `#411`→`#23` | 0/0 | PL#411 anchors on diagnosis/visit start rather than hospital discharge alive (visit_end_date). **Fix:** Add Circe DateAdjustment StartWith=END_DATE (discharge alive) to PL#411 (or require >=14d blanking after visit end) |
| `big6_idrs_uti_outpt_hosp_30d` | `VISIT_OR_DISCHARGE_FIX` | `6/6` | `#1301`→`#23` | 310,164/2,291 | PL#1301 lacks outpatient-only visit filter (includes inpatient-diagnosed CAP/UTI -> contaminates 30d hospitalization outcome PL#23). **Fix:** Add exclusion rule to PL#1301: 0 Inpatient/ER-IP visits (9201/262) overlapping day 0 (or restrict PrimaryCriteria to Outpatient/ER 9202/9203) |
| `big6_np_psych_discharge_to_readmission_30d` | `VISIT_OR_DISCHARGE_FIX` | `6/6` | `#1350`→`#23` | 345,477/1,432 | PL#1350 anchors on diagnosis/visit start rather than hospital discharge alive (visit_end_date). **Fix:** Add Circe DateAdjustment StartWith=END_DATE (discharge alive) to PL#1350 (or require >=14d blanking after visit end) |
| `big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y` | `VISIT_OR_DISCHARGE_FIX` | `6/6` | `#362`→`#930` | 0/0 | PL#362 anchors on diagnosis/visit start rather than hospital discharge alive (visit_end_date). **Fix:** Add Circe DateAdjustment StartWith=END_DATE (discharge alive) to PL#362 (or require >=14d blanking after visit end) |
| `big6_mrgi_14_incident_hemodialysis_to_mortality_1y` | `TARGET_REBUILD` | `3/6` | `#930`→`#25` | <5/<5 | TARGET FUTURE LOOK-AHEAD in PL#930: +90d (AdditionalCriteria requires 2nd ESRD dx [+1..+90d] -> 90d immortal time). **Fix:** Strip future window from PL#930 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_idrs_postpartum_vte_42d` | `TARGET_REBUILD` | `5/6` | `#1433`→`#1005` | - | TARGET FUTURE LOOK-AHEAD in PL#1433: +301d (Pregnancy episode anchors on LMP/conception, NOT live birth date! 1,227 future windows). **Fix:** Replace PL#1433 with delivery-date-anchored live birth cohort (Condition/Procedure delivery + liveborn, age 12-55, NO future window) |
| `big6_idrs_peds_febrile_seizure_recur_2y` | `TARGET_REBUILD` | `5/6` | `#54`→`#54` | 2,510/408 | TARGET FUTURE LOOK-AHEAD in PL#54: +42d (InclusionRules requires febrile seizure confirmation within [0..+42d]). **Fix:** Strip future window from PL#54 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_mrgi_16_acute_pancreatitis_to_recurrent_ap_2y` | `TARGET_REBUILD` | `6/6` | `#730`→`#986` | 443/0 | TARGET FUTURE LOOK-AHEAD in PL#730: +Inf & +1d (InclusionRules[3] excludes Hereditary Pancreatitis with End.Days=None -> NO SQL date bound. **Fix:** Fix PL#730 InclusionRules[3] End to Days=0,Coeff=-1 (<= day 0), remove +1d Inc[1], and anchor on discharge alive (END_DATE) |
| `big6_idrs_hiv_art_mace_5y` | `TARGET_REBUILD` | `6/6` | `#36`→`#965` | 953/<5 | TARGET FUTURE LOOK-AHEAD in PL#36: +Inf (AdditionalCriteria requires 2nd HIV dx anytime after index). **Fix:** Strip future window from PL#36 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y` | `TARGET_REBUILD` | `6/6` | `#957`→`#999` | 37,417/0 | TARGET FUTURE LOOK-AHEAD in PL#957: +Inf (AdditionalCriteria requires 2nd T2DM dx/drug/HbA1c anytime after index). **Fix:** Strip future window from PL#957 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y` | `TARGET_REBUILD` | `6/6` | `#957`→`#996` | 37,417/66 | TARGET FUTURE LOOK-AHEAD in PL#957: +Inf (AdditionalCriteria requires 2nd T2DM dx/drug/HbA1c anytime after index). **Fix:** Strip future window from PL#957 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_surg_psa_to_mace_3y` | `TARGET_REBUILD` | `6/6` | `#748`→`#965` | 1,093/<5 | TARGET FUTURE LOOK-AHEAD in PL#748: +60d (PrimaryCriteria CorrelatedCriteria peeks [-60..+60d]). **Fix:** Strip future window from PL#748 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_np_epilepsy_asm_to_dre_2y` | `TARGET_REBUILD` | `6/6` | `#1007`→`#254` | 10,812/1,784 | PL#1007 captures all diagnosed disease without the drug-initiation anchor specified in target_desc. **Fix:** Wrap PL#1007 with DrugExposure index (new users of target drug nested in PL#1007 diagnosis <= day 0, as in PL#1066) |
| `big6_np_mg_to_myasthenic_crisis_1y` | `TARGET_REBUILD` | `6/6` | `#1021`→`#403` | 381/0 | TARGET FUTURE LOOK-AHEAD in PL#1021: +365d & +60d (PrimaryCriteria CorrelatedCriteria peeks up to +365d). **Fix:** Strip future window from PL#1021 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_np_ms_dmt_to_serious_infection_1y` | `TARGET_REBUILD` | `6/6` | `#1026`→`#1074` | 1,336/0 | PL#1026 captures all diagnosed disease without the drug-initiation anchor specified in target_desc. **Fix:** Wrap PL#1026 with DrugExposure index (new users of target drug nested in PL#1026 diagnosis <= day 0, as in PL#1066) |
| `big6_onc_crc_resection_to_distant_met_3y` | `TARGET_REBUILD` | `6/6` | `#813`→`#854` | 0/0 | TARGET FUTURE LOOK-AHEAD in PL#813: +30d (InclusionRules allows CRC dx [-365..+30d] post-resection). **Fix:** Strip future window from PL#813 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_np_bipolar_lithium_to_ckd_3y` | `TARGET_REBUILD` | `6/6` | `#576`→`#923` | 2,980/25 | PL#576 captures all diagnosed disease without the drug-initiation anchor specified in target_desc. **Fix:** Wrap PL#576 with DrugExposure index (new users of target drug nested in PL#576 diagnosis <= day 0, as in PL#1066) |
| `big6_np_mdd_antidepressant_to_trd_1y` | `TARGET_REBUILD` | `6/6` | `#1020`→`#1009` | 51,401/1,990 | PL#1020 captures all diagnosed disease without the drug-initiation anchor specified in target_desc. **Fix:** Wrap PL#1020 with DrugExposure index (new users of target drug nested in PL#1020 diagnosis <= day 0, as in PL#1066) |
| `big6_mrgi_11_ckd_to_hospitalized_aki_1y` | `TARGET_REBUILD` | `6/6` | `#923`→`#267` | 23,502/0 | TARGET FUTURE LOOK-AHEAD in PL#923: +Inf (AdditionalCriteria requires 2nd CKD dx/eGFR anytime after index). **Fix:** Strip future window from PL#923 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_mrgi_12_ckd_to_ascvd_mace_3y` | `TARGET_REBUILD` | `6/6` | `#923`→`#965` | 23,461/26 | TARGET FUTURE LOOK-AHEAD in PL#923: +Inf (AdditionalCriteria requires 2nd CKD dx/eGFR anytime after index). **Fix:** Strip future window from PL#923 (require confirmation strictly <= day 0, or index on the confirming 2nd event) |
| `big6_idrs_influenza_pneumonia_hosp_30d` | `TARGET_REBUILD` | `6/6` | `#72`→`#1261` | 74,513/0 | LIVE IPCI M1 CONTAMINATION: PL#72 (Influenza) contains 15.6% SARS-CoV-2/COVID-19 rapid antigen & PCR LOINC tests (757685, 706163)!. **Fix:** Exclude SARS-CoV-2/COVID-19 LOINC concepts from PL#72 + add Inpatient/ED filter to PL#1261 |
| `big6_surg_asbo_to_recurrent_sbo_2y` | `TARGET_REBUILD` | `6/6` | `#805`→`#805` | 3,910/0 | SELF-RECURRENCE BUG: PL#805 uses Limit=First (returns 0 recurrent SBO events when used as both T and O!). **Fix:** Clone PL#805 for O with PrimaryCriteriaLimit=All, EndStrategy=StartDate+14, and Inpatient/ED visit restriction |

## 4. How to Run Wave-1A in US Production (`CCAE / MDCD / MDCR / Optum / HealthVerity`)
```r
source('data/us_big6_catalogue/wave1_pl44/production_bundle/run_wave1a_big6_screening.R')
zipPath <- runWave1aBig6Screening(
  connectionDetails    = connectionDetails,
  cdmDatabaseSchema    = cdmDatabaseSchema,
  cohortDatabaseSchema = cohortDatabaseSchema,
  databaseName         = 'CCAE',
  outputFolder         = 'output/big6_wave1a',
  bundleDir            = 'data/us_big6_catalogue/wave1_pl44/production_bundle'
)
```
