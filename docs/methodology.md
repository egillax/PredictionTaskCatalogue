# Methodology & Quality Assurance

Building a reliable OMOP CDM clinical prediction benchmark is harder than pairing two cohort definitions from a library. In real healthcare databases, clinically sensible `(Target, Outcome)` pairs routinely fail in silent ways:

- A target cohort quietly **peeks into the future** (e.g., requiring a second confirmatory diagnosis 30–365 days *after* Day 0), leaking survival and future health status into the prediction moment.
- A **SNOMED CT** (diagnosis) or **ATC** (drug) parent code pulls in **unrelated conditions or routes** (e.g., `Pancytopenia` and `Aplastic anemia` nested under SNOMED `Immune thrombocytopenia`, or IV colonoscopy sedation mixed into outpatient benzodiazepines).
- An outcome spikes in the **first 7 days of the risk window** because clinicians are still completing the baseline diagnostic workup, rewarding models that detect already-suspected disease rather than predicting future risk.
- A coding transition (such as **ICD-9 → ICD-10**) or clinic-level recording gap allows a model to achieve a high AUROC purely by memorizing **which care site** or **which calendar year** a patient entered.

To prevent those failure modes before any model is trained, every task in `PredictionTaskCatalogue` passes through **three independent quality layers**:

1. **Zero Target Look-Ahead** — enforced programmatically in CI on every target cohort across all 170 tasks.
2. **Clinical Literature Precedent** — matched to peer-reviewed multivariable prediction models (PubMed-verified PMIDs).
3. **Seven-Module Empirical Screening (`TaskDiagnosticsV3`)** — executed on real OMOP CDM databases using strictly aggregate-only SQL diagnostics (`minCellCount = 5`).

---

## 1. Causal Prediction Timeline (Zero Target Look-Ahead) { #causal-timeline }

At **Day 0** (the index prediction moment), a prediction model may only use information recorded on or before Day 0. Outcomes are evaluated strictly over a **Time-at-Risk (TAR)** window `[risk_window_start, risk_window_end]` after Day 0, with optional short blanking (`7–90` days) when immediate diagnostic-workup or discharge carry-over artifacts occur around index.

```mermaid
flowchart LR
    W["Prior Observation Washout\n(Day -365 to Day 0)"] --> I["Index Event (Day 0)\n0 Target Look-Ahead Allowed"]
    I --> B["Optional TAR Blanking\n(Days 1 to start - 1)"]
    B --> T["Time-at-Risk (TAR) Window\n(risk_window_start .. risk_window_end)"]
```

!!! example "What target look-ahead looks like in practice"
    Several widely used OHDSI PhenotypeLibrary definitions confirm chronic disease by requiring a **second diagnosis 30 to 365 days after Day 0** (for example, stock `#923` Chronic Kidney Disease, `#957` Type 2 Diabetes, `#134` ADHD, `#290` Thyroiditis, and `#1433` Pregnancy). That is fine for retrospective descriptive epidemiology, but invalid for patient-level prediction: at Day 0, you cannot know whether a patient will survive and return for a second code six months later.

Every target cohort across all **170 bundled tasks** is parsed and checked in automated CI tests (`python/tests/test_catalogue.py` and `pkg/tests/testthat/test-catalogue.R`) to verify that **zero** target inclusion criteria have a `StartWindow.End` extending past Day 0. Whenever a stock PhenotypeLibrary target has look-ahead, we ship a zero-lookahead causal rebuild (`#91xxx`–`#94xxx`) that requires confirmation strictly on or before Day 0.

---

## 2. Literature Precedent Grades & Task Ranking { #grades }

Every curated task in the **General Practice** and **Hospital & ICU** batteries was matched against peer-reviewed PubMed clinical prediction literature (primary PMIDs verified against NCBI E-utilities):

| Grade | Meaning | Examples |
|:---:|---|---|
| **A** | Published multivariable clinical prediction model with **external validation** (an established clinical risk score or multi-database OHDSI benchmark matching the target, outcome, and horizon). | GARFIELD-AF, MAGGIC, SCORE2, QFracture, QDiabetes, QCancer, BARC, QMortality, CRB-65 / CURB-65, GRACE 2.0, MELD, KFRE, SMART2 |
| **B** | Published clinical prediction model with **internal validation**, or an established real-world primary-care / OHDSI prediction benchmark. | OHDSI TRD, LUTIRE recurrent UTI, FeederNet steroid fracture, CPRD postherpetic neuralgia |
| **D** | No validated clinical prediction model precedent (pure comorbidity or association pairs). | **Excluded** from all bundled waves |

