# Methodology & Quality Assurance

Every task in `PredictionTaskCatalogue` is vetted along three axes before inclusion: **clinical literature precedent**, **zero-lookahead causal cohort design**, and **empirical 7-module screening (`TaskDiagnosticsV3`)** on real OMOP CDM databases.

---

## 1. Causal Prediction Timeline (Zero Target Look-Ahead)

Target cohorts must be fully determined using only information available on or before **Day 0** (the index prediction moment). Outcomes are evaluated strictly after Day 0, with optional short blanking (`7–90d`) when acute diagnostic-workup artifacts occur immediately around index.

```mermaid
flowchart LR
    W["Prior Observation Washout\n(Day -365 to Day 0)"] --> I["Index Event (Day 0)\n0 Target Look-Ahead Allowed"]
    I --> B["Optional TAR Blanking\n(Days 1 to start - 1)"]
    B --> T["Time-at-Risk Window\n(risk_window_start .. risk_window_end)"]
```

Every bundled target cohort across all **170 tasks** is programmatically audited in automated tests (`python/tests/test_catalogue.py` and `pkg/tests/testthat/test-catalogue.R`) to guarantee **zero** inclusion criteria extending past Day 0 (replacing look-ahead PhenotypeLibrary cohorts such as `#923` CKD, `#957` T2DM, `#134` ADHD, `#290` thyroiditis, and `#1433` pregnancy).

---

## 2. Literature Precedent Grades

For the **General Practice** and **Hospital & ICU** batteries, every candidate task was matched against peer-reviewed PubMed clinical prediction literature (primary PMIDs verified against NCBI E-utilities):

| Grade | Meaning | Examples |
|:---:|---|---|
| **A** | Published multivariable clinical prediction model with **external validation** (established clinical risk score or multi-database OHDSI benchmark matching target & horizon). | GARFIELD-AF, MAGGIC, SCORE2, QFracture, QDiabetes, QCancer, BARC, QMortality, CRB-65/CURB-65, GRACE 2.0, MELD, KFRE, SMART2 |
| **B** | Published clinical prediction model with **internal validation** or established real-world primary-care / OHDSI benchmark. | OHDSI TRD, LUTIRE recurrent UTI, FeederNet steroid fracture, CPRD postherpetic neuralgia |
| **D** | No validated clinical prediction model precedent (comorbidity/epidemiology pairs only). | **Excluded** from all bundled waves |

---

## 3. Seven-Module Empirical Screening (`TaskDiagnosticsV3`)

Tasks are evaluated across **7 aggregate-only diagnostic modules** (strictly enforcing `minCellCount = 5` with automated small-cell gating before any CSV leaves a site):

| Module | Check | `PASS_V3` Criterion | What It Catches |
|:---:|---|---|---|
| **M1** | **Index Code Purity** | Clinical audit of top Target & Outcome standard concepts | Subtle vocabulary hierarchy traps — e.g. `celecoxib` in `ATC L01`, CVA/cerebral infarction under SNOMED `Intracranial injury`, AKI under `Renal failure syndrome`, or tobacco under `Substance abuse`. |
| **M2** | **Database-Native Orphan Scan** | Flags unincluded standard concepts (`>= 500` persons) | Missing vocabulary mappings or OMOP Oncology `Measurement` migrations (e.g. distant organ metastasis `#91854`). |
| **M3** | **Temporal Corroboration** | Outcome-window corroboration (`[-365,-31]`, `[-30,-1]`, `d0`, `[+1,+30]`) | Distinguishes true incident clinical events from historical carry-forward codes; paired with **Early Ratio (`< 5.0`)** on Days 1–7 to detect workup spikes. |
| **M4** | **Visit Context** | `% Inpatient / ED / Outpatient` & `% on visit_start_date` | Verifies inpatient/ED anchoring for acute hospital outcomes and non-visit-restricted capture for outpatient GP tasks. |
| **M5** | **Site + Year Confounding** | 5-fold CV AUROC (`syAUC < 0.70`) & `Zero-Event Sites < 25%` | Fits a trivial model using *only* care-site ID and calendar year to catch practice coding heterogeneity or ICD-9 → ICD-10 transitions. |
| **M6** | **3-Way Censoring & Competing Risk** | Complete non-cases, admin censoring, true LTFU, competing death | Identifies cohorts dominated by short follow-up, missing death linkage, or heavy competing mortality. |
| **M7** | **Drug Route & Lab Units** | Clinical Drug Form & Measurement unit distributions | Removes topical/ophthalmic drug leakage (e.g. 66 topical NSAIDs excluded from `#93013`) and verifies LOINC unit consistency in lab-defined cohorts. |

---

## 4. Cohort Provenance & Multi-Dialect Portability

Every cohort explicitly records its exact provenance so researchers know whether a definition is untouched PhenotypeLibrary or adapted for a care setting:

- **Stock OHDSI PhenotypeLibrary (`#23`–`#1272`):** Unmodified cohorts directly from OHDSI PhenotypeLibrary v3.37.0, retaining their original cohort IDs (e.g. `#25` All-cause mortality, `#405` Atrial Fibrillation, `#864` Dementia, `#990` Bone Fracture, `#991` Breast Cancer, `#1009` TRD, `#1020` MDD, `#1030` Prostate Cancer, `#1071` Adults at risk).
- **Causal Claims & EHR Cohorts (`#91xxx`–`#93xxx`):** Zero-lookahead rebuilds replacing vocabulary-rotted or look-ahead PL definitions (OMOP Oncology `Measurement` metastasis, pure CKD excluding AKI, 14-day recurrent stroke ERA, dual CPT4+SNOMED procedures).
- **General Practice Cohorts (`#94xxx`):** Primary-care Circe JSONs and outpatient laboratory cohorts without inpatient-only visit restrictions.
- **Hospital & ICU Cohorts (`#95xxx`):** Acute-care admission, discharge, ED, ICU, and KDIGO/lab cohorts with multi-dialect OHDSI SQL sidecars for exact timestamp alignment.

All **`230 / 230`** bundled cohort SQL templates are verified across **all 8 OHDSI SQL dialects**: `spark` (Databricks), `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, and `duckdb`.
