# IPCI (Dutch General Practice) Prediction Task Catalogue

A curated, ready-to-run catalogue of **35 primary-care clinical prediction tasks** validated live on **IPCI version S** (Dutch General Practice OMOP CDM), packaged with pre-compiled OHDSI Circe JSONs and multi-dialect SQL in both **Python** (`prediction_task_catalogue`, `v0.6.0`, zero external dependencies) and **R** (`PredictionTaskCatalogue`).

- **Primary Recommended Slate (`setting = "general_practice"`, aliases `"primary_care"`, `"gp"`, `"ipci"`):** **35 tasks** — **`35 / 35 PASS_V3`** on IPCI version S (`31` Grade A, `4` Grade B; `1,228`–`84,479` events per task; **0 look-ahead targets**), ranked **#1 to #35** so you can start at the top.
- **Single source of truth for cohorts:** All `52` unique cohort JSONs & pre-compiled OHDSI SQL scripts (`12` unmodified stock OHDSI PhenotypeLibrary cohorts + `40` GP-adapted / Erasmus MC OHDSI / lab-rule cohorts) are bundled directly inside the package — **no PhenotypeLibrary or CirceR installation required at runtime**.
- **Secondary / Backup (`5` Grade-A tasks) & Hold / Excluded (`9` tasks):** Documented in Sections 6–7 for transparency.
- **Companion spreadsheet (CSV):** `data/confirmatory_selection/ipci_gp_tasks_only.csv`

---

## 1. Quickstart: Grab Any Task in Python or R

### Python API (`pip install .` — primary API, zero external dependencies)
```bash
# Install from GitHub or repo root
pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
```
```python
import prediction_task_catalogue as ptc

# 1. List available care settings and browse the 35 General Practice tasks (ranked #1 -> #35)
ptc.list_settings()
tasks = ptc.get_tasks("general_practice")
top_task = tasks[0]  # #1: af_to_mortality_1y (100% stock PL #405 -> #25)

# 2. Pull the Circe JSON (dict or str) and pre-compiled OHDSI SQL directly
target_cohort, outcome_cohort = ptc.get_task_cohorts("af_to_mortality_1y")
target_json = target_cohort.json   # parsed Python dict ready for Circe / ATLAS / prognos
target_sql  = target_cohort.sql    # parameterized OHDSI SQL

# 3. Or export JSON + SQL files + CSV manifests to a local directory in one line
ptc.export_cohorts("./gp_task1", setting="general_practice", only_tasks=["af_to_mortality_1y"])
```
*CLI included:* `ptc-catalogue settings` · `ptc-catalogue tasks --setting general_practice --top 10` · `ptc-catalogue show af_to_mortality_1y` · `ptc-catalogue export --setting general_practice --tasks af_to_mortality_1y --out ./out`

### R API (companion `CohortGenerator` / `PatientLevelPrediction`-ready API)
```r
# Install from repo root
install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")

library(PredictionTaskCatalogue)
listCatalogueSettings()
tasks   <- getCatalogueTasks(setting = "general_practice")                 # ranked #1 -> #35
cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
# `cohorts` is directly CohortGenerator::generateCohortSet()-compatible (cohortId, cohortName, json, sql)

# Or dump the raw .json / .sql files to disk
exportCatalogueCohorts("./gp_task1", setting = "general_practice", onlyTasks = "af_to_mortality_1y")
```

---

## 2. How to Read This Catalogue

### Literature Precedent Grades
| Grade | Meaning | Examples in IPCI Slate |
|:---:|---|---|
| **A** | Published clinical prediction model with **external validation** (established clinical risk score or multi-database OHDSI benchmark matching target & horizon). | GARFIELD-AF, MAGGIC, SCORE2, QFracture, QDiabetes, QCancer, BARC, QMortality, CRB-65, SMART2, KFRE |
| **B** | Published clinical prediction model with **internal validation** or established real-world primary-care / OHDSI benchmark. | OHDSI TRD, LUTIRE recurrent UTI, FeederNet steroid fracture, CPRD PHN |
| **D** | No validated clinical prediction model precedent in the literature (comorbidity pairs only). | Excluded from the primary slate (Section 6) |

### IPCI Version S Quality Diagnostics (`PASS_V3`)
Every task in the 35-task primary slate passed all automated **TaskDiagnosticsV3** checks on **IPCI version S** (aggregate-only, `minCellCount = 5`):
- **Zero Look-Ahead Targets:** Programmatically verified that target cohort inclusion criteria never peek past index Day 0.
- **Early Ratio (`< 5.0`):** Ratio of the outcome incidence rate during Days 1–7 of the time-at-risk (TAR) window to the rest of the window. Values near `1`–`3` confirm outcomes are genuine incident events rather than day-0 diagnostic workup or coding re-labeling.
- **Site + Year AUC (`< 0.70`):** Cross-validated AUROC of a trivial model using *only* GP practice ID and calendar year to predict the outcome. Values `< 0.70` confirm that practice-level coding heterogeneity or calendar-time drift does not artificially inflate discrimination.
- **Zero Sites (%):** Percentage of IPCI GP practices with zero observed outcome events. Low percentages confirm broad multi-practice capture.

### Phenotype Provenance (Where the Cohort JSONs Came From)
All cohort JSONs and pre-compiled SQL files live inside `pkg/inst/cohorts/` (shared automatically by both the R and Python packages). Each cohort's exact provenance is labeled in the table below:
- **Stock PL `#<id>` (`12` cohorts; `4` tasks use Stock PL for both Target & Outcome, `10` use Stock PL for one side):** Unmodified cohort definitions directly from **OHDSI PhenotypeLibrary v3.37.0** (preserving their original PhenotypeLibrary IDs, e.g., `#25`, `#405`, `#864`, `#990`, `#991`, `#1009`, `#1020`, `#1030`, `#1071`).
- **Erasmus MC OHDSI / GP JSON (`#94xxx`):** Validated Circe JSONs reused from prior Erasmus MC OMOP primary-care studies (`SignalAdaptiveStudy` / `IpciBenchmark`).
- **GP-Adapted Circe JSON (`#94xxx`):** PhenotypeLibrary or clinical cohorts adapted for Dutch general practice (for example: removing inpatient-only `restrictedByVisit = 1` constraints so GP diagnoses fire, stripping future confirmation look-ahead, or adding age/sex entry filters such as `age >= 50`).
- **Custom Lab Circe JSON / Custom OHDSI SQL (`#94xxx`):** Lab-threshold cohorts defined on outpatient eGFR / HbA1c / serum potassium measurements (`34/35` tasks are pure Circe JSON; `#31` `lab_ckd3_to_ckd_progression_3y` uses a verified 8-dialect OHDSI SQL script for its `>=40%` patient-relative eGFR drop outcome because Circe cannot express baseline-relative lab drops).

### Recommended Ranking Tiers (`#1` → `#35`)
Tasks are ordered top-to-bottom by overall plug-and-play quality so that **if you want to try just one task first, you can start at `#1`**:
- **Tier 1 — Flagship Start-Here (`12` tasks, `#1–#12`):** Grade A external validation, pure Circe JSON, `>=2,400` events on IPCI version S, lowest site/year confounding (`Site+Year AUC < 0.64`), clean `Early Ratio <= 2.5`, and `<5%` zero-event practices. Tasks `#1–#3` use **100% stock OHDSI PhenotypeLibrary** cohorts for both target and outcome.
- **Tier 2 — Strong Core GP (`15` tasks, `#13–#27`):** Grade A pure Circe JSON tasks spanning diabetes complications, oncology screening, respiratory exacerbations, anticoagulation bleeding, liver cirrhosis, and acute CAP.
- **Tier 3 — Lab-Defined GP (`4` tasks, `#28–#31`):** Grade A outpatient laboratory-threshold renal and glycemic tasks.
- **Tier 4 — Grade-B Real-World GP (`4` tasks, `#32–#35`):** Strong real-world primary-care benchmarks (recurrent UTI, steroid fracture, TRD, postherpetic neuralgia).

---

## 3. Start Here: Top 5 Flagship Tasks

