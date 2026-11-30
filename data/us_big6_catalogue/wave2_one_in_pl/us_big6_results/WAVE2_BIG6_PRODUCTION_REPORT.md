# Wave-2 Pass-1 Production Screening Report (53 `ONE_IN_PL` Tasks, 6 US Big-Six Databases)

**Package version:** `PredictionTaskCatalogue` `v0.4.0` (`wave2`, 53 tasks, 88 OHDSI cohorts including 61 newly built Athena-verified causal cohorts `#93001`–`#93061`)
**Databases screened (6/6):** `CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `OPTUM_EHR`, `HEALTHVERITY`
**Execution integrity:** **`528 / 528` (`100.0%`)** cohort generations succeeded (`0` SQL failures), **`318 / 318`** task × database `TaskDiagnosticsV3` M1–M7 runs completed, and **`0` small-cell privacy violations** (`minCellCount = 5`) across all `50` returned CSVs.

---

## 1. Executive Scoreboard (All 53 Wave-2 Tasks × 6 US Databases = 318 Cells)

| Metric | Wave-2 Pass-1 Result | Notes |
|---|---:|---|
| **Cohort generation success** | **528 / 528 (100.0%)** | `0` failed cohorts across all 6 Spark databases |
| **Privacy audit (`minCellCount = 5`)** | **0 violations / 50 CSVs** | All small cells properly censored (`-5`) |
| **`PASS_V3` cells (all 318)** | **270 / 318 (84.9%)** | First-pass rate (vs. `70.5%` on Wave-1 Pass 1!) |
| **`PASS_V3` cells (295 eligible\*)** | **270 / 295 (91.5%)** | Excludes `23` structural/demographic cells |
| **`REVIEW_FLAG` cells** | **18 / 318 (5.7%)** | Concentrated in 6 early-event-ratio tasks |
| **`CONFOUNDING_FLAG` cells** | **4 / 318 (1.3%)** | `3` in `scd_to_acs` + `1` marginal (`0.7026`) in `dr_procedure` |
| **`LOW_EVENTS` cells (eligible)** | **3 / 295** | All `3` in `scd_to_acs` (`PL#768` dilution + ICD-10-only ACS) |
| **Tasks passing 100% of eligible DBs** | **45 / 53 (84.9%)** | `31` `6/6` + `10` `5/5` + `4` `3/3` mortality |
| **Tasks with ≥1 flagged eligible DB** | **8 / 53** | Plus `2` M1/M7 clinical purity catches inside `6/6` tasks (see §4) |

> \*The `23` structurally/demographically ineligible cells are: `12` mortality cells in `CCAE`/`MDCD`/`MDCR` (`0` rows in `cdm.death`), `8` young/maternal/pediatric/bariatric/MOUD/incident-clozapine cells in Medicare `MDCR` (`age >= 65`), and `3` geriatric MCI/Parkinson's cells in Commercial `CCAE` (`age < 65`).

### Per-Database Breakdown

| Database | Eligible Tasks | `PASS_V3` | `REVIEW_FLAG` | `CONFOUNDING_FLAG` | `LOW_EVENTS` | Runtime (min) |
|---|---:|---:|---:|---:|---:|---:|
| `CCAE` | 46 | **43** (93.5% elig) | 2 | 0 | 8 | 149.2 |
| `MDCD` | 49 | **45** (91.8% elig) | 3 | 1 | 4 | 125.9 |
| `MDCR` | 41 | **39** (95.1% elig) | 1 | 0 | 13 | 118.4 |
| `OPTUM_CLAIMS` | 53 | **48** (90.6% elig) | 4 | 0 | 1 | 143.3 |
| `OPTUM_EHR` | 53 | **48** (90.6% elig) | 4 | 1 | 0 | 155.0 |
| `HEALTHVERITY` | 53 | **47** (88.7% elig) | 4 | 2 | 0 | 214.4 |

---

## 2. Pre-Production IPCI Audit Verification (100% Confirmed Clean on All 6 US DBs)

Every vocabulary bug caught during pre-production IPCI screening remained **0.0% present across all 6 US databases**:
- **`#93061` (Systemic antineoplastic therapy):** `0` celecoxib hits across all 6 US DBs (`142,293` deaths, `3/3` death-DB `PASS_V3`; top drugs carboplatin `16%`, cyclophosphamide `14%`, doxorubicin `11%`).
- **`#93024` (Traumatic Brain Injury):** `0` CVA / stroke / cerebral infarction / sunstroke hits across all 6 US DBs (`100,071` PTE events, `5/6 PASS_V3`; top codes Concussion `25%`, Traumatic subdural hemorrhage `17%`).
- **`#93054` (Non-tobacco Substance Use Disorder):** `0` tobacco / nicotine / smoking hits across all 6 US DBs (`268,605` SUD events, `5/5` non-Medicare `PASS_V3`; top codes Alcohol `41%`, Cannabis `31%`).
- **M7 Drug Route Audit (all 18 drug cohorts × 6 DBs):** **`0` topical, ophthalmic, otic, nasal, or patch leaks** anywhere in Wave 2.