### How Tasks Are Ranked (`#1` onward)

Within **General Practice (`#1`–`#35`)** and **Hospital & ICU (`#1`–`#38`)**, tasks are pre-ordered by plug-and-play benchmark quality so you can start directly at `#1`:

- **Tier 1 (Flagship Start-Here):** Grade A external precedent, simplest execution (Stock PhenotypeLibrary or Pure Circe JSON), strong event power, low Site+Year confounding (`syAUC`), and broad care-site coverage.
- **Tier 2 (Strong Core):** Grade A tasks with clean diagnostics, slightly narrower clinical populations, or care-setting-adapted definitions.
- **Tier 3 (Specialized / Lab-Driven):** Grade A tasks requiring specific laboratory measurements, multi-dialect OHDSI SQL sidecars (such as relative eGFR decline), or narrower specialty subpopulations.
- **Tier 4 (Grade-B Real-World Benchmarks):** Internally validated or established real-world OHDSI/primary-care prediction benchmarks (`#32`–`#35` in General Practice).

### Paper Alignment & Documented Deviations { #paper-deviations }

Prospective registries and randomized clinical trials frequently apply eligibility criteria that either cannot be operationalized reliably in routine OMOP EHR/claims data (for example, *subjective investigator-judged risk factors* or *envisaged prospective follow-up*) or would break cross-database portability (such as fixed historical recruitment windows or 10-year horizons with severe EHR loss to follow-up).

Rather than silently diverging from a cited paper — or overstating what a cohort SQL actually filters — every one of the **73 curated tasks with a `primary_pmid`** (`35` General Practice + `38` Hospital & ICU) carries three audited fields in the task CSVs, Python `TaskSpec`, R data frames, and [Task Explorer](explorer.md):

- **`paper_alignment`:** Whether the OMOP definition is `"aligned"` or `"adapted"` relative to the cited study.
- **`paper_population`:** Factual summary of the cited paper's actual study population, inclusion/exclusion rules, care setting, outcome, and horizon (verified directly from PubMed / PMC Methods).
- **`paper_deviations`:** Explicit semicolon-separated list of every material deviation between the cited paper and the bundled OMOP cohort, **each paired with its epidemiological or OMOP rationale**.

!!! example "Worked example: `af_to_mortality_1y` vs. GARFIELD-AF (PMID 29273652)"
    - **GARFIELD-AF paper:** Prospective registry (`2010–2015`, `n = 39,898`) of adults `>= 18` newly diagnosed with **non-valvular AF** within 6 weeks and `>= 1` investigator-judged (non-prespecified) stroke risk factor, excluding mechanical valves/severe valve disease and reversible AF; 1-year all-cause mortality.
    - **Bundled OMOP cohort (`#96405 → #25`):** Adults `>= 18` with newly recorded AF or atrial flutter (`Stock PL #405 + Age >= 18`, 365-day prior observation); 1-year all-cause mortality (`#25`).
    - **Documented deviations & reasons:** Includes valvular AF, atrial flutter, and reversible AF (reuses interoperable OHDSI AF phenotyping where echocardiographic valve severity and reversible-cause adjudication are not reliably coded in routine GP EHRs); omits investigator-judged risk factors and envisaged follow-up (unavailable in retrospective EHRs); replaces the 2010–2015 registry recruitment window and 6-week enrollment delay with Day-0 first-recorded adult AF after 365d washout (enables database-agnostic causal prediction with zero look-ahead).

---

## 3. Empirical Screening (`TaskDiagnosticsV3`) { #diagnostics }

