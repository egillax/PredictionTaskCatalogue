# PredictionTaskCatalogue

A curated, zero-lookahead **OMOP CDM clinical prediction task catalogue** organized by **clinical care setting**, shipped as a **Python-first package** (`prediction_task_catalogue`, zero external dependencies) with a matching **R API** (`PredictionTaskCatalogue`) and **`226` pre-compiled OHDSI Circe JSON & multi-dialect SQL cohorts**.

<div class="ptc-hero-grid">
  <div class="ptc-card">
    <div class="ptc-num">35</div>
    <div class="ptc-lbl">General Practice Tasks</div>
    <div class="ptc-sub">35/35 PASS_V3 on IPCI version S · ranked #1–#35</div>
  </div>
  <div class="ptc-card">
    <div class="ptc-num">38</div>
    <div class="ptc-lbl">Hospital &amp; ICU Tasks</div>
    <div class="ptc-sub">38/38 PASS_V3 on MIMIC-IV v3.1 · 100% Grade A</div>
  </div>
  <div class="ptc-card">
    <div class="ptc-num">97</div>
    <div class="ptc-lbl">US Claims &amp; Hospital EHR</div>
    <div class="ptc-sub">Wave 1: 44/44 verified across 6 US DBs · Wave 2: 53 tasks</div>
  </div>
  <div class="ptc-card">
    <div class="ptc-num">0</div>
    <div class="ptc-lbl">Target Look-Ahead</div>
    <div class="ptc-sub">170/170 causal targets · 226 cohorts × 8 SQL dialects</div>
  </div>
</div>

---

## 30-Second Quickstart

=== "Python (Primary)"

    ```bash
    pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
    # or from a local clone:
    pip install .
    ```

    ```python
    import prediction_task_catalogue as ptc

    # 1. Discover available care settings
    ptc.list_settings()
    # -> general_practice, hospital_icu, claims, hospital_ehr

    # 2. Fetch General Practice tasks (already ranked #1 -> #35 by plug-and-play quality)
    gp_tasks = ptc.get_tasks("general_practice")
    top = gp_tasks[0]  # #1: af_to_mortality_1y (100% Stock PhenotypeLibrary #405 -> #25)

    # 3. Grab Circe JSON (dict) and pre-compiled OHDSI SQL directly — no PhenotypeLibrary/CirceR needed
    target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
    print(target.cohort_id, target.source)   # 405, PhenotypeLibrary_v3.37.0
    circe_dict = target.json                 # parsed dict ready for Circe / ATLAS / prognos
    ohdsi_sql  = target.sql                  # parameterized OHDSI SQL

    # 4. Or export raw .json / .sql files + CSV manifest to a folder
    ptc.export_cohorts("./my_cohorts", setting="general_practice", only_tasks=["af_to_mortality_1y"])
    ```

=== "CLI"

    ```bash
    ptc-catalogue settings
    ptc-catalogue tasks --setting general_practice --top 10
    ptc-catalogue show af_to_mortality_1y
    ptc-catalogue export --setting general_practice --tasks af_to_mortality_1y --out ./my_cohorts
    ```

=== "R (Companion API)"

    ```r
    install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
    library(PredictionTaskCatalogue)

    listCatalogueSettings()
    tasks   <- getCatalogueTasks(setting = "general_practice")
    cohorts <- getCatalogueCohorts("general_practice", onlyTasks = "af_to_mortality_1y")
    # `cohorts` is directly CohortGenerator::generateCohortSet()-compatible!

    exportCatalogueCohorts("./my_cohorts", setting = "general_practice", onlyTasks = "af_to_mortality_1y")
    ```

---

## Care Settings at a Glance

| Care Setting (`setting=`) | Accepted Aliases | Tasks | Empirically Validated On | Start Here |
|---|---|---:|---|---|
| **`general_practice`** | `primary_care`, `gp`, `ipci` | **35** *(+6 cross-setting)* | **IPCI version S** (`35/35 PASS_V3`) | [General Practice Catalogue](populations/general-practice.md) |
| **`hospital_icu`** | `icu`, `mimic`, `inpatient_icu` | **38** | **MIMIC-IV v3.1** (`38/38 PASS_V3`) | [Hospital & ICU Catalogue](populations/hospital-icu.md) |
| **`claims`** | `us_claims`, `big6` | **97** (`44` W1 + `53` W2) | **CCAE, MDCD, MDCR, Optum Claims, HealthVerity** (`44/44` W1) | [Claims & EHR Catalogue](populations/claims-and-ehr.md) |
| **`hospital_ehr`** | `ehr`, `idn_ehr` | **96** | **Optum EHR** (`43/44` W1) | [Claims & EHR Catalogue](populations/claims-and-ehr.md) |

!!! tip "Not sure which task to try first?"
    Open the interactive **[Task Explorer](explorer.md)** to filter all 170 tasks by care setting, domain, horizon, and provenance — or start with **#1 in General Practice** (`af_to_mortality_1y`, **100% stock OHDSI PhenotypeLibrary `#405 → #25`**, GARFIELD-AF external precedent, `3,424` events on IPCI version S, `Site+Year AUC = 0.569`).

---

## Why PredictionTaskCatalogue?

1. **Zero Target Look-Ahead by Construction:** Every target cohort across all 170 tasks is programmatically tested to ensure inclusion criteria never peek past Day 0 (replacing look-ahead PhenotypeLibrary cohorts such as `#923`, `#957`, `#134`, `#290`, `#1433`, etc.).
2. **Empirically Screened Across Real OMOP Databases:** Tasks are not just pulled blindly from a library — every cohort has been checked with `TaskDiagnosticsV3` (index-code purity, orphan concepts, temporal corroboration, visit context, drug routes, lab units, early-event spikes, and site+year confounding).
3. **Single Source of Truth Across Python & R:** One set of pre-compiled OHDSI Circe JSONs and 8-dialect-verified SQL files (`spark`, `postgresql`, `redshift`, `snowflake`, `bigquery`, `sql server`, `oracle`, `duckdb`) powers both `prediction_task_catalogue` (Python) and `PredictionTaskCatalogue` (R).
4. **Transparent Cohort Provenance:** Every cohort explicitly labels whether it is an **unmodified Stock PhenotypeLibrary** definition (keeping its original PL ID), an **Erasmus MC OHDSI study JSON**, a **GP/claims-adapted Circe JSON**, or a **custom lab / multi-dialect SQL** cohort.
