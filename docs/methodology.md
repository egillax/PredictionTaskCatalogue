# Methodology and Quality Assurance

Pairing arbitrary cohort definitions from a phenotype library introduces four recurring methodological errors in observational OMOP CDM databases:

- A target cohort includes future information (for example, requiring a second confirmatory diagnosis 30 to 365 days after Day 0), leaking post-index survival and healthcare utilization into baseline eligibility.
- A SNOMED CT diagnosis or ATC drug ancestor pulls in unrelated descendants (for example, `Pancytopenia` and `Aplastic anemia` under SNOMED `Immune thrombocytopenia`, or IV procedural sedation mixed into outpatient benzodiazepines).
- Outcomes cluster in the first 7 days of the Time-at-Risk window because baseline diagnostic workups or discharge billing carry over past index.
- Coding transitions (such as ICD-9 to ICD-10) or clinic-level recording gaps let models achieve inflated AUROC purely from care-site ID or calendar year.

Every task in `PredictionTaskCatalogue` is verified against three quality checks (and authored under the formal [Cohort Design Rules and Specification](cohort-design-rules.md)):

1. **Zero target look-ahead:** Enforced programmatically in CI across all 170 target cohorts.
2. **Clinical literature precedent:** Matched to peer-reviewed multivariable prediction models with verified PubMed PMIDs and documented OMOP deviations.
3. **Seven-module empirical screening (`TaskDiagnosticsV3`):** Executed on real OMOP CDM databases using aggregate-only SQL diagnostics (`minCellCount = 5`).

## 1. Causal Prediction Timeline (Zero Target Look-Ahead) { #causal-timeline }

At Day 0 (the index prediction moment), a model may use only information recorded on or before Day 0. Outcomes are evaluated over the Time-at-Risk (TAR) window `[risk_window_start, risk_window_end]`, with an optional short blanking period (7 to 90 days) when immediate diagnostic-workup or discharge carry-over artifacts occur around index.

```mermaid
flowchart LR
    W["Prior Observation Washout\n(Day -365 to Day 0)"] --> I["Index Event (Day 0)\n0 Target Look-Ahead Allowed"]
    I --> B["Optional TAR Blanking\n(Days 1 to start - 1)"]
    B --> T["Time-at-Risk (TAR) Window\n(risk_window_start .. risk_window_end)"]
```

!!! example "Why target look-ahead breaks prediction"
    Several retrospective OHDSI PhenotypeLibrary definitions confirm chronic disease by requiring a second diagnosis 30 to 365 days after Day 0 (for example, stock `#923` Chronic Kidney Disease, `#957` Type 2 Diabetes, `#134` ADHD, `#290` Thyroiditis, and `#1433` Pregnancy). That rule is appropriate for retrospective descriptive epidemiology, but invalid for patient-level prediction because at Day 0 it is unknown whether a patient will survive and return months later.

Automated CI tests (`python/tests/test_catalogue.py` and `pkg/tests/testthat/test-catalogue.R`) parse all 170 target cohorts and verify that no target inclusion criterion has a `StartWindow.End` extending past Day 0. Whenever a stock PhenotypeLibrary target uses look-ahead, we ship a zero-lookahead rebuild (`#91xxx`–`#94xxx`) requiring confirmation strictly on or before Day 0.

## 2. Literature Precedent Grades and Task Ordering { #grades }

Every task in the General Practice (35 tasks) and Hospital & ICU (38 tasks) batteries is matched against peer-reviewed clinical prediction literature (primary PMIDs verified via NCBI E-utilities):

| Grade | Meaning | Examples |
|:---:|---|---|
| **A** | Published multivariable clinical prediction model with external validation (established clinical risk score or multi-database OHDSI benchmark matching target, outcome, and horizon). | GARFIELD-AF, MAGGIC, SCORE2, QFracture, QDiabetes, QCancer, BARC, QMortality, CRB-65 / CURB-65, GRACE 2.0, MELD, KFRE, SMART2 |
| **B** | Published clinical prediction model with internal validation, or an established real-world primary-care or OHDSI prediction benchmark. | OHDSI TRD, LUTIRE recurrent UTI, FeederNet steroid fracture, CPRD postherpetic neuralgia |
| **D** | No validated clinical prediction model precedent (pure comorbidity or association pair). | Excluded from all bundled waves |

### Ordering Within Settings