| Rank | Task ID | Cohorts (`T → O`) | TAR (d) | IPCI Events | Site+Yr AUC | Why Start Here |
|:---:|---|---|---:|---:|---:|---|
| **#1** | `af_to_mortality_1y` | `405 → 25` | `1..365` | 3,424 | 0.569 | **100% Stock PhenotypeLibrary** (`#405 → #25`), GARFIELD-AF (Grade A), lowest confounding (`0.569`), zero setup friction. |
| **#2** | `dementia_to_mortality_1y` | `864 → 25` | `1..365` | 2,483 | 0.572 | **100% Stock PhenotypeLibrary** (`#864 → #25`), Deardorff model (Grade A), ultra-clean `Early Ratio = 0.26` and `Site+Yr AUC = 0.572`. |
| **#3** | `adults_to_incident_af_6m` | `1071 → 405` | `1..180` | 3,764 | 0.634 | **100% Stock PhenotypeLibrary** (`#1071 → #405`), UCHealth OMOP AF benchmark (Grade A), general-population 6-month screening. |
| **#4** | `adults40_to_ascvd_mace_5y` | `94029 → 94028` | `1..1825` | 84,479 | 0.624 | SCORE2 landmark CVD prevention benchmark (Grade A), highest power (`84,479` events, `0.7%` zero sites, `Early Ratio = 0.51`). |
| **#5** | `hf_to_mortality_1y` | `94002 → 25` | `1..365` | 7,764 | 0.583 | MAGGIC Heart Failure Score (Grade A), `7,764` events (`17.3%` rate), broadest practice coverage (`0.3%` zero sites), `Site+Yr AUC = 0.583`. |

---

## 4. Complete Ranked Primary IPCI / GP Slate (`#1`–`#35` — All `PASS_V3` on IPCI Version S)

