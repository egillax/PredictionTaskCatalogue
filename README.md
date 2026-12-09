# PredictionTaskCatalogue

A curated, zero-lookahead **OMOP CDM clinical prediction task catalogue** organized by **clinical care setting** (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`) — shipped as a **zero-dependency Python package** (`prediction_task_catalogue`) with a companion **R API** (`PredictionTaskCatalogue`) and **`278` pre-compiled OHDSI Circe JSON & 8-dialect SQL cohorts**.

- **170 unique causal prediction tasks** (`0` target look-ahead criteria, verified programmatically)
- **General Practice (`35` primary tasks):** `35/35` validated on IPCI version S, ranked `#1` to `#35`
- **Hospital & ICU (`38` tasks):** `38/38` validated on MIMIC-IV v3.1 OMOP CDM, 100% Grade A external precedent
- **Claims & Hospital EHR (`97` tasks):** `44/44` Wave 1 verified + `53` Wave 2 screened across 6 US databases (`45/53` clean on initial screening, `8` queued for polish confirmation)
- **Classic OHDSI Studies (`classic_studies`):** Separate, explicitly look-ahead-audited collection of 5 landmark published OHDSI PLP studies (`50` Circe JSON & 8-dialect SQL cohorts, including predictor cohorts for Seek COVER and Walters Dementia) with lazy `.to_prognos()` adapters
- **Documentation & Interactive Task Explorer:** [egillax.github.io/PredictionTaskCatalogue](https://egillax.github.io/PredictionTaskCatalogue/) (including the formal [Cohort Design Rules & Specification](docs/cohort-design-rules.md))

## Installation

### Python (Primary — zero required dependencies)

```bash
uv pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
# or: pip install git+https://github.com/egillax/PredictionTaskCatalogue.git
```

Optional DataFrame extras: `pip install "prediction-task-catalogue[polars]"` or `pip install "prediction-task-catalogue[pandas]"`.

### Companion R Package (`CohortGenerator` / `PatientLevelPrediction`-ready)

```r
install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
```

## Quickstart

```python
import prediction_task_catalogue as ptc

# Browse care settings (general_practice, hospital_icu, claims, hospital_ehr)
ptc.list_settings()

# Fetch General Practice tasks (already ranked #1 -> #35 by plug-and-play quality)
gp_tasks = ptc.get_tasks("general_practice")
top = gp_tasks[0]  # #1: af_to_mortality_1y (Non-valvular AF/flutter #94059 -> #25)

# Pull parsed Circe JSON (dict) and parameterized OHDSI SQL directly
target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
circe_dict = target.json
ohdsi_sql = target.sql

# Export raw .json / .sql files + CSV manifests to disk
ptc.export_cohorts("./my_cohorts", only_tasks=["af_to_mortality_1y"])
```

CLI:

```bash
ptc settings
ptc tasks --setting general_practice --top 10
ptc show af_to_mortality_1y
ptc export --tasks af_to_mortality_1y --out ./my_cohorts
```

Companion R API:

```r
library(PredictionTaskCatalogue)

listCatalogueSettings()
tasks   <- getCatalogueTasks(setting = "general_practice")
cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
exportCatalogueCohorts("./my_cohorts", onlyTasks = "af_to_mortality_1y")
```

## Local Documentation Preview

```bash
uv run --with mkdocs-material --with 'mkdocstrings[python]' --with ruff --with-editable . mkdocs serve
# Serves on http://127.0.0.1:8001/
```

## License

Apache-2.0
