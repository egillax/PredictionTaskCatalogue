# Classic OHDSI PLP Studies (`classic_studies`)

The `prediction_task_catalogue.classic_studies` namespace (and companion R functions `listClassicStudies()`, `getClassicStudy()`, `getClassicStudyCohorts()`, `exportClassicStudyCohorts()`) ships **verbatim historical OHDSI Circe JSON and 8-dialect OHDSI SQL cohort bundles** for five landmark published `PatientLevelPrediction` studies.

!!! warning "Separate From the 170-Task Zero-Lookahead Benchmark"
    `classic_studies` is intentionally isolated from `get_tasks()`, `list_settings()`, and `list_waves()`.
    Published landmark studies preserve **verbatim upstream cohort definitions** for historical replication, teaching, and `prognos` / R PLP demos — including documented post-index target look-ahead rules where the original publication contained them. Every cohort is audited programmatically against the Circe JSON AST (`has_lookahead`, `lookahead_findings`, `lookahead_note`) and cross-linked to zero-lookahead canonical cohorts where applicable.

## Bundled Studies

| `study_id` | Paper | Cohorts (`T / O / P`) | Target Look-Ahead Audit | Upstream Source (Apache-2.0) |
|---|---|---|---|---|
| `reps_2018_depression` | Reps et al. (2018), *JAMIA* (PMID `29718407`, `PMC6077830`) | `1 T / 21 O / 0 P` | **Yes (verbatim):** PTD target <a href="#" data-ptc-cohort="2788" data-ptc-study="reps_2018_depression" data-ptc-file="depression" data-ptc-role="Reps et al. (2018) · Target #2788" data-ptc-title="Pharmaceutically Treated Depression (verbatim)">#2788</a> has `PostDays=+30d` and `0..+30d` MDD/antidepressant criteria | `OHDSI/StudyProtocolSandbox` (`DepressionModels`) |
| `seek_cover_2022` | Williams et al. (2022), *BMC Med Res Methodol* (PMID `35094685`) | `2 T / 3 O / 7 P` (1 group) | **No** (visit-bounded outpatient criteria; inspect <a href="#" data-ptc-cohort="flu_proxy" data-ptc-study="seek_cover_2022" data-ptc-file="flu_proxy" data-ptc-role="Seek COVER (2022) · Target" data-ptc-title="Influenza Proxy Target">flu_proxy</a> / <a href="#" data-ptc-cohort="hosp_pneumonia" data-ptc-study="seek_cover_2022" data-ptc-file="hosp_pneumonia" data-ptc-role="Seek COVER (2022) · Outcome" data-ptc-title="Hospitalization with Pneumonia">hosp_pneumonia</a>) | `ohdsi-studies/Covid19PredictionStudies` (`CovidSimpleModels`) |
| `reps_2020_afib_stroke` | Reps et al. (2020), *BMC Med Res Methodol* (PMID `32375693`) | `2 T / 1 O / 0 P` | **Yes (verbatim):** AFib targets <a href="#" data-ptc-cohort="7540" data-ptc-study="reps_2020_afib_stroke" data-ptc-file="female_afib" data-ptc-role="Reps et al. (2020) · Target #7540" data-ptc-title="Female AFib (verbatim)">#7540</a> &amp; <a href="#" data-ptc-cohort="7996" data-ptc-study="reps_2020_afib_stroke" data-ptc-file="female_afib_65plus" data-ptc-role="Reps et al. (2020) · Target #7996" data-ptc-title="Female AFib >=65 (verbatim)">#7996</a> allow 2nd AFib code in `+1..+Inf` days | `ohdsi-studies/ExistingStrokeRiskExternalValidation` |
| `reps_2021_ltfu_nausea` | Reps et al. (2021), *BMC Med Inform Decis Mak* (PMID `33549087`, `PMC7866757`) | `1 T / 1 O / 0 P` | **Yes (verbatim):** Shares PTD target <a href="#" data-ptc-cohort="2788" data-ptc-study="reps_2021_ltfu_nausea" data-ptc-file="depression" data-ptc-role="Reps et al. (2021) · Target #2788" data-ptc-title="Pharmaceutically Treated Depression (verbatim)">#2788</a> (`+30d` look-ahead) + Nausea <a href="#" data-ptc-cohort="2823" data-ptc-study="reps_2021_ltfu_nausea" data-ptc-file="nausea" data-ptc-role="Reps et al. (2021) · Outcome #2823" data-ptc-title="Nausea (verbatim)">#2823</a> (`TAR 1..1095d`) | `OHDSI/StudyProtocolSandbox` (`DepressionModels`) |
| `john_2022_walters_dementia` | John et al. (2022), *BMC Med Res Methodol* (PMID `36471238`) | `1 T / 1 O / 9 P` (3 groups) | **No** (inspect <a href="#" data-ptc-cohort="18210" data-ptc-study="john_2022_walters_dementia" data-ptc-file="primary_care_60_79" data-ptc-role="Walters (2022) · Target #18210" data-ptc-title="Primary Care Visits Age 60-79">#18210</a> → <a href="#" data-ptc-cohort="7414" data-ptc-study="john_2022_walters_dementia" data-ptc-file="incident_dementia" data-ptc-role="Walters (2022) · Outcome #7414" data-ptc-title="Incident Dementia">#7414</a>; losslessly restored from Hydra RJSONIO serialization) | `mi-erasmusmc/EmcWaltersDementiaModel` |

## Python & `prognos` Usage

Every cohort returned by `classic_studies` exposes `.json`, `.json_str`, `.sql`, look-ahead audit metadata, and a zero-dependency lazy `.to_prognos()` adapter (`pg.Cohort(id=..., name=..., definition=...)`). Predictor cohorts are grouped by their published lookback window in `study.predictor_groups`, with `.to_prognos_presence()` producing ready-to-use `CohortPresence` analyses whose cohort names match published score coefficient keys.

### 1. Multi-outcome depression benchmark (Reps et al., 2018)

```python
from prediction_task_catalogue import classic_studies as cs

study = cs.get_study("reps_2018_depression")
depression = study.target.to_prognos()  # verbatim PTD #2788 (has_lookahead=True)
outcomes = [c.to_prognos() for c in study.outcomes.values()]  # all 21 outcomes
```

### 2. Disease-proxy & 9-feature clinical score — Seek COVER (Williams et al., 2022)

```python
from prediction_task_catalogue import classic_studies as cs

cover = cs.get_study("seek_cover_2022")
flu_proxy = cover.targets["flu_proxy"].to_prognos()
covid_target = cover.targets["covid_outpatient"].to_prognos()
hosp_pneumonia = cover.outcomes["hosp_pneumonia"].to_prognos()
comorbidities = cover.predictor_groups["comorbidities"].to_prognos_presence()
# CohortPresence with 7 comorbidity cohorts (Hypertension..Cancer), Window(None, -1)
```

### 3. External validation of `CHADS2` & `CHA2DS2-VASc` in female AFib (Reps et al., 2020)

```python
from prediction_task_catalogue import classic_studies as cs

afib = cs.get_study("reps_2020_afib_stroke")
target = afib.targets["female_afib"].to_prognos()  # #7540 (or female_afib_65plus #7996)
outcome = afib.outcome.to_prognos()                # #7464 stroke
```

### 4. Loss to follow-up: binary vs. Cox (Reps et al., 2021)

```python
from prediction_task_catalogue import classic_studies as cs

ltfu = cs.get_study("reps_2021_ltfu_nausea")
target, outcome = ltfu.target.to_prognos(), ltfu.outcome.to_prognos()
```

### 5. Walters 5-year Dementia Risk Score with 9 predictors across 3 windows (John et al., 2022)

```python
from prediction_task_catalogue import classic_studies as cs

walters = cs.get_study("john_2022_walters_dementia")
target, outcome = walters.target.to_prognos(), walters.outcome.to_prognos()
predictor_analyses = [g.to_prognos_presence() for g in walters.predictor_groups.values()]
# -> [history_any (None..0), history_1y (-365..0), smoking_5y (-1825..0)]
```

## R & `CohortGenerator` Usage

```r
library(PredictionTaskCatalogue)

listClassicStudies()
walters <- getClassicStudy("john_2022_walters_dementia")
walters$study[, c("studyId", "hasLookahead", "nCohorts")]
walters$predictorGroups

# CohortGenerator-ready data.frame (target + outcome + 9 predictors)
cohorts <- getClassicStudyCohorts("john_2022_walters_dementia")
exportClassicStudyCohorts("john_2022_walters_dementia", "./walters_cohorts")
```

## CLI Usage

```bash
ptc classic list
ptc classic show seek_cover_2022
ptc classic export john_2022_walters_dementia --out ./walters_cohorts
```
