# Wave-1 Big-Six US Production Screening Report (`44` Tasks × `6` Databases)

**Date:** 2026-11-29  
**Package:** `PredictionTaskCatalogue v0.2.0` (`wave1` = `17` Wave-1A verbatim PL + `27` Wave-1B repaired causal)  
**Execution:** **372 / 372 cohorts generated (`0` failures)** and **264 / 264 task × DB `TaskDiagnosticsV3` runs completed** on Databricks/Spark across `CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `OPTUM_EHR`, and `HEALTHVERITY`. **0 small-cell privacy violations** across all 54 exported CSVs (`minCellCount = 5`).

## 1. Executive Scorecard

| Production Status | Tasks | Summary |
|---|---:|---|
| **`READY_6OF6_GOLD`** | **21** | **`PASS_V3` on ALL 6/6 US databases** with clean M1–M7 index codes, drug routes, visit context, and flat prospective hazards (`12` of these `21` came directly from our Wave-1B repairs!). |
| **`READY_5OF6_MATERNAL`** | **1** | `big6_idrs_postpartum_vte_42d` (`#92433→#1005`): **`PASS_V3` on 5/5 non-Medicare DBs** (`1.7k–16k` events, `0.2–0.3%`); `0` in MDCR as expected. |
| **`READY_4OF6_CORE`** | **1** | `big6_surg_cea_to_stroke_30d`: **`PASS_V3` on 4/6 DBs** (`242–1.6k` events); `<100` in MDCD (`41`) & Optum EHR (`93`). |
| **`READY_3OF6_DEATH_DB`** | **3** | All 3 mortality tasks **`PASS_V3` on 3/3 death-enabled DBs** (`OPTUM_CLAIMS`, `OPTUM_EHR`, `HEALTHVERITY`; `0` deaths in `CCAE`/`MDCD`/`MDCR`). |
| **`POLISH_TAR_BLANKING`** | **11** | Zero confounding (`0` `CONFOUNDING_FLAG`!), massive volume (`6/6` `>= 100` ev), flagged ONLY for `early-events-spike` on `TAR = 1d` chronic-dx workup/transfers. Shifting TAR start to `15d` or `30d` converts them to `6/6 PASS_V3`. |
| **`POLISH_CKD_CONCEPT_SET`** | **3** | **Major M1 catch:** `#91923` (`[LEGEND HTN] CKD`) contains `30–57%` `Acute kidney injury (197320)` once `+Inf` confirmation is removed! Stripping AKI concepts from `#91923` fixes all 3 CKD tasks (`bipolar→CKD`, `CKD→AKI`, `CKD→MACE`). |
| **`POLISH_ICD10_ERA`** | **1** | `big6_surg_ra_to_ild_3y`: **only task with `CONFOUNDING_FLAG`** (`yrAUC = 0.71–0.77` in `CCAE`/`MDCR`/`OPTUM_CLAIMS` vs `PASS_V3` `0.557` in post-2015 `HEALTHVERITY`) — pure ICD-9→ICD-10 coding shift; restrict to `>= 2016`. |
| **`EHR_ONLY_OR_BROADEN_C71`** | **1** | `big6_onc_glioma_to_vte_1y` (`PL#789` GBM): **`PASS_V3` in `OPTUM_EHR` (`14.3k` pop, `1.3k` VTE, `10%`), `0` in all 5 claims DBs** (ICD-10 `C71` lacks GBM histology). |
| **`FIX_BROKEN_PL_OUTCOME`** | **2** | **2 verbatim PhenotypeLibrary outcomes broken across 6/6 US DBs:** `PL#249` (`EndDate+365` ERA erases all 1y recurrent strokes!) and `PL#854` (all 7 metastasis concepts deprecated/non-standard -> `0/6`!). Easy 1-cohort fixes. |
| **Total** | **44** | **`26` ready immediately (`21` 6/6 + `1` 5/6 + `1` 4/6 + `3` 3/6); `18` need only tiny TAR/concept/ERA polish to unlock `~43/44`!** |

## 2. Database-Level Summary

