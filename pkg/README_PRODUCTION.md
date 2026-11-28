# PredictionTaskCatalogue: Production Screening Runbook

Screens versioned, pre-audited OMOP CDM prediction task waves (`CohortGenerator` + multi-dialect `TaskDiagnosticsV3` Modules M1–M7) directly in your database. **No covariates, no model fitting, no C++ compilation, and zero patient-level output**: every count in `1 .. (minCellCount - 1)` is censored to `-minCellCount` (with derived percentages blanked to prevent back-calculation) and verified by an automatic `assertNoSmallCells()` gate before zipping.

## 1. Install / Update (`git pull` Workflow)

Uses only lightweight R packages already present in a standard OHDSI / `SignalAdaptiveStudy` environment (`CohortGenerator`, `DatabaseConnector`, `SqlRender`, `jsonlite`, `zip`). Requires **no** `PhenotypeLibrary`, `CirceR`, `Cyclops`, `PatientLevelPrediction`, or Python at runtime.

```sh
git pull
R CMD INSTALL --no-multiarch pkg
```

*(First time on a server: `git clone <repo-url> PredictionTaskCatalogue && cd PredictionTaskCatalogue && R CMD INSTALL --no-multiarch pkg` — or install directly via `remotes::install_github("<org>/PredictionTaskCatalogue", subdir = "pkg")`.)*

## 2. Configure Site Settings (Once — Never Overwritten by `git pull`)

Copy `pkg/extras/localSettings_template.R` to `pkg/extras/localSettings.R` (git-ignored) and fill in `scratchSchema`, `minCellCount`, and `cdmSchemas`. If you already run `SignalAdaptiveStudy` on the same machine, its `extras/localSettings.R` and Databricks environment variables (`DATABASE_SERVER`, `DATABASE_PATH`, `DATABASE_PASSWORD`, `DATABASE_DRIVER`) work verbatim.

```sh
cp pkg/extras/localSettings_template.R pkg/extras/localSettings.R
# edit pkg/extras/localSettings.R
```

## 3. Smoke Test (Zero-Database / Local Synthetic Check, ~10s)

```sh
Rscript pkg/extras/smokeTest.R
```

Expect `smoke test PASSED`.

## 4. Run Screening in Production

Safe alongside `SignalAdaptiveStudy` or other OHDSI studies: each wave creates its own cohort table (`ptc_screen_<wave>_<database>`). Fully restartable — rerunning after any interruption skips already-generated cohorts and cached tasks.

### Option A — CLI across one or all databases (recommended)
```sh
# Screen every database in cdmSchemas using wave1 (all 44 audited tasks, default)
Rscript pkg/extras/runCatalogueScreening.R

# Screen specific databases
Rscript pkg/extras/runCatalogueScreening.R CCAE MDCD MDCR

# Screen only wave1a (17 verbatim PL) or wave1b (27 repaired causal)
Rscript pkg/extras/runCatalogueScreening.R --wave=wave1a CCAE
Rscript pkg/extras/runCatalogueScreening.R --wave=wave1b CCAE
```

### Option B — Interactive R session
Run `pkg/extras/CodeToRun.R` section by section in a fresh R session (the first line sets the Java `--add-opens` flag required by the Databricks JDBC driver).

## 5. What Leaves the Site

Each database produces one aggregate-only zip archive:
```text
PredictionTaskCatalogue_screening/<wave>/<database>/PredictionTaskCatalogue_<wave>_<database>_<YYYYMMDD>.zip
```

Contents (all strictly aggregate-only, `minCellCount = 5` enforced + verified by `assertNoSmallCells()`):
- `summary_v3.csv` — population, events, event rate, demographics, early-event spike (`d1–7`), 3-way censoring, site+year 5-fold CV AUROC (`syAUC`), `pct_zero_event_sites`, verdict
- `cohort_counts_v3.csv` — censored cohort entry & subject counts
- `index_codes_v3.csv` — M1 top standard index concepts (Target & Outcome)
- `orphan_concepts_v3.csv` — M2 database-native orphan concepts (`>= 500` persons)
- `temporal_profile_v3.csv` — M3 clinical corroboration around outcome date (`[-365,-31]`, `[-30,-1]`, `d0`, `[+1,+30]`)
- `visit_context_v3.csv` — M4 visit context on outcome date (`Inpatient`/`ED`/`Outpatient`)
- `drug_route_v3.csv` & `lab_units_v3.csv` — M7 Clinical Drug Form & Measurement unit checks
- `run_metadata.csv` — package version, wave, DBMS, runtime, failed cohort IDs

## 6. Available Waves

| Wave | Tasks | Cohorts | Notes |
|---|---:|---:|---|
| **`wave1`** *(default)* | **44** | **62** | Complete audited Big-Six Wave-1 battery (`wave1a` + `wave1b`: `38` `6/6`, `3` `5/6`, `3` `3/6`; `0` look-ahead targets). |
| `wave1a` | **17** | **26** | Strictly causal `t <= 0` verbatim PhenotypeLibrary `v3.37.0` core (`15` `6/6` + `2` `3/6`). |
| `wave1b` | **27** | **44** | Surgically repaired causal cohorts (10 look-ahead targets fixed, 4 drug-start wrappers, 6 discharge-alive/outpatient anchors, COVID-free flu, alcohol-free overdose, ingredient-level `DrugEra` 3rd-ASM DRE, `Limit=All` recurrent SBO). |
