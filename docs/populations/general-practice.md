# General Practice / Primary Care (35 Tasks)

Curated longitudinal primary-care prediction battery validated **`35 / 35 PASS_V3`** on **IPCI version S** (Dutch General Practice OMOP CDM), with **zero target look-ahead** and **`52` pre-compiled OHDSI cohorts** (`12` unmodified Stock PhenotypeLibrary cohorts + `40` GP-adapted / Erasmus MC / lab-rule cohorts).

Tasks are ranked **`#1` to `#35`** by plug-and-play quality so you can start directly at `#1`.

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    tasks = ptc.get_tasks("general_practice")             # 35 ranked tasks (#1 -> #35)
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
    ptc.export_cohorts("./gp_task1", setting="general_practice", only_tasks=["af_to_mortality_1y"])
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    tasks   <- getCatalogueTasks(setting = "general_practice")
    cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    exportCatalogueCohorts("./gp_task1", setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    ```

---

## Start Here: Top 5 Flagship GP Tasks

| Rank | Task ID | Cohorts (`T → O`) | TAR (d) | IPCI Events | Site+Yr AUC | Why Start Here |
|:---:|---|---|---:|---:|---:|---|
| **#1** | `af_to_mortality_1y` | `405 → 25` | `1..365` | 3,424 | 0.569 | **100% Stock PhenotypeLibrary** (`#405 → #25`), GARFIELD-AF (Grade A), lowest confounding (`0.569`). |
| **#2** | `dementia_to_mortality_1y` | `864 → 25` | `1..365` | 2,483 | 0.572 | **100% Stock PhenotypeLibrary** (`#864 → #25`), Deardorff model (Grade A), ultra-clean `Early Ratio = 0.26`. |
| **#3** | `adults_to_incident_af_6m` | `1071 → 405` | `1..180` | 3,764 | 0.634 | **100% Stock PhenotypeLibrary** (`#1071 → #405`), UCHealth OMOP AF benchmark (Grade A), 6-month screening. |
| **#4** | `adults40_to_ascvd_mace_5y` | `94029 → 94028` | `1..1825` | 84,479 | 0.624 | SCORE2 landmark CVD prevention benchmark (Grade A), highest power (`84,479` events, `0.7%` zero sites). |
| **#5** | `hf_to_mortality_1y` | `94002 → 25` | `1..365` | 7,764 | 0.583 | MAGGIC Heart Failure Score (Grade A), `7,764` events (`17.3%`), broadest practice coverage (`0.3%` zero sites). |

---

## Complete Ranked General Practice Slate (`#1`–`#35`)

| Rank | Tier | Task ID | Domain | Cohorts | TAR (d) | Grade | IPCI Pop | IPCI Events | Rate (%) | Early Ratio | Site+Yr AUC | Provenance (`T` / `O`) | Precedent |
|:---:|---|---|---|---:|---:|:---:|---:|---:|---:|---:|---:|---|---|
| **1** | T1 Flagship | `af_to_mortality_1y` | `cardiovascular` | `405→25` | `1..365` | **A** | 50,997 | 3,424 | 6.71 | 0.48 | 0.569 | Stock PL #405 / Stock PL #25 | [PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/) — GARFIELD-AF Integrated Risk Tool (and ABC-death score) |
| **2** | T1 Flagship | `dementia_to_mortality_1y` | `msk_geriatric` | `864→25` | `1..365` | **A** | 27,311 | 2,483 | 9.09 | 0.26 | 0.572 | Stock PL #864 / Stock PL #25 | [PMID 36156062](https://pubmed.ncbi.nlm.nih.gov/36156062/) — Deardorff Dementia Mortality Model (2022) / Haaksma Survival Time Tool (2020) / ADEPT |
| **3** | T1 Flagship | `adults_to_incident_af_6m` | `cardiovascular` | `1071→405` | `1..180` | **A** | 2,081,577 | 3,764 | 0.18 | 0.99 | 0.634 | Stock PL #1071 / Stock PL #405 | [PMID 31951272](https://pubmed.ncbi.nlm.nih.gov/31951272/) — UCHealth OMOP CDM Incident AF Prediction Study |
| **4** | T1 Flagship | `adults40_to_ascvd_mace_5y` | `cardiovascular` | `94029→94028` | `1..1825` | **A** | 1,211,426 | 84,479 | 6.97 | 0.51 | 0.624 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 34120177](https://pubmed.ncbi.nlm.nih.gov/34120177/) — SCORE2 (ESC European CVD algorithm) / QRISK3 |
| **5** | T1 Flagship | `hf_to_mortality_1y` | `cardiovascular` | `94002→25` | `1..365` | **A** | 44,918 | 7,764 | 17.28 | 0.80 | 0.583 | Erasmus MC OHDSI JSON / Stock PL #25 | [PMID 23095984](https://pubmed.ncbi.nlm.nih.gov/23095984/) — MAGGIC Heart Failure Risk Score / Seattle Heart Failure Model |
| **6** | T1 Flagship | `older_adults65_to_mortality_1y` | `msk_geriatric` | `94017→25` | `1..365` | **A** | 411,701 | 12,133 | 2.95 | 0.00 | 0.603 | GP-Adapted Circe JSON / Stock PL #25 | [PMID 28931509](https://pubmed.ncbi.nlm.nih.gov/28931509/) — QMortality (Hippisley-Cox & Coupland 2017) / Electronic Frailty Index (eFI, Clegg et al. 2016) |
| **7** | T1 Flagship | `adults50_to_major_osteoporotic_fracture_5y` | `msk_geriatric` | `94022→94023` | `1..1825` | **A** | 879,991 | 29,375 | 3.34 | 0.83 | 0.626 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/) — QFracture (Hippisley-Cox & Coupland 2012) / FRAX |
| **8** | T1 Flagship | `pad_to_mace_3y` | `cardiovascular` | `94027→94028` | `1..1095` | **A** | 30,467 | 4,549 | 14.93 | 1.07 | 0.587 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 35165703](https://pubmed.ncbi.nlm.nih.gov/35165703/) — SMART2 Risk Score / SMART-REACH / Ross EHR PAD-MACE (OHDSI Stream C) |
| **9** | T1 Flagship | `copd_to_mortality_1y` | `respiratory` | `94005→25` | `1..365` | **A** | 54,687 | 2,739 | 5.01 | 0.42 | 0.581 | Erasmus MC OHDSI JSON / Stock PL #25 | [PMID 30947728](https://pubmed.ncbi.nlm.nih.gov/30947728/) — BARC index (primary care 1y COPD mortality) / ADO index |
| **10** | T1 Flagship | `women40_to_breast_cancer_5y` | `oncology_redflag` | `94026→991` | `1..1825` | **A** | 641,985 | 7,763 | 1.21 | 1.03 | 0.638 | GP-Adapted Circe JSON / Stock PL #991 | [PMID 43052333](https://pubmed.ncbi.nlm.nih.gov/43052333/) — Gail / BCSC / BOADICEA / IBIS (Tyrer-Cuzick) Dutch External Validation & QCancer |
| **11** | T1 Flagship | `incident_t2dm_to_hf_5y` | `metabolic_endocrine` | `94012→94007` | `1..1825` | **A** | 113,149 | 5,101 | 4.51 | 2.01 | 0.632 | Erasmus MC GP JSON / Erasmus MC GP JSON | [PMID 31519694](https://pubmed.ncbi.nlm.nih.gov/31519694/) — WATCH-DM risk score (and TRS-HFDM) |
| **12** | T1 Flagship | `incident_t2dm_to_af_5y` | `cardiovascular` | `94012→94013` | `1..1825` | **A** | 112,106 | 4,733 | 4.22 | 2.04 | 0.633 | Erasmus MC GP JSON / Erasmus MC GP JSON | [PMID 32291091](https://pubmed.ncbi.nlm.nih.gov/32291091/) — ACCORD Diabetes 5-year AF Risk Score (and HARMS2-AF / CHARGE-AF in broader community) |
| **13** | T2 Core | `copd_to_acute_exacerbation_180d` | `respiratory` | `94005→94016` | `14..180` | **A** | 54,688 | 10,071 | 18.41 | 2.63 | 0.609 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 32178776](https://pubmed.ncbi.nlm.nih.gov/32178776/) — ACCEPT / ACCEPT 3.0-UK / Bertens Dutch Primary Care COPD Exacerbation Model |
| **14** | T2 Core | `adults_to_copd_3y` | `respiratory` | `94003→94011` | `1..1095` | **A** | 2,004,911 | 20,342 | 1.01 | 1.61 | 0.658 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 24841327](https://pubmed.ncbi.nlm.nih.gov/24841327/) — Kotz GP-recorded COPD Risk Prediction Model |
| **15** | T2 Core | `adults50_to_colorectal_cancer_5y` | `oncology_redflag` | `94022→94024` | `1..1825` | **A** | 884,832 | 8,911 | 1.01 | 1.19 | 0.641 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 22520670](https://pubmed.ncbi.nlm.nih.gov/22520670/) — QCancer-Colorectal (Hippisley-Cox & Coupland 2012 BJGP; UK Biobank 2022 BMJ) |
| **16** | T2 Core | `adults_to_t2dm_1y` | `metabolic_endocrine` | `94003→94004` | `1..365` | **A** | 1,967,495 | 14,257 | 0.72 | 1.15 | 0.664 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 29158232](https://pubmed.ncbi.nlm.nih.gov/29158232/) — QDiabetes-2018 (and FINDRISC) |
| **17** | T2 Core | `men50_to_prostate_cancer_5y` | `oncology_redflag` | `94025→1030` | `1..1825` | **A** | 419,498 | 7,803 | 1.86 | 1.51 | 0.646 | GP-Adapted Circe JSON / Stock PL #1030 | [PMID 33875417](https://pubmed.ncbi.nlm.nih.gov/33875417/) — QResearch Asymptomatic Prostate Cancer Risk Algorithm (Hippisley-Cox & Coupland 2021) / QCancer |
| **18** | T2 Core | `incident_htn_to_hf_3y` | `cardiovascular` | `94006→94007` | `1..1095` | **A** | 276,109 | 6,072 | 2.20 | 2.56 | 0.622 | Erasmus MC GP JSON / Erasmus MC GP JSON | [PMID 28465299](https://pubmed.ncbi.nlm.nih.gov/28465299/) — HOMAGE HF risk model (externally validated in hypertensive ASCOT) / ANBP2 hypertensive HF model / PCP-HF |
| **19** | T2 Core | `t2dm_to_stroke_5y` | `metabolic_endocrine` | `94008→94015` | `1..1825` | **A** | 113,647 | 3,943 | 3.47 | 2.15 | 0.621 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 38987773](https://pubmed.ncbi.nlm.nih.gov/38987773/) — CHIME / UKPDS-OM2 / RECODe OMOP CDM Adaptation |
| **20** | T2 Core | `cap_to_mortality_30d` | `respiratory` | `94001→25` | `1..30` | **A** | 118,716 | 1,880 | 1.58 | — | 0.618 | Erasmus MC GP JSON / Stock PL #25 | [PMID 12728155](https://pubmed.ncbi.nlm.nih.gov/12728155/) — CRB-65 / CURB-65 Severity Score |
| **21** | T2 Core | `adults_to_hip_fracture_3y` | `msk_geriatric` | `94003→94010` | `1..1095` | **A** | 2,029,388 | 3,805 | 0.19 | 0.67 | 0.661 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/) — QFracture-2012 (and FRAX) |
| **22** | T2 Core | `asthma_to_severe_exacerbation_1y` | `respiratory` | `94018→94016` | `14..365` | **A** | 48,208 | 4,944 | 10.26 | 3.43 | 0.630 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 27044486](https://pubmed.ncbi.nlm.nih.gov/27044486/) — Loymans Primary Care Severe Asthma Exacerbation Model (N60) |
| **23** | T2 Core | `incident_t2dm_to_mi_3y` | `cardiovascular` | `94008→94009` | `1..1095` | **A** | 112,542 | 2,144 | 1.91 | 2.43 | 0.612 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 37247330](https://pubmed.ncbi.nlm.nih.gov/37247330/) — SCORE2-Diabetes / RECODe / UKPDS Risk Engine |
| **24** | T2 Core | `oac_new_user_to_gi_bleed_3y` | `cardiovascular` | `94019→417` | `1..1095` | **A** | 63,148 | 2,269 | 3.59 | 3.55 | 0.598 | GP-Adapted Circe JSON / Stock PL #417 | [PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/) — QBleed (Hippisley-Cox & Coupland 2014 BMJ) / HAS-BLED / ORBIT |
| **25** | T2 Core | `t2dm_to_diabetic_retinopathy_5y` | `metabolic_endocrine` | `94008→94014` | `1..1825` | **A** | 112,695 | 3,499 | 3.10 | 1.61 | 0.679 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 24763851](https://pubmed.ncbi.nlm.nih.gov/24763851/) — Aspelund Retinopathy Risk Model (externally validated in Dutch Hoorn DCS) / Guo 21-Cohort DR Score / RECODe |
| **26** | T2 Core | `t2dm_to_diabetic_neuropathy_5y` | `metabolic_endocrine` | `94008→94021` | `1..1825` | **A** | 116,349 | 1,947 | 1.67 | 1.82 | 0.688 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 28803840](https://pubmed.ncbi.nlm.nih.gov/28803840/) — RECODe Risk Equations for Complications of Type 2 Diabetes (Basu et al. 2017/2018) |
| **27** | T2 Core | `adults_routine_labs_to_cirrhosis_5y` | `gi_hepatic` | `94020→710` | `30..1825` | **A** | 1,060,743 | 1,368 | 0.13 | 2.12 | 0.652 | GP-Adapted Circe JSON / Stock PL #710 | [PMID 40887472](https://pubmed.ncbi.nlm.nih.gov/40887472/) — Fibro-Predict |
| **28** | T3 Lab | `t2dm_metformin_to_glycemic_failure_1y` | `metabolic_endocrine` | `94030→94031` | `91..365` | **A** | 35,885 | 5,862 | 16.34 | 3.05 | 0.624 | Custom Lab Circe JSON / Custom Lab Circe JSON | [PMID 36617249](https://pubmed.ncbi.nlm.nih.gov/36617249/) — Bielinski et al. (2023) EHR Metformin Failure Model |
| **29** | T3 Lab | `lab_ckd3_to_hyperkalemia_lab_3y` | `renal_lab` | `94032→94034` | `1..1095` | **A** | 131,002 | 2,445 | 1.87 | 1.71 | 0.630 | Custom Lab Circe JSON / Custom Lab Circe JSON | [PMID 28724651](https://pubmed.ncbi.nlm.nih.gov/28724651/) — SCREAM Hyperkalemia Susceptibility Score (Bandak et al. 2017 JAHA) |
| **30** | T3 Lab | `t2dm_egfr60_to_lab_ckd_5y` | `renal_lab` | `94035→94036` | `1..1825` | **A** | 78,589 | 4,696 | 5.97 | 0.00 | 0.688 | Custom Lab Circe JSON / Custom Lab Circe JSON | [PMID 31703124](https://pubmed.ncbi.nlm.nih.gov/31703124/) — CKD-PC Incident CKD Risk Equations (Nelson et al. 2019) |
| **31** | T3 Lab | `lab_ckd3_to_ckd_progression_3y` | `renal_lab` | `94032→94033` | `1..1095` | **A** | 108,782 | 2,667 | 2.45 | 0.95 | 0.604 | Custom Lab Circe JSON / Custom OHDSI SQL | [PMID 35856507](https://pubmed.ncbi.nlm.nih.gov/35856507/) — CKD-PC Adverse Kidney Outcomes Equation (Grams et al. 2022) / KFRE (Tangri et al. 2016) |
| **32** | T4 Grade-B | `depression_antidepressant_to_trd_1y` | `neuro_psych` | `1020→1009` | `1..365` | **B** | 51,413 | 1,990 | 3.87 | 2.37 | 0.620 | Stock PL #1020 / Stock PL #1009 | [PMID 32715964](https://pubmed.ncbi.nlm.nih.gov/32715964/) — OHDSI Real-World TRD Prediction (Cepeda et al. 2018; Liberman et al. 2020) |
| **33** | T4 Grade-B | `systemic_steroids_to_bone_fracture_3y` | `msk_geriatric` | `94038→990` | `1..1095` | **B** | 128,094 | 5,056 | 3.95 | 1.06 | 0.607 | GP-Adapted Circe JSON / Stock PL #990 | [PMID 37190741](https://pubmed.ncbi.nlm.nih.gov/37190741/) — FeederNet OMOP CDM Federated Steroid Safety Study |
| **34** | T4 Grade-B | `women_uti_to_recurrent_uti_180d` | `infectious` | `94037→410` | `29..180` | **B** | 249,208 | 30,836 | 12.37 | 2.92 | 0.684 | GP-Adapted Circe JSON / Stock PL #410 | [PMID 24725240](https://pubmed.ncbi.nlm.nih.gov/24725240/) — LUTIRE Recurrence Nomogram (Cai et al. 2014; Gonzales Favoreto et al. 2020) & UK CPRD rUTI Benchmark (Vazquez-Montes et al. 2026) |
| **35** | T4 Grade-B | `herpes_zoster_to_phn_180d` | `neuro_psych` | `94039→94040` | `1..180` | **B** | 64,757 | 1,228 | 1.90 | 2.81 | 0.661 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 42502490](https://pubmed.ncbi.nlm.nih.gov/42502490/) — PHN Risk Nomogram (Yan et al. 2026) / PPSS (Lin et al. 2026) / UK CPRD PHN Study (Forbes et al. 2016) |

!!! info "Need the additional 6 GP-viable Big-Six tasks too?"
    Pass `include_cross_setting=True` in Python (`ptc.get_tasks("general_practice", include_cross_setting=True)`) to retrieve all **41** tasks that passed `PASS_V3` on IPCI version S (adding prediabetes → T2DM, pediatric wheeze/eczema → asthma, post-discharge HF mortality, systemic antineoplastics mortality, AML mortality, and Big-Six TRD).
