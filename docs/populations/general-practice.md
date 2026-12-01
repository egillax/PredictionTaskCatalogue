---
hide:
  - toc
---

# General Practice / Primary Care (35 Tasks)

Longitudinal primary-care prediction tasks validated on IPCI version S (Dutch General Practice OMOP CDM; 35/35 [`PASS_V3`](../methodology.md#verdict)). Every target cohort enforces zero look-ahead and self-contained age/sex eligibility across 53 pre-compiled OHDSI cohorts (10 unmodified Stock PhenotypeLibrary cohorts, 3 age-filtered Stock PL target wrappers `#96xxx`, and 40 primary-care or lab-rule cohorts).

Tasks are ordered #1 to #35 by literature precedent, cohort portability, event count, and diagnostic metrics. Click any task ID to open its full specification, paper deviations, and code snippets in the [Task Explorer](../explorer.md?setting=general_practice).

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    tasks = ptc.get_tasks("general_practice")  # 35 ordered tasks (#1 to #35)
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
    ptc.export_cohorts("./gp_task1", only_tasks=["af_to_mortality_1y"])
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    tasks   <- getCatalogueTasks(setting = "general_practice")
    cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    exportCatalogueCohorts("./gp_task1", onlyTasks = "af_to_mortality_1y")
    ```

## Recommended Starting Tasks

<div class="ptc-pop-table-wrap ptc-pop-table-wrap--prose" markdown>

| Rank | Task ID | Cohorts (T → O) | TAR (d) | IPCI Events | Site+Yr AUC | Clinical Precedent & Notes |
|:---:|---|---|---:|---:|---:|---|
| **#1** | [`af_to_mortality_1y`](../explorer.md?setting=general_practice&task=af_to_mortality_1y) | `96405 → 25` | `1..365` | 3,424 | 0.565 | Stock PL `#405` (+ Age >= 18) → Stock PL `#25`, [GARFIELD-AF (PMID 29273652)](https://pubmed.ncbi.nlm.nih.gov/29273652/); lowest site/year confounding (0.565). |
| **#2** | [`dementia_to_mortality_1y`](../explorer.md?setting=general_practice&task=dementia_to_mortality_1y) | `864 → 25` | `1..365` | 2,483 | 0.572 | Unmodified Stock PL (`#864 → #25`), [Deardorff 2022 (PMID 36156062)](https://pubmed.ncbi.nlm.nih.gov/36156062/); early-event ratio 0.26. |
| **#3** | [`adults_to_incident_af_6m`](../explorer.md?setting=general_practice&task=adults_to_incident_af_6m) | `96071 → 405` | `1..180` | 3,762 | 0.630 | Stock PL `#1071` (+ Age 18–100) → Stock PL `#405`, [UCHealth OMOP AF (PMID 31951272)](https://pubmed.ncbi.nlm.nih.gov/31951272/); 6-month screening. |
| **#4** | [`adults40_to_ascvd_mace_5y`](../explorer.md?setting=general_practice&task=adults40_to_ascvd_mace_5y) | `94029 → 94028` | `1..1825` | 84,479 | 0.624 | [SCORE2 (PMID 34120177)](https://pubmed.ncbi.nlm.nih.gov/34120177/) CVD benchmark; highest event power (84,479 events, 0.7% zero sites). |
| **#5** | [`hf_to_mortality_1y`](../explorer.md?setting=general_practice&task=hf_to_mortality_1y) | `94002 → 25` | `1..365` | 7,764 | 0.583 | [MAGGIC Score (PMID 23095984)](https://pubmed.ncbi.nlm.nih.gov/23095984/); 7,764 events (17.3%), broadest site coverage (0.3% zero sites). |

</div>

Low [Site+Yr AUC](../methodology.md#m5) (< 0.70) confirms that GP practice ID and calendar year cannot trivially predict the outcome, and [Early Ratio](../methodology.md#m3) (< 5.0) checks against first-7-day diagnostic workup spikes.

## Complete Ordered General Practice Slate (#1 to #35)

[Filter all 35 General Practice tasks in Task Explorer →](../explorer.md?setting=general_practice)

*Columns: **TAR** = Time-at-Risk window (days); **ER** = first-7-day TAR early-event ratio (< 5.0 for horizons >= 31d); **syAUC** = Site + Year 5-fold CV AUROC (< 0.70); [**Grade**](../methodology.md#grades) = literature precedent (A external, B internal).*

<div class="ptc-pop-table-wrap ptc-pop-table-wrap--prose ptc-pop-table-wrap--gp-full" markdown>

| # | Task ID | Domain | TAR (d) | Grade | Events (Rate) | ER / syAUC | Provenance (T / O) | Precedent |
|:---:|---|---|---:|:---:|---:|---:|---|---|
| **1** | [`af_to_mortality_1y`](../explorer.md?setting=general_practice&task=af_to_mortality_1y) | `cardiovascular` | `1..365` | **A** | 3,424 (6.72%) | 0.48 / 0.565 | Stock PL #405 (+Age >= 18) / Stock PL #25 | [PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/): GARFIELD-AF Integrated Risk Tool (and ABC-death score) |
| **2** | [`dementia_to_mortality_1y`](../explorer.md?setting=general_practice&task=dementia_to_mortality_1y) | `msk_geriatric` | `1..365` | **A** | 2,483 (9.09%) | 0.26 / 0.572 | Stock PL #864 / Stock PL #25 | [PMID 36156062](https://pubmed.ncbi.nlm.nih.gov/36156062/): Deardorff Dementia Mortality Model (2022) / Haaksma Survival Time Tool (2020) / ADEPT |
| **3** | [`adults_to_incident_af_6m`](../explorer.md?setting=general_practice&task=adults_to_incident_af_6m) | `cardiovascular` | `1..180` | **A** | 3,762 (0.22%) | 0.99 / 0.630 | Stock PL #1071 (+Age 18-100) / Stock PL #405 | [PMID 31951272](https://pubmed.ncbi.nlm.nih.gov/31951272/): UCHealth OMOP CDM Incident AF Prediction Study |
| **4** | [`adults40_to_ascvd_mace_5y`](../explorer.md?setting=general_practice&task=adults40_to_ascvd_mace_5y) | `cardiovascular` | `1..1825` | **A** | 84,479 (6.97%) | 0.51 / 0.624 | GP-Adapted Circe / GP-Adapted Circe | [PMID 34120177](https://pubmed.ncbi.nlm.nih.gov/34120177/): SCORE2 (ESC European CVD algorithm) / QRISK3 |
| **5** | [`hf_to_mortality_1y`](../explorer.md?setting=general_practice&task=hf_to_mortality_1y) | `cardiovascular` | `1..365` | **A** | 7,764 (17.28%) | 0.80 / 0.583 | Primary-Care JSON / Stock PL #25 | [PMID 23095984](https://pubmed.ncbi.nlm.nih.gov/23095984/): MAGGIC Heart Failure Risk Score / Seattle Heart Failure Model |
| **6** | [`older_adults65_to_mortality_1y`](../explorer.md?setting=general_practice&task=older_adults65_to_mortality_1y) | `msk_geriatric` | `1..365` | **A** | 12,133 (2.95%) | 0.00 / 0.603 | GP-Adapted Circe / Stock PL #25 | [PMID 28931509](https://pubmed.ncbi.nlm.nih.gov/28931509/): QMortality (Hippisley-Cox & Coupland 2017) / Electronic Frailty Index (eFI, Clegg et al. 2016) |
| **7** | [`adults50_to_major_osteoporotic_fracture_5y`](../explorer.md?setting=general_practice&task=adults50_to_major_osteoporotic_fracture_5y) | `msk_geriatric` | `1..1825` | **A** | 29,375 (3.34%) | 0.83 / 0.626 | GP-Adapted Circe / GP-Adapted Circe | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/): QFracture (Hippisley-Cox & Coupland 2012) / FRAX |
| **8** | [`pad_to_mace_3y`](../explorer.md?setting=general_practice&task=pad_to_mace_3y) | `cardiovascular` | `1..1095` | **A** | 4,549 (14.98%) | 1.07 / 0.589 | GP-Adapted Circe / GP-Adapted Circe | [PMID 35165703](https://pubmed.ncbi.nlm.nih.gov/35165703/): SMART2 Risk Score / SMART-REACH / Ross EHR PAD-MACE |
| **9** | [`copd_to_mortality_1y`](../explorer.md?setting=general_practice&task=copd_to_mortality_1y) | `respiratory` | `1..365` | **A** | 2,739 (5.01%) | 0.42 / 0.581 | Primary-Care JSON / Stock PL #25 | [PMID 30947728](https://pubmed.ncbi.nlm.nih.gov/30947728/): BARC index (primary care 1y COPD mortality) / ADO index |
| **10** | [`women40_to_breast_cancer_5y`](../explorer.md?setting=general_practice&task=women40_to_breast_cancer_5y) | `oncology_redflag` | `1..1825` | **A** | 7,763 (1.21%) | 1.03 / 0.638 | GP-Adapted Circe / Stock PL #991 | [PMID 43052333](https://pubmed.ncbi.nlm.nih.gov/43052333/): Gail / BCSC / BOADICEA / IBIS (Tyrer-Cuzick) Dutch External Validation & QCancer |
| **11** | [`incident_t2dm_to_hf_5y`](../explorer.md?setting=general_practice&task=incident_t2dm_to_hf_5y) | `metabolic_endocrine` | `1..1825` | **A** | 5,101 (4.51%) | 2.01 / 0.630 | Primary-Care JSON / Primary-Care JSON | [PMID 31519694](https://pubmed.ncbi.nlm.nih.gov/31519694/): WATCH-DM risk score (and TRS-HFDM) |
| **12** | [`incident_t2dm_to_af_5y`](../explorer.md?setting=general_practice&task=incident_t2dm_to_af_5y) | `cardiovascular` | `1..1825` | **A** | 4,733 (4.23%) | 2.04 / 0.635 | Primary-Care JSON / Primary-Care JSON | [PMID 32291091](https://pubmed.ncbi.nlm.nih.gov/32291091/): ACCORD Diabetes 5-year AF Risk Score (and HARMS2-AF / CHARGE-AF in broader community) |
| **13** | [`copd_to_acute_exacerbation_180d`](../explorer.md?setting=general_practice&task=copd_to_acute_exacerbation_180d) | `respiratory` | `14..180` | **A** | 10,071 (18.41%) | 2.63 / 0.609 | Primary-Care JSON / GP-Adapted Circe | [PMID 32178776](https://pubmed.ncbi.nlm.nih.gov/32178776/): ACCEPT / ACCEPT 3.0-UK / Bertens Dutch Primary Care COPD Exacerbation Model |
| **14** | [`adults_to_copd_3y`](../explorer.md?setting=general_practice&task=adults_to_copd_3y) | `respiratory` | `1..1095` | **A** | 20,342 (1.01%) | 1.61 / 0.658 | Primary-Care JSON / Primary-Care JSON | [PMID 24841327](https://pubmed.ncbi.nlm.nih.gov/24841327/): Kotz GP-recorded COPD Risk Prediction Model |
| **15** | [`adults50_to_colorectal_cancer_5y`](../explorer.md?setting=general_practice&task=adults50_to_colorectal_cancer_5y) | `oncology_redflag` | `1..1825` | **A** | 8,911 (1.01%) | 1.19 / 0.641 | GP-Adapted Circe / GP-Adapted Circe | [PMID 22520670](https://pubmed.ncbi.nlm.nih.gov/22520670/): QCancer-Colorectal (Hippisley-Cox & Coupland 2012 BJGP; UK Biobank 2022 BMJ) |
| **16** | [`adults_to_t2dm_1y`](../explorer.md?setting=general_practice&task=adults_to_t2dm_1y) | `metabolic_endocrine` | `1..365` | **A** | 14,257 (0.72%) | 1.15 / 0.664 | Primary-Care JSON / Primary-Care JSON | [PMID 29158232](https://pubmed.ncbi.nlm.nih.gov/29158232/): QDiabetes-2018 (and FINDRISC) |
| **17** | [`men50_to_prostate_cancer_5y`](../explorer.md?setting=general_practice&task=men50_to_prostate_cancer_5y) | `oncology_redflag` | `1..1825` | **A** | 7,803 (1.86%) | 1.51 / 0.646 | GP-Adapted Circe / Stock PL #1030 | [PMID 33875417](https://pubmed.ncbi.nlm.nih.gov/33875417/): QResearch Asymptomatic Prostate Cancer Risk Algorithm (Hippisley-Cox & Coupland 2021) / QCancer |
| **18** | [`incident_htn_to_hf_3y`](../explorer.md?setting=general_practice&task=incident_htn_to_hf_3y) | `cardiovascular` | `1..1095` | **A** | 6,072 (2.20%) | 2.56 / 0.621 | Primary-Care JSON / Primary-Care JSON | [PMID 28465299](https://pubmed.ncbi.nlm.nih.gov/28465299/): HOMAGE HF risk model (externally validated in hypertensive ASCOT) / ANBP2 hypertensive HF model / PCP-HF |
| **19** | [`t2dm_to_stroke_5y`](../explorer.md?setting=general_practice&task=t2dm_to_stroke_5y) | `metabolic_endocrine` | `1..1825` | **A** | 3,943 (3.47%) | 2.15 / 0.621 | Primary-Care JSON / GP-Adapted Circe | [PMID 38987773](https://pubmed.ncbi.nlm.nih.gov/38987773/): CHIME / UKPDS-OM2 / RECODe OMOP CDM Adaptation |
| **20** | [`cap_to_mortality_30d`](../explorer.md?setting=general_practice&task=cap_to_mortality_30d) | `respiratory` | `1..30` | **A** | 1,879 (1.86%) | — / 0.603 | Primary-Care JSON / Stock PL #25 | [PMID 12728155](https://pubmed.ncbi.nlm.nih.gov/12728155/): CRB-65 / CURB-65 Severity Score |
| **21** | [`adults_to_hip_fracture_3y`](../explorer.md?setting=general_practice&task=adults_to_hip_fracture_3y) | `msk_geriatric` | `1..1095` | **A** | 3,805 (0.19%) | 0.67 / 0.661 | Primary-Care JSON / Primary-Care JSON | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/): QFracture-2012 (and FRAX) |
| **22** | [`asthma_to_severe_exacerbation_1y`](../explorer.md?setting=general_practice&task=asthma_to_severe_exacerbation_1y) | `respiratory` | `14..365` | **A** | 9,166 (12.84%) | 3.40 / 0.637 | GP-Adapted Circe / GP-Adapted Circe | [PMID 27044486](https://pubmed.ncbi.nlm.nih.gov/27044486/): Loymans Primary Care Severe Asthma Exacerbation Model |
| **23** | [`incident_t2dm_to_mi_3y`](../explorer.md?setting=general_practice&task=incident_t2dm_to_mi_3y) | `cardiovascular` | `1..1095` | **A** | 2,144 (1.91%) | 2.43 / 0.612 | Primary-Care JSON / Primary-Care JSON | [PMID 37247330](https://pubmed.ncbi.nlm.nih.gov/37247330/): SCORE2-Diabetes / RECODe / UKPDS Risk Engine |
| **24** | [`oac_new_user_to_gi_bleed_3y`](../explorer.md?setting=general_practice&task=oac_new_user_to_gi_bleed_3y) | `cardiovascular` | `1..1095` | **A** | 2,266 (3.60%) | 3.55 / 0.597 | GP-Adapted Circe / Stock PL #417 | [PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/): QBleed (Hippisley-Cox & Coupland 2014 BMJ) / HAS-BLED / ORBIT |
| **25** | [`t2dm_to_diabetic_retinopathy_5y`](../explorer.md?setting=general_practice&task=t2dm_to_diabetic_retinopathy_5y) | `metabolic_endocrine` | `1..1825` | **A** | 3,499 (3.10%) | 1.61 / 0.679 | Primary-Care JSON / GP-Adapted Circe | [PMID 24763851](https://pubmed.ncbi.nlm.nih.gov/24763851/): Aspelund Retinopathy Risk Model (externally validated in Dutch Hoorn DCS) / Guo 21-Cohort DR Score / RECODe |
| **26** | [`t2dm_to_diabetic_neuropathy_5y`](../explorer.md?setting=general_practice&task=t2dm_to_diabetic_neuropathy_5y) | `metabolic_endocrine` | `1..1825` | **A** | 1,947 (1.67%) | 1.82 / 0.688 | Primary-Care JSON / GP-Adapted Circe | [PMID 28803840](https://pubmed.ncbi.nlm.nih.gov/28803840/): RECODe Risk Equations for Complications of Type 2 Diabetes (Basu et al. 2017/2018) |
| **27** | [`adults_routine_labs_to_cirrhosis_5y`](../explorer.md?setting=general_practice&task=adults_routine_labs_to_cirrhosis_5y) | `gi_hepatic` | `30..1825` | **A** | 1,368 (0.13%) | 2.12 / 0.652 | GP-Adapted Circe / Stock PL #710 | [PMID 40887472](https://pubmed.ncbi.nlm.nih.gov/40887472/): Fibro-Predict |
| **28** | [`t2dm_metformin_to_glycemic_failure_1y`](../explorer.md?setting=general_practice&task=t2dm_metformin_to_glycemic_failure_1y) | `metabolic_endocrine` | `91..365` | **A** | 6,522 (20.04%) | 3.28 / 0.603 | Lab Circe JSON / Lab Circe JSON | [PMID 36617249](https://pubmed.ncbi.nlm.nih.gov/36617249/): Bielinski et al. (2023) EHR Metformin Failure Model |
| **29** | [`lab_ckd3_to_hyperkalemia_lab_3y`](../explorer.md?setting=general_practice&task=lab_ckd3_to_hyperkalemia_lab_3y) | `renal_lab` | `1..1095` | **A** | 2,445 (1.87%) | 1.71 / 0.633 | Lab Circe JSON / Lab Circe JSON | [PMID 28724651](https://pubmed.ncbi.nlm.nih.gov/28724651/): SCREAM Hyperkalemia Susceptibility Score (Bandak et al. 2017 JAHA) |
| **30** | [`t2dm_egfr60_to_lab_ckd_5y`](../explorer.md?setting=general_practice&task=t2dm_egfr60_to_lab_ckd_5y) | `renal_lab` | `1..1825` | **A** | 3,389 (5.72%) | 0.00 / 0.693 | Lab Circe JSON / Lab Circe JSON | [PMID 31703124](https://pubmed.ncbi.nlm.nih.gov/31703124/): CKD-PC Incident CKD Risk Equations (Nelson et al. 2019) |
| **31** | [`lab_ckd3_to_ckd_progression_3y`](../explorer.md?setting=general_practice&task=lab_ckd3_to_ckd_progression_3y) | `renal_lab` | `1..1095` | **A** | 3,673 (2.76%) | 0.82 / 0.601 | Lab Circe JSON / Custom OHDSI SQL | [PMID 35856507](https://pubmed.ncbi.nlm.nih.gov/35856507/): CKD-PC Adverse Kidney Outcomes Equation (Grams et al. 2022) / KFRE (Tangri et al. 2016) |
| **32** | [`depression_antidepressant_to_trd_1y`](../explorer.md?setting=general_practice&task=depression_antidepressant_to_trd_1y) | `neuro_psych` | `1..365` | **B** | 1,928 (3.98%) | 2.42 / 0.623 | Stock PL #1020 (+Age >= 18) / Stock PL #1009 | [PMID 32715964](https://pubmed.ncbi.nlm.nih.gov/32715964/): OHDSI Real-World TRD Prediction (Cepeda et al. 2018; Liberman et al. 2020) |
| **33** | [`systemic_steroids_to_bone_fracture_3y`](../explorer.md?setting=general_practice&task=systemic_steroids_to_bone_fracture_3y) | `msk_geriatric` | `1..1095` | **B** | 4,697 (3.91%) | 1.11 / 0.603 | GP-Adapted Circe / Stock PL #990 | [PMID 37190741](https://pubmed.ncbi.nlm.nih.gov/37190741/): FeederNet OMOP CDM Federated Steroid Safety Study |
| **34** | [`women_uti_to_recurrent_uti_180d`](../explorer.md?setting=general_practice&task=women_uti_to_recurrent_uti_180d) | `infectious` | `29..180` | **B** | 28,679 (12.86%) | 2.92 / 0.681 | GP-Adapted Circe / Stock PL #410 | [PMID 24725240](https://pubmed.ncbi.nlm.nih.gov/24725240/): LUTIRE Recurrence Nomogram (Cai et al. 2014; Gonzales Favoreto et al. 2020) & UK CPRD rUTI Benchmark (Vazquez-Montes et al. 2026) |
| **35** | [`herpes_zoster_to_phn_180d`](../explorer.md?setting=general_practice&task=herpes_zoster_to_phn_180d) | `neuro_psych` | `1..180` | **B** | 1,227 (2.10%) | 2.81 / 0.656 | GP-Adapted Circe / GP-Adapted Circe | [PMID 42502490](https://pubmed.ncbi.nlm.nih.gov/42502490/): PHN Risk Nomogram (Yan et al. 2026) / PPSS (Lin et al. 2026) / UK CPRD PHN Study (Forbes et al. 2016) |

</div>

### Additional Cross-Setting GP Tasks (+6)

Pass `include_cross_setting=True` in Python (`ptc.get_tasks("general_practice", include_cross_setting=True)`) to retrieve all 41 tasks that passed [`PASS_V3`](../methodology.md#verdict) on IPCI version S, adding prediabetes to T2DM, pediatric wheeze/eczema to asthma, post-discharge HF mortality, systemic antineoplastics mortality, AML mortality, and antidepressant TRD.