Before releasing a task wave, we materialize its target and outcome cohorts on real OMOP CDM databases (see the [Validated Databases Reference](populations/index.md#validated-databases)) and run **`TaskDiagnosticsV3`** (`runTaskDiagnosticsV3()` in the R package).

### How the Evaluation Cohort Is Constructed

For every task `(target_id, outcome_id, risk_window_start, risk_window_end, washout_days, remove_prior_outcome)`:

1. **First target entry:** Take each patient's earliest `cohort_start_date` in the target cohort (`index_date`).
2. **Washout & eligibility:** Require continuous observation for at least `washout_days` before `index_date` (default `365` days) and at least `risk_window_start` days of follow-up after `index_date`.
3. **Prior-outcome exclusion:** When `remove_prior_outcome = TRUE`, remove anyone with an outcome event strictly before `index_date + risk_window_start`.
4. **Outcome capture:** Check whether an outcome occurs inside `[index_date + risk_window_start, index_date + risk_window_end]` while still within `observation_period_end_date`.
5. **Bounded diagnostic samples:** Detail queries inspect deterministic samples of up to **`25,000` target patients** and **`5,000` outcome cases** so the full battery finishes quickly even on 100M-patient databases.

---

### How the Automated Verdict Works { #verdict }

Every `(task, database)` cell receives one automated verdict based on four hard quantitative gates, evaluated in strict priority order:

```mermaid
flowchart TD
    S["Task x Database Screened"] --> E{"Events < 100?"}
    E -- Yes --> LOW["LOW_EVENTS\nInsufficient power in this DB"]
    E -- No --> C{"Site+Year AUC >= 0.70\nOR Zero-Event Sites > 25%?"}
    C -- Yes --> CONF["CONFOUNDING_FLAG\nSite or calendar-year artifact"]
    C -- No --> R{"Early Ratio > 5.0\n(when risk_window_end >= 31d)?"}
    R -- Yes --> REV["REVIEW_FLAG\nFirst-7-day TAR spike — inspect"]
    R -- No --> PASS["PASS_V3\nPasses all automated gates"]
```

*(Note: in the diagnostic `v3_flags` column, `zero-sites>25%` is logged whenever `events >= 50` and `early-events-spike` whenever `events >= 10` and `risk_window_end >= 31`; tasks with `events < 100` always receive `LOW_EVENTS` first.)*

| Verdict | Meaning | Recommended Action on Your Database |
|---|---|---|
| **`PASS_V3`** | Sufficient power (`>= 100` events), low site/year confounding, and no first-7-day TAR spike. | Check M1/M7 clinical purity once, then train models directly. |
| **`REVIEW_FLAG`** | Early-Event Ratio `> 5.0` in the first 7 days of the TAR window (`risk_window_start` to `risk_window_start + 6`). | Inspect M3 temporal profile. If workup or billing carry-over, increase `risk_window_start` (e.g., `15d` or `30d`); if biologically acute (e.g., first-week ACEi angioedema), keep as-is and document. |
| **`CONFOUNDING_FLAG`** | Site+Year CV AUROC `>= 0.70` or `> 25%` of population in zero-event care sites. | Compare `yrAUC` vs `syAUC` and `pct_zero_event_sites`: restrict to the ICD-10 era (`>= 2016-01-01`) if driven by a coding transition, or exclude non-reporting clinics. |
| **`LOW_EVENTS`** | Fewer than `100` outcome events in this database. | Often expected due to database scope (e.g., mortality in databases without a populated `death` table, pediatric/maternal tasks in Medicare `>= 65`, or geriatric tasks in commercial `< 65`). Otherwise check M2 orphan concepts. |

!!! important "Automated gates AND clinical-purity audits are both required"
    Passing the 4 automated quantitative gates (`PASS_V3`) guarantees statistical power, low site/year confounding, and no first-7-day TAR spike — **it does not guarantee that the underlying concept set is free of vocabulary hierarchy traps**. That is why we also review the aggregate tables from **M1–M7**. Two Wave 2 tasks passed every automated gate `6/6` yet were caught and refined via M1 and M7 (see examples below).

---

### At-a-Glance: All 7 Diagnostic Modules

| Module | Clinical Question Answered | Role | Healthy vs. Red-Flag Signal |
|:---:|---|---|---|
| **[M1](#m1)** | Are the *right* diagnoses/drugs/procedures actually entering the cohorts? | Clinical audit | Top codes match clinical definition vs. unexpected SNOMED/ATC descendants (`Pancytopenia` inside ITP, `celecoxib` inside chemo). |
| **[M2](#m2)** | Did we miss high-volume standard concepts recorded in this database? | Advisory audit | No major unincluded synonyms vs. domain shift (e.g., metastases stored in `Measurement` instead of `Condition`). |
| **[M3](#m3)** | Are outcomes genuine new events rather than baseline workup or carry-forward codes? | Gate (`ER`) + audit | `Early Ratio <= 5.0` + new clinical treatment at `[+1, +30]` vs. flat carry-forward percentages or `ER > 5.0` spike. |
| **[M4](#m4)** | Do outcomes occur in the expected care setting (inpatient/ED vs. outpatient)? | Clinical audit | Acute outcomes in Inpatient/ED (`pct_on_vstart` checked for day-0 back-dating); GP tasks not blocked by inpatient filters. |
| **[M5](#m5)** | Can a trivial model predict the outcome using *only* care-site ID and index year? | Hard gate | `syAUC < 0.70` (ideally `0.50–0.65`) and `zero-event sites <= 25%` vs. ICD-9→10 jump or silent non-coding clinics. |
| **[M6](#m6)** | How many non-cases are observed for the full horizon vs. censored or dying? | Clinical audit | High `pct_complete_noncase` vs. heavy true loss to follow-up, missing `death` table, or high competing mortality. |
| **[M7](#m7)** | Are drug routes systemic/oral as intended, and are lab measurement units consistent? | Clinical audit | Oral tablets/capsules & consistent lab units vs. topical gels, eye drops, IV procedural sedation, or mixed `°C`/`°F` units. |

---

### Concrete Examples: Reading Screening Results

| Example Task | Key Diagnostic Signals | Outcome & Lesson |
|---|---|---|
| **`af_to_mortality_1y`** *(IPCI version S)* | `3,424` events (`6.72%`), `ER = 0.48`, `syAUC = 0.565`, `2.6%` zero-event sites, M1 = `Atrial fibrillation` | **`PASS_V3` (#1 Flagship GP task):** Strong power, near-random site/year baseline, clean index codes. |
| **`big6_surg_ra_to_ild_3y`** *(US Claims & EHR)* | Before fix: `syAUC = 0.78` (`CONFOUNDING_FLAG` from 2015 ICD-9→10 shift). After `#91858` (`>= 2016-01-01`): `syAUC = 0.545–0.592` | **M5 caught a hidden calendar-era shortcut:** Restricting incident RA to the ICD-10 era eliminated `4/4` confounding flags. |
| **`big6_np_bzd_new_user_to_injurious_fall_180d`** *(US Claims & EHR)* | Statistically **`6/6 PASS_V3`** (`494k` events, `ER = 1.60`, `syAUC = 0.577`), **BUT** M7 showed `37–57%` `midazolam Injectable Solution` | **M7 caught what automated gates couldn't:** Half the cohort was IV colonoscopy sedation. Rebuilt as oral-only `#93063` (bundled in `v0.8.0`, queued for `wave2c` confirmation). |

---

### Detailed Module Reference (M1–M7)

#### M1 — Index Code Purity { #m1 }

**Output:** `index_codes_v3.csv` (`concept_id`, `concept_name`, `vocabulary_id`, `domain_id`, `n_persons`, `pct_of_sample`)

**Why it is needed:** OMOP concept sets expand through SNOMED CT and ATC hierarchies (`includeDescendants = TRUE`). One unexpected descendant link can silently flood a cohort with the wrong disease or drug without triggering any SQL error or statistical flag.

**What it computes:** Joins the sampled target cohort (up to `25,000` patients) and outcome cases (up to `5,000` patients) back to the OMOP domain tables on the exact `index_date` / `outcome_date` and ranks the **top 10 standard concepts** driving cohort entry.

**Real bugs caught & fixed in this catalogue:**

- **SNOMED `Immune thrombocytopenia` (`4103532`)** had `Pancytopenia` (`432881`, `43–60%`) and `Aplastic anemia` (`137829`, `29%`) as descendants — leaving only `14–16%` true ITP. Rebuilt as `#93062` excluding all 12 non-ITP descendants *(bundled in `v0.8.0`, queued for `wave2c` confirmation)*.
- **ATC `L01` (Antineoplastic agents)** includes `celecoxib` (an everyday arthritis NSAID) because of its legacy familial adenomatous polyposis (FAP) indication — caught on IPCI before US screening and excluded in `#93061` (`0` celecoxib hits across all 6 US databases).
- **SNOMED `Intracranial injury`** pulled in ischemic stroke, cerebral infarction, and sunstroke — excluded in `#93024` (TBI; `0` stroke hits across all 6 US databases).
- **Stock `#923` (CKD)** included `Renal failure syndrome` (`192359`), pulling in `30–57%` Acute Kidney Injury — stripped in `#91924` (`0%` AKI across all 6 US databases).
- **Stock `#768` (Sickle Cell Anemia)** included generic `Hemoglobinopathy` (`432868`, `75%` of the cohort) — replaced by true Sickle Cell Disease `#93065` *(bundled in `v0.8.0`, queued for `wave2c` confirmation)*.

#### M2 — Database-Native Orphan Concept Scan { #m2 }

**Output:** `orphan_concepts_v3.csv` (`concept_id`, `concept_name`, `domain_id`, `vocabulary_id`, `person_count`)

**Why it is needed:** Vocabulary updates and local extract-transform-load (ETL) mappings differ across health systems. A phenotype written years ago may miss high-volume standard concepts recorded in a database today (or miss concepts that migrated from `Condition` to `Measurement`).

**What it computes:** Once per database, builds a table of all standard concepts in `Condition`, `Drug`, `Procedure`, and `Measurement` occurring in **`>= 500` persons**. For each cohort, extracts domain keywords from the concept set names and lists up to **8 high-prevalence standard concepts NOT in the cohort** whose names match those keywords.

**How to interpret:** Orphan candidates are **advisory** (logged as `orphans(N)` in `v3_flags`, never an automatic failure, because keyword matches also pick up related but intentionally excluded conditions). Reviewers scan the list for genuinely missing synonyms or domain shifts.

**Real bug caught & fixed:** Stock `#854` (Distant Metastasis) produced near-zero events on US claims because modern OMOP Oncology vocabularies map ICD-10 `C78`/`C79` metastases into the `Measurement` table (`Cancer Modifier`, concept `36769180`) rather than `Condition`. Rebuilding `#91854` on `Measurement` recovered `57,690` colorectal cancer metastases across all 6 US databases.

#### M3 — Outcome Temporal Corroboration & Early-Event Ratio { #m3 }

**Output:** `temporal_profile_v3.csv` + `early_d1_7_pct`, `early_ratio` in `summary_v3.csv`

**Why it is needed:** An outcome recorded immediately after Day 0 is often **not** a new future event — it is either (a) a baseline workup result arriving days later (e.g., biopsy pathology or scheduled colonoscopy), or (b) a historical diagnosis copied forward onto a routine follow-up claim.

**What it computes (two complementary checks):**

1. **Early-Event Ratio (`early_ratio` — automated `REVIEW_FLAG` if `> 5.0` when `risk_window_end >= 31` days and `events >= 10`):** Compares the fraction of all outcomes occurring in the **first 7 days of the Time-at-Risk window** (`risk_window_start` through `risk_window_start + 6`, i.e., `tar_day = 1..7`) against what would be expected under a constant daily hazard over the cohort's observed person-days:

    ```text
    observed_first7_share = (events in first 7 days of TAR) / total_events
    expected_first7_share = min(1, (7 * population) / total_observed_tar_person_days)
    early_ratio           = observed_first7_share / expected_first7_share
    ```

    An Early Ratio of `1.0` means the first 7 days of TAR match the average daily event rate; `> 5.0` means those first 7 days have **more than 5× the background daily rate**, signaling a likely workup, billing carry-over, or immediate-switch spike.

2. **Clinical Temporal Profile (`temporal_profile_v3.csv`):** For up to `5,000` outcome cases, tabulates the top 8 co-occurring Conditions and top 6 ATC 4th-level Drug classes across four time windows around the outcome date: `[-365, -31]` (chronic baseline context), `[-30, -1]` (immediate pre-event prodrome), `day 0` (the outcome event itself), and `[+1, +30]` (new post-event treatment or follow-up). A true incident clinical event shows a clean diagnostic signature at `day 0` and new treatment starting in `[+1, +30]` (e.g., anticoagulants after AF/VTE), whereas carry-forward billing shows flat percentages across all four windows.

**Real bugs caught & fixed:**

- Moving `risk_window_start` from `1` or `15` days to `15` or `30` days eliminated baseline workup and discharge carry-over billing on `11` Wave 1 tasks (lifting Wave 1 eligible pass rate from `73.2%` to `98.0%`) and `4` Wave 2 tasks (`AMI → recurrent MI/stroke`, `TBI → PTE`, `Schizophrenia → clozapine`, `Hematochezia → CRC`, queued in `wave2c`).
- Conversely, when an early spike is **biologically genuine** (e.g., acute first-week angioedema after starting an ACE inhibitor, `ER = 4.3–5.8`), we intentionally keep `risk_window_start = 1` and document the pharmacology rather than blanking out real acute drug reactions.

#### M4 — Visit Context on Outcome Date { #m4 }

**Output:** `visit_context_v3.csv` (`visit_type`, `n_cases`, `pct_cases`, `pct_on_vstart`)

**Why it is needed:** The same diagnosis code means different things across care settings. An "acute myocardial infarction" recorded only on an outpatient follow-up claim is often a copied history code, whereas requiring an inpatient visit in a Dutch General Practice database (`IPCI`) will drop 95% of real events.

**What it computes:** For up to `5,000` outcome cases, joins `outcome_date` to `visit_occurrence` (`outcome_date BETWEEN visit_start_date AND visit_end_date`) and reports:

- `pct_cases` by `visit_type` (`Inpatient Visit`, `Emergency Room Visit`, `Outpatient Visit`, `No_Visit_On_Day`, etc.)
- `pct_on_vstart`: `% of cases` whose `outcome_date` equals `visit_start_date`. In inpatient EHRs that stamp every discharge diagnosis onto `visit_start_date` (admission day `0`), a high `pct_on_vstart` warns that same-stay complications would leak onto Day 0 unless discharge timestamps or `risk_window_start >= 1` are used.

**Real bugs caught & fixed:** Verified inpatient/ED anchoring for acute claims outcomes, prevented inpatient-only visit restrictions from breaking General Practice tasks (`#94xxx`), and guided exact timestamp separation on Hospital & ICU tasks (`#95xxx`).

#### M5 — Site and Calendar-Year Confounding { #m5 }

**Output:** `auroc_site_plus_year` (`syAUC`), `auroc_year_only` (`yrAUC`), and `pct_zero_event_sites` in `summary_v3.csv`

**Why it is needed:** In multi-practice EHRs and multi-decade claims databases, a complex ML model can achieve a deceptively strong AUROC (e.g., `0.78`) without learning *anything* about clinical patient risk — simply by learning **which clinic/GP practice** records a diagnosis or **which calendar year** the patient entered (e.g., when ICD-10 introduced a brand-new code in October 2015, or when only 40% of practices submit laboratory results).

**What it computes (strictly in memory — zero small-site export):**

1. Aggregates the full task cohort to a compact `(care_site_id, index_year, n_events, n_non_events)` table.
2. Splits every cell into **5 stratified folds** and fits a trivial additive log-odds model using **only `care_site_id` and `index_year`** with Empirical-Bayes shrinkage (`m = 20` pseudo-observations toward the training fold's base rate `p0`):

    ```text
    p_site = (site_events + 20 * p0) / (site_total + 20)
    p_year = (year_events + 20 * p0) / (year_total + 20)
    score  = logit(p_site) + logit(p_year) - logit(p0)
    ```

3. Evaluates the 5-fold cross-validated AUROC for **Site + Year (`syAUC`)** and **Year only (`yrAUC`)**.
4. Computes **`pct_zero_event_sites`**: the percentage of the target population belonging to care sites that recorded **zero** outcome events across the entire database (when `> 1` care site exists).

**Automated `CONFOUNDING_FLAG` thresholds:**

- `syAUC >= 0.70` (healthy tasks typically sit at `0.50–0.65`), **OR**
- `pct_zero_event_sites > 25%` (indicating large pockets of silent non-coding clinics).

**Real bugs caught & fixed:**

- **`big6_surg_ra_to_ild_3y`:** Pre-2016 ICD-9 coding shift pushed `syAUC` above `0.70`. Restricting incident RA entry to the ICD-10 era (`>= 2016-01-01` after `First = TRUE`, cohort `#91858`) dropped `syAUC` from `0.78` down to `0.545–0.592` across all 6 US databases (`0/6` confounding flags).
- **`big6_onc_scd_to_acute_chest_syndrome_1y`:** Because Acute Chest Syndrome (`D57.x1`) only exists in ICD-10, `syAUC` spiked to `0.725–0.897`. Rebuilt in `#93065` with `index_date >= 2016-01-01` *(bundled in `v0.8.0`, queued for `wave2c` confirmation)*.

#### M6 — Censoring & Competing Risk { #m6 }

**Output:** `pct_complete_noncase`, `pct_admin_censored`, `pct_true_ltfu`, `pct_competing_death`, and `post_obs_deaths_in_tar` in `summary_v3.csv`

**Why it is needed:** Binary clinical prediction models treat non-events as "definitely did not have the event" — but if 60% of patients left the insurance plan after 3 months, or 35% died from a competing cause before the outcome could occur, naive binary classification produces biased calibration. Some databases also have **unpopulated `death` tables** (e.g., commercial US claims without mortality linkage) or **deaths recorded *after* `observation_period_end_date`**.

**What it computes:** Reports four non-case (`has_event = 0`) strata, each expressed as **`% of the total target population`** (so together with `event_rate_pct` they account for ~100% of the cohort):

1. **`pct_complete_noncase`:** Non-cases observed through the entire risk window (`follow_days >= risk_window_end`).
2. **`pct_competing_death`:** Non-cases with a recorded death between `index_date + 1` and `index_date + risk_window_end`. *(In databases whose `observation_period_end_date` stays open past death, a deceased non-case with `follow_days >= risk_window_end` can appear in both `pct_complete_noncase` and `pct_competing_death`.)*
3. **`pct_admin_censored`:** Surviving non-cases whose follow-up ended early only because the **database itself ended** (`observation_period_end_date` within 90 days of the database's latest date) — benign calendar right-censoring.
4. **`pct_true_ltfu`:** Surviving non-cases who dropped out of observation **more than 90 days before database end** — true loss to follow-up (e.g., insurer churn).

Separately, M6 also reports **`post_obs_deaths_in_tar`**: the count of deaths recorded inside the TAR window *after* `observation_period_end_date` (catching ETLs that close observation periods slightly before recording death).

**How to use these numbers when modeling:** When `pct_true_ltfu` is large over a 3–5 year horizon, prefer survival / time-to-event models (or explicit censoring weights) over complete-case binary labels; when `pct_competing_death` is high (e.g., older oncology or heart-failure cohorts predicting non-fatal events), consider Fine-Gray competing-risk models alongside standard binary models.

#### M7 — Drug Route & Lab Unit Audit { #m7 }

**Output:** `drug_route_v3.csv` and `lab_units_v3.csv`

**Why it is needed:** In OMOP `concept_ancestor`, selecting an RxNorm **Ingredient** (like `diclofenac` or `diazepam`) with `includeDescendants = TRUE` pulls in **every formulation** — including topical gels, eye drops, nasal sprays, rectal suppositories, and IV procedural sedation. Similarly, in OMOP `measurement`, the same LOINC lab test (e.g., body temperature, hemoglobin, creatinine, eGFR) can be stored in **mixed units** (`°C` vs `°F`, `mmol/L` vs `mg/dL`, or `NO_UNIT`) across health systems.

**What it computes:**

1. **Drug Route Audit:** For every cohort referencing the `Drug` domain, maps index-day prescriptions up through `concept_ancestor` to their standard RxNorm **`Clinical Drug Form`** (e.g., `Oral Tablet`, `Topical Gel`, `Ophthalmic Solution`, `Injectable Solution`) and reports the top 8 forms (`n_persons`, `pct_of_sample`).
2. **Lab Unit Audit:** For every cohort referencing the `Measurement` domain, tabulates the top 8 `(measurement_concept_id, unit_concept_id)` pairs with `n_rows`, `n_persons`, and `mean_val` (intentionally omitting `MIN` and `MAX` to prevent single-patient outlier disclosure).

**Real bugs caught & fixed:**

- **Systemic NSAIDs (`#93013`):** Excluded **66** topical, ophthalmic, otic, and dermal NSAID forms pre-production → `0.0%` topical/ophthalmic leakage across all 6 US databases.
- **Outpatient Benzodiazepines (`#93043` → `#93063`):** M7 revealed that **`midazolam Injectable Solution [Versed]`** accounted for **`37.4%` (`OPTUM_CLAIMS`) to `57.1%` (`HEALTHVERITY`)** of index prescriptions — healthy adults receiving IV sedation for routine colonoscopies. Rebuilt as `#93063` dropping midazolam and excluding all 35 non-oral RxNorm / RxNorm Extension forms *(bundled in `v0.8.0`, queued for `wave2c` confirmation)*.

---

### Privacy & Small-Cell Protection (`minCellCount = 5`) { #privacy }

`TaskDiagnosticsV3` is built for multi-site OMOP networks where **no patient-level data may ever leave a site**:

- **Aggregate-only output:** Zero patient IDs, zero dates of birth, and zero individual rows are ever written to disk.
- **Automatic small-cell censoring (`v3CensorCounts`):** Every patient/event/row count strictly between `1` and `minCellCount - 1` (`1..4` by default) is replaced with `-5`.
- **Anti-back-calculation blanking:** Whenever a count is censored, derived rates, percentages, and means on that row (`event_rate_pct`, `early_d1_7_pct`, `early_ratio`, `pct_*`, `mean_*`) are automatically set to `NA` so the censored integer cannot be algebraically recovered.
- **No extreme-value disclosure:** Lab audits report `mean_val` only (never `MIN`/`MAX`), and M5's `(care_site_id, index_year)` count table stays strictly in memory and is discarded after computing `syAUC`.
- **Hard pre-zip gate (`assertNoSmallCells`):** Before `runCatalogueScreening()` writes the final `.zip` archive, an independent gate re-scans every exported CSV and aborts with an error if any uncensored small cell is found.

---

## 4. Cohort Provenance & Multi-Dialect Portability { #provenance }

Every cohort explicitly records its exact provenance so researchers know whether a definition is untouched OHDSI PhenotypeLibrary or adapted for a care setting:

- **Stock OHDSI PhenotypeLibrary (`#23`–`#1272`):** Unmodified cohorts directly from OHDSI PhenotypeLibrary v3.37.0, retaining their original cohort IDs (e.g., `#25` All-cause mortality, `#405` Atrial Fibrillation outcome, `#864` Dementia, `#990` Bone Fracture outcome, `#991` Breast Cancer, `#1009` TRD, `#1030` Prostate Cancer).
- **Self-Contained Demographic Target Wrappers (`#96xxx`):** Because most Stock PhenotypeLibrary definitions omit age limits so they stay reusable as outcome cohorts, any task requiring an age restriction (such as `Age >= 18`, `Age >= 40`, or `Age >= 50`) ships a deterministic `#96xxx` target cohort that preserves the exact clinical logic of its parent PhenotypeLibrary definition while baking the required `Age` rule directly into both Circe JSON and SQL (e.g., `#96405` = Stock PL `#405` + `Age >= 18`, `#96071` = Stock PL `#1071` + `Age 18–100`). Users never have to add separate post-hoc age filters — and CI tests verify that every task's `min_age` / `max_age` / `sex` metadata matches its target JSON and SQL.
- **Causal Claims & EHR Cohorts (`#91xxx`–`#93xxx`):** Zero-lookahead rebuilds replacing vocabulary-rotted or look-ahead PhenotypeLibrary definitions (OMOP Oncology `Measurement` metastasis, pure CKD excluding AKI, pure primary ITP excluding pancytopenia, oral-only benzodiazepines, major above-/below-knee amputation, 14-day recurrent stroke episode-collapse window [era], and dual CPT4+SNOMED procedures).
- **General Practice Cohorts (`#94xxx`):** Primary-care Circe JSONs and outpatient laboratory cohorts without inpatient-only visit restrictions.
- **Hospital & ICU Cohorts (`#95xxx`):** Acute-care admission, discharge, ED, ICU, and KDIGO/lab cohorts with multi-dialect OHDSI SQL sidecars for exact timestamp alignment.

### Where Age & Sex Filters Live in Circe Cohorts { #circe-age-placement }

In OHDSI Circe JSON, **where** an `Age` constraint is placed changes which patients enter a cohort. Rather than inserting every age rule in a single mechanical spot, every target cohort in `PredictionTaskCatalogue` uses the epidemiologically appropriate Circe placement:

- **Inside `PrimaryCriteria` (`.Age` on each domain criterion)** — used for **episodic, prevalent, or age-threshold cohorts** with `PrimaryCriteriaLimit = "First"` (e.g., adult CAP `#94001`, adult asthma `#94018`, adult herpes zoster `#94039`, hypertensive adults `>= 40` `#96771`, and established adult IBD `#96775`). Circe evaluates `YEAR(event) - year_of_birth >= X` **before** selecting each patient's earliest qualifying event (`ordinal = 1`), so adults who previously had a childhood episode or an earlier pre-threshold diagnosis are not silently dropped.
- **Inside `AdditionalCriteria.DemographicCriteriaList`** — used for cohorts with `PrimaryCriteriaLimit = "All"` and `QualifiedLimit = "First"` or `"All"` (e.g., adult AF `#96405`, general adult screening `18–100` `#96071`, sentinel fracture `>= 50` `#96990`, adult women UTI `#94037`, and T2DM `eGFR >= 60` `#94035`). Circe evaluates the age filter **before** the qualified-event limit picks the first eligible adult index date.
- **Inside `InclusionRules`** — used for **true first-ever incident adult-onset disease cohorts** (`First = TRUE` or incident `PrimaryCriteriaLimit = "First"`, such as newly diagnosed T2DM `#96957`, CKD `#96924`, MDD `#96020`, RA `#91858`, and incident HTN `#94006`). Circe locks onto the patient's true first-ever diagnosis first and then requires adult age at onset — preventing pediatric-onset chronic disease from masquerading as newly diagnosed at age 18 — while also generating a clean attrition row in ATLAS.

All **`250 / 250`** bundled cohort SQL templates are verified in automated tests across **all 8 OHDSI SQL dialects**: `spark` (Databricks), `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, and `duckdb`.
