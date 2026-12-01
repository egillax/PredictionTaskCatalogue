---
hide:
  - toc
---

# Claims & Hospital EHR (97 Tasks)

Longitudinal tasks spanning 6 clinical domains (Cardiovascular, Metabolic/Renal/GI, Oncology/Hematology, Neurology/Psychiatry, ID/Respiratory/OB/Peds, and Surgery/Ortho/MSK) for US commercial, Medicaid, and Medicare claims (`CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `HEALTHVERITY`; 97 tasks) and integrated hospital EHRs (`OPTUM_EHR`; 96 tasks). See the [Validated Databases Reference](index.md#validated-databases) for population scope and `death`-table availability.

- **Wave 1 (44 tasks, 69 cohorts):** 44/44 verified across 6 US databases, with 249/254 (98.0%) eligible database-task cells [`PASS_V3`](../methodology.md#verdict), 0/264 confounding flags, and 40/44 passing 100% of eligible databases.
- **Wave 2 (53 tasks, 89 cohorts):** Screened across all 6 US databases (528/528 cohort generations succeeded, 0 SQL failures), with 45/53 (84.9%) passing 100% of eligible databases on initial screening (270/295 = 91.5% eligible cells [`PASS_V3`](../methodology.md#verdict)) and 8 refined tasks queued for `wave2c` confirmation.

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    all_claims  = ptc.get_tasks("claims")               # 97 tasks (Wave 1 + Wave 2)
    w1_verified = ptc.get_tasks(wave="wave1")          # 44 tasks verified across 6 US DBs
    ccae_ready  = ptc.get_tasks("claims", validated_on="CCAE")
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    w1 <- getCatalogueTasks(wave = "wave1")
    w2 <- getCatalogueTasks(wave = "wave2")
    cohorts <- getCatalogueCohorts(wave = "wave1", onlyTasks = "big6_mrgi_11_ckd_to_hospitalized_aki_1y")
    ```

## Recommended Starting Tasks

<div class="ptc-pop-table-wrap" markdown>

| Task ID | Domain | TAR (d) | US DBs `PASS_V3` | Total Events | Med Rate (%) | Med syAUC |
|---|---|---:|---:|---:|---:|---:|
| [`big6_mrgi_11_ckd_to_hospitalized_aki_1y`](../explorer.md?setting=claims&task=big6_mrgi_11_ckd_to_hospitalized_aki_1y) | `metabolic_renal_gi` | `30..365` | **6/6** | 1,312,345 | 7.57 | 0.551 |
| [`big6_np_ischemic_stroke_to_recurrent_stroke_1y`](../explorer.md?setting=claims&task=big6_np_ischemic_stroke_to_recurrent_stroke_1y) | `neuro_psych` | `15..365` | **6/6** | 640,848 | 11.57 | 0.537 |
| [`big6_cv_af_no_hf_to_incident_hf_hosp_3y`](../explorer.md?setting=claims&task=big6_cv_af_no_hf_to_incident_hf_hosp_3y) | `cardiovascular` | `30..1095` | **6/6** | 1,009,925 | 11.63 | 0.570 |
| [`big6_onc_glioma_to_vte_1y`](../explorer.md?setting=claims&task=big6_onc_glioma_to_vte_1y) | `oncology_hematology` | `1..365` | **6/6** | 38,187 | 7.64 | 0.539 |
| [`big6_np_bipolar_lithium_to_ckd_3y`](../explorer.md?setting=claims&task=big6_np_bipolar_lithium_to_ckd_3y) | `neuro_psych` | `1..1095` | **6/6** | 17,407 | 2.78 | 0.597 |

</div>

Every Wave 1 task passes the [Site+Year AUC](../methodology.md#m5) check (0/6 confounding flags; `syAUC < 0.70`), ruling out ICD-9 to ICD-10 era artifacts and site-capture shortcuts.

## Wave 1: 6-Database Validated Tasks (44/44 Ready)

[Filter all 97 Claims & EHR tasks in Task Explorer →](../explorer.md?setting=claims)

*Columns: **PASS_V3 / Elig** = passing US databases out of eligible databases (mortality tasks evaluate on the 3 databases with populated `death` tables; postpartum VTE evaluates on the 5 non-Medicare databases; see [Database Key](index.md#validated-databases)); **Med ER** = median first-7-day TAR early-event ratio (for `risk_window_end >= 31d`); **Med syAUC** = median Site + Year CV AUROC.*

<div class="ptc-pop-table-wrap" markdown>

| Task ID | Domain | Cohorts | TAR (d) | `PASS_V3` / Elig | Total Events | Med Rate (%) | Med ER | Med syAUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [`big6_cv_af_no_hf_to_incident_hf_hosp_3y`](../explorer.md?setting=claims&task=big6_cv_af_no_hf_to_incident_hf_hosp_3y) | `cardiovascular` | `96405→938` | `30..1095` | **6/6** | 1,009,925 | 11.63 | 2.54 | 0.570 |
| [`big6_cv_cad_no_hf_to_incident_hf_hosp_3y`](../explorer.md?setting=claims&task=big6_cv_cad_no_hf_to_incident_hf_hosp_3y) | `cardiovascular` | `96031→938` | `30..1095` | **6/6** | 1,720,152 | 7.01 | 2.33 | 0.576 |
| [`big6_cv_htn_to_ischemic_stroke_3y`](../explorer.md?setting=claims&task=big6_cv_htn_to_ischemic_stroke_3y) | `cardiovascular` | `96770→75` | `30..1095` | **6/6** | 747,097 | 1.28 | 1.48 | 0.582 |
| [`big6_cv_post_stroke_no_af_to_incident_af_2y`](../explorer.md?setting=claims&task=big6_cv_post_stroke_no_af_to_incident_af_2y) | `cardiovascular` | `91075→405` | `15..730` | **6/6** | 293,188 | 7.98 | 3.17 | 0.550 |
| [`big6_idrs_cap_outpt_hosp_30d`](../explorer.md?setting=claims&task=big6_idrs_cap_outpt_hosp_30d) | `infectious_respiratory_ob` | `92261→23` | `1..30` | **6/6** | 693,808 | 12.26 | — | 0.572 |
| [`big6_idrs_hiv_art_mace_5y`](../explorer.md?setting=claims&task=big6_idrs_hiv_art_mace_5y) | `infectious_respiratory_ob` | `91036→965` | `30..1825` | **6/6** | 26,077 | 3.83 | 2.16 | 0.602 |
| [`big6_idrs_influenza_pneumonia_hosp_30d`](../explorer.md?setting=claims&task=big6_idrs_influenza_pneumonia_hosp_30d) | `infectious_respiratory_ob` | `91072→92262` | `1..30` | **6/6** | 97,324 | 0.32 | — | 0.589 |
| [`big6_idrs_peds_febrile_seizure_recur_2y`](../explorer.md?setting=claims&task=big6_idrs_peds_febrile_seizure_recur_2y) | `infectious_respiratory_ob` | `96054→91054` | `7..730` | **6/6** | 132,772 | 21.24 | 0.00 | 0.545 |
| [`big6_idrs_uti_outpt_hosp_30d`](../explorer.md?setting=claims&task=big6_idrs_uti_outpt_hosp_30d) | `infectious_respiratory_ob` | `92301→23` | `1..30` | **6/6** | 2,864,060 | 5.24 | — | 0.528 |
| [`big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y`](../explorer.md?setting=claims&task=big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y) | `metabolic_renal_gi` | `96957→999` | `30..1095` | **6/6** | 74,235 | 0.26 | 2.07 | 0.583 |
| [`big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y`](../explorer.md?setting=claims&task=big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y) | `metabolic_renal_gi` | `96957→91996` | `15..365` | **6/6** | 127,436 | 0.43 | 1.71 | 0.568 |
| [`big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y`](../explorer.md?setting=claims&task=big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y) | `metabolic_renal_gi` | `91362→91930` | `15..365` | **6/6** | 298,346 | 2.86 | 2.44 | 0.587 |
| [`big6_mrgi_11_ckd_to_hospitalized_aki_1y`](../explorer.md?setting=claims&task=big6_mrgi_11_ckd_to_hospitalized_aki_1y) | `metabolic_renal_gi` | `96924→91267` | `30..365` | **6/6** | 1,312,345 | 7.57 | 2.15 | 0.551 |
| [`big6_mrgi_12_ckd_to_ascvd_mace_3y`](../explorer.md?setting=claims&task=big6_mrgi_12_ckd_to_ascvd_mace_3y) | `metabolic_renal_gi` | `96924→965` | `30..1095` | **6/6** | 1,119,390 | 7.39 | 1.63 | 0.575 |
| [`big6_mrgi_16_acute_pancreatitis_to_recurrent_ap_2y`](../explorer.md?setting=claims&task=big6_mrgi_16_acute_pancreatitis_to_recurrent_ap_2y) | `metabolic_renal_gi` | `91730→986` | `30..730` | **6/6** | 184,525 | 12.11 | 0.36 | 0.531 |
| [`big6_np_aud_to_alcoholic_cirrhosis_3y`](../explorer.md?setting=claims&task=big6_np_aud_to_alcoholic_cirrhosis_3y) | `neuro_psych` | `96333→1334` | `30..1095` | **6/6** | 160,843 | 1.23 | 2.96 | 0.578 |
| [`big6_np_bipolar_lithium_to_ckd_3y`](../explorer.md?setting=claims&task=big6_np_bipolar_lithium_to_ckd_3y) | `neuro_psych` | `91576→91924` | `1..1095` | **6/6** | 17,407 | 2.78 | 1.56 | 0.597 |
| [`big6_np_epilepsy_asm_to_dre_2y`](../explorer.md?setting=claims&task=big6_np_epilepsy_asm_to_dre_2y) | `neuro_psych` | `92007→91254` | `1..730` | **6/6** | 354,089 | 19.74 | 0.84 | 0.555 |
| [`big6_np_ich_to_late_seizure_2y`](../explorer.md?setting=claims&task=big6_np_ich_to_late_seizure_2y) | `neuro_psych` | `96074→1007` | `15..730` | **6/6** | 90,711 | 6.89 | 3.92 | 0.546 |
| [`big6_np_ischemic_stroke_to_recurrent_stroke_1y`](../explorer.md?setting=claims&task=big6_np_ischemic_stroke_to_recurrent_stroke_1y) | `neuro_psych` | `91075→92249` | `15..365` | **6/6** | 640,848 | 11.57 | 3.28 | 0.537 |
| [`big6_np_mdd_antidepressant_to_trd_1y`](../explorer.md?setting=claims&task=big6_np_mdd_antidepressant_to_trd_1y) | `neuro_psych` | `92020→1009` | `1..365` | **6/6** | 1,272,489 | 6.62 | 1.52 | 0.542 |
| [`big6_np_mg_to_myasthenic_crisis_1y`](../explorer.md?setting=claims&task=big6_np_mg_to_myasthenic_crisis_1y) | `neuro_psych` | `92021→403` | `15..365` | **6/6** | 6,558 | 3.53 | 2.34 | 0.569 |
| [`big6_np_mh_outpatient_to_suicide_attempt_90d`](../explorer.md?setting=claims&task=big6_np_mh_outpatient_to_suicide_attempt_90d) | `neuro_psych` | `91350→91123` | `1..90` | **6/6** | 104,648 | 0.07 | 2.77 | 0.570 |
| [`big6_np_ms_dmt_to_serious_infection_1y`](../explorer.md?setting=claims&task=big6_np_ms_dmt_to_serious_infection_1y) | `neuro_psych` | `92026→1074` | `1..365` | **6/6** | 8,879 | 4.09 | 0.97 | 0.563 |
| [`big6_np_psych_discharge_to_readmission_30d`](../explorer.md?setting=claims&task=big6_np_psych_discharge_to_readmission_30d) | `neuro_psych` | `91351→23` | `1..30` | **6/6** | 7,583,835 | 18.93 | — | 0.525 |
| [`big6_np_schizophrenia_to_relapse_hosp_1y`](../explorer.md?setting=claims&task=big6_np_schizophrenia_to_relapse_hosp_1y) | `neuro_psych` | `96571→23` | `30..365` | **6/6** | 495,515 | 32.05 | 3.23 | 0.535 |
| [`big6_np_stimulant_ud_to_overdose_1y`](../explorer.md?setting=claims&task=big6_np_stimulant_ud_to_overdose_1y) | `neuro_psych` | `96367→92330` | `15..365` | **6/6** | 146,438 | 2.49 | 2.32 | 0.578 |
| [`big6_onc_glioma_to_vte_1y`](../explorer.md?setting=claims&task=big6_onc_glioma_to_vte_1y) | `oncology_hematology` | `91789→1005` | `1..365` | **6/6** | 38,187 | 7.64 | 2.77 | 0.539 |
| [`big6_surg_abdom_surg_to_vte_30d`](../explorer.md?setting=claims&task=big6_surg_abdom_surg_to_vte_30d) | `surgery_ortho_msk` | `865→1005` | `1..30` | **6/6** | 94,830 | 1.60 | — | 0.543 |
| [`big6_surg_asbo_to_recurrent_sbo_2y`](../explorer.md?setting=claims&task=big6_surg_asbo_to_recurrent_sbo_2y) | `surgery_ortho_msk` | `91805→92805` | `30..730` | **6/6** | 355,157 | 12.37 | 2.92 | 0.538 |
| [`big6_surg_cabg_to_poaf_30d`](../explorer.md?setting=claims&task=big6_surg_cabg_to_poaf_30d) | `surgery_ortho_msk` | `875→405` | `1..30` | **6/6** | 25,266 | 7.39 | — | 0.582 |
| [`big6_surg_htn_adults_to_injurious_fall_1y`](../explorer.md?setting=claims&task=big6_surg_htn_adults_to_injurious_fall_1y) | `surgery_ortho_msk` | `96771→91931` | `1..365` | **6/6** | 918,689 | 1.33 | 2.30 | 0.594 |
| [`big6_surg_mncs_to_resp_failure_30d`](../explorer.md?setting=claims&task=big6_surg_mncs_to_resp_failure_30d) | `surgery_ortho_msk` | `865→403` | `1..30` | **6/6** | 72,579 | 1.45 | — | 0.548 |
| [`big6_surg_psa_to_mace_3y`](../explorer.md?setting=claims&task=big6_surg_psa_to_mace_3y) | `surgery_ortho_msk` | `91748→965` | `1..1095` | **6/6** | 20,669 | 2.92 | 1.98 | 0.591 |
| [`big6_surg_ra_bdmard_to_serious_inf_1y`](../explorer.md?setting=claims&task=big6_surg_ra_bdmard_to_serious_inf_1y) | `surgery_ortho_msk` | `96066→1074` | `1..365` | **6/6** | 30,104 | 6.21 | 0.82 | 0.552 |
| [`big6_surg_sentinel_fx_to_imminent_mof_2y`](../explorer.md?setting=claims&task=big6_surg_sentinel_fx_to_imminent_mof_2y) | `surgery_ortho_msk` | `96990→990` | `90..730` | **6/6** | 5,609,190 | 14.71 | 0.42 | 0.547 |
| [`big6_idrs_postpartum_vte_42d`](../explorer.md?setting=claims&task=big6_idrs_postpartum_vte_42d) | `infectious_respiratory_ob` | `92433→1005` | `1..42` | **5/5** | 32,947 | 0.23 | 2.23 | 0.556 |
| [`big6_mrgi_14_incident_hemodialysis_to_mortality_1y`](../explorer.md?setting=claims&task=big6_mrgi_14_incident_hemodialysis_to_mortality_1y) | `metabolic_renal_gi` | `96930→25` | `1..365` | **3/3** | 231,344 | 8.71 | 1.60 | 0.569 |
| [`big6_mrgi_17_acute_pancreatitis_to_mortality_30d`](../explorer.md?setting=claims&task=big6_mrgi_17_acute_pancreatitis_to_mortality_30d) | `metabolic_renal_gi` | `96986→25` | `0..30` | **3/3** | 16,146 | 0.70 | — | 0.622 |
| [`big6_surg_cardiac_to_mortality_30d`](../explorer.md?setting=claims&task=big6_surg_cardiac_to_mortality_30d) | `surgery_ortho_msk` | `875→25` | `1..30` | **3/3** | 2,290 | 0.44 | — | 0.556 |
| [`big6_idrs_sepsis_survivor_readmit_1y`](../explorer.md?setting=claims&task=big6_idrs_sepsis_survivor_readmit_1y) | `infectious_respiratory_ob` | `91411→23` | `7..365` | **5/6** | 4,110,240 | 44.97 | 4.01 | 0.545 |
| [`big6_onc_crc_resection_to_distant_met_3y`](../explorer.md?setting=claims&task=big6_onc_crc_resection_to_distant_met_3y) | `oncology_hematology` | `91813→91854` | `31..1095` | **5/6** | 57,690 | 14.07 | 4.08 | 0.543 |
| [`big6_surg_ra_to_ild_3y`](../explorer.md?setting=claims&task=big6_surg_ra_to_ild_3y) | `surgery_ortho_msk` | `91858→1272` | `1..1095` | **5/6** | 45,753 | 1.42 | 3.29 | 0.555 |
| [`big6_surg_cea_to_stroke_30d`](../explorer.md?setting=claims&task=big6_surg_cea_to_stroke_30d) | `surgery_ortho_msk` | `868→982` | `1..30` | **4/6** | 3,828 | 1.76 | — | 0.558 |

</div>

## Wave 2: 6-Database Screened Expansion Tasks (45/53 Passing Initial Screening)

!!! note "Wave 2 Screening Status and Pending `wave2c` Confirmation"
    All 53 Wave 2 tasks completed `TaskDiagnosticsV3` M1-M7 screening across 6 US databases (528/528 cohort generations, 0 SQL errors, 270/295 = 91.5% eligible cells [`PASS_V3`](../methodology.md#verdict)). Forty-five passed 100% of eligible databases immediately (43 unchanged and 2 refined after M1/M7 review: pure primary ITP `#93062` and oral-only benzodiazepines `#93063`). Of the remaining 8 tasks, 2 are kept as-is (diabetic retinopathy 5/6 with `HEALTHVERITY syAUC = 0.703`; ACEi angioedema 4/6 with clinically expected week-1 acute onset) and 6 were refined for cohort or TAR-start adjustments, giving 8 updated tasks queued for `wave2c` confirmation.

    For the 8 rows marked `pending 6-DB confirmation` below, the **Cohorts** and **TAR (d)** columns show the updated bundled definitions, while numeric metrics (`PASS_V3 / Elig`, Events, Rate, ER, syAUC) reflect the initial screening results that motivated each fix.

<div class="ptc-pop-table-wrap ptc-pop-table-wrap--prose" markdown>

| Task ID | Domain | Cohorts | TAR (d) | `PASS_V3` / Elig | Total Events | Med Rate (%) | Med ER | Med syAUC | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| [`big6_cv_cabg_discharge_to_readmit_30d`](../explorer.md?setting=claims&task=big6_cv_cabg_discharge_to_readmit_30d) | `cardiovascular` | `93009→23` | `1..30` | **6/6** | 174,933 | 23.73 | — | 0.535 | Ready |
| [`big6_cv_carotid_stenosis_to_ischemic_stroke_3y`](../explorer.md?setting=claims&task=big6_cv_carotid_stenosis_to_ischemic_stroke_3y) | `cardiovascular` | `93003→75` | `30..1095` | **6/6** | 250,548 | 4.46 | 2.06 | 0.568 | Ready |
| [`big6_cv_dvt_to_post_thrombotic_syndrome_2y`](../explorer.md?setting=claims&task=big6_cv_dvt_to_post_thrombotic_syndrome_2y) | `cardiovascular` | `96088→93004` | `90..730` | **6/6** | 215,109 | 4.68 | 1.92 | 0.550 | Ready |
| [`big6_cv_hf_outpatient_to_hf_hosp_1y`](../explorer.md?setting=claims&task=big6_cv_hf_outpatient_to_hf_hosp_1y) | `cardiovascular` | `93005→938` | `15..365` | **6/6** | 1,293,480 | 15.13 | 2.50 | 0.557 | Ready |
| [`big6_cv_hf_to_vt_vf_cardiac_arrest_3y`](../explorer.md?setting=claims&task=big6_cv_hf_to_vt_vf_cardiac_arrest_3y) | `cardiovascular` | `93006→274` | `30..1095` | **6/6** | 671,571 | 5.28 | 2.81 | 0.578 | Ready |
| [`big6_cv_syncope_ed_to_arrhythmia_pacemaker_30d`](../explorer.md?setting=claims&task=big6_cv_syncope_ed_to_arrhythmia_pacemaker_30d) | `cardiovascular` | `93007→93008` | `1..30` | **6/6** | 56,593 | 0.66 | — | 0.530 | Ready |
| [`big6_idrs_copd_severe_exac_1y`](../explorer.md?setting=claims&task=big6_idrs_copd_severe_exac_1y) | `infectious_respiratory_ob` | `93040→93041` | `15..365` | **6/6** | 1,301,772 | 11.49 | 2.02 | 0.556 | Ready |
| [`big6_idrs_nsaid_aki_hosp_90d`](../explorer.md?setting=claims&task=big6_idrs_nsaid_aki_hosp_90d) | `infectious_respiratory_ob` | `93013→898` | `1..90` | **6/6** | 351,326 | 0.49 | 2.80 | 0.585 | Ready |
| [`big6_idrs_nsaid_upper_gi_bleed_180d`](../explorer.md?setting=claims&task=big6_idrs_nsaid_upper_gi_bleed_180d) | `infectious_respiratory_ob` | `93013→77` | `1..180` | **6/6** | 253,316 | 0.34 | 2.65 | 0.538 | Ready |
| [`big6_idrs_osa_incident_af_5y`](../explorer.md?setting=claims&task=big6_idrs_osa_incident_af_5y) | `infectious_respiratory_ob` | `93042→405` | `30..1825` | **6/6** | 761,059 | 4.39 | 1.80 | 0.603 | Ready |
| [`big6_idrs_ppi_cdi_180d`](../explorer.md?setting=claims&task=big6_idrs_ppi_cdi_180d) | `infectious_respiratory_ob` | `93014→1105` | `1..180` | **6/6** | 84,945 | 0.19 | 2.38 | 0.568 | Ready |
| [`big6_idrs_sga_vte_1y`](../explorer.md?setting=claims&task=big6_idrs_sga_vte_1y) | `infectious_respiratory_ob` | `93015→1005` | `1..365` | **6/6** | 170,510 | 1.38 | 2.11 | 0.551 | Ready |
| [`big6_mrgi_03_t1dm_to_dka_hospitalization_180d`](../explorer.md?setting=claims&task=big6_mrgi_03_t1dm_to_dka_hospitalization_180d) | `metabolic_renal_gi` | `93021→93022` | `15..180` | **6/6** | 27,628 | 1.10 | 1.36 | 0.606 | Ready |
| [`big6_mrgi_05_prediabetes_to_incident_t2dm_3y`](../explorer.md?setting=claims&task=big6_mrgi_05_prediabetes_to_incident_t2dm_3y) | `metabolic_renal_gi` | `93019→91957` | `30..1095` | **6/6** | 2,305,647 | 10.68 | 1.99 | 0.613 | Ready |
| [`big6_mrgi_13_hemodialysis_to_major_bleeding_3y`](../explorer.md?setting=claims&task=big6_mrgi_13_hemodialysis_to_major_bleeding_3y) | `metabolic_renal_gi` | `96930→93035` | `30..1095` | **6/6** | 207,638 | 9.65 | 3.55 | 0.556 | Ready |
| [`big6_mrgi_15_masld_nafld_to_cirrhosis_decompensation_5y`](../explorer.md?setting=claims&task=big6_mrgi_15_masld_nafld_to_cirrhosis_decompensation_5y) | `metabolic_renal_gi` | `93011→710` | `90..1825` | **6/6** | 235,430 | 2.08 | 1.97 | 0.598 | Ready |
| [`big6_mrgi_19_ibd_to_ibd_hospitalization_flare_1y`](../explorer.md?setting=claims&task=big6_mrgi_19_ibd_to_ibd_hospitalization_flare_1y) | `metabolic_renal_gi` | `96775→93012` | `30..365` | **6/6** | 202,155 | 6.42 | 2.53 | 0.541 | Ready |
| [`big6_np_first_seizure_to_epilepsy_2y`](../explorer.md?setting=claims&task=big6_np_first_seizure_to_epilepsy_2y) | `neuro_psych` | `93023→1007` | `30..730` | **6/6** | 587,488 | 14.89 | 3.70 | 0.563 | Ready |
| [`big6_onc_breast_ai_to_fracture_3y`](../explorer.md?setting=claims&task=big6_onc_breast_ai_to_fracture_3y) | `oncology_hematology` | `93025→990` | `1..1095` | **6/6** | 123,351 | 11.12 | 1.20 | 0.559 | Ready |
| [`big6_onc_breast_trastuzumab_to_hf_1y`](../explorer.md?setting=claims&task=big6_onc_breast_trastuzumab_to_hf_1y) | `oncology_hematology` | `93027→938` | `1..365` | **6/6** | 5,776 | 3.92 | 1.58 | 0.563 | Ready |
| [`big6_onc_dlbcl_rchop_to_fn_180d`](../explorer.md?setting=claims&task=big6_onc_dlbcl_rchop_to_fn_180d) | `oncology_hematology` | `93028→93029` | `1..180` | **6/6** | 18,570 | 18.63 | 2.33 | 0.552 | Ready |
| [`big6_onc_ici_to_thyroid_dysfunction_1y`](../explorer.md?setting=claims&task=big6_onc_ici_to_thyroid_dysfunction_1y) | `oncology_hematology` | `93032→93033` | `1..365` | **6/6** | 64,474 | 12.86 | 0.55 | 0.544 | Ready |
| [`big6_onc_myeloma_to_serious_infection_1y`](../explorer.md?setting=claims&task=big6_onc_myeloma_to_serious_infection_1y) | `oncology_hematology` | `93031→1074` | `1..365` | **6/6** | 36,716 | 28.99 | 1.45 | 0.549 | Ready |
| [`big6_onc_prostate_adt_to_fracture_3y`](../explorer.md?setting=claims&task=big6_onc_prostate_adt_to_fracture_3y) | `oncology_hematology` | `93030→990` | `1..1095` | **6/6** | 63,601 | 10.87 | 1.32 | 0.574 | Ready |
| [`big6_onc_prostate_adt_to_mace_3y`](../explorer.md?setting=claims&task=big6_onc_prostate_adt_to_mace_3y) | `oncology_hematology` | `93030→965` | `1..1095` | **6/6** | 38,054 | 6.65 | 1.02 | 0.578 | Ready |
| [`big6_onc_scd_voc_to_readmission_30d`](../explorer.md?setting=claims&task=big6_onc_scd_voc_to_readmission_30d) | `oncology_hematology` | `93049→23` | `1..30` | **6/6** | 11,322 | 18.48 | — | 0.547 | Ready |
| [`big6_surg_bariatric_to_readmit_30d`](../explorer.md?setting=claims&task=big6_surg_bariatric_to_readmit_30d) | `surgery_ortho_msk` | `93055→23` | `1..30` | **6/6** | 72,995 | 8.30 | — | 0.568 | Ready |
| [`big6_surg_lumbar_surg_to_ssi_90d`](../explorer.md?setting=claims&task=big6_surg_lumbar_surg_to_ssi_90d) | `surgery_ortho_msk` | `93036→93037` | `1..90` | **6/6** | 28,919 | 0.95 | 0.56 | 0.659 | Ready |
| [`big6_surg_ventral_hernia_to_ssi_30d`](../explorer.md?setting=claims&task=big6_surg_ventral_hernia_to_ssi_30d) | `surgery_ortho_msk` | `93045→93037` | `1..30` | **6/6** | 14,472 | 0.42 | — | 0.678 | Ready |
| [`big6_idrs_delivery_smm_42d`](../explorer.md?setting=claims&task=big6_idrs_delivery_smm_42d) | `infectious_respiratory_ob` | `92433→93047` | `0..42` | **5/5** | 581,627 | 4.04 | 4.63 | 0.582 | Ready |
| [`big6_idrs_peds_asthma_severe_exac_1y`](../explorer.md?setting=claims&task=big6_idrs_peds_asthma_severe_exac_1y) | `infectious_respiratory_ob` | `93051→93052` | `15..365` | **5/5** | 458,378 | 4.33 | 1.53 | 0.589 | Ready |
| [`big6_idrs_peds_wheeze_eczema_asthma_5y`](../explorer.md?setting=claims&task=big6_idrs_peds_wheeze_eczema_asthma_5y) | `infectious_respiratory_ob` | `93050→334` | `90..1825` | **5/5** | 504,022 | 18.85 | 1.60 | 0.582 | Ready |
| [`big6_mrgi_06_gdm_to_postpartum_t2dm_3y`](../explorer.md?setting=claims&task=big6_mrgi_06_gdm_to_postpartum_t2dm_3y) | `metabolic_renal_gi` | `93046→91957` | `43..1095` | **5/5** | 64,169 | 4.78 | 1.75 | 0.576 | Ready |
| [`big6_mrgi_07_bariatric_surgery_to_vte_30d`](../explorer.md?setting=claims&task=big6_mrgi_07_bariatric_surgery_to_vte_30d) | `metabolic_renal_gi` | `93020→1005` | `1..30` | **5/5** | 8,382 | 0.81 | — | 0.545 | Ready |
| [`big6_np_adhd_youth_to_sud_3y`](../explorer.md?setting=claims&task=big6_np_adhd_youth_to_sud_3y) | `neuro_psych` | `93053→93054` | `30..1095` | **5/5** | 268,605 | 3.45 | 1.63 | 0.585 | Ready |
| [`big6_np_mci_to_dementia_3y`](../explorer.md?setting=claims&task=big6_np_mci_to_dementia_3y) | `neuro_psych` | `93057→864` | `30..1095` | **5/5** | 353,633 | 24.49 | 2.04 | 0.600 | Ready |
| [`big6_np_oud_moud_to_overdose_1y`](../explorer.md?setting=claims&task=big6_np_oud_moud_to_overdose_1y) | `neuro_psych` | `93044→92330` | `15..365` | **5/5** | 59,478 | 3.63 | 1.42 | 0.574 | Ready |
| [`big6_np_pd_to_dementia_3y`](../explorer.md?setting=claims&task=big6_np_pd_to_dementia_3y) | `neuro_psych` | `93056→864` | `30..1095` | **5/5** | 124,951 | 18.42 | 2.03 | 0.584 | Ready |
| [`big6_np_pd_to_hip_fracture_2y`](../explorer.md?setting=claims&task=big6_np_pd_to_hip_fracture_2y) | `neuro_psych` | `93056→990` | `15..730` | **5/5** | 127,231 | 13.95 | 1.26 | 0.542 | Ready |
| [`big6_cv_hf_discharge_to_mortality_1y`](../explorer.md?setting=claims&task=big6_cv_hf_discharge_to_mortality_1y) | `cardiovascular` | `93058→25` | `1..365` | **3/3** | 879,311 | 7.35 | 2.82 | 0.582 | Ready |
| [`big6_cv_pe_acute_to_mortality_30d`](../explorer.md?setting=claims&task=big6_cv_pe_acute_to_mortality_30d) | `cardiovascular` | `93059→25` | `0..30` | **3/3** | 63,688 | 2.38 | — | 0.611 | Ready |
| [`big6_onc_aml_to_mortality_1y`](../explorer.md?setting=claims&task=big6_onc_aml_to_mortality_1y) | `oncology_hematology` | `93060→25` | `1..365` | **3/3** | 25,955 | 12.00 | 0.68 | 0.604 | Ready |
| [`big6_onc_cancer_systemic_to_mortality_180d`](../explorer.md?setting=claims&task=big6_onc_cancer_systemic_to_mortality_180d) | `oncology_hematology` | `93061→25` | `1..180` | **3/3** | 142,293 | 3.27 | 0.08 | 0.559 | Ready |
| [`big6_np_bzd_new_user_to_injurious_fall_180d`](../explorer.md?setting=claims&task=big6_np_bzd_new_user_to_injurious_fall_180d) | `neuro_psych` | `93063→91931` | `1..180` | **6/6** | 494,055 | 0.99 | 1.60 | 0.577 | Refined to oral benzodiazepines (#93063, excl. IV midazolam); pending 6-DB confirmation |
| [`big6_onc_itp_to_severe_bleeding_1y`](../explorer.md?setting=claims&task=big6_onc_itp_to_severe_bleeding_1y) | `oncology_hematology` | `93062→93035` | `15..365` | **6/6** | 143,017 | 6.61 | 2.73 | 0.533 | Refined to pure primary ITP (#93062, excl. pancytopenia/aplastic); pending 6-DB confirmation |
| [`big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y`](../explorer.md?setting=claims&task=big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y) | `metabolic_renal_gi` | `96957→93018` | `30..1095` | **5/6** | 442,435 | 1.35 | 1.80 | 0.569 | 5/6 PASS_V3 (HEALTHVERITY syAUC 0.703, +0.003 over 0.70) |
| [`big6_np_tbi_to_pte_2y`](../explorer.md?setting=claims&task=big6_np_tbi_to_pte_2y) | `neuro_psych` | `93024→1007` | `30..730` | **5/6** | 100,071 | 3.21 | 4.29 | 0.550 | TAR updated to 30..730d; pending 6-DB confirmation |
| [`big6_idrs_acei_angioedema_1y`](../explorer.md?setting=claims&task=big6_idrs_acei_angioedema_1y) | `infectious_respiratory_ob` | `93016→93017` | `1..365` | **4/6** | 64,157 | 0.27 | 4.59 | 0.570 | 4/6 PASS_V3 (clinically expected week-1 acute ACEi angioedema) |
| [`big6_cv_clti_revasc_to_major_amputation_1y`](../explorer.md?setting=claims&task=big6_cv_clti_revasc_to_major_amputation_1y) | `cardiovascular` | `93010→93064` | `15..365` | **3/6** | 81,451 | 10.79 | 6.38 | 0.541 | Refined to major AKA/BKA amputation (#93064) and TAR 15..365d; pending 6-DB confirmation |
| [`big6_cv_ami_discharge_to_recurrent_mi_stroke_3y`](../explorer.md?setting=claims&task=big6_cv_ami_discharge_to_recurrent_mi_stroke_3y) | `cardiovascular` | `93001→93002` | `30..1095` | **2/6** | 1,109,303 | 21.45 | 5.35 | 0.543 | TAR updated to 30..1095d; pending 6-DB confirmation |
| [`big6_np_schizophrenia_to_clozapine_trs_2y`](../explorer.md?setting=claims&task=big6_np_schizophrenia_to_clozapine_trs_2y) | `neuro_psych` | `93038→93039` | `30..730` | **2/5** | 4,492 | 0.88 | 11.95 | 0.599 | TAR updated to 30..730d; pending 6-DB confirmation |
| [`big6_onc_hematochezia_to_crc_1y`](../explorer.md?setting=claims&task=big6_onc_hematochezia_to_crc_1y) | `oncology_hematology` | `93026→790` | `30..365` | **1/6** | 98,997 | 1.29 | 5.81 | 0.534 | TAR updated to 30..365d; pending 6-DB confirmation |
| [`big6_onc_scd_to_acute_chest_syndrome_1y`](../explorer.md?setting=claims&task=big6_onc_scd_to_acute_chest_syndrome_1y) | `oncology_hematology` | `93065→93048` | `15..365` | **0/6** | 1,999 | 0.23 | 1.23 | 0.733 | Refined to true SCD >=2016 (#93065, excl. generic hemoglobinopathy); pending 6-DB confirmation |

</div>