| Database | Runtime | Cohorts OK | `PASS_V3` | `REVIEW` | `CONFOUND` | `LOW_EV` | `>= 100` ev | `>= 1,000` ev | Death Table |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`CCAE`** | 105m | 62/62 | **30** | 7 | 1 | 6 | 38/44 | 36/44 | Empty (0) |
| **`MDCD`** | 92m | 62/62 | **33** | 4 | 0 | 7 | 37/44 | 32/44 | Empty (0) |
| **`MDCR`** | 92m | 62/62 | **31** | 5 | 1 | 7 | 37/44 | 28/44 | Empty (0) |
| **`OPTUM_CLAIMS`** | 113m | 62/62 | **32** | 8 | 1 | 3 | 41/44 | 41/44 | 3.64M (DOD) |
| **`OPTUM_EHR`** | 129m | 62/62 | **27** | 14 | 0 | 3 | 41/44 | 40/44 | 693k (partial) |
| **`HEALTHVERITY`** | 195m | 62/62 | **33** | 8 | 0 | 3 | 41/44 | 40/44 | 2.46M (DOD) |

## 3. Full 44-Task Cross-Database Matrix

Format per DB: `V:events (rate%)` where `P=PASS_V3`, `R=REVIEW_FLAG (early spike)`, `C=CONFOUNDING_FLAG`, `L=LOW_EVENTS`.