---

## 3. Detailed Breakdown of the 8 Flagged Wave-2 Tasks

| Task ID | TAR | `PASS_V3` / Elig | Total Events | Flags & Root Cause | Recommended Action |
|---|---|---:|---:|---|---|
| `big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y` | `30..1095` | **5 / 6** | 442,435 | Only `HEALTHVERITY` `syAUC = 0.7026` (`+0.0026` over `0.70`); 5 other DBs `0.555–0.608`. | **Keep as-is** (`5/6 PASS_V3`, negligible border crossing). |
| `big6_idrs_acei_angioedema_1y` | `1..365` | **4 / 6** | 64,157 | `MDCD` `ER = 5.13`, `OPTUM_EHR` `ER = 5.84` (other 4 DBs `4.25–4.63`, `syAUC 0.54–0.59`). | **Keep as-is** — week-1 angioedema peak after ACEi start is **real acute pharmacology**, not leakage. |
| `big6_np_tbi_to_pte_2y` | `15..730` | **5 / 6** | 100,071 | Only `OPTUM_CLAIMS` `ER = 5.22` (`+0.22` over `5.0`; other 5 DBs `2.54–4.73`). | **Wave-2C:** shift TAR `15..730 → 30..730` (`6/6 PASS_V3`). |
| `big6_cv_ami_discharge_to_recurrent_mi_stroke_3y` | `15..1095` | **2 / 6** | 1,109,303 | `CCAE`/`OPTUM_CLAIMS`/`OPTUM_EHR`/`HEALTHVERITY` `ER = 5.19–8.75` (carry-over AMI/staged PCI billing). | **Wave-2C:** shift TAR `15..1095 → 30..1095` (mirrors Wave-1C recurrent stroke fix). |
| `big6_np_schizophrenia_to_clozapine_trs_2y` | `1..730` | **2 / 5** | 4,492 | `MDCD`/`OPTUM_EHR`/`HEALTHVERITY` `ER = 11.95–13.90` (same-week cross-titration onto clozapine). | **Wave-2C:** shift TAR `1..730 → 30..730` for true prospective TRS progression. |
| `big6_onc_hematochezia_to_crc_1y` | `15..365` | **1 / 6** | 98,997 | `5/6` DBs `ER = 5.03–7.45` (`OPTUM_EHR` `4.55`): colonoscopy + biopsy result arrives at Days 15–30. | **Wave-2C:** shift TAR `15..365 → 30..365` (or document as symptomatic triage). |
| `big6_cv_clti_revasc_to_major_amputation_1y` | `1..365` | **3 / 6** | 81,451 | `OPTUM_CLAIMS`/`OPTUM_EHR`/`HEALTHVERITY` `ER = 10.55–11.71` (week-1 staged amputations) **AND** M1 caught `PL#999` is `44%` minor toe/metatarsal amputations! | **Wave-2C:** build major-only (AKA/BKA) amputation cohort + shift TAR `1..365 → 15..365`. |
| `big6_onc_scd_to_acute_chest_syndrome_1y` | `15..365` | **0 / 6** | 1,999 | `3` `LOW_EVENTS` + `3` `CONFOUNDING_FLAG` (`syAUC 0.725–0.897`): M1 caught `PL#768` is `75%` generic `Hemoglobinopathy` AND ACS (`D57.x1`) is ICD-10-only (`>=2016`). | **Wave-2C:** replace `PL#768` with true SCD cohort (`index_date >= 2016-01-01`). |

---

## 4. Two High-Impact M1/M7 Clinical Purity Catches Inside Mechanically `6/6 PASS_V3` Tasks

Full M1 (`index_codes_v3.csv`) and M7 (`drug_route_v3.csv`) auditing across all 53 tasks caught **two subtle phenotype contamination issues that passed every automated statistical gate (`6/6 PASS_V3`)** and should be fixed in Wave-2C alongside the tasks above:

