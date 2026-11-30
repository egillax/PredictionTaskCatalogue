# Methodology & Quality Assurance

Every task in `PredictionTaskCatalogue` is vetted along three axes before inclusion: **clinical literature precedent**, **zero-lookahead cohort engineering**, and **empirical multi-module diagnostics (`TaskDiagnosticsV3`)** on real OMOP CDM data.

---

## 1. Literature Precedent Grades

For our confirmatory **General Practice** and **Hospital & ICU** batteries, every candidate task was matched against peer-reviewed PubMed clinical prediction literature (primary PMIDs live-verified against NCBI E-utilities):

| Grade | Meaning | Examples |
|:---:|---|---|
| **A** | Published multivariable clinical prediction model with **external validation** (established clinical risk score or multi-database OHDSI benchmark matching target & horizon). | GARFIELD-AF, MAGGIC, SCORE2, QFracture, QDiabetes, QCancer, BARC, QMortality, CRB-65/CURB-65, GRACE 2.0, MELD, KFRE, SMART2 |
| **B** | Published clinical prediction model with **internal validation** or established real-world primary-care / OHDSI benchmark. | OHDSI TRD, LUTIRE recurrent UTI, FeederNet steroid fracture, CPRD postherpetic neuralgia |
| **D** | No validated clinical prediction model precedent (comorbidity/epidemiology pairs only). | **Excluded** from all bundled waves |

---

## 2. Automated Quality Diagnostics (`TaskDiagnosticsV3`)

Before promotion to a ready wave, tasks are screened across **7 aggregate-only diagnostic modules** (strictly enforcing `minCellCount = 5` with automated small-cell gating):

| Check | Threshold (`PASS_V3`) | What It Catches |
|---|---|---|
| **Zero Target Look-Ahead** | `0` criteria peeking past Day 0 | Prevents silent survival/conditioning bias (e.g., PhenotypeLibrary `#923` CKD `+Inf`, `#957` T2DM `+Inf`, `#134` ADHD `+365d`, `#1433` pregnancy `+301d`). |
| **Early Ratio (Days 1–7)** | `< 5.0` | Detects same-week diagnostic workup or coding re-labeling spikes; resolved via proactive TAR blanking (`7–90d`) where clinically indicated. |
| **Site + Year 5-Fold CV AUROC (`syAUC`)** | `< 0.70` | Fits a trivial model using *only* care-site ID and calendar year. Flags practice coding heterogeneity or ICD-9 → ICD-10 vocabulary shifts (e.g., fixed via `RA >= 2016` in `#91858`). |
| **Zero-Event Sites (%)** | `< 25%` *(when events ≥ 50)* | Ensures broad multi-practice / multi-site capture rather than localized site artifacts. |
| **M1 Index Codes & M2 Orphans** | Manual + automated code purity review | Catches subtle SNOMED/ATC hierarchy traps before production — e.g., `celecoxib` in `ATC L01` (`32.8%`), CVA/cerebral infarction under SNOMED `Intracranial injury` (`95%`), AKI under `Renal failure syndrome` (`30–57%`), and tobacco under `Substance abuse` (`38.8%`). |
| **M3 Temporal & M4 Visit Context** | Corroboration around outcome date | Distinguishes genuine acute inpatient/ED events from outpatient history codes. |
| **M7 Drug Route & Lab Units** | Systemic vs. topical/ophthalmic & unit harmony | Excludes topical/ophthalmic drug forms (e.g., 66 topical NSAIDs removed from `#93013`) and verifies LOINC/unit alignment in lab-defined cohorts. |

---

## 3. Cohort Provenance Transparency

All cohort JSONs and pre-compiled SQL files live in a single directory (`pkg/inst/cohorts/`) shared by both the Python and R packages:

- **Stock PhenotypeLibrary (`#23`–`#1272`):** Unmodified cohorts directly from **OHDSI PhenotypeLibrary v3.37.0**, keeping their exact original PhenotypeLibrary cohort IDs (e.g., `#25` All-cause mortality, `#405` Atrial Fibrillation, `#864` Dementia, `#990` Bone Fracture, `#991` Breast Cancer, `#1009` TRD, `#1020` MDD, `#1030` Prostate Cancer, `#1071` General adults at risk).
- **Wave-1 / Wave-2 Repaired & Athena-Verified Cohorts (`#91xxx`–`#93xxx`):** Causal rebuilds replacing look-ahead or vocabulary-rotted PL definitions (including OMOP Oncology `Measurement` metastasis `#91854`, pure CKD excl. AKI `#91924`, 14-day recurrent stroke ERA `#92249`, dual CPT4+SNOMED procedures).
- **General Practice Cohorts (`#94xxx`):** Validated Erasmus MC primary-care JSONs and GP-adapted / lab-rule Circe definitions (removing inpatient-only visit restrictions so GP diagnoses fire cleanly).
- **Hospital & ICU Cohorts (`#95xxx`):** Acute-care admission, discharge, ED, ICU, and KDIGO/lab cohorts with verified multi-dialect OHDSI SQL sidecars for exact timestamp alignment.

### Multi-Dialect SQL Verification
Every bundled cohort SQL script (`226 / 226`) is automatically tested in CI (`R CMD check`) across **all 8 OHDSI SQL dialects**: `spark` (Databricks), `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, and `duckdb`.