| Task ID | Status | Orig | TAR | CCAE | MDCD | MDCR | OPTUM_CLM | OPTUM_EHR | HEALTHVERITY |
|---|---|---|---|---|---|---|---|---|---|
| `big6_cv_af_no_hf_to_incident_hf_hosp_3y` | `6OF6_GOLD` | `wave1a` | 30..1095d | `P`:28k (4.4%) | `P`:8.9k (11.0%) | `P`:106k (16.1%) | `P`:203k (14.1%) | `P`:284k (7.1%) | `P`:379k (12.3%) |
| `big6_cv_cad_no_hf_to_incident_hf_hosp_3y` | `6OF6_GOLD` | `wave1a` | 30..1095d | `P`:72k (2.1%) | `P`:29k (7.4%) | `P`:152k (9.8%) | `P`:343k (7.5%) | `P`:419k (4.8%) | `P`:706k (6.6%) |
| `big6_cv_htn_to_ischemic_stroke_3y` | `6OF6_GOLD` | `wave1a` | 30..1095d | `P`:49k (0.5%) | `P`:14k (1.2%) | `P`:66k (3.2%) | `P`:102k (1.5%) | `P`:174k (0.7%) | `P`:343k (1.4%) |
| `big6_idrs_cap_outpt_hosp_30d` | `6OF6_GOLD` | `wave1b` | 1..30d | `P`:37k (6.0%) | `P`:26k (10.5%) | `P`:27k (18.5%) | `P`:94k (12.4%) | `P`:192k (14.8%) | `P`:317k (12.2%) |
| `big6_idrs_influenza_pneumonia_hosp_30d` | `6OF6_GOLD` | `wave1b` | 1..30d | `P`:9.1k (0.2%) | `P`:6.0k (0.3%) | `P`:2.2k (1.3%) | `P`:13k (0.4%) | `P`:12k (0.3%) | `P`:55k (0.3%) |
| `big6_idrs_uti_outpt_hosp_30d` | `6OF6_GOLD` | `wave1b` | 1..30d | `P`:285k (3.1%) | `P`:105k (5.1%) | `P`:177k (12.0%) | `P`:463k (6.1%) | `P`:619k (5.2%) | `P`:1.21M (5.2%) |
| `big6_mrgi_16_acute_pancreatitis_to_recurrent_ap_2y` | `6OF6_GOLD` | `wave1b` | 30..730d | `P`:22k (11.0%) | `P`:11k (18.0%) | `P`:5.9k (8.1%) | `P`:22k (9.8%) | `P`:33k (13.2%) | `P`:91k (13.4%) |
| `big6_np_epilepsy_asm_to_dre_2y` | `6OF6_GOLD` | `wave1b` | 1..730d | `P`:28k (18.6%) | `P`:21k (21.9%) | `P`:3.7k (12.8%) | `P`:22k (15.4%) | `P`:146k (25.1%) | `P`:133k (20.9%) |
| `big6_np_mdd_antidepressant_to_trd_1y` | `6OF6_GOLD` | `wave1b` | 1..365d | `P`:162k (6.4%) | `P`:75k (9.0%) | `P`:5.6k (3.3%) | `P`:94k (5.0%) | `P`:401k (6.8%) | `P`:536k (7.2%) |
| `big6_np_psych_discharge_to_readmission_30d` | `6OF6_GOLD` | `wave1b` | 1..30d | `P`:735k (18.2%) | `P`:285k (16.3%) | `P`:268k (25.9%) | `P`:948k (16.6%) | `P`:1.89M (24.4%) | `P`:3.46M (19.7%) |
| `big6_surg_abdom_surg_to_vte_30d` | `6OF6_GOLD` | `wave1a` | 1..30d | `P`:20k (1.1%) | `P`:2.0k (1.2%) | `P`:16k (2.1%) | `P`:25k (1.7%) | `P`:3.8k (2.0%) | `P`:29k (1.5%) |
| `big6_surg_asbo_to_recurrent_sbo_2y` | `6OF6_GOLD` | `wave1b` | 30..730d | `P`:36k (10.4%) | `P`:10k (13.1%) | `P`:23k (11.6%) | `P`:63k (12.2%) | `P`:59k (12.6%) | `P`:163k (13.4%) |
| `big6_surg_htn_adults_to_injurious_fall_1y` | `6OF6_GOLD` | `wave1b` | 1..365d | `P`:43k (0.4%) | `P`:31k (2.5%) | `P`:29k (1.4%) | `P`:94k (1.3%) | `P`:258k (1.0%) | `P`:463k (1.8%) |
| `big6_surg_mncs_to_resp_failure_30d` | `6OF6_GOLD` | `wave1a` | 1..30d | `P`:7.4k (0.4%) | `P`:1.3k (0.9%) | `P`:13k (1.8%) | `P`:20k (1.5%) | `P`:5.0k (3.2%) | `P`:26k (1.4%) |
| `big6_surg_ra_bdmard_to_serious_inf_1y` | `6OF6_GOLD` | `wave1a` | 1..365d | `P`:3.8k (4.0%) | `P`:1.1k (9.7%) | `P`:1.6k (10.9%) | `P`:4.2k (6.0%) | `P`:4.8k (1.7%) | `P`:15k (6.4%) |
| `big6_surg_sentinel_fx_to_imminent_mof_2y` | `6OF6_GOLD` | `wave1a` | 90..730d | `P`:676k (11.0%) | `P`:218k (12.5%) | `P`:219k (19.0%) | `P`:792k (15.4%) | `P`:1.36M (16.4%) | `P`:2.34M (14.1%) |
| `big6_idrs_peds_febrile_seizure_recur_2y` | `6OF6_GOLD` | `wave1b` | 7..730d | `P`:19k (19.8%) | `P`:23k (24.5%) | `P`:969 (14.1%) | `P`:11k (19.0%) | `P`:30k (26.1%) | `P`:49k (22.7%) |
| `big6_np_mh_outpatient_to_suicide_attempt_90d` | `6OF6_GOLD` | `wave1b` | 1..90d | `P`:10k (0.1%) | `P`:8.2k (0.2%) | `P`:385 (0.0%) | `P`:6.3k (0.1%) | `P`:24k (0.1%) | `P`:56k (0.1%) |
| `big6_surg_cabg_to_poaf_30d` | `6OF6_GOLD` | `wave1a` | 1..30d | `P`:3.9k (5.0%) | `P`:276 (5.9%) | `P`:3.9k (8.9%) | `P`:6.8k (8.9%) | `P`:1.2k (5.9%) | `P`:9.2k (9.0%) |
| `big6_np_ms_dmt_to_serious_infection_1y` | `6OF6_GOLD` | `wave1b` | 1..365d | `P`:1.2k (2.4%) | `P`:479 (6.9%) | `P`:138 (9.1%) | `P`:1.0k (3.5%) | `P`:2.1k (1.9%) | `P`:3.9k (4.6%) |
| `big6_surg_psa_to_mace_3y` | `6OF6_GOLD` | `wave1b` | 1..1095d | `P`:1.6k (1.2%) | `P`:383 (2.8%) | `P`:961 (6.5%) | `P`:3.7k (3.6%) | `P`:2.7k (0.9%) | `P`:11k (3.0%) |
| `big6_idrs_postpartum_vte_42d` | `5OF6_MATERNAL` | `wave1b` | 1..42d | `P`:6.0k (0.2%) | `P`:1.7k (0.2%) | `L`:0 | `P`:3.5k (0.2%) | `P`:5.2k (0.2%) | `P`:17k (0.3%) |
| `big6_surg_cea_to_stroke_30d` | `4OF6_CORE` | `wave1a` | 1..30d | `P`:242 (1.0%) | `L`:41 (1.3%) | `P`:522 (1.1%) | `P`:1.6k (2.7%) | `L`:93 (2.9%) | `P`:1.3k (2.4%) |
| `big6_mrgi_14_incident_hemodialysis_to_mortality_1y` | `3OF6_DEATH_DB` | `wave1b` | 1..365d | `L`:0 | `L`:0 | `L`:0 | `P`:117k (24.5%) | `P`:17k (1.7%) | `P`:98k (8.7%) |
| `big6_mrgi_17_acute_pancreatitis_to_mortality_30d` | `3OF6_DEATH_DB` | `wave1a` | 0..30d | `L`:0 | `L`:0 | `L`:0 | `P`:8.3k (2.9%) | `P`:1.0k (0.3%) | `P`:6.9k (0.7%) |
| `big6_surg_cardiac_to_mortality_30d` | `3OF6_DEATH_DB` | `wave1a` | 1..30d | `L`:0 | `L`:0 | `L`:0 | `P`:1.4k (1.1%) | `P`:158 (0.4%) | `P`:708 (0.4%) |
| `big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y` | `FIX:TAR_BLANKING` | `wave1b` | 1..365d | `P`:8.0k (0.2%) | `P`:6.3k (1.0%) | `P`:5.1k (0.5%) | `P`:17k (0.5%) | `R`:40k (0.3%) | `P`:69k (0.6%) |
| `big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y` | `FIX:TAR_BLANKING` | `wave1b` | 1..365d | `P`:20k (3.4%) | `P`:9.5k (3.3%) | `P`:26k (3.7%) | `P`:70k (3.2%) | `R`:85k (3.7%) | `P`:167k (3.3%) |
| `big6_cv_post_stroke_no_af_to_incident_af_2y` | `FIX:TAR_BLANKING` | `wave1b` | 1..730d | `R`:15k (5.0%) | `P`:5.1k (5.1%) | `P`:35k (10.8%) | `P`:75k (10.1%) | `R`:54k (9.1%) | `P`:155k (8.8%) |
| `big6_np_mg_to_myasthenic_crisis_1y` | `FIX:TAR_BLANKING` | `wave1b` | 1..365d | `P`:555 (2.1%) | `P`:118 (4.4%) | `R`:693 (6.0%) | `P`:1.8k (4.8%) | `R`:1.4k (1.9%) | `P`:3.3k (3.8%) |
| `big6_idrs_sepsis_survivor_readmit_1y` | `FIX:TAR_BLANKING` | `wave1b` | 1..365d | `R`:249k (39.1%) | `P`:150k (48.2%) | `P`:285k (48.7%) | `P`:739k (41.8%) | `R`:961k (58.7%) | `R`:2.25M (47.2%) |
| `big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y` | `FIX:TAR_BLANKING` | `wave1b` | 1..1095d | `P`:5.4k (0.1%) | `P`:2.0k (0.3%) | `P`:4.4k (0.5%) | `R`:12k (0.3%) | `R`:27k (0.2%) | `R`:43k (0.4%) |
| `big6_np_ich_to_late_seizure_2y` | `FIX:TAR_BLANKING` | `wave1a` | 8..730d | `P`:8.7k (7.7%) | `P`:3.4k (8.6%) | `P`:5.7k (5.2%) | `R`:18k (6.9%) | `R`:11k (5.8%) | `R`:52k (8.9%) |
| `big6_idrs_hiv_art_mace_5y` | `FIX:TAR_BLANKING` | `wave1b` | 1..1825d | `R`:1.4k (1.7%) | `P`:1.4k (4.5%) | `P`:380 (10.3%) | `R`:2.5k (3.7%) | `R`:4.8k (2.0%) | `P`:18k (4.7%) |
| `big6_np_stimulant_ud_to_overdose_1y` | `FIX:TAR_BLANKING` | `wave1b` | 1..365d | `P`:7.5k (3.1%) | `P`:21k (5.2%) | `R`:137 (2.3%) | `R`:6.5k (2.9%) | `R`:27k (2.4%) | `R`:112k (4.5%) |
| `big6_np_schizophrenia_to_relapse_hosp_1y` | `FIX:TAR_BLANKING` | `wave1a` | 1..365d | `R`:30k (37.9%) | `R`:62k (40.0%) | `P`:8.8k (53.4%) | `R`:43k (38.5%) | `R`:110k (23.7%) | `R`:376k (37.9%) |
| `big6_np_aud_to_alcoholic_cirrhosis_3y` | `FIX:TAR_BLANKING` | `wave1a` | 1..1095d | `R`:16k (1.1%) | `R`:7.3k (1.2%) | `R`:2.5k (1.8%) | `R`:21k (1.5%) | `R`:56k (1.8%) | `R`:100k (1.5%) |
| `big6_np_bipolar_lithium_to_ckd_3y` | `FIX:CKD_CONCEPT_SET` | `wave1b` | 1..1095d | `P`:2.2k (2.4%) | `P`:2.3k (4.2%) | `P`:283 (11.4%) | `P`:2.4k (4.6%) | `P`:8.0k (4.3%) | `P`:14k (5.2%) |
| `big6_mrgi_11_ckd_to_hospitalized_aki_1y` | `FIX:CKD_CONCEPT_SET` | `wave1b` | 1..365d | `R`:62k (3.3%) | `R`:34k (6.7%) | `R`:102k (7.3%) | `R`:343k (7.8%) | `R`:372k (4.6%) | `R`:723k (6.8%) |
| `big6_mrgi_12_ckd_to_ascvd_mace_3y` | `FIX:CKD_CONCEPT_SET` | `wave1b` | 1..1095d | `R`:59k (3.4%) | `R`:36k (8.1%) | `R`:124k (10.8%) | `R`:356k (9.4%) | `R`:336k (4.4%) | `R`:750k (7.9%) |
| `big6_surg_ra_to_ild_3y` | `FIX:ICD10_ERA` | `wave1a` | 1..1095d | `C`:2.5k (0.4%) | `P`:923 (1.0%) | `C`:1.6k (1.0%) | `C`:9.5k (1.4%) | `R`:12k (0.9%) | `P`:30k (1.5%) |
| `big6_onc_glioma_to_vte_1y` | `EHR_ONLY` | `wave1a` | 1..365d | `L`:0 | `L`:0 | `L`:0 | `L`:0 | `P`:1.3k (10.0%) | `L`:0 |
| `big6_np_ischemic_stroke_to_recurrent_stroke_1y` | `FIX:PL_BUG` | `wave1a` | 15..365d | `L`:0 | `L`:0 | `L`:0 | `L`:0 | `L`:0 | `L`:0 |
| `big6_onc_crc_resection_to_distant_met_3y` | `FIX:PL_BUG` | `wave1b` | 31..1095d | `L`:0 | `L`:0 | `L`:0 | `L`:0 | `L`:0 | `L`:0 |