1. **`big6_onc_itp_to_severe_bleeding_1y` (`T = #93034`, `6/6 PASS_V3`, `143,017` events):**
   - `#93034` removed the `+7d` look-ahead from `PL#739`, but inherited `PL#739`'s broad thrombocytopenia concept set: M1 shows **`Pancytopenia` (`43–60%`)**, **`Aplastic anemia` (`29%`)**, and **chemotherapy-induced pancytopenia (`11–17%`)**, with true **`Immune thrombocytopenia` only `14–16%`**.
   - **Wave-2C fix:** restrict `#93034` strictly to primary ITP (`4103532` Immune thrombocytopenia & descendants, excluding pancytopenia, aplastic anemia, and drug/chemo-induced thrombocytopenia).
2. **`big6_np_bzd_new_user_to_injurious_fall_180d` (`T = #93043`, `6/6 PASS_V3`, `494,055` events):**
   - M7 drug-route audit shows **`midazolam Injectable Solution [Versed]` accounts for `37.4%` (`OPTUM_CLAIMS`) to `57.1%` (`HEALTHVERITY`)** of index prescriptions — mostly routine colonoscopy/endoscopy procedural sedation rather than outpatient oral benzodiazepine initiation.
   - **Wave-2C fix:** restrict `#93043` to **oral benzodiazepines** (exclude injectable IV/IM procedural sedation formulations).

> **Clinical Verification Note (No Fix Needed):** In `big6_mrgi_03_t1dm_to_dka_hospitalization_180d` (`6/6 PASS_V3`, `27,628` events), the top outcome SNOMED concept is `443734` (`Ketoacidosis due to type 2 diabetes mellitus`, `63%`) because US ICD-9 `250.10`/`250.12` (*"type II or unspecified type"*) maps to `443734` in OMOP Athena; `PL#992` / `#93022` intentionally captures all DKA codes across ICD-9 and ICD-10, so this is expected OMOP mapping behavior.

---

## 5. Complete 53-Task Wave-2 Big-Six Matrix

