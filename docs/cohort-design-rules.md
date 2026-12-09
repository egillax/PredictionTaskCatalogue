# Cohort Design Rules and Specification

Clinical prediction tasks executed on the OMOP Common Data Model (CDM) impose stricter methodological constraints than retrospective descriptive epidemiology or active pharmacovigilance phenotyping. A cohort definition that compiles without SQL errors and achieves high positive predictive value (PPV) in a retrospective safety study can still silently invalidate a clinical prediction model through post-index look-ahead, migrated pre-observation history leakage, vocabulary-granularity attrition, or subtle OHDSI Circe evaluation-order semantics.

This document specifies the design rules governing every target and outcome cohort in `PredictionTaskCatalogue`. It synthesizes OMOP cohort-engineering principles from OHDSI Circe, `Capr`, and [OHDSI Pegasus](https://github.com/OHDSI/Pegasus) with causal prediction requirements and multi-database empirical screening (`TaskDiagnosticsV3`), and is structured to serve both as a contributor reference and as a formal methodological specification.

---

## 1. Clinical Specification Before Operational Coding { #clinical-intent }

Every cohort begins with an explicit **clinical definition** strictly separated from database implementation artifacts (vocabulary IDs, table names, or SQL logic):

1. **Core clinical classifiers:** Define the clinical entity type (disease/disorder, symptom/sign, syndrome, history/status, exposure state), anatomical finding site, pathological process, morphology, and causative context or etiology.
2. **Refining modifiers:** Specify temporal course (acute, chronic, recurrent, incident vs. prevalent), severity/stage, life stage or age bounds, and care-setting context. Unconstrained attributes are left explicitly broad rather than silently narrowed.
3. **Explicit boundary exclusions:** Enumerate adjacent conditions, mimicking diagnoses, rule-out/suspected states, and history-only codes that lie outside clinical scope.
4. **Guideline-anchored justification:** Whenever clinical boundaries or adaptations from a published prediction score involve a substantive clinical choice (such as grouping related arrhythmias or defining subtype exclusions), anchor the rationale to current peer-reviewed clinical practice guidelines with verified PubMed IDs/DOIs and record material differences in `paperDeviations`.

### Epidemiological Course and Care-Setting Taxonomy

Each clinical entity is classified along two axes—**clinical course** and **expected care setting**—which govern downstream cohort exit, era collapsing, prior-outcome handling, and care-setting restrictions:

| Clinical Course | Typical Examples | Default Cohort Exit | `EraPad` | Prediction Outcome Role (`removePriorOutcome`) |
|---|---|---|---|---|
| **`PERSISTENT_STABLE`** | Atrial fibrillation, dementia, COPD, T2DM, primary malignancy | End of continuous observation (`observationExit`) | `0` days | Typically `TRUE` (incident onset; enforce `IgnoreObservationPeriod = true` on target) |
| **`PERSISTENT_RELAPSING`** | Asthma/COPD exacerbations, IBD flares, recurrent depression | Fixed offset (`fixedExit`) or persistence-gap era | Clinical inter-episode gap | `FALSE` when prior episodes are clinical predictors (or `TRUE` for first-ever onset) |
| **`TRANSIENT_RECURRENT`** | Acute MI, ischemic stroke, osteoporotic fracture, GI bleed, AKI, CAP, UTI | Bounded `fixedExit` (e.g., `startDate + 1d`) | Inter-episode gap (e.g., `14–90d`) | Often `FALSE` for secondary prevention/polyvascular scores (e.g., QFracture, SMART2); `TRUE` for first-ever primary prevention (e.g., SCORE2) |
| **`TRANSIENT_SINGLE`** | All-cause mortality, first live birth, surgical procedure | Fixed offset (`fixedExit`) or observation exit | `0` days | `TRUE` for death (structural); task-dependent for procedures |

| Expected Care Setting | Operational Implication for Cohort Authoring |
|---|---|
| **`ACUTE_CARE_EXPECTED`** | Inpatient/ED visit context improves PPV in hospital/claims databases (`wave1`, `wave2`, `hospital_icu`), but must **not** be applied to primary-care EHR cohorts (`general_practice`) where outpatient GP codes carry the primary record. |
| **`ACUTE_CARE_COMMON`** | Do not restrict by visit setting in the primary definition; inspect care-setting distribution empirically via [M4](methodology.md#m4). |
| **`OUTPATIENT_EXPECTED`** | Never require inpatient or ED visit context. |

---

## 2. Temporal Integrity and Prediction-Specific Rules { #temporal-integrity }

General-purpose phenotyping frameworks (including pharmacovigilance workflows such as OHDSI Pegasus) often improve PPV by indexing on an earliest suggestive code and confirming forward in a post-index window (for example, requiring a second diagnosis, procedure, or prescription within `[0, +30]` days). **Clinical prediction target cohorts must override this convention.**

### Rule 2.1 — Strict Zero Target Look-Ahead

At Day 0 (the clinical prediction moment), cohort membership may depend **only** on information recorded on or before Day 0:

- Every inclusion, demographic, and correlated criterion on a **target** cohort must satisfy `StartWindow.End <= 0` (`End.Coeff == -1`, or `End.Days == 0`).
- Post-index confirmation windows (`StartWindow.End > 0`) leak future survival, future healthcare utilization, and post-index clinical evolution into baseline eligibility, inducing immortal-time bias.
- Zero target look-ahead is enforced programmatically in CI across all 170 causal prediction tasks (`python/tests/test_catalogue.py` and `pkg/tests/testthat/test-catalogue.R`).
- Outcome cohorts may use short corroborative windows only when explicitly documented and compatible with the Time-at-Risk (TAR) censoring boundary.

### Rule 2.2 — Pre-`observation_period` Leakage Guard (`IgnoreObservationPeriod: true`)

A subtle structural interaction exists between OHDSI Circe SQL and modern longitudinal feature extractors:

- In Circe, `PrimaryCriteria` implicitly joins every domain table to `observation_period` (`event_date BETWEEN observation_period_start_date AND observation_period_end_date`). Consequently, an **outcome cohort** never captures diagnoses dated prior to a patient's `observation_period_start_date`.
- In primary-care EHR databases that migrate legacy problem lists prior to electronic registration (for example, over half of condition records in longitudinal GP registries can precede `observation_period_start_date`), an external modeling pipeline applying `removePriorOutcome = TRUE` against the generated outcome cohort will **fail to exclude prevalent cases** whose prior diagnosis sits before `observation_period_start_date`.
- When a prediction pipeline extracts historical baseline features without restricting strictly to the current observation period (e.g., all-prior lookbacks), those migrated pre-observation diagnoses leak directly into baseline predictors as prevalent-case shortcuts.

**Rule:**
1. Every non-mortality incident prediction task with `removePriorOutcome = TRUE` **must** encode an explicit `Count == 0` prior-outcome exclusion inside the **target cohort Circe JSON** with `StartWindow = (-Inf, 0)` (or `(-Inf, risk_window_start - 1)` when delayed TAR applies) and **`IgnoreObservationPeriod: true`**.
2. Every lifetime clinical exclusion in a target cohort (such as prior mechanical heart valve, prior mitral stenosis, prior malignancy, or prior end-stage kidney disease) **must** set **`IgnoreObservationPeriod: true`** so historical exclusions remain active regardless of when observation formally began.

### Rule 2.3 — Longitudinality of Lookback Windows

Observational databases frequently span a decade or more per patient. Lookback horizons must match biological persistence:

- Reserve all-time prior windows (`StartWindow = (-Inf, 0)`, `IgnoreObservationPeriod: true`) for **permanent, chronic, or lifetime-history states** (prior malignancy, mechanical valve replacement, prior incident outcome exclusion, established T1DM).
- Use **bounded lookbacks** (e.g., `(-365, 0)` or `(-90, 0)`) for **transient or time-varying states** (pregnancy, active medication exposure, acute infection, baseline laboratory measurements).
- Do not impose arbitrary `365`-day prior-observation windows on acute inpatient/ICU cohorts (`hospital_icu`) where patients enter at admission (`washoutDays = 0`); reserve `365`-day baseline washout for longitudinal outpatient/claims prediction tasks requiring structured medical history.

### Rule 2.4 — Time-at-Risk Blanking and Right-Censoring

- **TAR Blanking:** When diagnostic workups, delayed pathology reporting, or hospital discharge billing carry over past Day 0, set `risk_window_start` to `7–90` days based on empirical [M3 Early-Event Ratio and temporal profiles](methodology.md#m3). Preserve `risk_window_start = 1` when early events are biologically acute (e.g., week-1 ACE-inhibitor angioedema or 30-day pneumonia mortality).
- **Incomplete Follow-Up:** Consistent with Reps et al. (2021) [[2]](#references), dropping non-outcomes who are lost to follow-up (`drop_non_outcomes`) biases risk calibration upward and should be avoided; retain right-censored patients during model development (`keep`) and pair with survival modeling (e.g., Cox / IPCW evaluation) or explicit recalibration, particularly when [M6](methodology.md#m6) indicates substantial loss to follow-up or competing mortality.

---

## 3. Cross-Database Vocabulary Portability: Sensitivity-First Graceful Degradation { #graceful-degradation }

International OMOP networks span databases with markedly different source-coding granularity—from coarse primary-care classifications (such as Dutch ICPC-1, where a single code covers both atrial fibrillation and atrial flutter and omits valve-disease subtypes) to fine-grained hospital EHR and US claims vocabularies (ICD-10-CM, SNOMED CT, CPT-4). Rather than maintaining fragmented database-specific definitions, `PredictionTaskCatalogue` applies a **sensitivity-first graceful degradation** design pattern so a single canonical cohort executes faithfully across both regimes:

1. **Entry criteria — include clinically equivalent merged siblings:** When coarse source vocabularies map closely related clinical entities to a single concept and clinical guidelines manage them under the same risk-stratification framework, include the sibling standard concepts together in `PrimaryCriteria`. This prevents artificial population mismatch between databases that bundle the concepts at the source and databases that split them.
2. **Exclusion criteria — express fine-grained exclusions as `Count == 0` rules (`IgnoreObservationPeriod: true`):** Encode subtype exclusions using specific standard concepts (with descendants where verified) in `InclusionRules`. On granular ICD-10/SNOMED databases, these exclusions remove the unintended clinical subtype cleanly; on coarse primary-care databases where the subtype is uncoded, the rule evaluates to `0` exclusions and **degrades gracefully to higher sensitivity with zero false attrition**.
3. **Bridge EHR vs. claims modality gaps:** Claims reliably capture billed diagnoses, procedures, and pharmacy fills but rarely contain laboratory values; EHRs capture rich clinical measurements and outpatient diagnoses but miss out-of-network care and often record drug orders rather than fills. Unless a task is explicitly lab-driven (e.g., KFRE, eGFR progression), never gate entry on a single modality absent in an entire setting; use alternative entry paths (`PrimaryCriteria` OR-branches or `Groups` with `ANY`) when bridging modalities.
4. **Never author concept or unit IDs from memory:** Every clinical, drug-form, visit, provenance, and measurement-unit `concept_id` must be verified against an OMOP vocabulary table (`concept` and `concept_ancestor`) before serialization:
   - Audit SNOMED CT and ATC descendant trees (`includeDescendants = true`) against [M1 Index Code Purity](methodology.md#m1) and [M7 Drug Route Audit](methodology.md#m7) to prevent unintended hierarchy leakage (e.g., `Pancytopenia` inside SNOMED `Immune thrombocytopenia`, `celecoxib` inside ATC `L01`, or IV procedural `midazolam` inside outpatient benzodiazepines).
   - Inspect empirical `(measurement_concept_id, unit_concept_id)` distributions in real databases before fixing lab thresholds, normalize SI vs. US units (`mmol/L` vs. `mg/dL`, `umol/L` vs. `mg/dL`), and include `unit_concept_id = 0` only when empirical database diagnostics justify unmapped units.

### Worked Case Study: Non-Valvular Atrial Fibrillation / Flutter (`#94059`, `af_to_mortality_1y`)

Target cohort [`#94059`](explorer.md?setting=general_practice&task=af_to_mortality_1y) (paired with 1-year all-cause mortality `#25`, matching GARFIELD-AF [[4]](#references)) illustrates both halves of sensitivity-first graceful degradation:

- **Entry (`PrimaryCriteria`, `First = true`, `PriorDays = 365`, `Age >= 18`):** Includes both **Atrial fibrillation** (`313217` + descendants) and **Atrial flutter** (`314665` + descendants).
  - *Guideline basis:* The **2023 ACC/AHA/ACCP/HRS AF Guideline** (Joglar et al., *Circulation* 2024; Class 1, LOE B-NR) states verbatim: *"For patients with AFL, anticoagulant therapy is recommended according to the same risk profile used for AF"*, and notes a 34% subsequent incidence of AF within 14 months even after cavotricuspid isthmus flutter ablation [[5]](#references). The **2024 ESC AF Guidelines** (Van Gelder et al., *Eur Heart J* 2024; Class I, Level B) similarly recommend oral anticoagulation for atrial flutter at elevated thromboembolic risk under the same `CHA2DS2-VA` stroke-prevention framework as AF [[6]](#references).
  - *Coding basis:* Primary-care ICPC-1 `K78.00` (*Atrial fibrillation/flutter*) and unspecified ICD-10 `I48` already combine both arrhythmias under `313217`, and in IPCI version S `39.5%` of patients coded with the flutter-specific subcode (`K78.92`) also carry an AF diagnosis.
- **Graceful valvular-AF exclusions (`InclusionRules`, `Count == 0`, `StartWindow = (-Inf, 0)`, `IgnoreObservationPeriod = true`):** Both the 2023 ACC/AHA (Class 1, LOE A) [[5]](#references) and 2024 ESC [[6]](#references) guidelines define the VKA-only ("valvular") contraindication to DOACs specifically as **moderate-to-severe mitral stenosis** or **mechanical heart valves** (moving away from loosely excluding all native valve disease). `#94059` encodes three targeted exclusions:
  1. Mitral valve stenosis (`315273` + descendants)
  2. Prosthetic / replaced heart valve status (`42538119` + descendants; captures ICD-10 `Z95.2`/`Z95.4`)
  3. Mechanical heart valve replacement procedure (`44783274` + descendants)
- **Empirical cross-database behavior:** On coarse ICPC primary-care data (IPCI version S), `#94059 → #25` achieves exact 1-to-1 parity with `#96405 → #25` (`N = 50,963`, `3,424` deaths, `6.72%`, `0` patients spuriously dropped), while automatically excluding mitral stenosis and mechanical/prosthetic heart valves on granular ICD-10/SNOMED databases.

---

## 4. OHDSI Circe and Capr Semantic Rules and Silent Traps { #circe-traps }

Most malformed Circe JSON or `Capr` expressions fail validation immediately. The seven traps below **compile without error** yet silently alter cohort membership, index dates, or recurrence counts (synthesized from OHDSI Pegasus `CaprReference` / `MonoFlow` [[7]](#references) and empirical auditing across this catalogue):

```mermaid
flowchart LR
    PC["1. PrimaryCriteria\n(+ CorrelatedCriteria)"] --> OW["2. ObservationWindow\n(PriorDays / PostDays)"]
    OW --> PCL["3. PrimaryCriteriaLimit\n(First / All / Last)"]
    PCL --> AC["4. AdditionalCriteria\n(+ Demographics)"]
    AC --> QL["5. QualifiedLimit\n(First / All / Last)"]
    QL --> IR["6. InclusionRules\n(Attrition)"]
    IR --> EL["7. ExpressionLimit\n(First / All / Last)"]
    EL --> ES["8. EndStrategy\n& Censoring"]
    ES --> CS["9. CollapseSettings\n(EraPad)"]
```

| # | Silent Trap | What Goes Wrong Silently | Required Rule |
|---|---|---|---|
| **1** | **Implicit defaults** | Omitting `PrimaryCriteriaLimit`, `QualifiedLimit`, `ExpressionLimit`, or `EndStrategy` delegates silently to parser defaults that differ across tools. | Always serialize all limit types and `EndStrategy` explicitly (CI-verified across all 278 cohorts). |
| **2** | **Misplaced index qualifiers under `PrimaryCriteriaLimit = "First"`** | Placing an index-qualifying filter (e.g., inpatient visit, adult age threshold for episodic disease) in `InclusionRules` when `PrimaryCriteriaLimit = "First"` evaluates only each patient's *earliest raw event* and **drops the patient** if that event fails, rather than selecting their first *qualifying* event. | Attach index qualifiers directly on `PrimaryCriteria` (or `AdditionalCriteria` with `PrimaryCriteriaLimit = "All"` and `QualifiedLimit = "First"`). Reserve `InclusionRules` for screens intended to exclude the patient permanently if their true first-ever (`First = true`) event failed (see [Where Age and Sex Filters Live](methodology.md#circe-age-placement)). |
| **3** | **Bare `Criteria` inside `Capr::attrition()`** | Passing a bare `atLeast(...)` / `exactly(...)` directly to `Capr::attrition()` without a `Group` wrapper serializes cleanly and **silently disappears** from the JSON/UI. | Wrap every named attrition rule in a `Group` (`withAll()`, `withAny()`, `withAtLeast()`, `withAtMost()`). |
| **4** | **`PrimaryCriteriaLimit = "First"` vs. `First: true` (`firstOccurrence()`)** | `PrimaryCriteriaLimit = "First"` picks the first event *matching the query within `ObservationWindow`*, **not** the first occurrence in the patient's entire history. | Incident and new-user cohorts requiring true first-ever onset must set `First: true` on the `PrimaryCriteria` domain query (and pair with `IgnoreObservationPeriod: true` exclusions for prior history). |
| **5** | **`StartWindow` alone vs. true interval overlap** | Specifying only `StartWindow(-Inf, 0)` constrains when the correlated event *starts*, allowing long-ended prior stays or prescriptions to match as "concurrent." | To require an event overlapping Day 0 (e.g., ongoing inpatient stay or active drug exposure), specify **both** `StartWindow(-Inf, 0)` **and** `EndWindow(0, Inf)`. |
| **6** | **Recurrent cohorts with `EraPad > 0` + `observationExit()`** | Combining a non-zero `EraPad` with default end-of-continuous-observation exit stretches the first event through the end of observation, **absorbing all subsequent recurrences into one era**. | Recurrent cohorts using `EraPad > 0` must specify a bounded `EndStrategy` (`DateOffset` / `fixedExit` or `CustomEra` drug exit). Enforced programmatically in CI across all 278 cohorts. |
| **7** | **`visitType()` / `visit_type_concept_id` vs. care setting** | On a `VisitOccurrence` query, `VisitType` filters **record provenance** (`visit_type_concept_id`, e.g., EHR vs. claim), **not** care setting (`visit_concept_id`, e.g., inpatient vs. ED). | Put care-setting concepts (Inpatient `9201`, ED `9203`, ER+IP `262`) in the `VisitOccurrence` **ConceptSet** (`CodesetId`), not in `VisitType`. |

### When Circe Is the Wrong Tool (Explicit SQL Sidecars)

Circe/ATLAS JSON cannot faithfully express:
- Cross-event numerical arithmetic (e.g., KDIGO relative serum creatinine rise `>= 1.5x` baseline or `>= 40%` eGFR decline)
- Exact sub-day timestamp ordering within a single hospitalization or ICU stay (`visit_detail_start_datetime`)
- Arbitrary cross-cohort set intersections/differences or multi-row numeric aggregations (medians, slopes)

**Rule:** Never ship a silent Circe approximation that deviates from the intended clinical logic. State the limitation explicitly, provide a verified **multi-dialect OHDSI SQL sidecar** (tested across all 8 OHDSI SQL dialects via `SqlRender` and live DuckDB execution), and bundle a companion Circe reference JSON documenting the concept sets.

---

## 5. Empirical Screening, Validation, and Anti-Overfitting Discipline { #validation-discipline }

Before any cohort enters a release wave, it undergoes a strict two-stage empirical verification protocol designed to separate exploratory engineering from formal performance evaluation:

### Stage 1 — Pre-Registered Aggregate Diagnostics (Unlimited Iterations)

Before inspecting diagnostic outputs, state the expected qualitative direction or plausible range (expected age/sex gradient, acute vs. chronic care setting, baseline event rate) without fabricating artificial epidemiologic benchmarks. Iterate freely on **aggregate-only diagnostics** until all defects are resolved:

1. **Cohort counts and rule-by-rule attrition:** Verify non-zero counts and confirm no single inclusion rule causes unexpected attrition (guarding against Trap #2 and vocabulary mismatches).
2. **Age- and sex-stratified incidence:** Confirm demographic incidence profiles match clinical epidemiology.
3. **Temporal concept-set overlap & index-date audit:** Inspect overlap in immediate pre-index (`[-90, -1]`, `[-30, -1]`), index (`Day 0`), and post-index (`[+1, +30]`) windows for target diagnoses, parent concepts, hallmark workups, and disease-specific treatments. Heavy pre-index clustering signals a **late index date**; weak Day-0/post-index corroboration signals a **spurious or rule-out index code**.
4. **Seven-module prediction screening (`TaskDiagnosticsV3` M1–M7):** Execute aggregate-only SQL screening across real OMOP databases to verify M1 index code purity, M2 orphan/domain-shift concepts, M3 first-7-day TAR spike (`early_ratio <= 5.0`), M4 care-setting context, M5 site/year confounding (`syAUC < 0.70`, `zero_sites <= 25%`), M6 censoring/competing mortality, and M7 drug routes and lab units (see [Methodology: Empirical Screening](methodology.md#diagnostics)).

### Stage 2 — Reference-Set Evaluation and Chart Review (Hard Cap: `<= 3` Iterations)

Proceed to patient-level phenotype validation—whether clinician chart review or structured profile adjudication such as KEEPER [[8]](#references)[[9]](#references)—**only after Stage 1 passes cleanly**.

- **Anti-overfitting cap (adopted from OHDSI Pegasus):** Limit reference-set evaluation and subsequent cohort refinement to a **maximum of 3 evaluation iterations** per phenotype. Iterating indefinitely against a fixed 50–100 patient review sample overfits operational rules to sample noise and degrades external portability.
- Target operating characteristics for adjudicated definitions are **PPV > 80%** and **sensitivity > 80%**, with explicit documentation when clinical trade-offs (e.g., sensitivity-first graceful degradation on coarse vocabularies) prioritize sensitivity over specificity.

### Canonical Compilation and Automated CI Invariants

- Compile every Circe JSON canonically via `CirceR` (`generateStats = TRUE`) and verify SQL rendering across all 8 OHDSI SQL dialects (`spark`, `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, `duckdb`).
- Enforce machine-checkable invariants automatically on every pull request in `python/tests/test_catalogue.py` and `pkg/tests/testthat/test-catalogue.R`:
  - Zero target look-ahead (`StartWindow.End <= 0`) across all causal prediction tasks
  - `IgnoreObservationPeriod: true` enforced across all incident GP targets (`removePriorOutcome = TRUE`) and every lifetime all-prior (`-Inf..0`) `Count == 0` exclusion across all target cohorts
  - Explicit `PrimaryCriteriaLimit` and `ExpressionLimit` across all 278 cohorts
  - No `EraPad > 0` paired with unbounded `observationExit()`
  - Strict consistency between task CSV metadata (`minAge`, `maxAge`, `sex`) and compiled cohort JSON/SQL
  - Zero uncensored small cells (`1..(minCellCount - 1)`) in any exported aggregate diagnostic table

---

## 6. References { #references }

1. **Reps JM, Schuemie MJ, Suchard MA, Ryan PB, Rijnbeek PR.** Design and implementation of a standardized framework to generate and evaluate patient-level prediction models using observational healthcare data. *J Am Med Inform Assoc.* 2018;25(8):969–975. [PMID 29718407](https://pubmed.ncbi.nlm.nih.gov/29718407/) · [doi:10.1093/jamia/ocy032](https://doi.org/10.1093/jamia/ocy032)
2. **Reps JM, Rijnbeek P, Cuthbert A, Ryan PB, Pratt N, Schuemie M.** An empirical analysis of dealing with patients who are lost to follow-up when developing prognostic models using a cohort design. *BMC Med Inform Decis Mak.* 2021;21(1):43. [PMID 33549087](https://pubmed.ncbi.nlm.nih.gov/33549087/) · [doi:10.1186/s12911-021-01408-x](https://doi.org/10.1186/s12911-021-01408-x)
3. **OHDSI PhenotypeLibrary & Circe / Capr Specifications.** Observational Health Data Sciences and Informatics (OHDSI). [github.com/OHDSI/PhenotypeLibrary](https://github.com/OHDSI/PhenotypeLibrary) · [github.com/OHDSI/Capr](https://github.com/OHDSI/Capr)
4. **Fox KAA, Lucas JE, Pieper KS, et al.** Improved risk stratification of patients with atrial fibrillation: an integrated GARFIELD-AF tool for the prediction of mortality, stroke and bleed in patients with and without anticoagulation. *BMJ Open.* 2017;7(12):e017157. [PMID 29273652](https://pubmed.ncbi.nlm.nih.gov/29273652/) · [doi:10.1136/bmjopen-2017-017157](https://doi.org/10.1136/bmjopen-2017-017157)
5. **Joglar JA, Chung MK, Armbruster AL, et al.** 2023 ACC/AHA/ACCP/HRS Guideline for the Diagnosis and Management of Atrial Fibrillation: A Report of the American College of Cardiology/American Heart Association Joint Committee on Clinical Practice Guidelines. *Circulation.* 2024;149(1):e1–e156. [PMID 38033089](https://pubmed.ncbi.nlm.nih.gov/38033089/) · [PMCID PMC11095842](https://pmc.ncbi.nlm.nih.gov/articles/PMC11095842/) · [doi:10.1161/CIR.0000000000001193](https://doi.org/10.1161/CIR.0000000000001193)
6. **Van Gelder IC, Rienstra M, Bunting KV, et al.** 2024 ESC Guidelines for the management of atrial fibrillation developed in collaboration with the European Association for Cardio-Thoracic Surgery (EACTS). *Eur Heart J.* 2024;45(36):3314–3414. [PMID 39210723](https://pubmed.ncbi.nlm.nih.gov/39210723/) · [doi:10.1093/eurheartj/ehae176](https://doi.org/10.1093/eurheartj/ehae176)
7. **OHDSI Pegasus.** Agentic phenotype development skills, clinical definition refinement, and `Capr`/Circe semantic trap specifications. [github.com/OHDSI/Pegasus](https://github.com/OHDSI/Pegasus)
8. **Ostropolets A, Hripcsak G, Husain SA, et al.** Scalable and interpretable alternative to chart review for phenotype evaluation using standardized structured data from electronic health records (KEEPER). *J Am Med Inform Assoc.* 2023;31(1):119–129. [PMID 37847668](https://pubmed.ncbi.nlm.nih.gov/37847668/) · [doi:10.1093/jamia/ocad202](https://doi.org/10.1093/jamia/ocad202)
9. **Schuemie MJ, Ostropolets A, Zhuk A, et al.** Standardized patient profile review using large language models for case adjudication in observational research. *npj Digit Med.* 2025;8(1):18. [PMID 39789235](https://pubmed.ncbi.nlm.nih.gov/39789235/) · [doi:10.1038/s41746-025-01433-4](https://doi.org/10.1038/s41746-025-01433-4)