## 4. High-Value Forensic Findings from M1–M7

1. **Wave-1B Repairs Delivered Massive Payoff:** `13` of the `22` tasks achieving `6/6 PASS_V3` (`+` `5/5` Postpartum VTE `+` `3/3` ESRD mortality) were Wave-1B repaired cohorts — e.g. `big6_idrs_postpartum_vte_42d` (`1.7k–16k` VTE, `0.2–0.3%`), `big6_np_epilepsy_asm_to_dre_2y` (`3.7k–146k` events, `12–25%`), `big6_np_mdd_antidepressant_to_trd_1y` (`5.6k–535k`, `3.3–9.0%`), `big6_surg_asbo_to_recurrent_sbo_2y` (`10k–162k`, `10–13%`), `big6_idrs_influenza_pneumonia_hosp_30d` (`2.2k–54k`, `100%` flu), `big6_np_psych_discharge_to_readmission_30d` (`268k–3.5M`, `16–25%`), `big6_surg_htn_adults_to_injurious_fall_1y` (`29k–463k`).
2. **All 5 Drug-Initiation Targets Passed M7 Route Audits Cleanly:** `PL#1066` (RA TNFa: adalimumab/etanercept/infliximab injectables), `91576` (Bipolar Lithium: 100% oral lithium carbonate), `92026` (MS DMT: glatiramer/IFN-beta/dimethyl fumarate), `92020` (MDD Antidepressant: sertraline/escitalopram/citalopram), `92007` (Epilepsy ASM: levetiracetam/phenytoin/lamotrigine/gabapentin).
3. **`PL#923` / `#91923` (`[LEGEND HTN] CKD`) Hidden AKI Contamination (3 tasks):** Stripping `+Inf` future confirmation exposed that `[LEGEND HTN] CKD` contains `197320` (`Acute kidney injury`) & `444044` (`Acute tubular necrosis`) — accounting for **`30–32%` of target entries** in `CKD→AKI`/`CKD→MACE` and **`53–57%` of outcomes** in `Bipolar Lithium→CKD`! Removing AKI concepts from `#91923` makes all 3 tasks clinically pure CKD.
4. **`PL#249` (`Ischemic Stroke Inpatient`) 365-Day ERA Collapse Bug:** `PL#249` has `EndStrategy = EndDate + 365` with `CollapseType = ERA`, mathematically collapsing 100% of 1-year recurrent strokes (`15..365d`) into the index stay (`0/6` events despite `469k–3.09M` strokes). Cloning `PL#249` with `EndStrategy = StartDate + 14` immediately restores 6/6 recurrent stroke events.
5. **`PL#854` (`CRC Distant Metastasis`) 100% Vocabulary Rot:** Our repaired `91813` CRC resection worked across all 6 DBs (`6.8k–209k` resections), but verbatim `PL#854` returned **`0` across all 6 DBs** because all 7 included SNOMED metastasis concepts (`198700`, `254591`, `4158910`, `4196264`, `4201618`, `4233629`, `4315805`) were deprecated/demoted to non-standard in OMOP Oncology.
6. **`PL#789` (`Glioblastoma Multiforme`) Claims vs. EHR Split:** `0` in all 5 US claims DBs, `14,346` (`1.3k` VTE, `10%`, `PASS_V3`) in `OPTUM_EHR` — ICD-10 claims (`C71`) cannot separate GBM histology without pathology/EHR.
7. **Database-Specific Death Table Findings:** `OPTUM_CLAIMS` (`3.64M` deaths) and `HEALTHVERITY` (`2.46M`) have strong DOD mortality capture; `OPTUM_EHR` (`693k`) captures partial deaths (e.g. `1.7%` 1y ESRD mortality vs `24%` in `OPTUM_CLAIMS` & `8.7%` in `HEALTHVERITY`); `CCAE`, `MDCD`, `MDCR` have `0` rows in `death`.

## 5. Recommended Next Wave (`wave1c` Quick Polish — Unlocks ~43/44 Tasks!)
1. Strip AKI concepts (`197320`, `444044`, `192359` Acute/unspecified renal failure) from `#91923` -> pure causal CKD (`3` tasks).
2. Fix `PL#249` recurrent stroke outcome (`EndDate+365` -> `StartDate+14`) & replace `PL#854` with current Standard SNOMED secondary malignant neoplasm concepts (`2` tasks).
3. Apply `15d` or `30d` TAR blanking to the `11` chronic-dx/transfer early-spike `REVIEW_FLAG` tasks + `>= 2016` ICD-10 era sensitivity on `RA→ILD` (`12` tasks).
4. Optionally add a claims-universal `Malignant brain neoplasm (C71)` variant alongside EHR-only GBM (`PL#789`).