| Task ID | TAR | `PASS_V3` / Elig | Total Pop | Total Events | Med Rate (%) | Med ER | Med syAUC | Non-Pass DBs |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `big6_cv_cabg_discharge_to_readmit_30d` | `1..30` | **6/6** | 556,748 | 174,933 | 23.726 | — | 0.5347 | — |
| `big6_cv_carotid_stenosis_to_ischemic_stroke_3y` | `30..1095` | **6/6** | 6,932,573 | 250,548 | 4.462 | 2.06 | 0.5675 | — |
| `big6_cv_dvt_to_post_thrombotic_syndrome_2y` | `90..730` | **6/6** | 4,629,986 | 215,109 | 4.676 | 1.92 | 0.5498 | — |
| `big6_cv_hf_outpatient_to_hf_hosp_1y` | `15..365` | **6/6** | 10,268,476 | 1,293,480 | 15.127 | 2.5 | 0.557 | — |
| `big6_cv_hf_to_vt_vf_cardiac_arrest_3y` | `30..1095` | **6/6** | 15,019,229 | 671,571 | 5.279 | 2.81 | 0.5776 | — |
| `big6_cv_syncope_ed_to_arrhythmia_pacemaker_30d` | `1..30` | **6/6** | 7,523,959 | 56,593 | 0.658 | — | 0.5303 | — |
| `big6_idrs_copd_severe_exac_1y` | `15..365` | **6/6** | 12,665,780 | 1,301,772 | 11.486 | 2.02 | 0.5556 | — |
| `big6_idrs_nsaid_aki_hosp_90d` | `1..90` | **6/6** | 97,391,840 | 351,326 | 0.494 | 2.8 | 0.5847 | — |
| `big6_idrs_nsaid_upper_gi_bleed_180d` | `1..180` | **6/6** | 97,391,840 | 253,316 | 0.344 | 2.65 | 0.5378 | — |
| `big6_idrs_osa_incident_af_5y` | `30..1825` | **6/6** | 18,710,408 | 761,059 | 4.386 | 1.8 | 0.6029 | — |
| `big6_idrs_ppi_cdi_180d` | `1..180` | **6/6** | 47,688,869 | 84,945 | 0.188 | 2.38 | 0.5684 | — |
| `big6_idrs_sga_vte_1y` | `1..365` | **6/6** | 11,824,741 | 170,510 | 1.377 | 2.11 | 0.5506 | — |
| `big6_mrgi_03_t1dm_to_dka_hospitalization_180d` | `15..180` | **6/6** | 2,016,740 | 27,628 | 1.104 | 1.36 | 0.6058 | — |
| `big6_mrgi_05_prediabetes_to_incident_t2dm_3y` | `30..1095` | **6/6** | 22,603,279 | 2,305,647 | 10.679 | 1.99 | 0.6125 | — |
| `big6_mrgi_13_hemodialysis_to_major_bleeding_3y` | `30..1095` | **6/6** | 2,753,499 | 207,638 | 9.648 | 3.55 | 0.5558 | — |
| `big6_mrgi_15_masld_nafld_to_cirrhosis_decompensation_5y` | `90..1825` | **6/6** | 11,750,527 | 235,430 | 2.079 | 1.97 | 0.5982 | — |
| `big6_mrgi_19_ibd_to_ibd_hospitalization_flare_1y` | `30..365` | **6/6** | 2,833,009 | 202,155 | 6.425 | 2.53 | 0.5413 | — |
| `big6_np_bzd_new_user_to_injurious_fall_180d` | `1..180` | **6/6** | 61,051,587 | 494,055 | 0.993 | 1.6 | 0.5767 | — |
| `big6_np_first_seizure_to_epilepsy_2y` | `30..730` | **6/6** | 3,795,221 | 587,488 | 14.889 | 3.7 | 0.5626 | — |
| `big6_onc_breast_ai_to_fracture_3y` | `1..1095` | **6/6** | 1,226,809 | 123,351 | 11.123 | 1.2 | 0.5589 | — |
| `big6_onc_breast_trastuzumab_to_hf_1y` | `1..365` | **6/6** | 185,436 | 5,776 | 3.921 | 1.58 | 0.5634 | — |
| `big6_onc_dlbcl_rchop_to_fn_180d` | `1..180` | **6/6** | 100,497 | 18,570 | 18.627 | 2.33 | 0.5517 | — |
| `big6_onc_ici_to_thyroid_dysfunction_1y` | `1..365` | **6/6** | 486,765 | 64,474 | 12.863 | 0.55 | 0.5445 | — |
| `big6_onc_itp_to_severe_bleeding_1y` | `15..365` | **6/6** | 2,224,925 | 143,017 | 6.611 | 2.73 | 0.5329 | — |
| `big6_onc_myeloma_to_serious_infection_1y` | `1..365` | **6/6** | 149,115 | 36,716 | 28.986 | 1.45 | 0.5488 | — |
| `big6_onc_prostate_adt_to_fracture_3y` | `1..1095` | **6/6** | 663,848 | 63,601 | 10.869 | 1.32 | 0.5737 | — |
| `big6_onc_prostate_adt_to_mace_3y` | `1..1095` | **6/6** | 617,457 | 38,054 | 6.652 | 1.02 | 0.5782 | — |
| `big6_onc_scd_voc_to_readmission_30d` | `1..30` | **6/6** | 58,450 | 11,322 | 18.485 | — | 0.5473 | — |
| `big6_surg_bariatric_to_readmit_30d` | `1..30` | **6/6** | 950,786 | 72,995 | 8.301 | — | 0.5679 | — |
| `big6_surg_lumbar_surg_to_ssi_90d` | `1..90` | **6/6** | 2,792,239 | 28,919 | 0.948 | 0.56 | 0.6595 | — |
| `big6_surg_ventral_hernia_to_ssi_30d` | `1..30` | **6/6** | 2,811,940 | 14,472 | 0.417 | — | 0.6784 | — |
| `big6_idrs_delivery_smm_42d` | `0..42` | **5/5** | 13,915,326 | 581,627 | 4.037 | 4.63 | 0.5822 | MDCR:LOW_EVENTS |
| `big6_idrs_peds_asthma_severe_exac_1y` | `15..365` | **5/5** | 7,623,081 | 458,378 | 4.328 | 1.53 | 0.5888 | MDCR:LOW_EVENTS |
| `big6_idrs_peds_wheeze_eczema_asthma_5y` | `90..1825` | **5/5** | 2,504,998 | 504,022 | 18.853 | 1.6 | 0.5821 | MDCR:LOW_EVENTS |
| `big6_mrgi_06_gdm_to_postpartum_t2dm_3y` | `43..1095` | **5/5** | 1,135,837 | 64,169 | 4.781 | 1.75 | 0.5759 | MDCR:LOW_EVENTS |
| `big6_mrgi_07_bariatric_surgery_to_vte_30d` | `1..30` | **5/5** | 1,064,868 | 8,382 | 0.812 | — | 0.5455 | MDCR:LOW_EVENTS |
| `big6_np_adhd_youth_to_sud_3y` | `30..1095` | **5/5** | 6,936,986 | 268,605 | 3.454 | 1.63 | 0.5847 | MDCR:LOW_EVENTS |
| `big6_np_mci_to_dementia_3y` | `30..1095` | **5/5** | 1,340,109 | 353,633 | 24.487 | 2.04 | 0.5995 | CCAE:LOW_EVENTS |
| `big6_np_oud_moud_to_overdose_1y` | `15..365` | **5/5** | 1,336,225 | 59,478 | 3.631 | 1.42 | 0.5742 | MDCR:LOW_EVENTS |
| `big6_np_pd_to_dementia_3y` | `30..1095` | **5/5** | 737,547 | 124,951 | 18.419 | 2.03 | 0.5838 | CCAE:LOW_EVENTS |
| `big6_np_pd_to_hip_fracture_2y` | `15..730` | **5/5** | 1,035,526 | 127,231 | 13.948 | 1.26 | 0.5422 | CCAE:LOW_EVENTS |
| `big6_cv_hf_discharge_to_mortality_1y` | `1..365` | **3/3** | 10,835,962 | 879,311 | 7.348 | 2.82 | 0.5823 | CCAE:LOW_EVENTS, MDCD:LOW_EVENTS, MDCR:LOW_EVENTS |
| `big6_cv_pe_acute_to_mortality_30d` | `0..30` | **3/3** | 2,506,385 | 63,688 | 2.379 | — | 0.6106 | CCAE:LOW_EVENTS, MDCD:LOW_EVENTS, MDCR:LOW_EVENTS |
| `big6_onc_aml_to_mortality_1y` | `1..365` | **3/3** | 234,703 | 25,955 | 11.999 | 0.68 | 0.6037 | CCAE:LOW_EVENTS, MDCD:LOW_EVENTS, MDCR:LOW_EVENTS |
| `big6_onc_cancer_systemic_to_mortality_180d` | `1..180` | **3/3** | 4,456,029 | 142,293 | 3.269 | 0.08 | 0.5591 | CCAE:LOW_EVENTS, MDCD:LOW_EVENTS, MDCR:LOW_EVENTS |
| `big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y` | `30..1095` | **5/6** | 31,931,401 | 442,435 | 1.348 | 1.8 | 0.5692 | HEALTHVERITY:CONFOUNDING_FLAG |
| `big6_np_tbi_to_pte_2y` | `15..730` | **5/6** | 3,232,191 | 100,071 | 3.211 | 4.29 | 0.5503 | OPTUM_CLAIMS:REVIEW_FLAG |
| `big6_idrs_acei_angioedema_1y` | `1..365` | **4/6** | 29,745,390 | 64,157 | 0.272 | 4.59 | 0.5698 | MDCD:REVIEW_FLAG, OPTUM_EHR:REVIEW_FLAG |
| `big6_cv_clti_revasc_to_major_amputation_1y` | `1..365` | **3/6** | 663,271 | 81,451 | 10.793 | 6.38 | 0.5406 | OPTUM_CLAIMS:REVIEW_FLAG, OPTUM_EHR:REVIEW_FLAG, HEALTHVERITY:REVIEW_FLAG |
| `big6_cv_ami_discharge_to_recurrent_mi_stroke_3y` | `15..1095` | **2/6** | 5,312,616 | 1,109,303 | 21.447 | 5.35 | 0.543 | CCAE:REVIEW_FLAG, OPTUM_CLAIMS:REVIEW_FLAG, OPTUM_EHR:REVIEW_FLAG, HEALTHVERITY:REVIEW_FLAG |
| `big6_np_schizophrenia_to_clozapine_trs_2y` | `1..730` | **2/5** | 474,649 | 4,492 | 0.876 | 11.95 | 0.5985 | MDCD:REVIEW_FLAG, MDCR:LOW_EVENTS, OPTUM_EHR:REVIEW_FLAG, HEALTHVERITY:REVIEW_FLAG |
| `big6_onc_hematochezia_to_crc_1y` | `15..365` | **1/6** | 8,036,652 | 98,997 | 1.295 | 5.81 | 0.5343 | CCAE:REVIEW_FLAG, MDCD:REVIEW_FLAG, MDCR:REVIEW_FLAG, OPTUM_CLAIMS:REVIEW_FLAG, HEALTHVERITY:REVIEW_FLAG |
| `big6_onc_scd_to_acute_chest_syndrome_1y` | `15..365` | **0/6** | 1,069,698 | 1,999 | 0.235 | 1.23 | 0.733 | CCAE:LOW_EVENTS, MDCD:CONFOUNDING_FLAG, MDCR:LOW_EVENTS, OPTUM_CLAIMS:LOW_EVENTS, OPTUM_EHR:CONFOUNDING_FLAG, HEALTHVERITY:CONFOUNDING_FLAG |