Within General Practice (#1 to #35) and Hospital & ICU (#1 to #38), tasks are ordered by literature precedent, cohort portability, event count, and diagnostic metrics:

- **Tier 1 (Primary Reference):** Grade A external precedent, simplest execution (Stock PhenotypeLibrary or Pure Circe JSON), strong event power, low Site+Year confounding (`syAUC`), and broad care-site coverage.
- **Tier 2 (Core):** Grade A tasks with passing diagnostics, slightly narrower clinical populations, or care-setting-adapted definitions.
- **Tier 3 (Specialized / Lab-Driven):** Grade A tasks requiring specific laboratory measurements, multi-dialect OHDSI SQL sidecars (such as relative eGFR decline), or narrower specialty subpopulations.
- **Tier 4 (Grade-B Real-World Benchmarks):** Internally validated or established primary-care and OHDSI prediction benchmarks (#32 to #35 in General Practice).

### Paper Alignment and Documented Deviations { #paper-deviations }

Prospective registries and clinical trials often use eligibility criteria that cannot be operationalized reliably in routine OMOP EHR or claims data (such as subjective investigator-judged risk factors or envisaged prospective follow-up) or would restrict cross-database portability (such as fixed historical recruitment windows or 10-year horizons with heavy EHR loss to follow-up).

All 73 tasks with a `primary_pmid` (35 General Practice, 38 Hospital & ICU) record three explicit alignment fields across the task CSVs, Python `TaskSpec`, R data frames, and [Task Explorer](explorer.md):

- `paper_alignment`: Whether the OMOP definition is `"aligned"` or `"adapted"` relative to the cited study.
- `paper_population`: Factual summary of the cited paper's study population, key exclusions, care setting, outcome, and horizon, verified from PubMed and PMC Methods.
- `paper_deviations`: Semicolon-separated list of material deviations between the cited paper and the bundled OMOP cohort, each paired with its rationale.

#### Example: `af_to_mortality_1y` vs. GARFIELD-AF (PMID 29273652)

| Dimension | GARFIELD-AF Paper (PMID 29273652) | Bundled OMOP Task (`#94059 → #25`) | Reason for Adaptation |
|---|---|---|---|
| **Population** | 39,898 adults (>=18) with newly diagnosed non-valvular AF (excluding mechanical valves, severe valve disease, and reversible AF) | Adults (>=18) with newly recorded non-valvular AF or atrial flutter (`#94059`: AF `313217` + Flutter `314665`, excluding prior mitral stenosis `315273`, prosthetic heart valve status `42538119`, and mechanical valve replacement `44783274` with `IgnoreObservationPeriod = true`) | Standard primary-care coding (ICPC-1 `K78.00`, unspecified ICD-10 `I48`) already merges AF and flutter under `313217`. Both the **2023 ACC/AHA/ACCP/HRS Guideline** ([PMID 38033089](https://pubmed.ncbi.nlm.nih.gov/38033089/), Class 1 LOE B-NR) — *"For patients with AFL, anticoagulant therapy is recommended according to the same risk profile used for AF"* — and **2024 ESC Guidelines** ([PMID 39210723](https://pubmed.ncbi.nlm.nih.gov/39210723/), Class I LOE B) manage flutter under the same risk framework and narrow the DOAC valvular exclusion to mechanical valves and moderate-to-severe mitral stenosis. Encoding those three exclusions as `Count == 0` (`IgnoreObservationPeriod = true`) excludes valvular AF on granular ICD-10/SNOMED databases while degrading gracefully with zero attrition on coarse ICPC primary-care EHRs (see [Sensitivity-First Graceful Degradation](cohort-design-rules.md#graceful-degradation)). |
| **Risk-factor gate** | Required >=1 investigator-judged (non-prespecified) stroke risk factor and envisaged follow-up | No subjective risk-factor gate | Non-prespecified clinician judgment and prospective follow-up intent are unavailable in retrospective EHRs. |
| **Index & window** | Prospective enrollment within 6 weeks of diagnosis (Mar 2010–Jul 2015, 35 countries) | Day-0 first recorded AF/flutter after 365-day prior observation across all database years | Eliminates enrollment delay, enforces zero look-ahead, and runs on any historical or current OMOP CDM. |
| **Outcome** | 1-year all-cause mortality via 4-monthly follow-up interviews and hospital records | 1-year all-cause mortality (`#25`) over days 1–365 with observation-period censoring | Standardized OMOP `death` table ascertainment matching the 1-year mortality endpoint. |

## 3. Empirical Screening (`TaskDiagnosticsV3`) { #diagnostics }

Before releasing a task wave, we materialize its target and outcome cohorts on real OMOP CDM databases (see [Validated Databases Reference](populations/index.md#validated-databases)) and run `TaskDiagnosticsV3` (`runTaskDiagnosticsV3()` in the R package).

### Evaluation Cohort Construction

For every task `(target_id, outcome_id, risk_window_start, risk_window_end, washout_days, remove_prior_outcome)`:

1. **First target entry:** Select each patient's earliest `cohort_start_date` in the target cohort (`index_date`).
2. **Washout and eligibility:** Require continuous observation for at least `washout_days` before `index_date` (default 365 days) and at least `risk_window_start` days of follow-up after `index_date`.
3. **Prior-outcome exclusion:** When `remove_prior_outcome = TRUE`, exclude patients with an outcome event strictly before `index_date + risk_window_start`.
4. **Outcome capture:** Record whether an outcome occurs within `[index_date + risk_window_start, index_date + risk_window_end]` while still within `observation_period_end_date`.
5. **Bounded diagnostic samples:** Detail queries inspect deterministic samples of up to 25,000 target patients and 5,000 outcome cases so full-wave screening completes quickly on large databases.

### Automated Verdict Rules { #verdict }

Each `(task, database)` cell receives one automated verdict based on four quantitative gates evaluated in priority order:

```mermaid
flowchart TD
    S["Task x Database Screened"] --> E{"Events < 100?"}
    E -- Yes --> LOW["LOW_EVENTS\nInsufficient power in this DB"]
    E -- No --> C{"Site+Year AUC >= 0.70\nOR Zero-Event Sites > 25%?"}
    C -- Yes --> CONF["CONFOUNDING_FLAG\nSite or calendar-year artifact"]
    C -- No --> R{"Early Ratio > 5.0\n(when risk_window_end >= 31d)?"}
    R -- Yes --> REV["REVIEW_FLAG\nFirst-7-day TAR spike (inspect)"]
    R -- No --> PASS["PASS_V3\nPasses all automated gates"]
```

In `v3_flags`, `zero-sites>25%` is logged whenever `events >= 50` and `early-events-spike` whenever `events >= 10` and `risk_window_end >= 31`; tasks with `events < 100` always receive `LOW_EVENTS` first.

| Verdict | Meaning | Action on Your Database |
|---|---|---|
| `PASS_V3` | Sufficient power (>=100 events), low site/year confounding, and no first-7-day TAR spike. | Verify M1/M7 clinical purity once, then train models directly. |
| `REVIEW_FLAG` | Early-Event Ratio > 5.0 in the first 7 days of the TAR window (`risk_window_start` to `risk_window_start + 6`). | Inspect the M3 temporal profile. Increase `risk_window_start` (for example, 15d or 30d) if caused by workup or billing carry-over; keep as-is and document if biologically acute (for example, week-1 ACEi angioedema). |
| `CONFOUNDING_FLAG` | Site+Year CV AUROC >= 0.70 or >25% of population in zero-event care sites. | Compare `yrAUC` vs. `syAUC` and `pct_zero_event_sites`: restrict to the ICD-10 era (>= 2016-01-01) if driven by a coding transition, or exclude non-reporting clinics. |
| `LOW_EVENTS` | Fewer than 100 outcome events in this database. | Often expected from database scope (for example, mortality in databases without a `death` table, pediatric/maternal tasks in Medicare >=65, or geriatric tasks in commercial <65). Otherwise check M2 orphan concepts. |

Passing the 4 automated quantitative gates (`PASS_V3`) does not guarantee that concept hierarchies are free of vocabulary traps. Aggregate tables from M1–M7 are also audited manually; two Wave 2 tasks passed every automated gate 6/6 yet were refined via M1 and M7.

### Diagnostic Modules Summary (M1–M7)

| Module | Question Answered | Role | Healthy vs. Flagged Signal |
|:---:|---|---|---|
| **[M1](#m1)** | Are the intended diagnoses, drugs, or procedures entering the cohorts? | Clinical audit | Top concepts match definition vs. unintended SNOMED/ATC descendants (`Pancytopenia` inside ITP, `celecoxib` inside antineoplastics). |
| **[M2](#m2)** | Did we miss high-volume standard concepts recorded in this database? | Advisory audit | No major unincluded synonyms vs. domain shift (for example, metastases mapped to `Measurement` instead of `Condition`). |
| **[M3](#m3)** | Are outcomes genuine new events rather than baseline workup or carry-forward codes? | Gate (`ER`) + audit | `Early Ratio <= 5.0` and new post-event treatment at `[+1, +30]` vs. flat carry-forward percentages or `ER > 5.0` spike. |
| **[M4](#m4)** | Do outcomes occur in the expected care setting (inpatient/ED vs. outpatient)? | Clinical audit | Acute outcomes in inpatient/ED (`pct_on_vstart` checked for day-0 back-dating); GP tasks not blocked by inpatient filters. |
| **[M5](#m5)** | Can a trivial model predict the outcome using only care-site ID and index year? | Hard gate | `syAUC < 0.70` (typically 0.50–0.65) and zero-event sites <=25% vs. ICD-9 to ICD-10 jump or non-coding clinics. |
| **[M6](#m6)** | How many non-cases complete follow-up vs. experience censoring or competing death? | Clinical audit | High `pct_complete_noncase` vs. heavy true loss to follow-up, missing `death` table, or high competing mortality. |
| **[M7](#m7)** | Are drug routes systemic/oral as intended, and are lab measurement units consistent? | Clinical audit | Oral tablets/capsules and consistent lab units vs. topical gels, eye drops, IV sedation, or mixed temperature/concentration units. |

### Screening Audit Examples

| Example Task | Diagnostic Signals | Outcome and Action |
|---|---|---|
| `af_to_mortality_1y` (IPCI version S) | 3,424 events (6.72%), `ER = 0.48`, `syAUC = 0.565`, 2.6% zero-event sites, M1 = `Atrial fibrillation` | `PASS_V3` (#1 GP task): high event count, near-random site/year baseline, verified index codes. |
| `big6_surg_ra_to_ild_3y` (US Claims & EHR) | Before fix: `syAUC = 0.78` (`CONFOUNDING_FLAG` from 2015 ICD-9 to ICD-10 shift). After `#91858` (>= 2016-01-01): `syAUC = 0.545–0.592` | M5 identified a calendar-era artifact; restricting incident RA to the ICD-10 era removed 4/4 confounding flags. |
| `big6_np_bzd_new_user_to_injurious_fall_180d` (US Claims & EHR) | 6/6 `PASS_V3` (494k events, `ER = 1.60`, `syAUC = 0.577`), but M7 showed 37–57% `midazolam Injectable Solution` | M7 caught procedural IV colonoscopy sedation missed by automated gates. Rebuilt as oral-only `#93063` (bundled in v0.8.0; pending `wave2c` confirmation). |

### Detailed Module Reference (M1–M7)

<details id="m1" markdown="1">
<summary><strong>M1: Index Code Purity</strong> (<code>index_codes_v3.csv</code>)</summary>

**Output:** `index_codes_v3.csv` (`concept_id`, `concept_name`, `vocabulary_id`, `domain_id`, `n_persons`, `pct_of_sample`).

**Rationale:** OMOP concept sets expand through SNOMED CT and ATC hierarchies (`includeDescendants = TRUE`). One unexpected descendant can contaminate a cohort with the wrong condition or drug without raising a SQL error or statistical flag.

**Computation:** Joins the sampled target cohort (up to 25,000 patients) and outcome cases (up to 5,000 patients) back to OMOP domain tables on exact `index_date` or `outcome_date` and ranks the top 10 standard concepts driving cohort entry.

**Audit findings fixed in this catalogue:**

- SNOMED `Immune thrombocytopenia` (`4103532`) included `Pancytopenia` (`432881`; 43–60% of entries) and `Aplastic anemia` (`137829`; 29%), leaving only 14–16% true ITP. Cohort `#93062` excludes all 12 non-ITP descendants (bundled in v0.8.0; pending `wave2c` confirmation).
- ATC `L01` (Antineoplastic agents) included `celecoxib` because of its legacy familial adenomatous polyposis indication. Caught on IPCI prior to US screening and excluded in `#93061` (0 celecoxib entries across all 6 US databases).
- SNOMED `Intracranial injury` pulled in ischemic stroke, cerebral infarction, and sunstroke. Excluded in `#93024` (TBI; 0 stroke entries across all 6 US databases).
- Stock `#923` (CKD) included `Renal failure syndrome` (`192359`), pulling in 30–57% Acute Kidney Injury. Removed in `#91924` (0% AKI across all 6 US databases).
- Stock `#768` (Sickle Cell Anemia) included generic `Hemoglobinopathy` (`432868`; 75% of the cohort). Replaced by true Sickle Cell Disease `#93065` (bundled in v0.8.0; pending `wave2c` confirmation).

</details>

<details id="m2" markdown="1">
<summary><strong>M2: Database-Native Orphan Concept Scan</strong> (<code>orphan_concepts_v3.csv</code>)</summary>

**Output:** `orphan_concepts_v3.csv` (`concept_id`, `concept_name`, `domain_id`, `vocabulary_id`, `person_count`).

**Rationale:** Vocabulary releases and local ETL mappings vary across health systems. A phenotype authored years earlier may miss high-volume standard concepts recorded today or miss concepts that moved from `Condition` to `Measurement`.

**Computation:** Builds a once-per-database table of standard concepts in `Condition`, `Drug`, `Procedure`, and `Measurement` occurring in >=500 persons. For each cohort, extracts keywords from concept-set names and lists up to 8 high-prevalence standard concepts not in the cohort whose names match those keywords.

**Interpretation:** Orphan candidates are advisory (logged as `orphans(N)` in `v3_flags`, never an automatic failure, because keyword matches also return intentionally excluded conditions).

**Audit finding fixed:** Stock `#854` (Distant Metastasis) produced near-zero events on US claims because modern OMOP Oncology vocabularies map ICD-10 `C78`/`C79` metastases into `Measurement` (`Cancer Modifier`, concept `36769180`) instead of `Condition`. Rebuilding `#91854` on `Measurement` recovered 57,690 colorectal cancer metastases across all 6 US databases.

</details>

<details id="m3" markdown="1">
<summary><strong>M3: Outcome Temporal Corroboration and Early-Event Ratio</strong> (<code>temporal_profile_v3.csv</code>)</summary>

**Output:** `temporal_profile_v3.csv` plus `early_d1_7_pct` and `early_ratio` in `summary_v3.csv`.

**Rationale:** An outcome recorded immediately after Day 0 is often not a new future event, but either a baseline workup result arriving days later (for example, biopsy pathology or scheduled colonoscopy) or a historical diagnosis copied onto a follow-up claim.

**Computation:**

1. **Early-Event Ratio (`early_ratio`; automated `REVIEW_FLAG` if > 5.0 when `risk_window_end >= 31` days and `events >= 10`):** Compares the share of outcomes occurring in the first 7 days of the TAR window (`risk_window_start` through `risk_window_start + 6`) against a constant daily hazard over observed person-days:

```text
observed_first7_share = (events in first 7 days of TAR) / total_events
expected_first7_share = min(1, (7 * population) / total_observed_tar_person_days)
early_ratio           = observed_first7_share / expected_first7_share
```

An Early Ratio of 1.0 matches the background daily rate; values above 5.0 indicate more than 5x the background rate during the first 7 days of TAR.

2. **Clinical Temporal Profile (`temporal_profile_v3.csv`):** For up to 5,000 outcome cases, tabulates the top 8 co-occurring Conditions and top 6 ATC 4th-level Drug classes across four windows around the outcome date: `[-365, -31]` (chronic baseline), `[-30, -1]` (immediate pre-event prodrome), `day 0` (outcome day), and `[+1, +30]` (new post-event treatment). A true incident event shows a distinct diagnostic signature at `day 0` and new treatment starting in `[+1, +30]`, whereas carry-forward billing shows flat percentages across all four windows.

**Audit findings fixed:**

- Moving `risk_window_start` from 1 or 15 days to 15 or 30 days eliminated baseline workup and discharge carry-over billing on 11 Wave 1 tasks (lifting Wave 1 eligible pass rate from 73.2% to 98.0%) and 4 Wave 2 tasks (`AMI → recurrent MI/stroke`, `TBI → PTE`, `Schizophrenia → clozapine`, `Hematochezia → CRC`; queued in `wave2c`).
- When an early spike is biologically expected (for example, acute first-week angioedema after starting an ACE inhibitor, `ER = 4.3–5.8`), `risk_window_start = 1` is preserved and documented.

</details>

<details id="m4" markdown="1">
<summary><strong>M4: Visit Context on Outcome Date</strong> (<code>visit_context_v3.csv</code>)</summary>

**Output:** `visit_context_v3.csv` (`visit_type`, `n_cases`, `pct_cases`, `pct_on_vstart`).

**Rationale:** The same diagnosis code behaves differently across care settings. An acute myocardial infarction recorded only on an outpatient follow-up claim is frequently a carried-forward history code, whereas requiring an inpatient visit in a primary-care EHR (`IPCI`) drops the majority of genuine events.

**Computation:** For up to 5,000 outcome cases, joins `outcome_date` to `visit_occurrence` (`outcome_date BETWEEN visit_start_date AND visit_end_date`) and reports `pct_cases` by `visit_type` alongside `pct_on_vstart` (percentage of cases whose `outcome_date` equals `visit_start_date`). In inpatient EHRs that stamp discharge diagnoses onto admission day 0, high `pct_on_vstart` warns that same-stay complications leak onto Day 0 unless discharge timestamps or `risk_window_start >= 1` are used.

**Audit findings:** Verified inpatient/ED anchoring for acute claims outcomes, prevented inpatient-only visit filters from breaking General Practice tasks (`#94xxx`), and guided exact timestamp separation on Hospital & ICU tasks (`#95xxx`).

</details>

<details id="m5" markdown="1">
<summary><strong>M5: Site and Calendar-Year Confounding</strong> (<code>syAUC</code>, <code>yrAUC</code>, <code>pct_zero_event_sites</code>)</summary>

**Output:** `auroc_site_plus_year` (`syAUC`), `auroc_year_only` (`yrAUC`), and `pct_zero_event_sites` in `summary_v3.csv`.

**Rationale:** In multi-practice EHRs and multi-decade claims databases, a model can achieve an inflated AUROC (for example, 0.78) without modeling patient-level clinical risk simply by learning which clinic records a diagnosis or which calendar year the patient entered (such as after the October 2015 ICD-10 transition, or when only a subset of clinics submit labs).

**Computation (in memory only; no small-site counts exported):**

1. Aggregates the task cohort to `(care_site_id, index_year, n_events, n_non_events)`.
2. Splits cells into 5 stratified folds and fits an additive log-odds model using only `care_site_id` and `index_year` with Empirical-Bayes shrinkage (`m = 20` pseudo-observations toward training-fold base rate `p0`):

```text
p_site = (site_events + 20 * p0) / (site_total + 20)
p_year = (year_events + 20 * p0) / (year_total + 20)
score  = logit(p_site) + logit(p_year) - logit(p0)
```

3. Evaluates 5-fold cross-validated AUROC for Site + Year (`syAUC`) and Year only (`yrAUC`), plus `pct_zero_event_sites` (share of target population in care sites with zero recorded outcome events when >1 care site exists).

**Automated `CONFOUNDING_FLAG` thresholds:** `syAUC >= 0.70` (healthy tasks typically sit between 0.50 and 0.65) or `pct_zero_event_sites > 25%`.

**Audit findings fixed:**

- `big6_surg_ra_to_ild_3y`: Pre-2016 ICD-9 coding shift pushed `syAUC` above 0.70. Restricting incident RA entry to the ICD-10 era (`>= 2016-01-01` after `First = TRUE`, cohort `#91858`) lowered `syAUC` from 0.78 to 0.545–0.592 across all 6 US databases (0/6 confounding flags).
- `big6_onc_scd_to_acute_chest_syndrome_1y`: Acute Chest Syndrome (`D57.x1`) exists only in ICD-10, pushing `syAUC` to 0.725–0.897. Rebuilt in `#93065` with `index_date >= 2016-01-01` (bundled in v0.8.0; pending `wave2c` confirmation).

</details>

<details id="m6" markdown="1">
<summary><strong>M6: Censoring and Competing Risk</strong> (<code>pct_complete_noncase</code>, <code>pct_true_ltfu</code>, <code>pct_competing_death</code>)</summary>

**Output:** `pct_complete_noncase`, `pct_admin_censored`, `pct_true_ltfu`, `pct_competing_death`, and `post_obs_deaths_in_tar` in `summary_v3.csv`.

**Rationale:** Binary classifiers treat non-events as confirmed event-free, which biases calibration when large fractions of patients leave insurance coverage early or die from competing causes. Some databases also lack a populated `death` table or record deaths after `observation_period_end_date`.

**Computation:** Reports four non-case (`has_event = 0`) strata expressed as percentages of the total target population (summing with `event_rate_pct` to ~100%):

1. `pct_complete_noncase`: Non-cases observed through the full risk window (`follow_days >= risk_window_end`).
2. `pct_competing_death`: Non-cases with a recorded death between `index_date + 1` and `index_date + risk_window_end`. (Where `observation_period_end_date` stays open past death, a deceased non-case with `follow_days >= risk_window_end` can appear in both `pct_complete_noncase` and `pct_competing_death`.)
3. `pct_admin_censored`: Surviving non-cases whose follow-up ended early because `observation_period_end_date` fell within 90 days of database end (benign calendar right-censoring).
4. `pct_true_ltfu`: Surviving non-cases leaving observation more than 90 days before database end (true loss to follow-up).

M6 also reports `post_obs_deaths_in_tar`, counting deaths recorded inside the TAR window after `observation_period_end_date`. When `pct_true_ltfu` is large over 3–5 year horizons, prefer survival or censoring-weighted models; when `pct_competing_death` is substantial, evaluate Fine-Gray competing-risk models alongside binary models.

</details>

<details id="m7" markdown="1">
<summary><strong>M7: Drug Route and Lab Unit Audit</strong> (<code>drug_route_v3.csv</code>, <code>lab_units_v3.csv</code>)</summary>

**Output:** `drug_route_v3.csv` and `lab_units_v3.csv`.

**Rationale:** Selecting an RxNorm Ingredient (such as `diclofenac` or `diazepam`) with `includeDescendants = TRUE` pulls in every formulation, including topical gels, eye drops, nasal sprays, and IV procedural sedation. Similarly, the same LOINC measurement can appear in mixed units (such as Celsius vs. Fahrenheit or `mmol/L` vs. `mg/dL`).

**Computation:**

1. **Drug Route Audit:** Maps index-day prescriptions through `concept_ancestor` to standard RxNorm `Clinical Drug Form` (for example, `Oral Tablet`, `Topical Gel`, `Injectable Solution`) and reports the top 8 forms (`n_persons`, `pct_of_sample`).
2. **Lab Unit Audit:** Tabulates the top 8 `(measurement_concept_id, unit_concept_id)` pairs with `n_rows`, `n_persons`, and `mean_val` (omitting `MIN` and `MAX` to prevent single-patient outlier disclosure).

**Audit findings fixed:**

- **Systemic NSAIDs (`#93013`):** Excluded 66 topical, ophthalmic, otic, and dermal NSAID forms prior to production, reducing topical and ophthalmic leakage to 0.0% across all 6 US databases.
- **Outpatient Benzodiazepines (`#93043` → `#93063`):** M7 showed that `midazolam Injectable Solution` accounted for 37.4% (`OPTUM_CLAIMS`) to 57.1% (`HEALTHVERITY`) of index prescriptions from routine IV colonoscopy sedation. Rebuilt as `#93063` removing midazolam and excluding 35 non-oral forms (bundled in v0.8.0; pending `wave2c` confirmation).

</details>

### Privacy and Small-Cell Protection (`minCellCount = 5`) { #privacy }

`TaskDiagnosticsV3` is designed for multi-site OMOP networks where no patient-level data may leave a site:

- **Aggregate-only output:** No patient IDs, dates of birth, or row-level records are written to disk.
- **Automatic small-cell censoring (`v3CensorCounts`):** Every patient, event, or row count strictly between 1 and `minCellCount - 1` (1–4 by default) is replaced with `-5`.
- **Anti-back-calculation blanking:** Whenever a count is censored, derived rates, percentages, and means on that row (`event_rate_pct`, `early_d1_7_pct`, `early_ratio`, `pct_*`, `mean_*`) are set to `NA` so the censored integer cannot be recovered algebraically.
- **No extreme-value disclosure:** Lab audits report `mean_val` only (never `MIN`/`MAX`), and M5's `(care_site_id, index_year)` count table remains in memory and is discarded after computing `syAUC`.
- **Pre-zip verification (`assertNoSmallCells`):** Before `runCatalogueScreening()` creates the `.zip` archive, an independent gate re-scans every exported CSV and aborts if any uncensored small cell is detected.

## 4. Cohort Provenance and Multi-Dialect Portability { #provenance }

Every cohort records its provenance so researchers can distinguish untouched OHDSI PhenotypeLibrary cohorts from care-setting adaptations:

- **Stock OHDSI PhenotypeLibrary (`#23`–`#1272`):** Unmodified cohorts from OHDSI PhenotypeLibrary v3.37.0 retaining original cohort IDs (for example, `#25` All-cause mortality, `#405` Atrial Fibrillation outcome, `#864` Dementia, `#990` Bone Fracture outcome, `#991` Breast Cancer, `#1009` TRD, `#1030` Prostate Cancer).
- **Self-Contained Demographic Target Wrappers (`#96xxx`):** Because most Stock PhenotypeLibrary cohorts omit age bounds so they stay reusable as outcome definitions, target roles requiring an age constraint ship a `#96xxx` cohort preserving the parent clinical logic while encoding `Age` directly in JSON and SQL (for example, `#96405` = Stock PL `#405` + `Age >= 18`, `#96071` = Stock PL `#1071` + `Age 18–100`). CI verifies that every task's `min_age`, `max_age`, and `sex` metadata match its target JSON and SQL.
- **Causal Claims and EHR Cohorts (`#91xxx`–`#93xxx`):** Zero-lookahead rebuilds replacing vocabulary-rotted or look-ahead definitions (OMOP Oncology `Measurement` metastasis, pure CKD excluding AKI, pure primary ITP excluding pancytopenia, oral-only benzodiazepines, major above-/below-knee amputation, 14-day recurrent stroke era, and dual CPT4+SNOMED procedures).
- **General Practice Cohorts (`#94xxx`):** Primary-care Circe JSONs and outpatient laboratory cohorts without inpatient-only visit restrictions.
- **Hospital and ICU Cohorts (`#95xxx`):** Acute-care admission, discharge, ED, ICU, and KDIGO/lab cohorts with multi-dialect OHDSI SQL sidecars for exact timestamp alignment.

<details id="circe-age-placement" markdown="1">
<summary><strong>Where Age and Sex Filters Live in Circe Cohorts</strong></summary>

Age constraint placement in OHDSI Circe JSON determines which patients enter a cohort. Target cohorts place age filters according to cohort entry semantics:

- **Inside `PrimaryCriteria` (`.Age` on each domain criterion):** Used for episodic, prevalent, or age-threshold cohorts with `PrimaryCriteriaLimit = "First"` (for example, adult pneumonia `#94001`, adult asthma `#94018`, adult herpes zoster `#94039`, hypertensive adults >=40 `#96771`, and established adult IBD >=18 `#96775`). Circe evaluates `YEAR(event) - year_of_birth >= X` before selecting each patient's earliest qualifying event (`ordinal = 1`), so adults who previously had a childhood episode or pre-threshold diagnosis are not excluded.
- **Inside `AdditionalCriteria.DemographicCriteriaList`:** Used when `PrimaryCriteriaLimit = "All"` and `QualifiedLimit = "First"` or `"All"` (for example, adult AF `#96405`, general adult screening 18–100 `#96071`, sentinel fracture >=50 `#96990`, adult women UTI `#94037`, and T2DM `eGFR >= 60` `#94035`). Circe evaluates age before the qualified-event limit selects the first eligible adult index date.
- **Inside `InclusionRules`:** Used for first-ever incident adult-onset disease cohorts (`First = TRUE` or incident `PrimaryCriteriaLimit = "First"`, such as newly diagnosed T2DM `#96957`, CKD `#96924`, MDD `#96020`, RA `#91858`, and incident HTN `#94006`). Circe identifies the patient's true first-ever diagnosis first and then requires adult age at onset, preventing pediatric-onset chronic disease from entering as newly diagnosed at age 18 and producing an explicit attrition row in ATLAS.

</details>

All 278 bundled cohort SQL templates are verified in automated tests across all 8 OHDSI SQL dialects (`spark`, `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, and `duckdb`), including live DuckDB execution tests covering custom SQL age enforcement, SI-vs-US laboratory unit normalization (`mmol/L` vs `mg/dL`, `umol/L` vs `mg/dL`), parenteral/IV route guards, and ESRD/old-MI exclusions.
