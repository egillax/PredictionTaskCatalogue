---
hide:
  - toc
---

# Hospital & ICU Acute Care (38 Tasks)

Inpatient, emergency department, ICU organ-failure, mortality, and 30-day readmission tasks with 100% [Grade A](../methodology.md#grades) external literature precedent, validated 38/38 [`PASS_V3`](../methodology.md#verdict) on MIMIC-IV v3.1 OMOP CDM (exact hospital/ICU timestamps, zero same-stay day-0 ICD leakage, all calendar-year confounding AUROCs 0.51–0.58) across 42 pre-compiled OHDSI cohorts. Two of 38 tasks are Pure Circe JSON; 36 ship verified multi-dialect OHDSI SQL sidecars alongside Circe reference JSONs for exact discharge timestamps and patient-relative KDIGO creatinine rises.

=== "Python"

    ```python
    import prediction_task_catalogue as ptc

    tasks = ptc.get_tasks("hospital_icu")                    # 38 ordered tasks (#1 to #38)
    short = ptc.get_tasks("hospital_icu", max_horizon_days=30)
    target, outcome = ptc.get_task_cohorts("mimic_admit_to_mort_30d")
    ```

=== "R"

    ```r
    library(PredictionTaskCatalogue)

    tasks   <- getCatalogueTasks(setting = "hospital_icu")
    cohorts <- getCatalogueCohorts(setting = "hospital_icu", onlyTasks = "mimic_admit_to_mort_30d")
    ```

## Recommended Starting Tasks

<div class="ptc-pop-table-wrap ptc-pop-table-wrap--prose" markdown>

| Rank | Task ID | Cohorts (T → O) | TAR (d) | MIMIC Events | Yr AUC | Clinical Precedent |
|:---:|---|---|---:|---:|---:|---|
| **#1** | [`mimic_ed_to_revisit_or_admit_30d`](../explorer.md?setting=hospital_icu&task=mimic_ed_to_revisit_or_admit_30d) | `95027 → 95028` | `1..30` | 18,852 | 0.522 | [PMID 25393305](https://pubmed.ncbi.nlm.nih.gov/25393305/): Maine HIE 30-day ED Revisit Model (Hao 2014) / Multi-ED Return Visit Admission ML (Zhang 2024) |
| **#2** | [`mimic_admit_to_prolonged_los_7d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_prolonged_los_7d) | `95004 → 95031` | `0..7` | 37,576 | 0.519 | [PMID 31304302](https://pubmed.ncbi.nlm.nih.gov/31304302/): Rajkomar 2018 EHR Benchmark / OMOP LoS>=7d (Lee 2024) / Harutyunyan MIMIC & EHRSHOT |
| **#3** | [`mimic_discharge_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_discharge_to_readmit_30d) | `95025 → 95002` | `1..30` | 21,108 | 0.514 | [PMID 34583416](https://pubmed.ncbi.nlm.nih.gov/34583416/): OHDSI OMOP 30-day Readmission (Ryu 2021) / HOSPITAL Score (Donzé 2016) / LACE Index (van Walraven 2010) |
| **#4** | [`mimic_nephrotoxin_to_aki_30d`](../explorer.md?setting=hospital_icu&task=mimic_nephrotoxin_to_aki_30d) | `95019 → 95018` | `1..30` | 22,727 | 0.522 | [PMID 39039992](https://pubmed.ncbi.nlm.nih.gov/39039992/): Multicenter OMOP DRN Nephrotoxic Drug AKI Study (IMV-LSTM) |
| **#5** | [`mimic_admit_to_icu_transfer_7d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_icu_transfer_7d) | `95011 → 95012` | `1..7` | 17,223 | 0.526 | [PMID 25089847](https://pubmed.ncbi.nlm.nih.gov/25089847/): eCART (Churpek 2014) / NEWS (Smith 2013) |

</div>

Because MIMIC-IV comes from a single health system with shifted anchor years, we report calendar-year confounding ([`Yr AUC`](../methodology.md#m5); all 38 tasks range from 0.51 to 0.58). Early Ratio is omitted where `risk_window_end <= 30` days.

## Complete Ordered Hospital & ICU Slate (#1 to #38)

[Filter all 38 Hospital & ICU tasks in Task Explorer →](../explorer.md?setting=hospital_icu)

*Columns: **TAR** = risk window days; **Yr AUC** = calendar-year confounding AUROC (< 0.70); **Mode** = Pure Circe JSON vs. Circe JSON + multi-dialect OHDSI SQL.*

<div class="ptc-pop-table-wrap ptc-pop-table-wrap--prose" markdown>

| # | Task ID | Domain | TAR (d) | Mode | Events (Rate) | Yr AUC | Precedent |
|:---:|---|---|---:|---|---:|---:|---|
| **1** | [`mimic_ed_to_revisit_or_admit_30d`](../explorer.md?setting=hospital_icu&task=mimic_ed_to_revisit_or_admit_30d) | `hospital_icu` | `1..30` | `Pure Circe JSON` | 18,852 (8.55%) | 0.522 | [PMID 25393305](https://pubmed.ncbi.nlm.nih.gov/25393305/): Maine HIE 30-day ED Revisit Model (Hao 2014) / Multi-ED Return Visit Admission ML (Zhang 2024) |
| **2** | [`mimic_admit_to_prolonged_los_7d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_prolonged_los_7d) | `hospital_icu` | `0..7` | `Circe JSON + OHDSI SQL` | 37,576 (20.34%) | 0.519 | [PMID 31304302](https://pubmed.ncbi.nlm.nih.gov/31304302/): Rajkomar 2018 EHR Benchmark / OMOP LoS>=7d (Lee 2024) / Harutyunyan MIMIC & EHRSHOT |
| **3** | [`mimic_discharge_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_discharge_to_readmit_30d) | `hospital_icu` | `1..30` | `Circe JSON + OHDSI SQL` | 21,108 (11.78%) | 0.514 | [PMID 34583416](https://pubmed.ncbi.nlm.nih.gov/34583416/): OHDSI OMOP 30-day Readmission (Ryu 2021) / HOSPITAL Score (Donzé 2016) / LACE Index (van Walraven 2010) |
| **4** | [`mimic_nephrotoxin_to_aki_30d`](../explorer.md?setting=hospital_icu&task=mimic_nephrotoxin_to_aki_30d) | `renal_lab` | `1..30` | `Circe JSON + OHDSI SQL` | 22,727 (37.29%) | 0.522 | [PMID 39039992](https://pubmed.ncbi.nlm.nih.gov/39039992/): Multicenter OMOP DRN Nephrotoxic Drug AKI Study (IMV-LSTM) |
| **5** | [`mimic_admit_to_icu_transfer_7d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_icu_transfer_7d) | `hospital_icu` | `1..7` | `Circe JSON + OHDSI SQL` | 17,223 (10.48%) | 0.526 | [PMID 25089847](https://pubmed.ncbi.nlm.nih.gov/25089847/): eCART (Churpek 2014) / NEWS (Smith 2013) |
| **6** | [`mimic_discharge_to_mort_1y`](../explorer.md?setting=hospital_icu&task=mimic_discharge_to_mort_1y) | `hospital_icu` | `1..365` | `Circe JSON + OHDSI SQL` | 15,774 (8.80%) | 0.531 | [PMID 26054605](https://pubmed.ncbi.nlm.nih.gov/26054605/): HOMR (Hospital-patient One-year Mortality Risk, van Walraven 2014/2015) |
| **7** | [`mimic_icu_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_icu_to_mort_30d) | `hospital_icu` | `0..30` | `Circe JSON + OHDSI SQL` | 9,260 (14.26%) | 0.523 | [PMID 8254858](https://pubmed.ncbi.nlm.nih.gov/8254858/): SAPS-II (Le Gall 1993) / OASIS (Johnson 2013) / Harutyunyan MIMIC Benchmark |
| **8** | [`mimic_ed_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_ed_to_mort_30d) | `hospital_icu` | `0..30` | `Circe JSON + OHDSI SQL` | 7,066 (2.27%) | 0.524 | [PMID 34448870](https://pubmed.ncbi.nlm.nih.gov/34448870/): SERP-30d (Score for Emergency Risk Prediction; Xie/Liu 2021 JAMA Netw Open; ext val 2024) |
| **9** | [`mimic_admit_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_mort_30d) | `hospital_icu` | `0..30` | `Circe JSON + OHDSI SQL` | 7,784 (4.21%) | 0.530 | [PMID 18388836](https://pubmed.ncbi.nlm.nih.gov/18388836/): LAPS/COPS 30-day Hospital Mortality Model (Escobar 2008) / Rajkomar 2018 / Harutyunyan MIMIC / CHoRUS-MIMIC-IV |
| **10** | [`mimic_icu_discharge_to_icu_readmit_7d`](../explorer.md?setting=hospital_icu&task=mimic_icu_discharge_to_icu_readmit_7d) | `hospital_icu` | `1..7` | `Circe JSON + OHDSI SQL` | 5,179 (8.50%) | 0.520 | [PMID 18431260](https://pubmed.ncbi.nlm.nih.gov/18431260/): SWIFT Score (Stability and Workload Index for Transfer; Gajic 2008 Crit Care Med) |
| **11** | [`mimic_icu_to_vasopressor_7d`](../explorer.md?setting=hospital_icu&task=mimic_icu_to_vasopressor_7d) | `hospital_icu` | `1..7` | `Circe JSON + OHDSI SQL` | 5,789 (13.64%) | 0.525 | [PMID 41175845](https://pubmed.ncbi.nlm.nih.gov/41175845/): ICU Septic Shock / Vasopressor ML (Zhou 2026 Int J Med Inform ext val) / SSAM (Wu 2017) |
| **12** | [`mimic_copd_to_mort_or_readmit_90d`](../explorer.md?setting=hospital_icu&task=mimic_copd_to_mort_or_readmit_90d) | `respiratory` | `1..90` | `Circe JSON + OHDSI SQL` | 5,956 (31.24%) | 0.534 | [PMID 28235886](https://pubmed.ncbi.nlm.nih.gov/28235886/): PEARL Score (Echevarria 2017) / DECAF Score (Steer 2012) |
| **13** | [`mimic_cancer_discharge_to_mort_180d`](../explorer.md?setting=hospital_icu&task=mimic_cancer_discharge_to_mort_180d) | `oncology_redflag` | `1..180` | `Circe JSON + OHDSI SQL` | 5,794 (20.37%) | 0.539 | [PMID 32970131](https://pubmed.ncbi.nlm.nih.gov/32970131/): Manz Cancer 180-Day Mortality ML Model (Manz et al. 2020 JAMA Oncol) |
| **14** | [`mimic_af_to_mort_1y`](../explorer.md?setting=hospital_icu&task=mimic_af_to_mort_1y) | `cardiovascular` | `1..365` | `Circe JSON + OHDSI SQL` | 5,986 (19.27%) | 0.541 | [PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/): GARFIELD-AF Integrated Risk Tool (Fox 2017/2022) / ABC-death Risk Score (Hijazi 2018) |
| **15** | [`mimic_hf_to_mort_1y`](../explorer.md?setting=hospital_icu&task=mimic_hf_to_mort_1y) | `cardiovascular` | `1..365` | `Circe JSON + OHDSI SQL` | 6,411 (21.55%) | 0.546 | [PMID 23095984](https://pubmed.ncbi.nlm.nih.gov/23095984/): MAGGIC Heart Failure Risk Score (Pocock 2013; Khanam 2018) / GWTG-HF (Peterson 2010) |
| **16** | [`mimic_icu_to_mech_vent_7d`](../explorer.md?setting=hospital_icu&task=mimic_icu_to_mech_vent_7d) | `hospital_icu` | `1..7` | `Circe JSON + OHDSI SQL` | 3,982 (9.61%) | 0.528 | [PMID 39511328](https://pubmed.ncbi.nlm.nih.gov/39511328/): MIMIC-IV/eICU ICU Intubation ML (Liu 2024) / VentNet Deep Learning (Shashikumar 2021) / ROX Index (Roca 2019) |
| **17** | [`mimic_hf_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_hf_to_readmit_30d) | `cardiovascular` | `1..30` | `Circe JSON + OHDSI SQL` | 5,001 (16.81%) | 0.538 | [PMID 27784047](https://pubmed.ncbi.nlm.nih.gov/27784047/): GWTG-HF 30-Day Readmission ML Benchmark (Frizzell 2017) / CMS-Krumholz HF Readmission Model (Keenan 2008) |
| **18** | [`mimic_sepsis_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_sepsis_to_mort_30d) | `infectious` | `0..30` | `Circe JSON + OHDSI SQL` | 4,219 (22.87%) | 0.543 | [PMID 26903335](https://pubmed.ncbi.nlm.nih.gov/26903335/): Sepsis-3 SOFA / qSOFA Prognostic Criteria (Seymour et al. 2016 JAMA) |
| **19** | [`mimic_pneumonia_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_pneumonia_to_mort_30d) | `infectious` | `0..30` | `Circe JSON + OHDSI SQL` | 3,407 (14.79%) | 0.538 | [PMID 12728155](https://pubmed.ncbi.nlm.nih.gov/12728155/): CURB-65 (Lim 2003) / Pneumonia Severity Index (PSI, Fine 1997) |
| **20** | [`mimic_pneumonia_discharge_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_pneumonia_discharge_to_readmit_30d) | `respiratory` | `1..30` | `Circe JSON + OHDSI SQL` | 3,644 (17.87%) | 0.543 | [PMID 21387551](https://pubmed.ncbi.nlm.nih.gov/21387551/): CMS Pneumonia 30-Day Readmission Risk Model (Lindenauer et al. 2011 J Hosp Med) |
| **21** | [`mimic_acs_to_mort_1y`](../explorer.md?setting=hospital_icu&task=mimic_acs_to_mort_1y) | `cardiovascular` | `1..365` | `Circe JSON + OHDSI SQL` | 3,405 (16.89%) | 0.542 | [PMID 24561498](https://pubmed.ncbi.nlm.nih.gov/24561498/): GRACE 2.0 Risk Score (Fox 2014) / GRACE (Fox 2006) |
| **22** | [`mimic_sepsis_discharge_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_sepsis_discharge_to_readmit_30d) | `infectious` | `1..30` | `Circe JSON + OHDSI SQL` | 2,936 (20.02%) | 0.545 | [PMID 35511233](https://pubmed.ncbi.nlm.nih.gov/35511233/): All of Us 35-Hospital OMOP Sepsis Readmission Study |
| **23** | [`mimic_acs_discharge_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_acs_discharge_to_readmit_30d) | `cardiovascular` | `1..30` | `Circe JSON + OHDSI SQL` | 3,042 (15.09%) | 0.547 | [PMID 21406673](https://pubmed.ncbi.nlm.nih.gov/21406673/): CMS AMI 30-Day Readmission Risk Model (Krumholz et al. 2011 Circ Cardiovasc Qual Outcomes) |
| **24** | [`mimic_stroke_to_mort_90d`](../explorer.md?setting=hospital_icu&task=mimic_stroke_to_mort_90d) | `neuro_psych` | `0..90` | `Circe JSON + OHDSI SQL` | 1,818 (19.90%) | 0.544 | [PMID 21300951](https://pubmed.ncbi.nlm.nih.gov/21300951/): iScore (Saposnik 2011) / ASTRAL (Ntaios 2012) |
| **25** | [`mimic_major_surgery_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_major_surgery_to_mort_30d) | `hospital_icu` | `1..30` | `Circe JSON + OHDSI SQL` | 1,266 (2.98%) | 0.534 | [PMID 25388883](https://pubmed.ncbi.nlm.nih.gov/25388883/): SORT (Surgical Outcome Risk Tool; Protopapa et al. 2014 Br J Surg) |
| **26** | [`mimic_gi_bleed_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_gi_bleed_to_mort_30d) | `gi_hepatic` | `0..30` | `Circe JSON + OHDSI SQL` | 1,545 (11.88%) | 0.550 | [PMID 26302496](https://pubmed.ncbi.nlm.nih.gov/26302496/): AIMS65 / Glasgow-Blatchford Score (Abougergi 2016 J Clin Gastroenterol; Blatchford 2000 Lancet) |
| **27** | [`mimic_hip_fracture_to_mort_1y`](../explorer.md?setting=hospital_icu&task=mimic_hip_fracture_to_mort_1y) | `msk_geriatric` | `0..365` | `Circe JSON + OHDSI SQL` | 1,344 (20.99%) | 0.547 | [PMID 18723517](https://pubmed.ncbi.nlm.nih.gov/18723517/): Nottingham Hip Fracture Score (NHFS; Maxwell et al. 2008 Br J Anaesth) |
| **28** | [`mimic_ich_to_mort_30d`](../explorer.md?setting=hospital_icu&task=mimic_ich_to_mort_30d) | `neuro_psych` | `0..30` | `Circe JSON + OHDSI SQL` | 1,511 (20.79%) | 0.555 | [PMID 11283388](https://pubmed.ncbi.nlm.nih.gov/11283388/): The ICH Score (Hemphill et al. 2001 Stroke; prospective validation 2009 Neurology) |
| **29** | [`mimic_cirrhosis_discharge_to_readmit_30d`](../explorer.md?setting=hospital_icu&task=mimic_cirrhosis_discharge_to_readmit_30d) | `gi_hepatic` | `1..30` | `Circe JSON + OHDSI SQL` | 1,467 (21.70%) | 0.569 | [PMID 26690389](https://pubmed.ncbi.nlm.nih.gov/26690389/): NACSELD Cirrhosis Readmission Model (Bajaj et al. 2016 Hepatology; Global Validation 2026) |
| **30** | [`mimic_anticoag_to_gi_bleed_1y`](../explorer.md?setting=hospital_icu&task=mimic_anticoag_to_gi_bleed_1y) | `gi_hepatic` | `14..365` | `Circe JSON + OHDSI SQL` | 741 (2.45%) | 0.581 | [PMID 33657116](https://pubmed.ncbi.nlm.nih.gov/33657116/): Qazi Hospitalized AF OAC Bleeding Model / HAS-BLED (Pisters 2010; Lip 2011) |
| **31** | [`mimic_admit_to_hyperkalemia_30d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_hyperkalemia_30d) | `renal_lab` | `1..30` | `Pure Circe JSON` | 10,671 (6.12%) | 0.526 | [PMID 28724651](https://pubmed.ncbi.nlm.nih.gov/28724651/): SCREAM Hyperkalemia Susceptibility Score (Bandak 2017) / CKD Hyperkalemia Model (Sharma 2020) / Inpatient DDI Hyperkalemia (Eschmann 2017) |
| **32** | [`mimic_admit_to_aki_14d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_aki_14d) | `renal_lab` | `1..14` | `Circe JSON + OHDSI SQL` | 29,670 (16.11%) | 0.519 | [PMID 32780123](https://pubmed.ncbi.nlm.nih.gov/32780123/): Churpek/Koyner Multicenter Inpatient AKI GBM (2018/2020) / Tomašev DeepMind AKI (2019) / OMOP DRN AKI (Heo 2024) |
| **33** | [`mimic_major_surgery_to_aki_30d`](../explorer.md?setting=hospital_icu&task=mimic_major_surgery_to_aki_30d) | `renal_lab` | `1..30` | `Circe JSON + OHDSI SQL` | 9,794 (24.48%) | 0.526 | [PMID 35179188](https://pubmed.ncbi.nlm.nih.gov/35179188/): OAKS Prognostic Model (STARSurg/EuroSurg 2022) |
| **34** | [`mimic_lab_aki_to_mort_90d`](../explorer.md?setting=hospital_icu&task=mimic_lab_aki_to_mort_90d) | `renal_lab` | `1..90` | `Circe JSON + OHDSI SQL` | 8,886 (18.27%) | 0.528 | [PMID 43065402](https://pubmed.ncbi.nlm.nih.gov/43065402/): KDIGO AKI / MAKE Prognostic ML Models (Ding 2026 Front Med; James 2017 JAMA) |
| **35** | [`mimic_admit_to_hypoglycemia_14d`](../explorer.md?setting=hospital_icu&task=mimic_admit_to_hypoglycemia_14d) | `metabolic_endocrine` | `1..14` | `Circe JSON + OHDSI SQL` | 6,319 (9.56%) | 0.523 | [PMID 33416883](https://pubmed.ncbi.nlm.nih.gov/33416883/): Johns Hopkins Inpatient Iatrogenic Hypoglycemia ML (Mathioudakis 2021) / HyDHo Score (Di Salvo 2024) / EHRSHOT |
| **36** | [`mimic_icu_to_aki_stage23_7d`](../explorer.md?setting=hospital_icu&task=mimic_icu_to_aki_stage23_7d) | `renal_lab` | `1..7` | `Circe JSON + OHDSI SQL` | 5,870 (9.04%) | 0.530 | [PMID 28402551](https://pubmed.ncbi.nlm.nih.gov/28402551/): Malhotra ICU AKI Risk Score (2017) / Zappalà Persistent ICU AKI Stage 3 ML (2024) |
| **37** | [`mimic_icu_to_rrt_14d`](../explorer.md?setting=hospital_icu&task=mimic_icu_to_rrt_14d) | `renal_lab` | `1..14` | `Circe JSON + OHDSI SQL` | 1,265 (2.04%) | 0.530 | [PMID 43063976](https://pubmed.ncbi.nlm.nih.gov/43063976/): ICU RRT Early Warning ML System (Mamandipoor 2026 Anesth Analg; Koyner 2018 Crit Care Med) |
| **38** | [`mimic_cirrhosis_to_mort_90d`](../explorer.md?setting=hospital_icu&task=mimic_cirrhosis_to_mort_90d) | `gi_hepatic` | `0..90` | `Circe JSON + OHDSI SQL` | 1,608 (21.21%) | 0.543 | [PMID 11172350](https://pubmed.ncbi.nlm.nih.gov/11172350/): MELD Score (Kamath 2001) / CLIF-C ACLF Score (Jalan 2014) |

</div>
