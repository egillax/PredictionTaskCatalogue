# IPCI (Dutch General Practice) Prediction Task Catalogue

Dedicated GP / primary-care view of all **49 literature-graded IPCI confirmatory candidate tasks** (separated from MIMIC-IV), enriched with live `TaskDiagnosticsV3` (M1–M7) verification on `duckyS.duckdb` (`minCellCount = 5`), plus an appendix of **6 additional GP-viable `PASS_V3` tasks** identified during Big-Six Wave-1/Wave-2 screening.

- **Primary Recommended Slate:** **35 tasks** — **`35 / 35 PASS_V3`** on live IPCI `duckyS.duckdb` (`31` Grade A, `4` Grade B; `1,228` to `84,479` events per task)
- **Secondary / Backup Slate:** **5 tasks** — all Grade A (`432`–`921` events on IPCI; high clinical validity, slightly below primary held-out power cap)
- **Hold / Discuss:** **9 tasks** — `4` confounding-flagged, `1` early-spike review, `1` empty phenotype, `3` Grade D (no validated prediction-model precedent)
- **Companion IPCI-only CSV:** [ipci_gp_tasks_only.csv](file:///home/egill/github/PredictionTaskCatalogue/data/confirmatory_selection/ipci_gp_tasks_only.csv)

---

## 1. Primary Slate Balance (35 `PASS_V3` GP Tasks)

| Dimension | Distribution (n = 35) |
|---|---|
| **Clinical Domains** | `cardiovascular`: 9, `metabolic_endocrine`: 6, `msk_geriatric`: 5, `respiratory`: 5, `oncology_redflag`: 3, `renal_lab`: 3, `neuro_psych`: 2, `gi_hepatic`: 1, `infectious`: 1 |
| **Time Horizons** | `short`: 5, `medium`: 9, `long`: 21 |
| **Information Regimes** | `longitudinal_trajectory`: 15, `general_pop_screening`: 10, `lab_threshold_heavy`: 6, `medication_initiation`: 3, `acute_inpatient_physiology`: 1 |
| **Literature Precedent** | Grade **A**: 31, Grade **B**: 4 |
| **Phenotype Readiness** | `both_ready`: 17, `one_ready_one_adapt`: 11, `lab_or_custom_rule`: 4, `both_adapt`: 3 |
| **Shared Cross-DB (IPCI ↔ MIMIC-IV)** | 7 tasks |

---

## 2. Primary Recommended IPCI / GP Slate (35 Tasks — All `PASS_V3`)

| ID | Task ID | Domain | TAR (d) | Grade | IPCI Pop | IPCI Events | Rate (%) | Early Ratio | Site+Yr AUC | Zero Sites (%) | Phenotype Ready | Named Score / Precedent |
|---|---|---|---:|:---:|---:|---:|---:|---:|---:|---:|---|---|
| IPCI-01 | `cap_to_mortality_30d` | `respiratory` | `1..30` | **A** | 118,716 | 1,880 | 1.58 | — | 0.618 | 7.4 | `both_ready` | [PMID 12728155](https://pubmed.ncbi.nlm.nih.gov/12728155/) — CRB-65 / CURB-65 Severity Score |
| IPCI-02 | `adults_to_incident_af_6m` | `cardiovascular` | `1..180` | **A** | 2,081,577 | 3,764 | 0.18 | 0.99 | 0.634 | 1.1 | `both_ready` | [PMID 31951272](https://pubmed.ncbi.nlm.nih.gov/31951272/) — UCHealth OMOP CDM Incident AF Prediction Study |
| IPCI-03 | `af_to_mortality_1y` | `cardiovascular` | `1..365` | **A** | 50,997 | 3,424 | 6.71 | 0.48 | 0.569 | 2.6 | `both_ready` | [PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/) — GARFIELD-AF Integrated Risk Tool (and ABC-death score) |
| IPCI-04 | `hf_to_mortality_1y` | `cardiovascular` | `1..365` | **A** | 44,918 | 7,764 | 17.29 | 0.80 | 0.583 | 0.3 | `both_ready` | [PMID 23095984](https://pubmed.ncbi.nlm.nih.gov/23095984/) — MAGGIC Heart Failure Risk Score / Seattle Heart Failure Model |
| IPCI-05 | `adults_to_t2dm_1y` | `metabolic_endocrine` | `1..365` | **A** | 1,967,495 | 14,257 | 0.72 | 1.15 | 0.664 | 0.7 | `both_ready` | [PMID 29158232](https://pubmed.ncbi.nlm.nih.gov/29158232/) — QDiabetes-2018 (and FINDRISC) |
| IPCI-06 | `dementia_to_mortality_1y` | `msk_geriatric` | `1..365` | **A** | 27,311 | 2,483 | 9.09 | 0.26 | 0.572 | 2.9 | `both_ready` | [PMID 36156062](https://pubmed.ncbi.nlm.nih.gov/36156062/) — Deardorff Dementia Mortality Model (2022) / Haaksma Survival Time Tool (2020) / ADEPT |
| IPCI-07 | `copd_to_mortality_1y` | `respiratory` | `1..365` | **A** | 54,687 | 2,739 | 5.01 | 0.42 | 0.581 | 3.7 | `both_ready` | [PMID 30947728](https://pubmed.ncbi.nlm.nih.gov/30947728/) — BARC index (primary care 1y COPD mortality) / ADO index |
| IPCI-08 | `incident_htn_to_hf_3y` | `cardiovascular` | `1..1095` | **A** | 276,109 | 6,072 | 2.20 | 2.56 | 0.622 | 2.5 | `both_ready` | [PMID 28465299](https://pubmed.ncbi.nlm.nih.gov/28465299/) — HOMAGE HF risk model (externally validated in hypertensive ASCOT) / ANBP2 hypertensive HF model / PCP-HF |
| IPCI-09 | `incident_t2dm_to_mi_3y` | `cardiovascular` | `1..1095` | **A** | 112,542 | 2,144 | 1.91 | 2.43 | 0.612 | 8.4 | `both_ready` | [PMID 37247330](https://pubmed.ncbi.nlm.nih.gov/37247330/) — SCORE2-Diabetes / RECODe / UKPDS Risk Engine |
| IPCI-10 | `adults_to_hip_fracture_3y` | `msk_geriatric` | `1..1095` | **A** | 2,029,388 | 3,805 | 0.19 | 0.67 | 0.661 | 5.1 | `both_ready` | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/) — QFracture-2012 (and FRAX) |
| IPCI-11 | `adults_to_copd_3y` | `respiratory` | `1..1095` | **A** | 2,004,911 | 20,342 | 1.01 | 1.61 | 0.658 | 1.1 | `both_ready` | [PMID 24841327](https://pubmed.ncbi.nlm.nih.gov/24841327/) — Kotz GP-recorded COPD Risk Prediction Model |
| IPCI-12 | `incident_t2dm_to_af_5y` | `cardiovascular` | `1..1825` | **A** | 112,106 | 4,733 | 4.22 | 2.04 | 0.633 | 3.5 | `both_ready` | [PMID 32291091](https://pubmed.ncbi.nlm.nih.gov/32291091/) — ACCORD Diabetes 5-year AF Risk Score (and HARMS2-AF / CHARGE-AF in broader community) |
| IPCI-13 | `incident_t2dm_to_hf_5y` | `metabolic_endocrine` | `1..1825` | **A** | 113,149 | 5,101 | 4.51 | 2.01 | 0.632 | 3.4 | `both_ready` | [PMID 31519694](https://pubmed.ncbi.nlm.nih.gov/31519694/) — WATCH-DM risk score (and TRS-HFDM) |
| IPCI-14 | `t2dm_to_diabetic_retinopathy_5y` | `metabolic_endocrine` | `1..1825` | **A** | 112,695 | 3,499 | 3.10 | 1.61 | 0.679 | 5.8 | `both_ready` | [PMID 24763851](https://pubmed.ncbi.nlm.nih.gov/24763851/) — Aspelund Retinopathy Risk Model (externally validated in Dutch Hoorn DCS) / Guo 21-Cohort DR Score / RECODe |
| IPCI-15 | `t2dm_to_stroke_5y` | `metabolic_endocrine` | `1..1825` | **A** | 113,647 | 3,943 | 3.47 | 2.15 | 0.621 | 5.2 | `both_ready` | [PMID 38987773](https://pubmed.ncbi.nlm.nih.gov/38987773/) — CHIME / UKPDS-OM2 / RECODe OMOP CDM Adaptation |
| IPCI-16 | `copd_to_acute_exacerbation_180d` | `respiratory` | `14..193` | **A** | 54,688 | 10,071 | 18.41 | 2.63 | 0.609 | 0.2 | `one_ready_one_adapt` | [PMID 32178776](https://pubmed.ncbi.nlm.nih.gov/32178776/) — ACCEPT / ACCEPT 3.0-UK / Bertens Dutch Primary Care COPD Exacerbation Model |
| IPCI-17 | `older_adults65_to_mortality_1y` | `msk_geriatric` | `1..365` | **A** | 411,701 | 12,133 | 2.95 | 0.00 | 0.603 | 1.0 | `one_ready_one_adapt` | [PMID 28931509](https://pubmed.ncbi.nlm.nih.gov/28931509/) — QMortality (Hippisley-Cox & Coupland 2017) / Electronic Frailty Index (eFI, Clegg et al. 2016) |
| IPCI-18 | `asthma_to_severe_exacerbation_1y` | `respiratory` | `14..378` | **A** | 48,208 | 4,944 | 10.26 | 3.43 | 0.630 | 1.2 | `one_ready_one_adapt` | [PMID 27044486](https://pubmed.ncbi.nlm.nih.gov/27044486/) — Loymans Primary Care Severe Asthma Exacerbation Model (N60) |
| IPCI-19 | `oac_new_user_to_gi_bleed_3y` | `cardiovascular` | `1..1095` | **A** | 63,148 | 2,269 | 3.59 | 3.55 | 0.598 | 5.7 | `one_ready_one_adapt` | [PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/) — QBleed (Hippisley-Cox & Coupland 2014 BMJ) / HAS-BLED / ORBIT |
| IPCI-20 | `adults_routine_labs_to_cirrhosis_5y` | `gi_hepatic` | `30..1825` | **A** | 1,060,743 | 1,368 | 0.13 | 2.12 | 0.652 | 16.7 | `one_ready_one_adapt` | [PMID 40887472](https://pubmed.ncbi.nlm.nih.gov/40887472/) — Fibro-Predict |
| IPCI-21 | `t2dm_to_diabetic_neuropathy_5y` | `metabolic_endocrine` | `1..1825` | **A** | 116,349 | 1,947 | 1.67 | 1.82 | 0.688 | 11.9 | `one_ready_one_adapt` | [PMID 28803840](https://pubmed.ncbi.nlm.nih.gov/28803840/) — RECODe Risk Equations for Complications of Type 2 Diabetes (Basu et al. 2017/2018) |
| IPCI-22 | `adults50_to_major_osteoporotic_fracture_5y` | `msk_geriatric` | `1..1825` | **A** | 879,991 | 29,375 | 3.34 | 0.83 | 0.626 | 0.8 | `one_ready_one_adapt` | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/) — QFracture (Hippisley-Cox & Coupland 2012) / FRAX |
| IPCI-23 | `adults50_to_colorectal_cancer_5y` | `oncology_redflag` | `1..1825` | **A** | 884,832 | 8,911 | 1.01 | 1.19 | 0.641 | 2.2 | `one_ready_one_adapt` | [PMID 22520670](https://pubmed.ncbi.nlm.nih.gov/22520670/) — QCancer-Colorectal (Hippisley-Cox & Coupland 2012 BJGP; UK Biobank 2022 BMJ) |
| IPCI-24 | `men50_to_prostate_cancer_5y` | `oncology_redflag` | `1..1825` | **A** | 419,498 | 7,803 | 1.86 | 1.51 | 0.646 | 2.4 | `one_ready_one_adapt` | [PMID 33875417](https://pubmed.ncbi.nlm.nih.gov/33875417/) — QResearch Asymptomatic Prostate Cancer Risk Algorithm (Hippisley-Cox & Coupland 2021) / QCancer |
| IPCI-25 | `women40_to_breast_cancer_5y` | `oncology_redflag` | `1..1825` | **A** | 641,985 | 7,763 | 1.21 | 1.03 | 0.638 | 3.5 | `one_ready_one_adapt` | [PMID 43052333](https://pubmed.ncbi.nlm.nih.gov/43052333/) — Gail / BCSC / BOADICEA / IBIS (Tyrer-Cuzick) Dutch External Validation & QCancer |
| IPCI-26 | `pad_to_mace_3y` | `cardiovascular` | `1..1095` | **A** | 30,467 | 4,549 | 14.93 | 1.07 | 0.587 | 1.4 | `both_adapt` | [PMID 35165703](https://pubmed.ncbi.nlm.nih.gov/35165703/) — SMART2 Risk Score / SMART-REACH / Ross EHR PAD-MACE (OHDSI Stream C) |
| IPCI-27 | `adults40_to_ascvd_mace_5y` | `cardiovascular` | `1..1825` | **A** | 1,211,426 | 84,479 | 6.97 | 0.51 | 0.624 | 0.7 | `both_adapt` | [PMID 34120177](https://pubmed.ncbi.nlm.nih.gov/34120177/) — SCORE2 (ESC European CVD algorithm) / QRISK3 |
| IPCI-28 | `t2dm_metformin_to_glycemic_failure_1y` | `metabolic_endocrine` | `91..455` | **A** | 35,885 | 5,862 | 16.34 | 3.05 | 0.624 | 1.1 | `lab_or_custom_rule` | [PMID 36617249](https://pubmed.ncbi.nlm.nih.gov/36617249/) — Bielinski et al. (2023) EHR Metformin Failure Model |
| IPCI-29 | `lab_ckd3_to_ckd_progression_3y` | `renal_lab` | `1..1095` | **A** | 108,782 | 2,667 | 2.45 | 0.95 | 0.604 | 4.2 | `lab_or_custom_rule` | [PMID 35856507](https://pubmed.ncbi.nlm.nih.gov/35856507/) — CKD-PC Adverse Kidney Outcomes Equation (Grams et al. 2022) / KFRE (Tangri et al. 2016) |
| IPCI-30 | `lab_ckd3_to_hyperkalemia_lab_3y` | `renal_lab` | `1..1095` | **A** | 131,002 | 2,445 | 1.87 | 1.71 | 0.630 | 7.4 | `lab_or_custom_rule` | [PMID 28724651](https://pubmed.ncbi.nlm.nih.gov/28724651/) — SCREAM Hyperkalemia Susceptibility Score (Bandak et al. 2017 JAHA) |
| IPCI-31 | `t2dm_egfr60_to_lab_ckd_5y` | `renal_lab` | `1..1825` | **A** | 78,589 | 4,696 | 5.97 | 0.00 | 0.688 | 6.9 | `lab_or_custom_rule` | [PMID 31703124](https://pubmed.ncbi.nlm.nih.gov/31703124/) — CKD-PC Incident CKD Risk Equations (Nelson et al. 2019) |
| IPCI-32 | `women_uti_to_recurrent_uti_180d` | `infectious` | `29..180` | **B** | 249,208 | 30,836 | 12.37 | 2.92 | 0.684 | 0.2 | `both_ready` | [PMID 24725240](https://pubmed.ncbi.nlm.nih.gov/24725240/) — LUTIRE Recurrence Nomogram (Cai et al. 2014; Gonzales Favoreto et al. 2020) & UK CPRD rUTI Benchmark (Vazquez-Montes et al. 2026) |
| IPCI-33 | `depression_antidepressant_to_trd_1y` | `neuro_psych` | `1..365` | **B** | 51,413 | 1,990 | 3.87 | 2.37 | 0.620 | 7.3 | `both_ready` | [PMID 32715964](https://pubmed.ncbi.nlm.nih.gov/32715964/) — OHDSI Real-World TRD Prediction (Cepeda et al. 2018; Liberman et al. 2020) |
| IPCI-34 | `systemic_steroids_to_bone_fracture_3y` | `msk_geriatric` | `1..1095` | **B** | 128,094 | 5,056 | 3.95 | 1.06 | 0.607 | 2.0 | `one_ready_one_adapt` | [PMID 37190741](https://pubmed.ncbi.nlm.nih.gov/37190741/) — FeederNet OMOP CDM Federated Steroid Safety Study |
| IPCI-35 | `herpes_zoster_to_phn_180d` | `neuro_psych` | `1..180` | **B** | 64,757 | 1,228 | 1.90 | 2.81 | 0.661 | 19.5 | `both_adapt` | [PMID 42502490](https://pubmed.ncbi.nlm.nih.gov/42502490/) — PHN Risk Nomogram (Yan et al. 2026) / PPSS (Lin et al. 2026) / UK CPRD PHN Study (Forbes et al. 2016) |

### Primary Slate Clinical Definitions & Phenotype Specifications (Grouped by Domain)

#### `cardiovascular` (9 tasks)

- **IPCI-02 `adults_to_incident_af_6m`** (`1..180d`, `general_pop_screening`, Grade **A**, `n=2,081,577`, `ev=3,764`, `0.18%`)
  - **Target:** General adult population in routine care with no prior atrial fibrillation *(Moment: Index primary-care visit / annual risk-set date with >=365 days prior observation and no prior AF)*
  - **Outcome:** 6-month incident atrial fibrillation or flutter · **Top IPCI outcome:** `Atrial fibrillation (95%)`
  - **Phenotypes (`both_ready`):** Target=`PhenotypeLibrary #1071 (persons at risk at start of year 2012-2022 with 365d prior observation) or #344 (Doctors office or clinic visit without other overlapping visits), excluding prior #405` (1071; 344); Outcome=`PhenotypeLibrary #405 (Atrial Fibrillation or Flutter — non-visit-restricted)` (405)
- **IPCI-03 `af_to_mortality_1y`** (`1..365d`, `longitudinal_trajectory`, Grade **A**, `n=50,997`, `ev=3,424`, `6.71%`) · **Cross-DB:** `mimic_af_to_mort_1y`
  - **Target:** Adults with newly recorded atrial fibrillation or flutter (365-day prior observation) *(Moment: First recorded atrial fibrillation diagnosis)*
  - **Outcome:** All-cause mortality within 1 year · **Top IPCI outcome:** `(death/visit/lab)`
  - **Phenotypes (`both_ready`):** Target=`PhenotypeLibrary #405 (Atrial Fibrillation or Flutter, v=0) or local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/3017.json (with 365d prior observation)` (405); Outcome=`PhenotypeLibrary #25 (All cause mortality, v=0) / OMOP Death table / local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/3014.json` (25)
- **IPCI-04 `hf_to_mortality_1y`** (`1..365d`, `longitudinal_trajectory`, Grade **A**, `n=44,918`, `ev=7,764`, `17.29%`) · **Cross-DB:** `mimic_hf_to_mort_1y`
  - **Target:** Adults aged >=18 with newly recorded heart failure (365-day prior observation) *(Moment: First recorded heart failure diagnosis)*
  - **Outcome:** All-cause mortality within 1 year · **Top IPCI outcome:** `(death/visit/lab)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1005.json (heart_failure >=18y, 365d obs) or PhenotypeLibrary #934 (Persons with heart failure, v=0)` (934); Outcome=`PhenotypeLibrary #25 (All cause mortality, v=0) / OMOP Death table / local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/3014.json` (25)
- **IPCI-08 `incident_htn_to_hf_3y`** (`1..1095d`, `longitudinal_trajectory`, Grade **A**, `n=276,109`, `ev=6,072`, `2.20%`)
  - **Target:** Adults with newly recorded hypertension without prior heart failure (365-day prior observation) *(Moment: First recorded hypertensive disorder diagnosis (IpciBenchmark Incident_HTN_to_HF_3y))*
  - **Outcome:** Incident heart failure diagnosis · **Top IPCI outcome:** `Heart failure (93%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/projects/IpciBenchmark/cohorts/target/Incident_HTN_to_HF_3y_target.json (cf. PhenotypeLibrary #34 Hypertensive disorder or hypertensive complications; #770 Essential Hypertension)` (34; 770); Outcome=`Local /home/egill/projects/IpciBenchmark/cohorts/outcome/Incident_HTN_to_HF_3y_outcome.json (cf. PhenotypeLibrary #934 Persons with heart failure)` (934)
- **IPCI-09 `incident_t2dm_to_mi_3y`** (`1..1095d`, `longitudinal_trajectory`, Grade **A**, `n=112,542`, `ev=2,144`, `1.91%`)
  - **Target:** Adults with newly recorded type 2 diabetes mellitus and no prior myocardial infarction (365-day prior observation) *(Moment: First recorded T2DM diagnosis)*
  - **Outcome:** Incident acute myocardial infarction (GP-compatible non-visit-restricted MI) · **Top IPCI outcome:** `Acute myocardial infarction (100%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1008.json (T2DM >=18y, 365d obs) or PhenotypeLibrary #957 (Persons with type 2 diabetes mellitus, v=0)` (957); Outcome=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/2009.json (MI, v=0; avoid PhenotypeLibrary #881 which has restrictedByVisit=1)` (custom)
- **IPCI-12 `incident_t2dm_to_af_5y`** (`1..1825d`, `longitudinal_trajectory`, Grade **A**, `n=112,106`, `ev=4,733`, `4.22%`)
  - **Target:** Adults with newly recorded type 2 diabetes mellitus without prior atrial fibrillation (365-day prior observation) *(Moment: First recorded T2DM diagnosis (IpciBenchmark Incident_T2DM_to_AF_5y))*
  - **Outcome:** Incident atrial fibrillation diagnosis · **Top IPCI outcome:** `Atrial fibrillation (100%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/projects/IpciBenchmark/cohorts/target/Incident_T2DM_to_AF_5y_target.json (cf. PhenotypeLibrary #957 Persons with type 2 diabetes mellitus)` (957); Outcome=`Local /home/egill/projects/IpciBenchmark/cohorts/outcome/Incident_T2DM_to_AF_5y_outcome.json (cf. PhenotypeLibrary #405 Atrial Fibrillation or Flutter)` (405)
- **IPCI-19 `oac_new_user_to_gi_bleed_3y`** (`1..1095d`, `medication_initiation`, Grade **A**, `n=63,148`, `ev=2,269`, `3.59%`) · **Cross-DB:** `mimic_anticoag_to_gi_bleed_1y`
  - **Target:** New users of oral anticoagulants (VKA or DOAC: ATC B01AA / B01AF / B01AE) in primary care *(Moment: First oral anticoagulant prescription in IPCI (>=365d prior observation))*
  - **Outcome:** Acute gastrointestinal bleeding (PhenotypeLibrary #417, restrictedByVisit=0) · **Top IPCI outcome:** `Rectal hemorrhage (74%)` · **M7:** GI bleed clinical corroboration: 32.7% PPI/iron Rx within [-14..+30d]; 9.8% ED/Inpatient visit within +/-7d
  - **Phenotypes (`one_ready_one_adapt`):** Target=`1st Oral Anticoagulant DrugExposure (ATC 21600962 VKA, 43534760 FXa inhibitors, RxNorm 40228152 dabigatran etexilate + descendants)` (custom); Outcome=`OHDSI PhenotypeLibrary #417 (Acute gastrointestinal bleeding, restrictedByVisit=0)` (417)
- **IPCI-26 `pad_to_mace_3y`** (`1..1095d`, `longitudinal_trajectory`, Grade **A**, `n=30,467`, `ev=4,549`, `14.93%`)
  - **Target:** Adults aged >=18 with newly recorded peripheral artery disease / intermittent claudication (365-day prior observation) *(Moment: First recorded PAD diagnosis)*
  - **Outcome:** Major adverse cardiovascular event or all-cause mortality within 3 years (GP-coded MI, stroke, or death) · **Top IPCI outcome:** `Cerebrovascular accident (19%)`
  - **Phenotypes (`both_adapt`):** Target=`Custom PAD condition cohort combining SNOMED Peripheral arterial occlusive disease + PhenotypeLibrary #371 (Claudication Pain, v=0; ICPC K92 in Dutch GP)` (371); Outcome=`GP-compatible MACE/all-cause mortality composite: local 2009.json (MI, v=0) + PhenotypeLibrary #1422 ([P] Stroke events, v=0) + PhenotypeLibrary #25 (All cause mortality, v=0) (avoid #965 restrictedByVisit=1)` (1422; 25)
- **IPCI-27 `adults40_to_ascvd_mace_5y`** (`1..1825d`, `general_pop_screening`, Grade **A**, `n=1,211,426`, `ev=84,479`, `6.97%`)
  - **Target:** General primary-care adults aged >=40 years without prior atherosclerotic cardiovascular disease *(Moment: Observation period / routine GP baseline visit >=40y with 365-day prior observation and no prior CVD)*
  - **Outcome:** Major adverse cardiovascular event (acute MI, ischemic or hemorrhagic stroke, or cardiovascular/all-cause vascular death — GP-compatible non-visit-restricted MACE) · **Top IPCI outcome:** `Cerebrovascular accident (20%)`
  - **Phenotypes (`both_adapt`):** Target=`Adapt local 1001.json (age >=40, 365d washout, exclude prior CVD: MI/stroke/CAD cf. PhenotypeLibrary #1031)` (custom); Outcome=`Combine local 2009.json (MI, v=0) + PhenotypeLibrary #1422 ([P] Stroke events, v=0) + #25 (All cause mortality, v=0) or strip restrictedByVisit=1 from #965 (3-point MACE)` (1422; 25)

#### `gi_hepatic` (1 tasks)

- **IPCI-20 `adults_routine_labs_to_cirrhosis_5y`** (`30..1825d`, `lab_threshold_heavy`, Grade **A**, `n=1,060,743`, `ev=1,368`, `0.13%`)
  - **Target:** General adult primary-care population with routine blood tests and no prior cirrhosis or advanced liver disease *(Moment: Index primary-care encounter or date with routine blood tests (liver enzymes/CBC) and >=365 days prior observation)*
  - **Outcome:** 5-year incident liver cirrhosis or advanced liver fibrosis · **Top IPCI outcome:** `Cirrhosis of liver (100%)` · **M7:** Baseline Creatinine (LOINC 40762887): 100.0% umol/L (unit 8749), quantiles p05=54.2 / p50=74.8 / p95=109.5 umol/L
  - **Phenotypes (`one_ready_one_adapt`):** Target=`PhenotypeLibrary #1071 (persons at risk at start of year 2012-2022 with 365d prior observation) or #344 (Doctors office or clinic visit without other overlapping visits), restricted to adults with routine liver/CBC blood panel measurements and excluding prior #710/#1333/#715` (1071; 344); Outcome=`PhenotypeLibrary #710 (Cirrhosis of liver or its sequela), #1333 (Advanced Liver Disease), and #715 (Hepatic fibrosis)` (710; 1333; 715)

#### `infectious` (1 tasks)

- **IPCI-32 `women_uti_to_recurrent_uti_180d`** (`29..180d`, `longitudinal_trajectory`, Grade **B**, `n=249,208`, `ev=30,836`, `12.37%`)
  - **Target:** Adult women (aged >= 18 years) presenting with an acute uncomplicated urinary tract infection in primary care *(Moment: Date of index acute UTI diagnosis (after >=180-day UTI-free clean window, or first recorded episode))*
  - **Outcome:** Recurrent acute urinary tract infection (new UTI episode >=28 days after index) within 180 days · **Top IPCI outcome:** `Urinary tract infectious disease (60%)` · **M7:** Recurrent UTI [29..180d] corroborated by antibiotic Rx (ATC J01) within +/-7d: 66.6%
  - **Phenotypes (`both_ready`):** Target=`PhenotypeLibrary #1301 (Acute Urinary tract infections UTI) restricted to adult females aged >= 18 years (index episode)` (1301); Outcome=`PhenotypeLibrary #1301 (Acute Urinary tract infections UTI) occurring at days 28-180 post-index (with antibiotic treatment confirmation optional)` (1301)

#### `metabolic_endocrine` (6 tasks)

- **IPCI-05 `adults_to_t2dm_1y`** (`1..365d`, `general_pop_screening`, Grade **A**, `n=1,967,495`, `ev=14,257`, `0.72%`)
  - **Target:** General primary-care adults aged >=18 without prior type 2 diabetes *(Moment: Observation period entry >=18y (SignalAdaptiveStudy 1001.json))*
  - **Outcome:** Incident type 2 diabetes mellitus diagnosis (SignalAdaptiveStudy 2010.json) · **Top IPCI outcome:** `Type 2 diabetes mellitus (100%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json (General adults >=18 observation period)` (custom); Outcome=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/2010.json (cf. PhenotypeLibrary #957 Persons with type 2 diabetes mellitus; #288 T2DM diagnosis/tx/lab)` (957; 288)
- **IPCI-13 `incident_t2dm_to_hf_5y`** (`1..1825d`, `longitudinal_trajectory`, Grade **A**, `n=113,149`, `ev=5,101`, `4.51%`)
  - **Target:** Adults with newly recorded type 2 diabetes mellitus without prior heart failure (365-day prior observation) *(Moment: First recorded T2DM diagnosis (IpciBenchmark Incident_T2DM_to_HF_5y))*
  - **Outcome:** Incident heart failure diagnosis · **Top IPCI outcome:** `Heart failure (92%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/projects/IpciBenchmark/cohorts/target/Incident_T2DM_to_HF_5y_target.json (cf. PhenotypeLibrary #957 Persons with type 2 diabetes mellitus)` (957); Outcome=`Local /home/egill/projects/IpciBenchmark/cohorts/outcome/Incident_T2DM_to_HF_5y_outcome.json (cf. PhenotypeLibrary #934 Persons with heart failure)` (934)
- **IPCI-14 `t2dm_to_diabetic_retinopathy_5y`** (`1..1825d`, `lab_threshold_heavy`, Grade **A**, `n=112,695`, `ev=3,499`, `3.10%`)
  - **Target:** Adults aged >=18 with recorded type 2 diabetes mellitus and no prior diabetic retinopathy (365-day prior observation) *(Moment: Recorded T2DM diagnosis in primary care)*
  - **Outcome:** Incident diabetic retinopathy diagnosis within 5 years · **Top IPCI outcome:** `Retinopathy due to diabetes mellitu (94%)` · **M7:** SNOMED 443767 breakdown: Retinopathy due to diabetes mellitus (93.8%); Disorder of left macula due to diabetes mellitus (5.1%); Disorder of right macula due to diabetes mellitus (5.0%)
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1008.json (T2DM >=18y, 365d obs) or PhenotypeLibrary #957 (Persons with type 2 diabetes mellitus, v=0)` (957); Outcome=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/2005.json (diabetic_retinopathy, ConditionOccurrence, v=0)` (custom)
- **IPCI-15 `t2dm_to_stroke_5y`** (`1..1825d`, `longitudinal_trajectory`, Grade **A**, `n=113,647`, `ev=3,943`, `3.47%`)
  - **Target:** Adults with Type 2 Diabetes Mellitus and no prior stroke *(Moment: First qualifying Type 2 Diabetes Mellitus diagnosis/treatment index date with >=365 days prior observation)*
  - **Outcome:** 5-year incident stroke (ischemic or hemorrhagic) · **Top IPCI outcome:** `Cerebrovascular accident (84%)`
  - **Phenotypes (`both_ready`):** Target=`PhenotypeLibrary #1032 (Earliest event of Type 2 Diabetes Mellitus (DM), with no type 1 or secondary DM) or #957 (Persons with type 2 diabetes mellitus); also local SignalAdaptiveStudy/inst/cohorts/1008.json` (1032; 957); Outcome=`PhenotypeLibrary #1422 ([P] Stroke events — non-visit-restricted, critical for primary care GP capture)` (1422)
- **IPCI-21 `t2dm_to_diabetic_neuropathy_5y`** (`1..1825d`, `longitudinal_trajectory`, Grade **A**, `n=116,349`, `ev=1,947`, `1.67%`)
  - **Target:** Adults with Type 2 diabetes mellitus in Dutch primary care (SAS 1008) *(Moment: Incident T2DM diagnosis in IPCI (>=365d prior observation))*
  - **Outcome:** Incident diabetic neuropathy (SNOMED 4044391 Neuropathy due to diabetes mellitus + descendants) · **Top IPCI outcome:** `Neuropathy due to diabetes mellitus (100%)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`SAS 1008 T2DM Circe JSON` (custom); Outcome=`SNOMED 4044391 (Neuropathy due to diabetes mellitus + descendants, 10,238 persons in IPCI)` (custom)
- **IPCI-28 `t2dm_metformin_to_glycemic_failure_1y`** (`91..455d`, `lab_threshold_heavy`, Grade **A**, `n=35,885`, `ev=5,862`, `16.34%`)
  - **Target:** Adults with type 2 diabetes initiating first-line metformin monotherapy (with baseline HbA1c available and no prior second-line antidiabetic or insulin) *(Moment: First metformin prescription in T2DM patients without prior non-metformin glucose-lowering therapy)*
  - **Outcome:** Glycemic deterioration or metformin failure within 1 year: follow-up HbA1c >= 64 mmol/mol (8.0%) after >=90d or initiation of second-line antidiabetic / insulin therapy · **Top IPCI outcome:** `Hemoglobin A1c/Hemoglobin.total in  (88%)` · **M7:** Pre-metformin HbA1c [-90..0d]: 3620/5000 measured, median 59.9 mmol/mol, 40.3% >=64 at index (mitigated via 90d post-start blanking TAR [91..455d] + LOINC 3004410)
  - **Phenotypes (`lab_or_custom_rule`):** Target=`Adapt PhenotypeLibrary #1032 (Earliest event of Type 2 Diabetes Mellitus) + first metformin drug exposure (ATC A10BA02) with washout of all non-metformin antidiabetics` (1032; 957); Outcome=`Lab + Drug rule: HbA1c >= 64 mmol/mol (8.0%) at day 90-365 OR initiation of second-line antidiabetic/insulin using concept sets from /home/egill/github/SignalAdaptiveStudy/inst/cohorts/3002.json` (custom)

#### `msk_geriatric` (5 tasks)

- **IPCI-06 `dementia_to_mortality_1y`** (`1..365d`, `longitudinal_trajectory`, Grade **A**, `n=27,311`, `ev=2,483`, `9.09%`)
  - **Target:** Adults aged >= 18 (predominantly older adults) with newly recorded dementia *(Moment: Date of first recorded dementia diagnosis)*
  - **Outcome:** All-cause mortality within 1 year · **Top IPCI outcome:** `(death/visit/lab)`
  - **Phenotypes (`both_ready`):** Target=`PhenotypeLibrary #864 (Earliest event of Dementia, age >= 18)` (864); Outcome=`OMOP Death table (all-cause mortality)` (custom)
- **IPCI-10 `adults_to_hip_fracture_3y`** (`1..1095d`, `general_pop_screening`, Grade **A**, `n=2,029,388`, `ev=3,805`, `0.19%`)
  - **Target:** General primary-care adults aged >=18 without prior hip fracture *(Moment: Observation period entry >=18y (SignalAdaptiveStudy 1001.json))*
  - **Outcome:** Incident hip fracture diagnosis (SignalAdaptiveStudy 2007.json) · **Top IPCI outcome:** `Fracture of neck of femur (100%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json (General adults >=18 observation period)` (custom); Outcome=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/2007.json (cf. PhenotypeLibrary #990 Bone Fracture — broader than hip)` (custom)
- **IPCI-17 `older_adults65_to_mortality_1y`** (`1..365d`, `general_pop_screening`, Grade **A**, `n=411,701`, `ev=12,133`, `2.95%`)
  - **Target:** Older adults aged >= 65 years attending a routine primary care GP visit *(Moment: First qualifying GP visit at age >= 65 years (with >=365 days prior observation))*
  - **Outcome:** All-cause mortality within 1 year · **Top IPCI outcome:** `(death/visit/lab)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`Adapt local general-adult cohort /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json restricting to age >= 65 years at GP visit (sample_size=400000)` (custom); Outcome=`OMOP Death table (all-cause mortality)` (custom)
- **IPCI-22 `adults50_to_major_osteoporotic_fracture_5y`** (`1..1825d`, `general_pop_screening`, Grade **A**, `n=879,991`, `ev=29,375`, `3.34%`)
  - **Target:** Adults aged >= 50 years at a routine primary care GP visit *(Moment: First qualifying GP visit at age >= 50 years (with >=365 days prior observation))*
  - **Outcome:** Major osteoporotic fracture (composite of hip, clinical vertebral, distal radius/wrist, or proximal humerus fracture) within 5 years · **Top IPCI outcome:** `Fracture of radius (24%)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`Adapt local general-adult cohort /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json restricting to age >= 50 years at GP visit (sample_size=400000)` (custom); Outcome=`Adapt PhenotypeLibrary #990 (Bone Fracture) narrowing to 4 major osteoporotic fracture sites (hip, vertebral, distal radius/wrist, proximal humerus; excluding skull/digits/high-trauma codes)` (990)
- **IPCI-34 `systemic_steroids_to_bone_fracture_3y`** (`1..1095d`, `medication_initiation`, Grade **B**, `n=128,094`, `ev=5,056`, `3.95%`)
  - **Target:** Adults initiating systemic corticosteroid prescriptions or injections *(Moment: First systemic corticosteroid exposure (ATC H02AB) after >=365 days corticosteroid-free prior observation)*
  - **Outcome:** 3-year incident bone fracture (any site) · **Top IPCI outcome:** `Fracture of radius (11%)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`Custom new-user drug cohort adapting local SignalAdaptiveStudy/inst/cohorts/101181.json (CORTICOSTEROIDS FOR SYSTEMIC USE ingredients, ATC H02AB, 365-day clean washout)` (custom); Outcome=`PhenotypeLibrary #990 (Bone Fracture — non-visit-restricted, 90-day episode gap); optional secondary #1221 (Osteoporosis)` (990)

#### `neuro_psych` (2 tasks)

- **IPCI-33 `depression_antidepressant_to_trd_1y`** (`1..365d`, `medication_initiation`, Grade **B**, `n=51,413`, `ev=1,990`, `3.87%`)
  - **Target:** Adults with newly recorded depression initiating a first-line antidepressant (SSRI/SNRI/TCA, no prior mania, bipolar disorder, psychosis, or dementia) *(Moment: Date of first antidepressant prescription within 365 days of newly recorded depressive disorder)*
  - **Outcome:** Treatment-resistant depression (TRD) proxy within 1 year: >=3 distinct antidepressants or augmentation with an antipsychotic (OHDSI PhenotypeLibrary #1009 definition) · **Top IPCI outcome:** `quetiapine 25 MG Delayed Release Or (30%)`
  - **Phenotypes (`both_ready`):** Target=`Adapt PhenotypeLibrary #1020 (Earliest event of Major depressive disorder, with NO occurrence of certain psychiatric disorder) indexed on first antidepressant dispensing` (1020); Outcome=`PhenotypeLibrary #1009 (Earliest event of Treatment resistant depression (TRD): >=3 distinct first-line antidepressants or antidepressant + antipsychotic/esketamine)` (1009)
- **IPCI-35 `herpes_zoster_to_phn_180d`** (`1..180d`, `longitudinal_trajectory`, Grade **B**, `n=64,757`, `ev=1,228`, `1.90%`)
  - **Target:** Adults with newly recorded acute herpes zoster (shingles) in primary care *(Moment: Date of first recorded acute herpes zoster episode (with 365-day clean window))*
  - **Outcome:** Postherpetic neuralgia (PHN) within 180 days (PHN diagnosis code or new neuropathic pain agent initiated/persisting 90-180 days post-zoster) · **Top IPCI outcome:** `Postherpetic neuralgia (100%)` · **M7:** PHN corroborated by neuropathic pain / analgesic Rx (gabapentinoids/TCAs/opioids/analgesics) within [-14..+30d]: 78.1%
  - **Phenotypes (`both_adapt`):** Target=`Custom Circe JSON: acute herpes zoster diagnosis (ICPC S70 / SNOMED 4740000 descendants) with 365d washout` (custom); Outcome=`Custom Circe JSON: PHN diagnosis code (SNOMED postherpetic neuralgia) OR Forbes CPRD proxy (new gabapentinoid/amitriptyline/lidocaine patch/neuropathic pain record at days 90-180 post-zoster without prior baseline use)` (custom)

#### `oncology_redflag` (3 tasks)

- **IPCI-23 `adults50_to_colorectal_cancer_5y`** (`1..1825d`, `general_pop_screening`, Grade **A**, `n=884,832`, `ev=8,911`, `1.01%`)
  - **Target:** Adults aged >=50 in Dutch primary care (SAS 1001 age>=50, uncapped) *(Moment: Routine primary care index after >=365d observation)*
  - **Outcome:** Incident colorectal cancer (colon, rectosigmoid, or rectal malignancy) · **Top IPCI outcome:** `Malignant tumor of colon (58%)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`SAS 1001 Adults with Age >= 50 DemographicCriteria (uncapped)` (custom); Outcome=`SAS 3004 Colorectal cancer + SNOMED 4180790 (colon), 37168850 (colorectal), 443390 (rectum) + descendants` (custom)
- **IPCI-24 `men50_to_prostate_cancer_5y`** (`1..1825d`, `general_pop_screening`, Grade **A**, `n=419,498`, `ev=7,803`, `1.86%`)
  - **Target:** Men aged >= 50 years at a routine primary care GP visit with no prior prostate cancer *(Moment: First qualifying GP visit at age >= 50 years (with >=365 days prior observation))*
  - **Outcome:** Incident primary malignant neoplasm of prostate within 5 years · **Top IPCI outcome:** `Malignant tumor of prostate (100%)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`Adapt local general-adult cohort /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json restricting to males aged >= 50 years at GP visit (sample_size=400000)` (custom); Outcome=`PhenotypeLibrary #1030 (Earliest event of Prostate cancer, among adult males)` (1030)
- **IPCI-25 `women40_to_breast_cancer_5y`** (`1..1825d`, `general_pop_screening`, Grade **A**, `n=641,985`, `ev=7,763`, `1.21%`)
  - **Target:** Women aged >= 40 years at a routine primary care GP visit with no prior breast cancer *(Moment: First qualifying GP visit at age >= 40 years (with >=365 days prior observation))*
  - **Outcome:** Incident primary malignant neoplasm of breast within 5 years · **Top IPCI outcome:** `Malignant tumor of breast (90%)`
  - **Phenotypes (`one_ready_one_adapt`):** Target=`Adapt local general-adult cohort /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json restricting to females aged >= 40 years at GP visit (sample_size=400000)` (custom); Outcome=`PhenotypeLibrary #991 (Breast cancer Malignant tumor of breast: earliest event)` (991)

#### `renal_lab` (3 tasks)

- **IPCI-29 `lab_ckd3_to_ckd_progression_3y`** (`1..1095d`, `lab_threshold_heavy`, Grade **A**, `n=108,782`, `ev=2,667`, `2.45%`)
  - **Target:** Adults with lab-defined CKD Stage 3 (baseline eGFR 30-59 mL/min/1.73m2, no prior eGFR < 15 or KRT) *(Moment: First qualifying outpatient eGFR 30-59 mL/min/1.73m2 measurement (confirmed by a second eGFR < 60 >=90d prior or incident stage 3))*
  - **Outcome:** CKD progression composite: >=40% eGFR decline from baseline, sustained eGFR < 15 mL/min/1.73m2, or kidney replacement therapy (dialysis/transplant) · **Top IPCI outcome:** `Glomerular filtration rate/1.73 sq  (69%)` · **M7:** Baseline eGFR formula mix: Glomerular filtration rate/1.73 sq  (n=3051, p50=56.0); Glomerular filtration rate/1.73 sq  (n=2715, p50=55.0); Glomerular filtration rate/1.73 sq  (n=10, p50=52.5); Glomerular filtration rate/1.73 sq  (n=1, p50=57.0)
  - **Phenotypes (`lab_or_custom_rule`):** Target=`Lab rule: outpatient eGFR 30-59 mL/min/1.73m2 (pure lab-defined stage 3 avoids PhenotypeLibrary #923 future-confirmation lookahead and diagnosis-code bias)` (custom); Outcome=`Lab rule (>=40% relative eGFR decline from index value or sustained eGFR < 15) OR PhenotypeLibrary #930 (Persons with end stage renal disease)` (930)
- **IPCI-30 `lab_ckd3_to_hyperkalemia_lab_3y`** (`1..1095d`, `lab_threshold_heavy`, Grade **A**, `n=131,002`, `ev=2,445`, `1.87%`) · **Cross-DB:** `mimic_admit_to_hyperkalemia_30d`
  - **Target:** Adults with lab-defined CKD Stage 3 (first eGFR 30-59.9 mL/min/1.73m2 across 5 IPCI LOINCs) *(Moment: First qualifying eGFR measurement in [30, 59.9] after >=365d observation)*
  - **Outcome:** Lab-defined hyperkalemia (serum potassium LOINC 3005456 >= 5.5 mmol/L) · **Top IPCI outcome:** `Potassium [Moles/volume] in Blood (100%)` · **M7:** Outcome K+ (LOINC 3005456): 100.0% mmol/L (unit 8753), quantiles p05=5.50 / p50=5.60 / p95=6.22 mmol/L (prior K+>=5.5 excluded at baseline)
  - **Phenotypes (`lab_or_custom_rule`):** Target=`Lab CKD Stage 3 Circe JSON (first eGFR 30-59.9 across 5 IPCI LOINCs)` (custom); Outcome=`Lab Hyperkalemia Circe JSON (LOINC 3005456 serum potassium 5.5-12.0 mmol/L)` (custom)
- **IPCI-31 `t2dm_egfr60_to_lab_ckd_5y`** (`1..1825d`, `lab_threshold_heavy`, Grade **A**, `n=78,589`, `ev=4,696`, `5.97%`)
  - **Target:** Adults with type 2 diabetes and baseline eGFR >= 60 mL/min/1.73m2 (no prior sustained eGFR < 60 or KRT) *(Moment: First qualifying outpatient eGFR >= 60 measurement on or after T2DM diagnosis/treatment)*
  - **Outcome:** Lab-defined incident CKD (sustained eGFR < 60 mL/min/1.73m2 on >=2 outpatient measurements >=90 days apart) · **Top IPCI outcome:** `Glomerular filtration rate/1.73 sq  (67%)` · **M7:** Baseline eGFR formula mix: Glomerular filtration rate/1.73 sq  (n=3021, p50=76.8); Glomerular filtration rate/1.73 sq  (n=2605, p50=88.1); Glomerular filtration rate/1.73 sq  (n=11, p50=78.0)
  - **Phenotypes (`lab_or_custom_rule`):** Target=`Adapt PhenotypeLibrary #1032 (Earliest event of Type 2 Diabetes Mellitus (DM), with no type 1 or secondary DM) + baseline eGFR >= 60 mL/min/1.73m2 measurement rule` (1032); Outcome=`Lab rule: two outpatient eGFR measurements < 60 mL/min/1.73m2 separated by >=90 days (or CKD-EPI computed from serum creatinine if direct eGFR missing)` (custom)

#### `respiratory` (5 tasks)

- **IPCI-01 `cap_to_mortality_30d`** (`1..30d`, `acute_inpatient_physiology`, Grade **A**, `n=118,716`, `ev=1,880`, `1.58%`) · **Cross-DB:** `mimic_pneumonia_to_mort_30d`
  - **Target:** Adults aged >=18 with newly recorded community-acquired pneumonia episode in primary care (365-day prior observation, 30-day pneumonia washout) *(Moment: Date of GP pneumonia diagnosis (acute CAP presentation))*
  - **Outcome:** All-cause mortality within 30 days · **Top IPCI outcome:** `(death/visit/lab)`
  - **Phenotypes (`both_ready`):** Target=`PhenotypeLibrary #1261 (Acute Typical Pneumonia, v=0) or local /home/egill/projects/IpciBenchmark/cohorts/outcome/Incident_COPD_to_Pneumonia_3y_outcome.json (with 365d obs, 30d washout, age >=18)` (1261); Outcome=`PhenotypeLibrary #25 (All cause mortality, v=0) / OMOP Death table / local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/3014.json` (25)
- **IPCI-07 `copd_to_mortality_1y`** (`1..365d`, `longitudinal_trajectory`, Grade **A**, `n=54,687`, `ev=2,739`, `5.01%`) · **Cross-DB:** `mimic_copd_to_mort_or_readmit_90d`
  - **Target:** Adults aged >=18 (or >=35) with recorded COPD (365-day prior observation) *(Moment: Recorded COPD diagnosis in primary care)*
  - **Outcome:** All-cause mortality within 1 year · **Top IPCI outcome:** `(death/visit/lab)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1003.json (COPD >=18y, 365d obs) or PhenotypeLibrary #1271 (Chronic obstructive pulmonary disease (COPD), v=0)` (1271; 1263); Outcome=`PhenotypeLibrary #25 (All cause mortality, v=0) / OMOP Death table / local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/3014.json` (25)
- **IPCI-11 `adults_to_copd_3y`** (`1..1095d`, `general_pop_screening`, Grade **A**, `n=2,004,911`, `ev=20,342`, `1.01%`)
  - **Target:** General primary-care adults aged >=18 without prior COPD *(Moment: Observation period entry >=18y (SignalAdaptiveStudy 1001.json))*
  - **Outcome:** Incident GP-recorded COPD diagnosis (SignalAdaptiveStudy 2004.json) · **Top IPCI outcome:** `Chronic obstructive pulmonary disea (100%)`
  - **Phenotypes (`both_ready`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1001.json (General adults >=18 observation period)` (custom); Outcome=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/2004.json (cf. PhenotypeLibrary #1271 Chronic obstructive pulmonary disease (COPD))` (1271)
- **IPCI-16 `copd_to_acute_exacerbation_180d`** (`14..193d`, `longitudinal_trajectory`, Grade **A**, `n=54,688`, `ev=10,071`, `18.41%`) · **Cross-DB:** `mimic_copd_to_mort_or_readmit_90d`
  - **Target:** Adults with recorded COPD (365-day prior observation) *(Moment: Recorded COPD diagnosis (or stable COPD GP encounter))*
  - **Outcome:** Moderate-to-severe acute COPD exacerbation within 180 days (oral corticosteroid and/or respiratory antibiotic burst with COPD/LRTI code, or COPD exacerbation code/admission) · **Top IPCI outcome:** `prednisolone 30 MG Oral Tablet (57%)` · **M7:** Within +/-14d of steroid Rx: 86.6% resp dx/inhaler/abx (59.4% resp dx); 3.8% non-resp steroid dx (gout/RA/PMR/IBD)
  - **Phenotypes (`one_ready_one_adapt`):** Target=`Local /home/egill/github/SignalAdaptiveStudy/inst/cohorts/1003.json or PhenotypeLibrary #1271 (Chronic obstructive pulmonary disease (COPD), v=0) / #1263 (COPD without asthma, v=0)` (1271; 1263); Outcome=`Custom GP-compatible AECOPD JSON: acute COPD exacerbation diagnosis code OR short-course systemic prednisolone (ATC H02AB, <=14d) +/- doxycycline/amoxicillin-clavulanate in COPD patients (NOT inpatient-only!)` (1271)
- **IPCI-18 `asthma_to_severe_exacerbation_1y`** (`14..378d`, `longitudinal_trajectory`, Grade **A**, `n=48,208`, `ev=4,944`, `10.26%`)
  - **Target:** Adults aged >=18 with recorded asthma (excluding comorbid COPD if using narrow cohort; 365-day prior observation) *(Moment: Recorded asthma diagnosis (or annual review / controller therapy index))*
  - **Outcome:** Severe asthma exacerbation within 1 year (short course of systemic/oral corticosteroids for asthma or asthma-related ED/hospitalization) · **Top IPCI outcome:** `prednisolone 30 MG Oral Tablet (55%)` · **M7:** Within +/-14d of steroid Rx: 81.8% resp dx/inhaler/abx (53.4% resp dx); 3.0% non-resp steroid dx (gout/RA/PMR/IBD)
  - **Phenotypes (`one_ready_one_adapt`):** Target=`PhenotypeLibrary #334 (Asthma, v=0) or #27 (Asthma without COPD, v=0); also local screening 200037.json` (334; 27); Outcome=`Custom GP-compatible severe exacerbation JSON: systemic oral corticosteroid burst (prednisolone/prednisone <=14d supply, ATC H02AB, excluding chronic maintenance steroid users) linked to respiratory/asthma encounter or asthma hospitalization (adapt local 200079.json which is hospital-only!)` (334)

---

## 3. Secondary / Backup IPCI Tasks (5 Grade-A Tasks)

Clinically strong Grade-A GP models that fell just short of primary held-out event power on `duckyS.duckdb` (`432`–`921` events) or overlap a stronger primary task:

| ID | Task ID | Domain | TAR (d) | IPCI Pop | IPCI Events | Rate (%) | Verdict | Named Score / Precedent | Notes |
|---|---|---|---:|---:|---:|---:|---|---|---|
| IPCI-36 | `anemia_to_colorectal_cancer_1y` | `oncology_redflag` | `1..365` | 78,734 | 807 | 1.02 | `UNDERPOWERED` | [PMID 26911814](https://pubmed.ncbi.nlm.nih.gov/26911814/) — ColonFlag / IDIOM score / QCancer Colorectal | Clinically high-value red-flag oncology task, but modest IPCI event count (807 total events -> secondary power tier). Note 3003.json uses diagnosis-coded anemia |
| IPCI-37 | `af_oac_to_gi_bleed_3y` | `cardiovascular` | `1..1095` | 22,844 | 921 | 4.03 | `UNDERPOWERED` | [PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/) — QBleed / HAS-BLED / Qazi AF OAC Bleeding Model (SAR-108) / AF-BLEED | CLASSIC IPCI INPATIENT-FILTER TRAP RESOLVED: SAR-108 (50,870 AF+OAC starters) recorded 3,470 deaths_at_risk in 1y yet only 61 GI bleeds solely because Phenotype |
| IPCI-38 | `cirrhosis_to_decompensation_or_mortality_3y` | `gi_hepatic` | `1..1095` | 2,645 | 573 | 21.66 | `UNDERPOWERED` | [PMID 35007409](https://pubmed.ncbi.nlm.nih.gov/35007409/) — EPOD Score (Schneider et al. 2022) / ALBI-FIB-4 (Guha et al. 2019; SAR N57) | PhenotypeLibrary #710 has restrictedByVisit=0, proc=0; note '#710 Cirrhosis of liver or its sequela' includes sequelae codes, so strictly exclude patients whose |
| IPCI-39 | `new_t2dm50_to_pancreatic_cancer_3y` | `oncology_redflag` | `1..1095` | 103,754 | 432 | 0.42 | `UNDERPOWERED` | [PMID 27923728](https://pubmed.ncbi.nlm.nih.gov/27923728/) — Boursi PDA Model (2017) / Clift QResearch Model (2024) / END-PAC (SAR N21) | Included transparently as a clinically landmark Grade A red-flag backup task with explicit power caveat. Key biology/confounding note: paraneoplastic pancreatog |
| IPCI-40 | `tia_to_ischemic_stroke_90d` | `cardiovascular` | `1..90` | 19,168 | 707 | 3.69 | `UNDERPOWERED` | [PMID 17258668](https://pubmed.ncbi.nlm.nih.gov/17258668/) — ABCD2 Score (N51) / Canadian TIA Score | Classic Grade A short-horizon (90d) neurological/vascular benchmark with strong MIMIC-IV pairing. TWO IPCI CAVEATS: (1) Both PhenotypeLibrary #956 (TIA) and #94 |

---

## 4. Hold / Discuss IPCI Tasks (9 Tasks)

Excluded from the primary GP slate due to confounding flags, early-event spikes, empty phenotypes on IPCI, or Grade-D (no published prediction-model precedent):

| ID | Task ID | Domain | Grade | IPCI Pop | IPCI Events | Verdict | Reason / Notes |
|---|---|---|:---:|---:|---:|---|---|
| IPCI-41 | `cvd_betablocker_to_mdd_1y` | `neuro_psych` | **A** | 41,800 | 357 | `CONFOUNDING_FLAG` | Both PhenotypeLibrary #1036 and #199 have restrictedByVisit=0, proc=0. Note that Jin et al. required >=30d continuous beta-blocker exposure (easily implemented as min era length or dropped to pure int |
| IPCI-42 | `osteoporosis_to_hip_fracture_3y` | `msk_geriatric` | **A** | 27,442 | 307 | `CONFOUNDING_FLAG` | PhenotypeLibrary #1221 has restrictedByVisit=0, proc=0; SAS 2007.json is ConditionOccurrence-only and already ran cleanly on IPCI. Critical caveat from dryRun: 11,664 of 41,223 osteoporosis patients h |
| IPCI-43 | `haematuria_to_urinary_tract_cancer_1y` | `oncology_redflag` | **A** | 36,012 | 1,007 | `EARLY_SPIKE_REVIEW` | PhenotypeLibrary #989, #1003, and #1028 all have restrictedByVisit=0, proc=0. Two IPCI caveats: (1) ICPC U06 ('Haematuria') does not always distinguish visible/macroscopic vs non-visible/microscopic h |
| IPCI-44 | `ckd_or_raasi_to_hyperkalemia_lab_1y` | `renal_lab` | **A** | 127,021 | 598 | `CONFOUNDING_FLAG` | PhenotypeLibrary #940 has restrictedByVisit=0 and includes both ConditionOccurrence and Measurement (K+ >5.6 mmol/L, easily tuned to >=5.5 mmol/L). Guard against pseudohyperkalemia from hemolyzed GP p |
| IPCI-45 | `first_vte_to_recurrent_vte_3y` | `cardiovascular` | **A** | 37,310 | 5,957 | `CONFOUNDING_FLAG` | Dutch Utrecht flagship model (VTE-PREDICT) with direct cross-DB transferability to MIMIC-IV. MAIN IPCI CODING CHALLENGE: distinguishing true recurrent VTE from routine follow-up coding of the index VT |
| IPCI-46 | `mental_disorder_to_psychosis_2y` | `neuro_psych` | **A** | 0 | 0 | `PHENOTYPE_EMPTY` | Distinct from excluded failed task MDD_to_bipolar_1y in both broader transdiagnostic target and psychotic-disorder outcome (2y horizon). Ensure organic psychoses/delirium (ICPC P71) and dementia are e |
| IPCI-47 | `heart_failure_to_copd_3y` | `respiratory` | **D** | — | — | `NOT_RUN` | Honest Grade D precedent and major methodological red flags: (1) no published clinical prediction model or risk-based guideline; (2) severe competing mortality (10,894 deaths vs 1,363 COPD events = 8: |
| IPCI-48 | `hypertension_to_copd_3y` | `respiratory` | **D** | — | — | `NOT_RUN` | Honest Grade D precedent: hypertension is not a causal pathway or clinical decision trigger for COPD screening (shared age/smoking confounding only; general adult COPD prediction is already covered by |
| IPCI-49 | `incident_copd_to_pneumonia_3y` | `respiratory` | **D** | — | — | `NOT_RUN` | Honest Grade D precedent: while pneumonia in COPD is clinically important (especially for ICS risk-benefit), no validated multivariable clinical risk prediction model exists for incident outpatient CA |

---

## 5. Appendix: Additional GP-Viable Tasks Screened `PASS_V3` on IPCI (from US Big-Six Waves 1–2)

While screening the US Big-Six catalogue (`44` Wave-1 + `53` Wave-2 tasks) on IPCI `duckyS.duckdb` as a sanity check, these **6 tasks** also achieved `PASS_V3` directly in Dutch primary care:

| Wave | Task ID | TAR (d) | IPCI Pop | IPCI Events | Rate (%) | Early Ratio | Site+Yr AUC | Relation to IPCI Primary Slate |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Wave 1 | `big6_np_mdd_antidepressant_to_trd_1y` | `1..365` | 51,401 | 1,990 | 3.87 | 2.37 | 0.618 | Matches `IPCI-33` (`depression_antidepressant_to_trd_1y`) |
| Wave 2 | `big6_mrgi_05_prediabetes_to_incident_t2dm_3y` | `30..1095` | 36,567 | 1,920 | 5.25 | 3.13 | 0.687 | **New GP candidate** (complements `IPCI-05` `adults_to_t2dm_1y`) |
| Wave 2 | `big6_idrs_peds_wheeze_eczema_asthma_5y` | `90..1825` | 12,744 | 962 | 7.55 | 0.47 | 0.607 | **New pediatric GP candidate** (adds pediatrics to GP slate) |
| Wave 2 | `big6_cv_hf_discharge_to_mortality_1y` | `1..365` | 3,201 | 939 | 29.34 | 1.85 | 0.554 | Post-discharge variant of `IPCI-04` (`hf_to_mortality_1y`) |
| Wave 2 | `big6_onc_cancer_systemic_to_mortality_180d` | `1..180` | 6,224 | 689 | 11.07 | 0.03 | 0.558 | **New GP oncology mortality task** (GP-recorded systemic antineoplastics) |
| Wave 2 | `big6_onc_aml_to_mortality_1y` | `1..365` | 545 | 262 | 48.07 | 0.96 | 0.505 | **New GP hematology mortality task** (smaller `n=545`, `48.1%` 1y mortality) |