| Rank | Tier | Task ID | Domain | Cohorts (`T → O`) | TAR (d) | Grade | IPCI Pop | IPCI Events | Rate (%) | Early Ratio | Site+Yr AUC | Zero Sites (%) | Provenance (`T` / `O`) | Precedent |
|:---:|---|---|---|---:|---:|:---:|---:|---:|---:|---:|---:|---:|---|---|
| **1** | T1 Flagship | `af_to_mortality_1y` | `cardiovascular` | `405→25` | `1..365` | **A** | 50,997 | 3,424 | 6.71 | 0.48 | 0.569 | 2.6 | Stock PL #405 / Stock PL #25 | [PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/) — GARFIELD-AF Integrated Risk Tool (and ABC-death score) |
| **2** | T1 Flagship | `dementia_to_mortality_1y` | `msk_geriatric` | `864→25` | `1..365` | **A** | 27,311 | 2,483 | 9.09 | 0.26 | 0.572 | 2.9 | Stock PL #864 / Stock PL #25 | [PMID 36156062](https://pubmed.ncbi.nlm.nih.gov/36156062/) — Deardorff Dementia Mortality Model (2022) / Haaksma Survival Time Tool (2020) / ADEPT |
| **3** | T1 Flagship | `adults_to_incident_af_6m` | `cardiovascular` | `1071→405` | `1..180` | **A** | 2,081,577 | 3,764 | 0.18 | 0.99 | 0.634 | 1.1 | Stock PL #1071 / Stock PL #405 | [PMID 31951272](https://pubmed.ncbi.nlm.nih.gov/31951272/) — UCHealth OMOP CDM Incident AF Prediction Study |
| **4** | T1 Flagship | `adults40_to_ascvd_mace_5y` | `cardiovascular` | `94029→94028` | `1..1825` | **A** | 1,211,426 | 84,479 | 6.97 | 0.51 | 0.624 | 0.7 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 34120177](https://pubmed.ncbi.nlm.nih.gov/34120177/) — SCORE2 (ESC European CVD algorithm) / QRISK3 |
| **5** | T1 Flagship | `hf_to_mortality_1y` | `cardiovascular` | `94002→25` | `1..365` | **A** | 44,918 | 7,764 | 17.28 | 0.80 | 0.583 | 0.3 | Erasmus MC OHDSI JSON / Stock PL #25 | [PMID 23095984](https://pubmed.ncbi.nlm.nih.gov/23095984/) — MAGGIC Heart Failure Risk Score / Seattle Heart Failure Model |
| **6** | T1 Flagship | `older_adults65_to_mortality_1y` | `msk_geriatric` | `94017→25` | `1..365` | **A** | 411,701 | 12,133 | 2.95 | 0.00 | 0.603 | 1.0 | GP-Adapted Circe JSON / Stock PL #25 | [PMID 28931509](https://pubmed.ncbi.nlm.nih.gov/28931509/) — QMortality (Hippisley-Cox & Coupland 2017) / Electronic Frailty Index (eFI, Clegg et al. 2016) |
| **7** | T1 Flagship | `adults50_to_major_osteoporotic_fracture_5y` | `msk_geriatric` | `94022→94023` | `1..1825` | **A** | 879,991 | 29,375 | 3.34 | 0.83 | 0.626 | 0.8 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/) — QFracture (Hippisley-Cox & Coupland 2012) / FRAX |
| **8** | T1 Flagship | `pad_to_mace_3y` | `cardiovascular` | `94027→94028` | `1..1095` | **A** | 30,467 | 4,549 | 14.93 | 1.07 | 0.587 | 1.4 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 35165703](https://pubmed.ncbi.nlm.nih.gov/35165703/) — SMART2 Risk Score / SMART-REACH / Ross EHR PAD-MACE (OHDSI Stream C) |
| **9** | T1 Flagship | `copd_to_mortality_1y` | `respiratory` | `94005→25` | `1..365` | **A** | 54,687 | 2,739 | 5.01 | 0.42 | 0.581 | 3.7 | Erasmus MC OHDSI JSON / Stock PL #25 | [PMID 30947728](https://pubmed.ncbi.nlm.nih.gov/30947728/) — BARC index (primary care 1y COPD mortality) / ADO index |
| **10** | T1 Flagship | `women40_to_breast_cancer_5y` | `oncology_redflag` | `94026→991` | `1..1825` | **A** | 641,985 | 7,763 | 1.21 | 1.03 | 0.638 | 3.5 | GP-Adapted Circe JSON / Stock PL #991 | [PMID 43052333](https://pubmed.ncbi.nlm.nih.gov/43052333/) — Gail / BCSC / BOADICEA / IBIS (Tyrer-Cuzick) Dutch External Validation & QCancer |
| **11** | T1 Flagship | `incident_t2dm_to_hf_5y` | `metabolic_endocrine` | `94012→94007` | `1..1825` | **A** | 113,149 | 5,101 | 4.51 | 2.01 | 0.632 | 3.4 | Erasmus MC GP JSON / Erasmus MC GP JSON | [PMID 31519694](https://pubmed.ncbi.nlm.nih.gov/31519694/) — WATCH-DM risk score (and TRS-HFDM) |
| **12** | T1 Flagship | `incident_t2dm_to_af_5y` | `cardiovascular` | `94012→94013` | `1..1825` | **A** | 112,106 | 4,733 | 4.22 | 2.04 | 0.633 | 3.5 | Erasmus MC GP JSON / Erasmus MC GP JSON | [PMID 32291091](https://pubmed.ncbi.nlm.nih.gov/32291091/) — ACCORD Diabetes 5-year AF Risk Score (and HARMS2-AF / CHARGE-AF in broader community) |
| **13** | T2 Core | `copd_to_acute_exacerbation_180d` | `respiratory` | `94005→94016` | `14..180` | **A** | 54,688 | 10,071 | 18.41 | 2.63 | 0.609 | 0.2 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 32178776](https://pubmed.ncbi.nlm.nih.gov/32178776/) — ACCEPT / ACCEPT 3.0-UK / Bertens Dutch Primary Care COPD Exacerbation Model |
| **14** | T2 Core | `adults_to_copd_3y` | `respiratory` | `94003→94011` | `1..1095` | **A** | 2,004,911 | 20,342 | 1.01 | 1.61 | 0.658 | 1.0 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 24841327](https://pubmed.ncbi.nlm.nih.gov/24841327/) — Kotz GP-recorded COPD Risk Prediction Model |
| **15** | T2 Core | `adults50_to_colorectal_cancer_5y` | `oncology_redflag` | `94022→94024` | `1..1825` | **A** | 884,832 | 8,911 | 1.01 | 1.19 | 0.641 | 2.2 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 22520670](https://pubmed.ncbi.nlm.nih.gov/22520670/) — QCancer-Colorectal (Hippisley-Cox & Coupland 2012 BJGP; UK Biobank 2022 BMJ) |
| **16** | T2 Core | `adults_to_t2dm_1y` | `metabolic_endocrine` | `94003→94004` | `1..365` | **A** | 1,967,495 | 14,257 | 0.72 | 1.15 | 0.664 | 0.7 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 29158232](https://pubmed.ncbi.nlm.nih.gov/29158232/) — QDiabetes-2018 (and FINDRISC) |
| **17** | T2 Core | `men50_to_prostate_cancer_5y` | `oncology_redflag` | `94025→1030` | `1..1825` | **A** | 419,498 | 7,803 | 1.86 | 1.51 | 0.646 | 2.4 | GP-Adapted Circe JSON / Stock PL #1030 | [PMID 33875417](https://pubmed.ncbi.nlm.nih.gov/33875417/) — QResearch Asymptomatic Prostate Cancer Risk Algorithm (Hippisley-Cox & Coupland 2021) / QCancer |
| **18** | T2 Core | `incident_htn_to_hf_3y` | `cardiovascular` | `94006→94007` | `1..1095` | **A** | 276,109 | 6,072 | 2.20 | 2.56 | 0.622 | 2.5 | Erasmus MC GP JSON / Erasmus MC GP JSON | [PMID 28465299](https://pubmed.ncbi.nlm.nih.gov/28465299/) — HOMAGE HF risk model (externally validated in hypertensive ASCOT) / ANBP2 hypertensive HF model / PCP-HF |
| **19** | T2 Core | `t2dm_to_stroke_5y` | `metabolic_endocrine` | `94008→94015` | `1..1825` | **A** | 113,647 | 3,943 | 3.47 | 2.15 | 0.621 | 5.2 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 38987773](https://pubmed.ncbi.nlm.nih.gov/38987773/) — CHIME / UKPDS-OM2 / RECODe OMOP CDM Adaptation |
| **20** | T2 Core | `cap_to_mortality_30d` | `respiratory` | `94001→25` | `1..30` | **A** | 118,716 | 1,880 | 1.58 | — | 0.618 | 7.4 | Erasmus MC GP JSON / Stock PL #25 | [PMID 12728155](https://pubmed.ncbi.nlm.nih.gov/12728155/) — CRB-65 / CURB-65 Severity Score |
| **21** | T2 Core | `adults_to_hip_fracture_3y` | `msk_geriatric` | `94003→94010` | `1..1095` | **A** | 2,029,388 | 3,805 | 0.19 | 0.67 | 0.661 | 5.1 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/) — QFracture-2012 (and FRAX) |
| **22** | T2 Core | `asthma_to_severe_exacerbation_1y` | `respiratory` | `94018→94016` | `14..365` | **A** | 48,208 | 4,944 | 10.26 | 3.43 | 0.630 | 1.2 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 27044486](https://pubmed.ncbi.nlm.nih.gov/27044486/) — Loymans Primary Care Severe Asthma Exacerbation Model (N60) |
| **23** | T2 Core | `incident_t2dm_to_mi_3y` | `cardiovascular` | `94008→94009` | `1..1095` | **A** | 112,542 | 2,144 | 1.91 | 2.43 | 0.612 | 8.4 | Erasmus MC OHDSI JSON / Erasmus MC OHDSI JSON | [PMID 37247330](https://pubmed.ncbi.nlm.nih.gov/37247330/) — SCORE2-Diabetes / RECODe / UKPDS Risk Engine |
| **24** | T2 Core | `oac_new_user_to_gi_bleed_3y` | `cardiovascular` | `94019→417` | `1..1095` | **A** | 63,148 | 2,269 | 3.59 | 3.55 | 0.598 | 5.7 | GP-Adapted Circe JSON / Stock PL #417 | [PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/) — QBleed (Hippisley-Cox & Coupland 2014 BMJ) / HAS-BLED / ORBIT |
| **25** | T2 Core | `t2dm_to_diabetic_retinopathy_5y` | `metabolic_endocrine` | `94008→94014` | `1..1825` | **A** | 112,695 | 3,499 | 3.10 | 1.61 | 0.679 | 5.8 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 24763851](https://pubmed.ncbi.nlm.nih.gov/24763851/) — Aspelund Retinopathy Risk Model (externally validated in Dutch Hoorn DCS) / Guo 21-Cohort DR Score / RECODe |
| **26** | T2 Core | `t2dm_to_diabetic_neuropathy_5y` | `metabolic_endocrine` | `94008→94021` | `1..1825` | **A** | 116,349 | 1,947 | 1.67 | 1.82 | 0.688 | 11.9 | Erasmus MC OHDSI JSON / GP-Adapted Circe JSON | [PMID 28803840](https://pubmed.ncbi.nlm.nih.gov/28803840/) — RECODe Risk Equations for Complications of Type 2 Diabetes (Basu et al. 2017/2018) |
| **27** | T2 Core | `adults_routine_labs_to_cirrhosis_5y` | `gi_hepatic` | `94020→710` | `30..1825` | **A** | 1,060,743 | 1,368 | 0.13 | 2.12 | 0.652 | 16.7 | GP-Adapted Circe JSON / Stock PL #710 | [PMID 40887472](https://pubmed.ncbi.nlm.nih.gov/40887472/) — Fibro-Predict |
| **28** | T3 Lab | `t2dm_metformin_to_glycemic_failure_1y` | `metabolic_endocrine` | `94030→94031` | `91..365` | **A** | 35,885 | 5,862 | 16.34 | 3.05 | 0.624 | 1.1 | Custom Lab Circe JSON / Custom Lab Circe JSON | [PMID 36617249](https://pubmed.ncbi.nlm.nih.gov/36617249/) — Bielinski et al. (2023) EHR Metformin Failure Model |
| **29** | T3 Lab | `lab_ckd3_to_hyperkalemia_lab_3y` | `renal_lab` | `94032→94034` | `1..1095` | **A** | 131,002 | 2,445 | 1.87 | 1.71 | 0.630 | 7.4 | Custom Lab Circe JSON / Custom Lab Circe JSON | [PMID 28724651](https://pubmed.ncbi.nlm.nih.gov/28724651/) — SCREAM Hyperkalemia Susceptibility Score (Bandak et al. 2017 JAHA) |
| **30** | T3 Lab | `t2dm_egfr60_to_lab_ckd_5y` | `renal_lab` | `94035→94036` | `1..1825` | **A** | 78,589 | 4,696 | 5.97 | 0.00 | 0.688 | 6.9 | Custom Lab Circe JSON / Custom Lab Circe JSON | [PMID 31703124](https://pubmed.ncbi.nlm.nih.gov/31703124/) — CKD-PC Incident CKD Risk Equations (Nelson et al. 2019) |
| **31** | T3 Lab | `lab_ckd3_to_ckd_progression_3y` | `renal_lab` | `94032→94033` | `1..1095` | **A** | 108,782 | 2,667 | 2.45 | 0.95 | 0.604 | 4.2 | Custom Lab Circe JSON / Custom OHDSI SQL | [PMID 35856507](https://pubmed.ncbi.nlm.nih.gov/35856507/) — CKD-PC Adverse Kidney Outcomes Equation (Grams et al. 2022) / KFRE (Tangri et al. 2016) |
| **32** | T4 Grade-B | `depression_antidepressant_to_trd_1y` | `neuro_psych` | `1020→1009` | `1..365` | **B** | 51,413 | 1,990 | 3.87 | 2.37 | 0.620 | 7.3 | Stock PL #1020 / Stock PL #1009 | [PMID 32715964](https://pubmed.ncbi.nlm.nih.gov/32715964/) — OHDSI Real-World TRD Prediction (Cepeda et al. 2018; Liberman et al. 2020) |
| **33** | T4 Grade-B | `systemic_steroids_to_bone_fracture_3y` | `msk_geriatric` | `94038→990` | `1..1095` | **B** | 128,094 | 5,056 | 3.95 | 1.06 | 0.607 | 2.0 | GP-Adapted Circe JSON / Stock PL #990 | [PMID 37190741](https://pubmed.ncbi.nlm.nih.gov/37190741/) — FeederNet OMOP CDM Federated Steroid Safety Study |
| **34** | T4 Grade-B | `women_uti_to_recurrent_uti_180d` | `infectious` | `94037→410` | `29..180` | **B** | 249,208 | 30,836 | 12.37 | 2.92 | 0.684 | 0.2 | GP-Adapted Circe JSON / Stock PL #410 | [PMID 24725240](https://pubmed.ncbi.nlm.nih.gov/24725240/) — LUTIRE Recurrence Nomogram (Cai et al. 2014; Gonzales Favoreto et al. 2020) & UK CPRD rUTI Benchmark (Vazquez-Montes et al. 2026) |
| **35** | T4 Grade-B | `herpes_zoster_to_phn_180d` | `neuro_psych` | `94039→94040` | `1..180` | **B** | 64,757 | 1,228 | 1.90 | 2.81 | 0.661 | 19.5 | GP-Adapted Circe JSON / GP-Adapted Circe JSON | [PMID 42502490](https://pubmed.ncbi.nlm.nih.gov/42502490/) — PHN Risk Nomogram (Yan et al. 2026) / PPSS (Lin et al. 2026) / UK CPRD PHN Study (Forbes et al. 2016) |

### Primary Slate Balance Summary (`n = 35`)
- **Domains:** `cardiovascular` (9), `metabolic_endocrine` (6), `msk_geriatric` (5), `respiratory` (5), `oncology_redflag` (3), `renal_lab` (3), `neuro_psych` (2), `gi_hepatic` (1), `infectious` (1)
- **Horizons:** Short (`<=180d`): 5, Medium (`~1y`): 9, Long (`3–5y`): 21
- **Grades:** Grade **A**: 31 · Grade **B**: 4
- **Cohort format:** `34/35` Pure Circe JSON · `1/35` Circe JSON + Custom Multi-Dialect OHDSI SQL (`#31` `lab_ckd3_to_ckd_progression_3y`)

---

## 5. Clinical & Phenotype Specifications (Ordered `#1`–`#35`)

- **#1 `af_to_mortality_1y`** (Tier 1: Flagship Start-Here, `cardiovascular`, TAR `1..365d`, Grade **A**, `n=50,997`, `ev=3,424`, `6.71%`) · **Cross-DB pair:** `mimic_af_to_mort_1y`
  - **Target (`#405` — Stock PhenotypeLibrary #405):** Adults with newly recorded atrial fibrillation or flutter (365-day prior observation) *(Index moment: First recorded atrial fibrillation diagnosis)*
  - **Outcome (`#25` — Stock PhenotypeLibrary #25):** All-cause mortality within 1 year · **Top IPCI outcome code:** `(death/visit/lab)`
  - **Precedent:** GARFIELD-AF Integrated Risk Tool (and ABC-death score) ([PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/))
- **#2 `dementia_to_mortality_1y`** (Tier 1: Flagship Start-Here, `msk_geriatric`, TAR `1..365d`, Grade **A**, `n=27,311`, `ev=2,483`, `9.09%`)
  - **Target (`#864` — Stock PhenotypeLibrary #864):** Adults aged >= 18 (predominantly older adults) with newly recorded dementia *(Index moment: Date of first recorded dementia diagnosis)*
  - **Outcome (`#25` — Stock PhenotypeLibrary #25):** All-cause mortality within 1 year · **Top IPCI outcome code:** `(death/visit/lab)`
  - **Precedent:** Deardorff Dementia Mortality Model (2022) / Haaksma Survival Time Tool (2020) / ADEPT ([PMID 36156062](https://pubmed.ncbi.nlm.nih.gov/36156062/))
- **#3 `adults_to_incident_af_6m`** (Tier 1: Flagship Start-Here, `cardiovascular`, TAR `1..180d`, Grade **A**, `n=2,081,577`, `ev=3,764`, `0.18%`)
  - **Target (`#1071` — Stock PhenotypeLibrary #1071):** General adult population in routine care with no prior atrial fibrillation *(Index moment: Index primary-care visit / annual risk-set date with >=365 days prior observation and no prior AF)*
  - **Outcome (`#405` — Stock PhenotypeLibrary #405):** 6-month incident atrial fibrillation or flutter · **Top IPCI outcome code:** `Atrial fibrillation (95%)`
  - **Precedent:** UCHealth OMOP CDM Incident AF Prediction Study ([PMID 31951272](https://pubmed.ncbi.nlm.nih.gov/31951272/))
- **#4 `adults40_to_ascvd_mace_5y`** (Tier 1: Flagship Start-Here, `cardiovascular`, TAR `1..1825d`, Grade **A**, `n=1,211,426`, `ev=84,479`, `6.97%`)
  - **Target (`#94029` — GP-adapted / modified Circe JSON):** General primary-care adults aged >=40 years without prior atherosclerotic cardiovascular disease *(Index moment: Observation period / routine GP baseline visit >=40y with 365-day prior observation and no prior CVD)*
  - **Outcome (`#94028` — GP-adapted / modified Circe JSON):** Major adverse cardiovascular event (acute MI, ischemic or hemorrhagic stroke, or cardiovascular/all-cause vascular death — GP-compatible non-visit-restricted MACE) · **Top IPCI outcome code:** `Cerebrovascular accident (20%)`
  - **Precedent:** SCORE2 (ESC European CVD algorithm) / QRISK3 ([PMID 34120177](https://pubmed.ncbi.nlm.nih.gov/34120177/))
- **#5 `hf_to_mortality_1y`** (Tier 1: Flagship Start-Here, `cardiovascular`, TAR `1..365d`, Grade **A**, `n=44,918`, `ev=7,764`, `17.28%`) · **Cross-DB pair:** `mimic_hf_to_mort_1y`
  - **Target (`#94002` — Erasmus MC OHDSI study JSON (SAS): 1005.json):** Adults aged >=18 with newly recorded heart failure (365-day prior observation) *(Index moment: First recorded heart failure diagnosis)*
  - **Outcome (`#25` — Stock PhenotypeLibrary #25):** All-cause mortality within 1 year · **Top IPCI outcome code:** `(death/visit/lab)`
  - **Precedent:** MAGGIC Heart Failure Risk Score / Seattle Heart Failure Model ([PMID 23095984](https://pubmed.ncbi.nlm.nih.gov/23095984/))
- **#6 `older_adults65_to_mortality_1y`** (Tier 1: Flagship Start-Here, `msk_geriatric`, TAR `1..365d`, Grade **A**, `n=411,701`, `ev=12,133`, `2.95%`)
  - **Target (`#94017` — GP-adapted / modified Circe JSON):** Older adults aged >= 65 years attending a routine primary care GP visit *(Index moment: First qualifying GP visit at age >= 65 years (with >=365 days prior observation))*
  - **Outcome (`#25` — Stock PhenotypeLibrary #25):** All-cause mortality within 1 year · **Top IPCI outcome code:** `(death/visit/lab)`
  - **Precedent:** QMortality (Hippisley-Cox & Coupland 2017) / Electronic Frailty Index (eFI, Clegg et al. 2016) ([PMID 28931509](https://pubmed.ncbi.nlm.nih.gov/28931509/))
- **#7 `adults50_to_major_osteoporotic_fracture_5y`** (Tier 1: Flagship Start-Here, `msk_geriatric`, TAR `1..1825d`, Grade **A**, `n=879,991`, `ev=29,375`, `3.34%`)
  - **Target (`#94022` — GP-adapted / modified Circe JSON):** Adults aged >= 50 years at a routine primary care GP visit *(Index moment: First qualifying GP visit at age >= 50 years (with >=365 days prior observation))*
  - **Outcome (`#94023` — GP-adapted / modified Circe JSON):** Major osteoporotic fracture (composite of hip, clinical vertebral, distal radius/wrist, or proximal humerus fracture) within 5 years · **Top IPCI outcome code:** `Fracture of radius (24%)`
  - **Precedent:** QFracture (Hippisley-Cox & Coupland 2012) / FRAX ([PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/))
- **#8 `pad_to_mace_3y`** (Tier 1: Flagship Start-Here, `cardiovascular`, TAR `1..1095d`, Grade **A**, `n=30,467`, `ev=4,549`, `14.93%`)
  - **Target (`#94027` — GP-adapted / modified Circe JSON):** Adults aged >=18 with newly recorded peripheral artery disease / intermittent claudication (365-day prior observation) *(Index moment: First recorded PAD diagnosis)*
  - **Outcome (`#94028` — GP-adapted / modified Circe JSON):** Major adverse cardiovascular event or all-cause mortality within 3 years (GP-coded MI, stroke, or death) · **Top IPCI outcome code:** `Cerebrovascular accident (19%)`
  - **Precedent:** SMART2 Risk Score / SMART-REACH / Ross EHR PAD-MACE (OHDSI Stream C) ([PMID 35165703](https://pubmed.ncbi.nlm.nih.gov/35165703/))
- **#9 `copd_to_mortality_1y`** (Tier 1: Flagship Start-Here, `respiratory`, TAR `1..365d`, Grade **A**, `n=54,687`, `ev=2,739`, `5.01%`) · **Cross-DB pair:** `mimic_copd_to_mort_or_readmit_90d`
  - **Target (`#94005` — Erasmus MC OHDSI study JSON (SAS): 1003.json):** Adults aged >=18 (or >=35) with recorded COPD (365-day prior observation) *(Index moment: Recorded COPD diagnosis in primary care)*
  - **Outcome (`#25` — Stock PhenotypeLibrary #25):** All-cause mortality within 1 year · **Top IPCI outcome code:** `(death/visit/lab)`
  - **Precedent:** BARC index (primary care 1y COPD mortality) / ADO index ([PMID 30947728](https://pubmed.ncbi.nlm.nih.gov/30947728/))
- **#10 `women40_to_breast_cancer_5y`** (Tier 1: Flagship Start-Here, `oncology_redflag`, TAR `1..1825d`, Grade **A**, `n=641,985`, `ev=7,763`, `1.21%`)
  - **Target (`#94026` — GP-adapted / modified Circe JSON):** Women aged >= 40 years at a routine primary care GP visit with no prior breast cancer *(Index moment: First qualifying GP visit at age >= 40 years (with >=365 days prior observation))*
  - **Outcome (`#991` — Stock PhenotypeLibrary #991):** Incident primary malignant neoplasm of breast within 5 years · **Top IPCI outcome code:** `Malignant tumor of breast (90%)`
  - **Precedent:** Gail / BCSC / BOADICEA / IBIS (Tyrer-Cuzick) Dutch External Validation & QCancer ([PMID 43052333](https://pubmed.ncbi.nlm.nih.gov/43052333/))
- **#11 `incident_t2dm_to_hf_5y`** (Tier 1: Flagship Start-Here, `metabolic_endocrine`, TAR `1..1825d`, Grade **A**, `n=113,149`, `ev=5,101`, `4.51%`)
  - **Target (`#94012` — Erasmus MC GP study JSON (IpciBenchmark): Incident_T2DM_to_HF_5y_target.json):** Adults with newly recorded type 2 diabetes mellitus without prior heart failure (365-day prior observation) *(Index moment: First recorded T2DM diagnosis (IpciBenchmark Incident_T2DM_to_HF_5y))*
  - **Outcome (`#94007` — Erasmus MC GP study JSON (IpciBenchmark): Incident_HTN_to_HF_3y_outcome.json):** Incident heart failure diagnosis · **Top IPCI outcome code:** `Heart failure (92%)`
  - **Precedent:** WATCH-DM risk score (and TRS-HFDM) ([PMID 31519694](https://pubmed.ncbi.nlm.nih.gov/31519694/))
- **#12 `incident_t2dm_to_af_5y`** (Tier 1: Flagship Start-Here, `cardiovascular`, TAR `1..1825d`, Grade **A**, `n=112,106`, `ev=4,733`, `4.22%`)
  - **Target (`#94012` — Erasmus MC GP study JSON (IpciBenchmark): Incident_T2DM_to_HF_5y_target.json):** Adults with newly recorded type 2 diabetes mellitus without prior atrial fibrillation (365-day prior observation) *(Index moment: First recorded T2DM diagnosis (IpciBenchmark Incident_T2DM_to_AF_5y))*
  - **Outcome (`#94013` — Erasmus MC GP study JSON (IpciBenchmark): Incident_T2DM_to_AF_5y_outcome.json):** Incident atrial fibrillation diagnosis · **Top IPCI outcome code:** `Atrial fibrillation (100%)`
  - **Precedent:** ACCORD Diabetes 5-year AF Risk Score (and HARMS2-AF / CHARGE-AF in broader community) ([PMID 32291091](https://pubmed.ncbi.nlm.nih.gov/32291091/))
- **#13 `copd_to_acute_exacerbation_180d`** (Tier 2: Strong Core GP, `respiratory`, TAR `14..180d`, Grade **A**, `n=54,688`, `ev=10,071`, `18.41%`) · **Cross-DB pair:** `mimic_copd_to_mort_or_readmit_90d`
  - **Target (`#94005` — Erasmus MC OHDSI study JSON (SAS): 1003.json):** Adults with recorded COPD (365-day prior observation) *(Index moment: Recorded COPD diagnosis (or stable COPD GP encounter))*
  - **Outcome (`#94016` — GP-adapted / modified Circe JSON):** Moderate-to-severe acute COPD exacerbation within 180 days (oral corticosteroid and/or respiratory antibiotic burst with COPD/LRTI code, or COPD exacerbation code/admission) · **Top IPCI outcome code:** `prednisolone 30 MG Oral Tablet (57%)`
  - **Precedent:** ACCEPT / ACCEPT 3.0-UK / Bertens Dutch Primary Care COPD Exacerbation Model ([PMID 32178776](https://pubmed.ncbi.nlm.nih.gov/32178776/))
- **#14 `adults_to_copd_3y`** (Tier 2: Strong Core GP, `respiratory`, TAR `1..1095d`, Grade **A**, `n=2,004,911`, `ev=20,342`, `1.01%`)
  - **Target (`#94003` — Erasmus MC OHDSI study JSON (SAS): 1001.json):** General primary-care adults aged >=18 without prior COPD *(Index moment: Observation period entry >=18y (SignalAdaptiveStudy 1001.json))*
  - **Outcome (`#94011` — Erasmus MC OHDSI study JSON (SAS): 2004.json):** Incident GP-recorded COPD diagnosis (SignalAdaptiveStudy 2004.json) · **Top IPCI outcome code:** `Chronic obstructive pulmonary disea (100%)`
  - **Precedent:** Kotz GP-recorded COPD Risk Prediction Model ([PMID 24841327](https://pubmed.ncbi.nlm.nih.gov/24841327/))
- **#15 `adults50_to_colorectal_cancer_5y`** (Tier 2: Strong Core GP, `oncology_redflag`, TAR `1..1825d`, Grade **A**, `n=884,832`, `ev=8,911`, `1.01%`)
  - **Target (`#94022` — GP-adapted / modified Circe JSON):** Adults aged >=50 in Dutch primary care (SAS 1001 age>=50, uncapped) *(Index moment: Routine primary care index after >=365d observation)*
  - **Outcome (`#94024` — GP-adapted / modified Circe JSON):** Incident colorectal cancer (colon, rectosigmoid, or rectal malignancy) · **Top IPCI outcome code:** `Malignant tumor of colon (58%)`
  - **Precedent:** QCancer-Colorectal (Hippisley-Cox & Coupland 2012 BJGP; UK Biobank 2022 BMJ) ([PMID 22520670](https://pubmed.ncbi.nlm.nih.gov/22520670/))
- **#16 `adults_to_t2dm_1y`** (Tier 2: Strong Core GP, `metabolic_endocrine`, TAR `1..365d`, Grade **A**, `n=1,967,495`, `ev=14,257`, `0.72%`)
  - **Target (`#94003` — Erasmus MC OHDSI study JSON (SAS): 1001.json):** General primary-care adults aged >=18 without prior type 2 diabetes *(Index moment: Observation period entry >=18y (SignalAdaptiveStudy 1001.json))*
  - **Outcome (`#94004` — Erasmus MC OHDSI study JSON (SAS): 2010.json):** Incident type 2 diabetes mellitus diagnosis (SignalAdaptiveStudy 2010.json) · **Top IPCI outcome code:** `Type 2 diabetes mellitus (100%)`
  - **Precedent:** QDiabetes-2018 (and FINDRISC) ([PMID 29158232](https://pubmed.ncbi.nlm.nih.gov/29158232/))
- **#17 `men50_to_prostate_cancer_5y`** (Tier 2: Strong Core GP, `oncology_redflag`, TAR `1..1825d`, Grade **A**, `n=419,498`, `ev=7,803`, `1.86%`)
  - **Target (`#94025` — GP-adapted / modified Circe JSON):** Men aged >= 50 years at a routine primary care GP visit with no prior prostate cancer *(Index moment: First qualifying GP visit at age >= 50 years (with >=365 days prior observation))*
  - **Outcome (`#1030` — Stock PhenotypeLibrary #1030):** Incident primary malignant neoplasm of prostate within 5 years · **Top IPCI outcome code:** `Malignant tumor of prostate (100%)`
  - **Precedent:** QResearch Asymptomatic Prostate Cancer Risk Algorithm (Hippisley-Cox & Coupland 2021) / QCancer ([PMID 33875417](https://pubmed.ncbi.nlm.nih.gov/33875417/))
- **#18 `incident_htn_to_hf_3y`** (Tier 2: Strong Core GP, `cardiovascular`, TAR `1..1095d`, Grade **A**, `n=276,109`, `ev=6,072`, `2.20%`)
  - **Target (`#94006` — Erasmus MC GP study JSON (IpciBenchmark): Incident_HTN_to_HF_3y_target.json):** Adults with newly recorded hypertension without prior heart failure (365-day prior observation) *(Index moment: First recorded hypertensive disorder diagnosis (IpciBenchmark Incident_HTN_to_HF_3y))*
  - **Outcome (`#94007` — Erasmus MC GP study JSON (IpciBenchmark): Incident_HTN_to_HF_3y_outcome.json):** Incident heart failure diagnosis · **Top IPCI outcome code:** `Heart failure (93%)`
  - **Precedent:** HOMAGE HF risk model (externally validated in hypertensive ASCOT) / ANBP2 hypertensive HF model / PCP-HF ([PMID 28465299](https://pubmed.ncbi.nlm.nih.gov/28465299/))
- **#19 `t2dm_to_stroke_5y`** (Tier 2: Strong Core GP, `metabolic_endocrine`, TAR `1..1825d`, Grade **A**, `n=113,647`, `ev=3,943`, `3.47%`)
  - **Target (`#94008` — Erasmus MC OHDSI study JSON (SAS): 1008.json):** Adults with Type 2 Diabetes Mellitus and no prior stroke *(Index moment: First qualifying Type 2 Diabetes Mellitus diagnosis/treatment index date with >=365 days prior observation)*
  - **Outcome (`#94015` — GP-adapted / modified Circe JSON):** 5-year incident stroke (ischemic or hemorrhagic) · **Top IPCI outcome code:** `Cerebrovascular accident (84%)`
  - **Precedent:** CHIME / UKPDS-OM2 / RECODe OMOP CDM Adaptation ([PMID 38987773](https://pubmed.ncbi.nlm.nih.gov/38987773/))
- **#20 `cap_to_mortality_30d`** (Tier 2: Strong Core GP, `respiratory`, TAR `1..30d`, Grade **A**, `n=118,716`, `ev=1,880`, `1.58%`) · **Cross-DB pair:** `mimic_pneumonia_to_mort_30d`
  - **Target (`#94001` — Erasmus MC GP study JSON (IpciBenchmark): Incident_COPD_to_Pneumonia_3y_outcome.json):** Adults aged >=18 with newly recorded community-acquired pneumonia episode in primary care (365-day prior observation, 30-day pneumonia washout) *(Index moment: Date of GP pneumonia diagnosis (acute CAP presentation))*
  - **Outcome (`#25` — Stock PhenotypeLibrary #25):** All-cause mortality within 30 days · **Top IPCI outcome code:** `(death/visit/lab)`
  - **Precedent:** CRB-65 / CURB-65 Severity Score ([PMID 12728155](https://pubmed.ncbi.nlm.nih.gov/12728155/))
- **#21 `adults_to_hip_fracture_3y`** (Tier 2: Strong Core GP, `msk_geriatric`, TAR `1..1095d`, Grade **A**, `n=2,029,388`, `ev=3,805`, `0.19%`)
  - **Target (`#94003` — Erasmus MC OHDSI study JSON (SAS): 1001.json):** General primary-care adults aged >=18 without prior hip fracture *(Index moment: Observation period entry >=18y (SignalAdaptiveStudy 1001.json))*
  - **Outcome (`#94010` — Erasmus MC OHDSI study JSON (SAS): 2007.json):** Incident hip fracture diagnosis (SignalAdaptiveStudy 2007.json) · **Top IPCI outcome code:** `Fracture of neck of femur (100%)`
  - **Precedent:** QFracture-2012 (and FRAX) ([PMID 22619194](https://pubmed.ncbi.nlm.nih.gov/22619194/))
- **#22 `asthma_to_severe_exacerbation_1y`** (Tier 2: Strong Core GP, `respiratory`, TAR `14..365d`, Grade **A**, `n=48,208`, `ev=4,944`, `10.26%`)
  - **Target (`#94018` — GP-adapted / modified Circe JSON):** Adults aged >=18 with recorded asthma (excluding comorbid COPD if using narrow cohort; 365-day prior observation) *(Index moment: Recorded asthma diagnosis (or annual review / controller therapy index))*
  - **Outcome (`#94016` — GP-adapted / modified Circe JSON):** Severe asthma exacerbation within 1 year (short course of systemic/oral corticosteroids for asthma or asthma-related ED/hospitalization) · **Top IPCI outcome code:** `prednisolone 30 MG Oral Tablet (55%)`
  - **Precedent:** Loymans Primary Care Severe Asthma Exacerbation Model (N60) ([PMID 27044486](https://pubmed.ncbi.nlm.nih.gov/27044486/))
- **#23 `incident_t2dm_to_mi_3y`** (Tier 2: Strong Core GP, `cardiovascular`, TAR `1..1095d`, Grade **A**, `n=112,542`, `ev=2,144`, `1.91%`)
  - **Target (`#94008` — Erasmus MC OHDSI study JSON (SAS): 1008.json):** Adults with newly recorded type 2 diabetes mellitus and no prior myocardial infarction (365-day prior observation) *(Index moment: First recorded T2DM diagnosis)*
  - **Outcome (`#94009` — Erasmus MC OHDSI study JSON (SAS): 2009.json):** Incident acute myocardial infarction (GP-compatible non-visit-restricted MI) · **Top IPCI outcome code:** `Acute myocardial infarction (100%)`
  - **Precedent:** SCORE2-Diabetes / RECODe / UKPDS Risk Engine ([PMID 37247330](https://pubmed.ncbi.nlm.nih.gov/37247330/))
- **#24 `oac_new_user_to_gi_bleed_3y`** (Tier 2: Strong Core GP, `cardiovascular`, TAR `1..1095d`, Grade **A**, `n=63,148`, `ev=2,269`, `3.59%`) · **Cross-DB pair:** `mimic_anticoag_to_gi_bleed_1y`
  - **Target (`#94019` — GP-adapted / modified Circe JSON):** New users of oral anticoagulants (VKA or DOAC: ATC B01AA / B01AF / B01AE) in primary care *(Index moment: First oral anticoagulant prescription in IPCI (>=365d prior observation))*
  - **Outcome (`#417` — Stock PhenotypeLibrary #417):** Acute gastrointestinal bleeding (PhenotypeLibrary #417, restrictedByVisit=0) · **Top IPCI outcome code:** `Rectal hemorrhage (74%)`
  - **Precedent:** QBleed (Hippisley-Cox & Coupland 2014 BMJ) / HAS-BLED / ORBIT ([PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/))
- **#25 `t2dm_to_diabetic_retinopathy_5y`** (Tier 2: Strong Core GP, `metabolic_endocrine`, TAR `1..1825d`, Grade **A**, `n=112,695`, `ev=3,499`, `3.10%`)
  - **Target (`#94008` — Erasmus MC OHDSI study JSON (SAS): 1008.json):** Adults aged >=18 with recorded type 2 diabetes mellitus and no prior diabetic retinopathy (365-day prior observation) *(Index moment: Recorded T2DM diagnosis in primary care)*
  - **Outcome (`#94014` — GP-adapted / modified Circe JSON):** Incident diabetic retinopathy diagnosis within 5 years · **Top IPCI outcome code:** `Retinopathy due to diabetes mellitu (94%)`
  - **Precedent:** Aspelund Retinopathy Risk Model (externally validated in Dutch Hoorn DCS) / Guo 21-Cohort DR Score / RECODe ([PMID 24763851](https://pubmed.ncbi.nlm.nih.gov/24763851/))
- **#26 `t2dm_to_diabetic_neuropathy_5y`** (Tier 2: Strong Core GP, `metabolic_endocrine`, TAR `1..1825d`, Grade **A**, `n=116,349`, `ev=1,947`, `1.67%`)
  - **Target (`#94008` — Erasmus MC OHDSI study JSON (SAS): 1008.json):** Adults with Type 2 diabetes mellitus in Dutch primary care (SAS 1008) *(Index moment: Incident T2DM diagnosis in IPCI (>=365d prior observation))*
  - **Outcome (`#94021` — GP-adapted / modified Circe JSON):** Incident diabetic neuropathy (SNOMED 4044391 Neuropathy due to diabetes mellitus + descendants) · **Top IPCI outcome code:** `Neuropathy due to diabetes mellitus (100%)`
  - **Precedent:** RECODe Risk Equations for Complications of Type 2 Diabetes (Basu et al. 2017/2018) ([PMID 28803840](https://pubmed.ncbi.nlm.nih.gov/28803840/))
- **#27 `adults_routine_labs_to_cirrhosis_5y`** (Tier 2: Strong Core GP, `gi_hepatic`, TAR `30..1825d`, Grade **A**, `n=1,060,743`, `ev=1,368`, `0.13%`)
  - **Target (`#94020` — GP-adapted / modified Circe JSON):** General adult primary-care population with routine blood tests and no prior cirrhosis or advanced liver disease *(Index moment: Index primary-care encounter or date with routine blood tests (liver enzymes/CBC) and >=365 days prior observation)*
  - **Outcome (`#710` — Stock PhenotypeLibrary #710):** 5-year incident liver cirrhosis or advanced liver fibrosis · **Top IPCI outcome code:** `Cirrhosis of liver (100%)`
  - **Precedent:** Fibro-Predict ([PMID 40887472](https://pubmed.ncbi.nlm.nih.gov/40887472/))
- **#28 `t2dm_metformin_to_glycemic_failure_1y`** (Tier 3: Lab-Defined GP, `metabolic_endocrine`, TAR `91..365d`, Grade **A**, `n=35,885`, `ev=5,862`, `16.34%`)
  - **Target (`#94030` — Custom lab-rule Circe JSON (IPCI GP)):** Adults with type 2 diabetes initiating first-line metformin monotherapy (with baseline HbA1c available and no prior second-line antidiabetic or insulin) *(Index moment: First metformin prescription in T2DM patients without prior non-metformin glucose-lowering therapy)*
  - **Outcome (`#94031` — Custom lab-rule Circe JSON (IPCI GP)):** Glycemic deterioration or metformin failure within 1 year: follow-up HbA1c >= 64 mmol/mol (8.0%) after >=90d or initiation of second-line antidiabetic / insulin therapy · **Top IPCI outcome code:** `Hemoglobin A1c/Hemoglobin.total in  (88%)`
  - **Precedent:** Bielinski et al. (2023) EHR Metformin Failure Model ([PMID 36617249](https://pubmed.ncbi.nlm.nih.gov/36617249/))
- **#29 `lab_ckd3_to_hyperkalemia_lab_3y`** (Tier 3: Lab-Defined GP, `renal_lab`, TAR `1..1095d`, Grade **A**, `n=131,002`, `ev=2,445`, `1.87%`) · **Cross-DB pair:** `mimic_admit_to_hyperkalemia_30d`
  - **Target (`#94032` — Custom lab-rule Circe JSON (IPCI GP)):** Adults with lab-defined CKD Stage 3 (first eGFR 30-59.9 mL/min/1.73m2 across 5 IPCI LOINCs) *(Index moment: First qualifying eGFR measurement in [30, 59.9] after >=365d observation)*
  - **Outcome (`#94034` — Custom lab-rule Circe JSON (IPCI GP)):** Lab-defined hyperkalemia (serum potassium LOINC 3005456 >= 5.5 mmol/L) · **Top IPCI outcome code:** `Potassium [Moles/volume] in Blood (100%)`
  - **Precedent:** SCREAM Hyperkalemia Susceptibility Score (Bandak et al. 2017 JAHA) ([PMID 28724651](https://pubmed.ncbi.nlm.nih.gov/28724651/))
- **#30 `t2dm_egfr60_to_lab_ckd_5y`** (Tier 3: Lab-Defined GP, `renal_lab`, TAR `1..1825d`, Grade **A**, `n=78,589`, `ev=4,696`, `5.97%`)
  - **Target (`#94035` — Custom lab-rule Circe JSON (IPCI GP)):** Adults with type 2 diabetes and baseline eGFR >= 60 mL/min/1.73m2 (no prior sustained eGFR < 60 or KRT) *(Index moment: First qualifying outpatient eGFR >= 60 measurement on or after T2DM diagnosis/treatment)*
  - **Outcome (`#94036` — Custom lab-rule Circe JSON (IPCI GP)):** Lab-defined incident CKD (sustained eGFR < 60 mL/min/1.73m2 on >=2 outpatient measurements >=90 days apart) · **Top IPCI outcome code:** `Glomerular filtration rate/1.73 sq  (67%)`
  - **Precedent:** CKD-PC Incident CKD Risk Equations (Nelson et al. 2019) ([PMID 31703124](https://pubmed.ncbi.nlm.nih.gov/31703124/))
- **#31 `lab_ckd3_to_ckd_progression_3y`** (Tier 3: Lab-Defined GP, `renal_lab`, TAR `1..1095d`, Grade **A**, `n=108,782`, `ev=2,667`, `2.45%`)
  - **Target (`#94032` — Custom lab-rule Circe JSON (IPCI GP)):** Adults with lab-defined CKD Stage 3 (baseline eGFR 30-59 mL/min/1.73m2, no prior eGFR < 15 or KRT) *(Index moment: First qualifying outpatient eGFR 30-59 mL/min/1.73m2 measurement (confirmed by a second eGFR < 60 >=90d prior or incident stage 3))*
  - **Outcome (`#94033` — Custom multi-dialect OHDSI SQL (relative eGFR >=40% decline / ESRD)):** CKD progression composite: >=40% eGFR decline from baseline, sustained eGFR < 15 mL/min/1.73m2, or kidney replacement therapy (dialysis/transplant) · **Top IPCI outcome code:** `Glomerular filtration rate/1.73 sq  (69%)`
  - **Precedent:** CKD-PC Adverse Kidney Outcomes Equation (Grams et al. 2022) / KFRE (Tangri et al. 2016) ([PMID 35856507](https://pubmed.ncbi.nlm.nih.gov/35856507/))
- **#32 `depression_antidepressant_to_trd_1y`** (Tier 4: Grade-B Real-World GP, `neuro_psych`, TAR `1..365d`, Grade **B**, `n=51,413`, `ev=1,990`, `3.87%`)
  - **Target (`#1020` — Stock PhenotypeLibrary #1020):** Adults with newly recorded depression initiating a first-line antidepressant (SSRI/SNRI/TCA, no prior mania, bipolar disorder, psychosis, or dementia) *(Index moment: Date of first antidepressant prescription within 365 days of newly recorded depressive disorder)*
  - **Outcome (`#1009` — Stock PhenotypeLibrary #1009):** Treatment-resistant depression (TRD) proxy within 1 year: >=3 distinct antidepressants or augmentation with an antipsychotic (OHDSI PhenotypeLibrary #1009 definition) · **Top IPCI outcome code:** `quetiapine 25 MG Delayed Release Or (30%)`
  - **Precedent:** OHDSI Real-World TRD Prediction (Cepeda et al. 2018; Liberman et al. 2020) ([PMID 32715964](https://pubmed.ncbi.nlm.nih.gov/32715964/))
- **#33 `systemic_steroids_to_bone_fracture_3y`** (Tier 4: Grade-B Real-World GP, `msk_geriatric`, TAR `1..1095d`, Grade **B**, `n=128,094`, `ev=5,056`, `3.95%`)
  - **Target (`#94038` — GP-adapted / modified Circe JSON):** Adults initiating systemic corticosteroid prescriptions or injections *(Index moment: First systemic corticosteroid exposure (ATC H02AB) after >=365 days corticosteroid-free prior observation)*
  - **Outcome (`#990` — Stock PhenotypeLibrary #990):** 3-year incident bone fracture (any site) · **Top IPCI outcome code:** `Fracture of radius (11%)`
  - **Precedent:** FeederNet OMOP CDM Federated Steroid Safety Study ([PMID 37190741](https://pubmed.ncbi.nlm.nih.gov/37190741/))
- **#34 `women_uti_to_recurrent_uti_180d`** (Tier 4: Grade-B Real-World GP, `infectious`, TAR `29..180d`, Grade **B**, `n=249,208`, `ev=30,836`, `12.37%`)
  - **Target (`#94037` — GP-adapted / modified Circe JSON):** Adult women (aged >= 18 years) presenting with an acute uncomplicated urinary tract infection in primary care *(Index moment: Date of index acute UTI diagnosis (after >=180-day UTI-free clean window, or first recorded episode))*
  - **Outcome (`#410` — Stock PhenotypeLibrary #410):** Recurrent acute urinary tract infection (new UTI episode >=28 days after index) within 180 days · **Top IPCI outcome code:** `Urinary tract infectious disease (60%)`
  - **Precedent:** LUTIRE Recurrence Nomogram (Cai et al. 2014; Gonzales Favoreto et al. 2020) & UK CPRD rUTI Benchmark (Vazquez-Montes et al. 2026) ([PMID 24725240](https://pubmed.ncbi.nlm.nih.gov/24725240/))
- **#35 `herpes_zoster_to_phn_180d`** (Tier 4: Grade-B Real-World GP, `neuro_psych`, TAR `1..180d`, Grade **B**, `n=64,757`, `ev=1,228`, `1.90%`)
  - **Target (`#94039` — GP-adapted / modified Circe JSON):** Adults with newly recorded acute herpes zoster (shingles) in primary care *(Index moment: Date of first recorded acute herpes zoster episode (with 365-day clean window))*
  - **Outcome (`#94040` — GP-adapted / modified Circe JSON):** Postherpetic neuralgia (PHN) within 180 days (PHN diagnosis code or new neuropathic pain agent initiated/persisting 90-180 days post-zoster) · **Top IPCI outcome code:** `Postherpetic neuralgia (100%)`
  - **Precedent:** PHN Risk Nomogram (Yan et al. 2026) / PPSS (Lin et al. 2026) / UK CPRD PHN Study (Forbes et al. 2016) ([PMID 42502490](https://pubmed.ncbi.nlm.nih.gov/42502490/))

---

## 6. Secondary / Backup & Excluded GP Candidates (Not Bundled in `wave = "ipci"`)

### Secondary / Backup (`5` Grade-A Tasks — Strong Precedent, Lower Event Count on IPCI Version S)

| Task ID | Domain | TAR (d) | IPCI Pop | IPCI Events | Rate (%) | Screening Status | Precedent |
|---|---|---:|---:|---:|---:|---|---|
| `anemia_to_colorectal_cancer_1y` | `oncology_redflag` | `1..365` | 78,734 | 807 | 1.02 | `UNDERPOWERED` | [PMID 26911814](https://pubmed.ncbi.nlm.nih.gov/26911814/) — ColonFlag / IDIOM score / QCancer Colorectal |
| `af_oac_to_gi_bleed_3y` | `cardiovascular` | `1..1095` | 22,844 | 921 | 4.03 | `UNDERPOWERED` | [PMID 25069704](https://pubmed.ncbi.nlm.nih.gov/25069704/) — QBleed / HAS-BLED / Qazi AF OAC Bleeding Model (SAR-108) / AF-BLEED |
| `cirrhosis_to_decompensation_or_mortality_3y` | `gi_hepatic` | `1..1095` | 2,645 | 573 | 21.66 | `UNDERPOWERED` | [PMID 35007409](https://pubmed.ncbi.nlm.nih.gov/35007409/) — EPOD Score (Schneider et al. 2022) / ALBI-FIB-4 (Guha et al. 2019; SAR N57) |
| `new_t2dm50_to_pancreatic_cancer_3y` | `oncology_redflag` | `1..1095` | 103,754 | 432 | 0.42 | `UNDERPOWERED` | [PMID 27923728](https://pubmed.ncbi.nlm.nih.gov/27923728/) — Boursi PDA Model (2017) / Clift QResearch Model (2024) / END-PAC (SAR N21) |
| `tia_to_ischemic_stroke_90d` | `cardiovascular` | `1..90` | 19,168 | 707 | 3.69 | `UNDERPOWERED` | [PMID 17258668](https://pubmed.ncbi.nlm.nih.gov/17258668/) — ABCD2 Score (N51) / Canadian TIA Score |

### Hold / Excluded (`9` Tasks)

| Task ID | Domain | Grade | IPCI Pop | IPCI Events | Status | Reason Excluded |
|---|---|:---:|---:|---:|---|---|
| `cvd_betablocker_to_mdd_1y` | `neuro_psych` | **A** | 41,800 | 357 | `CONFOUNDING_FLAG` | Both PhenotypeLibrary #1036 and #199 have restrictedByVisit=0, proc=0. Note that Jin et al. required >=30d continuous beta-blocker exposure (easily implemented as min era length or dropped t |
| `osteoporosis_to_hip_fracture_3y` | `msk_geriatric` | **A** | 27,442 | 307 | `CONFOUNDING_FLAG` | PhenotypeLibrary #1221 has restrictedByVisit=0, proc=0; SAS 2007.json is ConditionOccurrence-only and already ran cleanly on IPCI. Critical caveat from dryRun: 11,664 of 41,223 osteoporosis  |
| `haematuria_to_urinary_tract_cancer_1y` | `oncology_redflag` | **A** | 36,012 | 1,007 | `EARLY_SPIKE_REVIEW` | PhenotypeLibrary #989, #1003, and #1028 all have restrictedByVisit=0, proc=0. Two IPCI caveats: (1) ICPC U06 ('Haematuria') does not always distinguish visible/macroscopic vs non-visible/mic |
| `ckd_or_raasi_to_hyperkalemia_lab_1y` | `renal_lab` | **A** | 127,021 | 598 | `CONFOUNDING_FLAG` | PhenotypeLibrary #940 has restrictedByVisit=0 and includes both ConditionOccurrence and Measurement (K+ >5.6 mmol/L, easily tuned to >=5.5 mmol/L). Guard against pseudohyperkalemia from hemo |
| `first_vte_to_recurrent_vte_3y` | `cardiovascular` | **A** | 37,310 | 5,957 | `CONFOUNDING_FLAG` | Dutch Utrecht flagship model (VTE-PREDICT) with direct cross-DB transferability to MIMIC-IV. MAIN IPCI CODING CHALLENGE: distinguishing true recurrent VTE from routine follow-up coding of th |
| `mental_disorder_to_psychosis_2y` | `neuro_psych` | **A** | 0 | 0 | `PHENOTYPE_EMPTY` | Distinct from excluded failed task MDD_to_bipolar_1y in both broader transdiagnostic target and psychotic-disorder outcome (2y horizon). Ensure organic psychoses/delirium (ICPC P71) and deme |
| `heart_failure_to_copd_3y` | `respiratory` | **D** | — | — | `NOT_RUN` | Honest Grade D precedent and major methodological red flags: (1) no published clinical prediction model or risk-based guideline; (2) severe competing mortality (10,894 deaths vs 1,363 COPD e |
| `hypertension_to_copd_3y` | `respiratory` | **D** | — | — | `NOT_RUN` | Honest Grade D precedent: hypertension is not a causal pathway or clinical decision trigger for COPD screening (shared age/smoking confounding only; general adult COPD prediction is already  |
| `incident_copd_to_pneumonia_3y` | `respiratory` | **D** | — | — | `NOT_RUN` | Honest Grade D precedent: while pneumonia in COPD is clinically important (especially for ICS risk-benefit), no validated multivariable clinical risk prediction model exists for incident out |

---

## 7. Appendix: Additional GP-Viable Tasks from US Big-Six Waves 1–2 (`PASS_V3` on IPCI Version S)

Also bundled in `PredictionTaskCatalogue` under `wave = "wave1"` / `wave = "wave2"`, these **6 tasks** passed `PASS_V3` directly on IPCI version S (including two net-new primary-care tasks: prediabetes → T2DM and pediatric wheeze/eczema → asthma):

| Wave | Task ID | TAR (d) | IPCI Pop | IPCI Events | Rate (%) | Early Ratio | Site+Yr AUC | Relation to Primary IPCI Slate |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `wave1` | `big6_np_mdd_antidepressant_to_trd_1y` | `1..365` | 51,401 | 1,990 | 3.87 | 2.37 | 0.618 | Big-Six counterpart to `#32` (`depression_antidepressant_to_trd_1y`) |
| `wave2` | `big6_mrgi_05_prediabetes_to_incident_t2dm_3y` | `30..1095` | 36,567 | 1,920 | 5.25 | 3.13 | 0.687 | **New GP task** (prediabetes cohort complementing `#16` `adults_to_t2dm_1y`) |
| `wave2` | `big6_idrs_peds_wheeze_eczema_asthma_5y` | `90..1825` | 12,744 | 962 | 7.55 | 0.47 | 0.607 | **New pediatric GP task** (adds pediatric asthma prediction) |
| `wave2` | `big6_cv_hf_discharge_to_mortality_1y` | `1..365` | 3,201 | 939 | 29.34 | 1.85 | 0.554 | Post-discharge variant of `#5` (`hf_to_mortality_1y`) |
| `wave2` | `big6_onc_cancer_systemic_to_mortality_180d` | `1..180` | 6,224 | 689 | 11.07 | 0.03 | 0.558 | **New GP oncology task** (systemic antineoplastics → 180d mortality) |
| `wave2` | `big6_onc_aml_to_mortality_1y` | `1..365` | 545 | 262 | 48.07 | 0.96 | 0.505 | **New hematology mortality task** (smaller `n=545`, `48.1%` 1y mortality) |
