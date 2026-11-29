# Wave-1 Final Production Screening Report (Post-Wave-1C Polish, 6 US Big-Six Databases)

**Package versions:** `PredictionTaskCatalogue` `v0.2.0` (`wave1`, 26 baseline-clean tasks) + `v0.3.0` (`wave1c`, 18 polished tasks)
**Databases screened (6/6):** `CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `OPTUM_EHR`, `HEALTHVERITY`
**Execution integrity:** `100%` cohort generation success (`0` SQL failures), `264/264` task × database `TaskDiagnosticsV3` M1–M7 runs completed, **`0` small-cell privacy violations** (`minCellCount = 5`) across all `108` returned CSVs (`54` wave1 + `54` wave1c).

---

## 1. Executive Scoreboard (All 44 Wave-1 Tasks × 6 US Databases = 264 Cells)

| Metric | Baseline Wave-1 (`v0.2.0`) | Final Polished Wave-1 (`v0.3.0`) | Change |
|---|---:|---:|---:|
| **`PASS_V3` cells (all 264)** | 186 / 264 (70.5%) | **249 / 264 (94.3%)** | **+63 cells** |
| **`PASS_V3` cells (254 eligible\*)** | 186 / 254 (73.2%) | **249 / 254 (98.0%)** | **+63 cells** |
| **`CONFOUNDING_FLAG` cells** | 4 / 264 | **0 / 264 (0.0%)** | **-4 (eliminated)** |
| **`REVIEW_FLAG` cells** | 49 / 264 | **3 / 264 (1.1%)** | **-46** |
| **`LOW_EVENTS` cells** | 25 / 264 | **12 / 264** | **-13** |
| **Tasks with `6/6 PASS_V3`** | 21 / 44 | **36 / 44** | **+15 tasks** |
| **Benchmark-ready Wave-1 tasks** | 26 / 44 | **44 / 44 (100%)** | **+18 tasks** |

> \*The `10` structurally/biologically ineligible cells are: `9` mortality cells in `CCAE`/`MDCD`/`MDCR` (`0` rows in `death` table) and `1` postpartum VTE cell in `MDCR` (Medicare ≥65). Across the remaining `254` eligible cells, **`249 / 254` (`98.0%`) pass `PASS_V3`**, `2` are `LOW_EVENTS` (`CEA` in young `MDCD` and sparse-CPT `OPTUM_EHR`), and `3` are mild `OPTUM_EHR`-only `REVIEW_FLAG` (`early_ratio = 5.19–8.08`, zero confounding `syAUC = 0.518–0.545`).

---

## 2. Five New Wave-1C Cohorts Verified Across All 6 US Databases

| Cohort ID | Name | CCAE | MDCD | MDCR | OPTUM_CLAIMS | OPTUM_EHR | HEALTHVERITY | Key Validation |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| `91924` | [Wave1C] Pure Chronic Kidney Disease excl. AKI/ATN (causal, from #91923) | 2,531,955 | 656,704 | 1,902,713 | 7,031,476 | 8,219,265 | 12,370,859 | **0% AKI/ATN** across all 6 DBs (was 30–57%) |
| `92249` | [Wave1C] Recurrent Ischemic Stroke Inpatient (14d ERA, fixes PL#249 365d collapse) | 468,808 | 214,778 | 563,840 | 1,401,184 | 889,373 | 3,094,560 | **640,848** recurrent strokes (was 0/6) |
| `91854` | [Wave1C] Distant Organ Metastasis (OMOP Oncology Measurement 36769180, replaces PL#854) | 603,341 | 175,121 | 430,638 | 1,102,676 | 1,482,248 | 2,322,143 | **57,690** CRC mets; liver met #1 in 6/6 (was 0/6) |
| `91789` | [Wave1C] Primary Malignant Brain Neoplasm (C71 claims-universal, replaces EHR-only PL#789) | 157,480 | 36,025 | 50,272 | 159,774 | 148,040 | 317,658 | **38,187** VTEs, 29.4× recovery (was 1,298) |
| `91858` | [Wave1C] Incident Rheumatoid Arthritis ICD-10 era (>=2016, from PL#858) | 426,645 | 96,612 | 94,267 | 844,052 | 1,133,404 | 2,498,417 | **0/6** year confounding (`syAUC` 0.545–0.592) |

---

## 3. Before vs. After Wave-1C Polish (All 18 Rerun Tasks: `42/108 → 105/108 PASS_V3`)

| Task ID | TAR Before → After | `PASS_V3` Before → After | Total Events Before → After | Median Early Ratio | Non-Pass DBs After |
|---|---|---:|---:|---:|---|
| `big6_cv_post_stroke_no_af_to_incident_af_2y` | `1..730` → `15..730` | 4/6 → **6/6** | 339,343 → 293,188 | 4.65 → 3.17 | — |
| `big6_idrs_hiv_art_mace_5y` | `1..1825` → `30..1825` | 3/6 → **6/6** | 28,705 → 26,077 | 5.24 → 2.16 | — |
| `big6_idrs_sepsis_survivor_readmit_1y` | `1..365` → `7..365` | 3/6 → **5/6** | 4,630,080 → 4,110,240 | 5.12 → 4.01 | OPTUM_EHR:REVIEW_FLAG |
| `big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y` | `1..1095` → `30..1095` | 3/6 → **6/6** | 94,143 → 74,235 | 10.12 → 2.07 | — |
| `big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y` | `1..365` → `15..365` | 5/6 → **6/6** | 145,977 → 127,436 | 4.19 → 1.71 | — |
| `big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y` | `1..365` → `15..365` | 5/6 → **6/6** | 378,449 → 298,346 | 3.73 → 2.44 | — |
| `big6_mrgi_11_ckd_to_hospitalized_aki_1y` | `1..365` → `30..365` | 0/6 → **6/6** | 1,636,209 → 1,312,345 | 7.06 → 2.15 | — |
| `big6_mrgi_12_ckd_to_ascvd_mace_3y` | `1..1095` → `30..1095` | 0/6 → **6/6** | 1,661,274 → 1,119,390 | 8.99 → 1.63 | — |
| `big6_np_aud_to_alcoholic_cirrhosis_3y` | `1..1095` → `30..1095` | 0/6 → **6/6** | 202,925 → 160,843 | 8.79 → 2.96 | — |
| `big6_np_bipolar_lithium_to_ckd_3y` | `1..1095` → `1..1095` | 6/6 → **6/6** | 29,469 → 17,407 | 1.84 → 1.56 | — |
| `big6_np_ich_to_late_seizure_2y` | `8..730` → `15..730` | 3/6 → **6/6** | 99,986 → 90,711 | 4.67 → 3.92 | — |
| `big6_np_ischemic_stroke_to_recurrent_stroke_1y` | `15..365` → `15..365` | 0/6 → **6/6** | 0 → 640,848 |  → 3.28 | — |
| `big6_np_mg_to_myasthenic_crisis_1y` | `1..365` → `15..365` | 4/6 → **6/6** | 7,824 → 6,558 | 4.29 → 2.34 | — |
| `big6_np_schizophrenia_to_relapse_hosp_1y` | `1..365` → `30..365` | 1/6 → **6/6** | 629,112 → 495,515 | 7.37 → 3.23 | — |
| `big6_np_stimulant_ud_to_overdose_1y` | `1..365` → `15..365` | 2/6 → **6/6** | 174,119 → 146,438 | 5.64 → 2.32 | — |
| `big6_onc_crc_resection_to_distant_met_3y` | `31..1095` → `31..1095` | 0/6 → **5/6** | 0 → 57,690 |  → 4.08 | OPTUM_EHR:REVIEW_FLAG |
| `big6_onc_glioma_to_vte_1y` | `1..365` → `1..365` | 1/6 → **6/6** | 1,298 → 38,187 | 2.64 → 2.77 | — |
| `big6_surg_ra_to_ild_3y` | `1..1095` → `1..1095` | 2/6 → **5/6** | 56,720 → 45,753 | 2.93 → 3.29 | OPTUM_EHR:REVIEW_FLAG |

---

## 4. Only 3 Non-`PASS_V3` Cells Remaining in Wave-1C (All `OPTUM_EHR`-Only `REVIEW_FLAG`)

- `big6_onc_crc_resection_to_distant_met_3y` (`OPTUM_EHR`): `pop = 59,817`, `ev = 8,415` (`14.07%`), `early_ratio = 5.19` (just over the `5.0x` threshold; `syAUC = 0.529`, `PASS_V3` on all 5 other DBs).
- `big6_surg_ra_to_ild_3y` (`OPTUM_EHR`): `pop = 871,310`, `ev = 8,716` (`1.00%`), `early_ratio = 5.83` (EHR problem-list capture of baseline ILD at RA workup; `syAUC = 0.545`, `PASS_V3` on all 5 other DBs).
- `big6_idrs_sepsis_survivor_readmit_1y` (`OPTUM_EHR`): `pop = 1,568,482`, `ev = 753,161` (`48.02%`), `early_ratio = 8.08` (EHR inpatient-visit splitting / immediate readmission; `syAUC = 0.518`, `PASS_V3` on all 5 other DBs).

All 3 are clean `5/6 PASS_V3` tasks with zero site/year confounding and strong event counts; no further cohort edits needed.

---

## 5. Complete 44-Task Final Big-Six Matrix

| Task ID | Wave | TAR | `PASS_V3` | Total Pop | Total Events | Med Rate (%) | Med ER | Med syAUC |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `big6_cv_af_no_hf_to_incident_hf_hosp_3y` | `wave1` | `30..1095` | **6/6** | 9,938,970 | 1,009,925 | 11.629 | 2.54 | 0.5701 |
| `big6_cv_cad_no_hf_to_incident_hf_hosp_3y` | `wave1` | `30..1095` | **6/6** | 29,292,884 | 1,720,152 | 7.013 | 2.33 | 0.5761 |
| `big6_cv_htn_to_ischemic_stroke_3y` | `wave1` | `30..1095` | **6/6** | 68,712,183 | 747,097 | 1.284 | 1.48 | 0.5821 |
| `big6_cv_post_stroke_no_af_to_incident_af_2y` | `wave1c` | `15..730` | **6/6** | 3,648,947 | 293,188 | 7.978 | 3.17 | 0.5496 |
| `big6_idrs_cap_outpt_hosp_30d` | `wave1` | `1..30` | **6/6** | 5,683,040 | 693,808 | 12.262 |  | 0.5721 |
| `big6_idrs_hiv_art_mace_5y` | `wave1c` | `30..1825` | **6/6** | 783,281 | 26,077 | 3.827 | 2.16 | 0.6022 |
| `big6_idrs_influenza_pneumonia_hosp_30d` | `wave1` | `1..30` | **6/6** | 31,951,047 | 97,324 | 0.316 |  | 0.5885 |
| `big6_idrs_peds_febrile_seizure_recur_2y` | `wave1` | `7..730` | **6/6** | 585,184 | 132,772 | 21.241 | 0.0 | 0.5452 |
| `big6_idrs_uti_outpt_hosp_30d` | `wave1` | `1..30` | **6/6** | 55,213,178 | 2,864,060 | 5.236 |  | 0.5282 |
| `big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y` | `wave1c` | `30..1095` | **6/6** | 32,392,404 | 74,235 | 0.263 | 2.07 | 0.5832 |
| `big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y` | `wave1c` | `15..365` | **6/6** | 32,848,355 | 127,436 | 0.429 | 1.71 | 0.5682 |
| `big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y` | `wave1c` | `15..365` | **6/6** | 10,471,487 | 298,346 | 2.862 | 2.44 | 0.5871 |
| `big6_mrgi_11_ckd_to_hospitalized_aki_1y` | `wave1c` | `30..365` | **6/6** | 20,672,318 | 1,312,345 | 7.574 | 2.15 | 0.5511 |
| `big6_mrgi_12_ckd_to_ascvd_mace_3y` | `wave1c` | `30..1095` | **6/6** | 18,602,473 | 1,119,390 | 7.395 | 1.63 | 0.5751 |
| `big6_mrgi_16_acute_pancreatitis_to_recurrent_ap_2y` | `wave1` | `30..730` | **6/6** | 1,482,922 | 184,525 | 12.114 | 0.36 | 0.5311 |
| `big6_np_aud_to_alcoholic_cirrhosis_3y` | `wave1c` | `30..1095` | **6/6** | 12,699,533 | 160,843 | 1.23 | 2.96 | 0.5776 |
| `big6_np_bipolar_lithium_to_ckd_3y` | `wave1c` | `1..1095` | **6/6** | 682,054 | 17,407 | 2.779 | 1.56 | 0.597 |
| `big6_np_epilepsy_asm_to_dre_2y` | `wave1` | `1..730` | **6/6** | 1,638,897 | 354,089 | 19.739 | 0.84 | 0.5552 |
| `big6_np_ich_to_late_seizure_2y` | `wave1c` | `15..730` | **6/6** | 1,264,512 | 90,711 | 6.893 | 3.92 | 0.5456 |
| `big6_np_ischemic_stroke_to_recurrent_stroke_1y` | `wave1c` | `15..365` | **6/6** | 5,035,142 | 640,848 | 11.57 | 3.28 | 0.5373 |
| `big6_np_mdd_antidepressant_to_trd_1y` | `wave1` | `1..365` | **6/6** | 18,751,606 | 1,272,489 | 6.625 | 1.52 | 0.5419 |
| `big6_np_mg_to_myasthenic_crisis_1y` | `wave1c` | `15..365` | **6/6** | 234,848 | 6,558 | 3.532 | 2.34 | 0.5688 |
| `big6_np_mh_outpatient_to_suicide_attempt_90d` | `wave1` | `1..90` | **6/6** | 116,540,065 | 104,648 | 0.067 | 2.77 | 0.5696 |
| `big6_np_ms_dmt_to_serious_infection_1y` | `wave1` | `1..365` | **6/6** | 285,821 | 8,879 | 4.088 | 0.97 | 0.5631 |
| `big6_np_psych_discharge_to_readmission_30d` | `wave1` | `1..30` | **6/6** | 37,882,245 | 7,583,835 | 18.931 |  | 0.5248 |
| `big6_np_schizophrenia_to_relapse_hosp_1y` | `wave1c` | `30..365` | **6/6** | 1,756,671 | 495,515 | 32.053 | 3.23 | 0.5352 |
| `big6_np_stimulant_ud_to_overdose_1y` | `wave1c` | `15..365` | **6/6** | 4,356,925 | 146,438 | 2.494 | 2.32 | 0.5776 |
| `big6_onc_glioma_to_vte_1y` | `wave1c` | `1..365` | **6/6** | 503,153 | 38,187 | 7.645 | 2.77 | 0.5389 |
| `big6_surg_abdom_surg_to_vte_30d` | `wave1` | `1..30` | **6/6** | 6,301,694 | 94,830 | 1.603 |  | 0.5433 |
| `big6_surg_asbo_to_recurrent_sbo_2y` | `wave1` | `30..730` | **6/6** | 2,838,311 | 355,157 | 12.366 | 2.92 | 0.5385 |
| `big6_surg_cabg_to_poaf_30d` | `wave1` | `1..30` | **6/6** | 325,391 | 25,266 | 7.386 |  | 0.5821 |
| `big6_surg_htn_adults_to_injurious_fall_1y` | `wave1` | `1..365` | **6/6** | 71,369,813 | 918,689 | 1.332 | 2.3 | 0.5943 |
| `big6_surg_mncs_to_resp_failure_30d` | `wave1` | `1..30` | **6/6** | 5,942,454 | 72,579 | 1.452 |  | 0.5485 |
| `big6_surg_psa_to_mace_3y` | `wave1` | `1..1095` | **6/6** | 937,302 | 20,669 | 2.915 | 1.98 | 0.5913 |
| `big6_surg_ra_bdmard_to_serious_inf_1y` | `wave1` | `1..365` | **6/6** | 700,240 | 30,104 | 6.213 | 0.82 | 0.5519 |
| `big6_surg_sentinel_fx_to_imminent_mof_2y` | `wave1` | `90..730` | **6/6** | 39,167,437 | 5,609,190 | 14.71 | 0.42 | 0.5467 |
| `big6_idrs_postpartum_vte_42d` | `wave1` | `1..42` | **5/6** | 13,864,847 | 32,947 | 0.229 | 2.23 | 0.556 |
| `big6_idrs_sepsis_survivor_readmit_1y` | `wave1c` | `7..365` | **5/6** | 9,436,123 | 4,110,240 | 44.971 | 4.01 | 0.5452 |
| `big6_onc_crc_resection_to_distant_met_3y` | `wave1c` | `31..1095` | **5/6** | 410,270 | 57,690 | 14.069 | 4.08 | 0.5433 |
| `big6_surg_ra_to_ild_3y` | `wave1c` | `1..1095` | **5/6** | 3,220,821 | 45,753 | 1.423 | 3.29 | 0.5551 |
| `big6_surg_cea_to_stroke_30d` | `wave1` | `1..30` | **4/6** | 193,732 | 3,828 | 1.762 |  | 0.5578 |
| `big6_mrgi_14_incident_hemodialysis_to_mortality_1y` | `wave1` | `1..365` | **3/6** | 2,988,775 | 231,344 | 8.705 | 1.6 | 0.5688 |
| `big6_mrgi_17_acute_pancreatitis_to_mortality_30d` | `wave1` | `0..30` | **3/6** | 2,055,115 | 16,146 | 0.701 |  | 0.6224 |
| `big6_surg_cardiac_to_mortality_30d` | `wave1` | `1..30` | **3/6** | 485,550 | 2,290 | 0.441 |  | 0.5558 |
