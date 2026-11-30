# PredictionTaskCatalogue

A curated, zero-lookahead OMOP CDM clinical prediction task catalogue (**170 unique causal tasks** across **`226` pre-compiled OHDSI Circe JSON & 8-dialect SQL cohorts**), organized by **clinical care setting** (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`). Shipped primarily as a zero-dependency **Python package** (`prediction_task_catalogue`) with a companion **R API** (`pkg/`) and an **MkDocs Material** documentation website (`docs/`).

## Quickstart (`v0.6.0`)

### Python API (Primary — zero external dependencies)
```bash
pip install .
```
```python
import prediction_task_catalogue as ptc

ptc.list_settings()                           # general_practice, hospital_icu, claims, hospital_ehr
gp_tasks = ptc.get_tasks("general_practice")  # 35 GP tasks ranked #1 -> #35 (IPCI version S)
icu_tasks = ptc.get_tasks("hospital_icu")     # 38 Hospital/ICU tasks ranked #1 -> #38 (MIMIC-IV v3.1)
claims_tasks = ptc.get_tasks("claims")        # 97 US Claims tasks (Wave 1 44/44 verified + Wave 2)

target, outcome = ptc.get_task_cohorts("af_to_mortality_1y")
ptc.export_cohorts("./my_cohorts", setting="general_practice", only_tasks=["af_to_mortality_1y"])
```
CLI: `ptc-catalogue settings` · `ptc-catalogue tasks --setting general_practice --top 10` · `ptc-catalogue export --setting general_practice --tasks af_to_mortality_1y --out ./out`

### Companion R API (`CohortGenerator` / `PatientLevelPrediction`-ready)
```r
install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
library(PredictionTaskCatalogue)

listCatalogueSettings()
tasks   <- getCatalogueTasks(setting = "general_practice")
cohorts <- getCatalogueCohorts(setting = "general_practice", onlyTasks = "af_to_mortality_1y")
exportCatalogueCohorts("./my_cohorts", setting = "general_practice", onlyTasks = "af_to_mortality_1y")
```

### Documentation Website (MkDocs Material + Interactive Task Explorer)
```bash
# Preview the website locally
uv run --with mkdocs-material --with 'mkdocstrings[python]' --with-editable . mkdocs serve
```
Automatically deploys to GitHub Pages via `.github/workflows/docs.yml`.

### Catalogue Docs
- **General Practice (35 tasks, IPCI version S):** `docs/populations/general-practice.md` · `data/confirmatory_selection/IPCI_GP_TASK_CATALOGUE.md`
- **Hospital & ICU (38 tasks, MIMIC-IV v3.1):** `docs/populations/hospital-icu.md`
- **US Claims & Hospital EHR (97 tasks, 6-DB Wave 1 report):** `docs/populations/claims-and-ehr.md` · `data/us_big6_catalogue/wave1_pl44/us_big6_wave1c_results/WAVE1_FINAL_BIG6_PRODUCTION_REPORT.md`
- **Production Databricks screening runbook:** `pkg/README_PRODUCTION.md`

## Layout

- `python/`: primary pure-stdlib Python `prediction_task_catalogue` package, CLI (`ptc-catalogue`), and tests.
- `docs/` + `mkdocs.yml`: MkDocs Material documentation website, interactive Task Explorer, and auto-generated Python API reference.
- `pkg/`: companion pure-R `PredictionTaskCatalogue` package + single-source-of-truth cohorts (`pkg/inst/cohorts/`) and task registries (`pkg/inst/tasks/`).

- `config/search_strings.json`: versioned PubMed search strings for the three streams (A systematic reviews, B routine-data studies, C OMOP/OHDSI), plus the pilot-only stream X.
- `prompts/`: LLM prompts and output schemas, versioned; every output row records the prompt's hash.
- `src/`: scripts, standard-library Python except where noted.
- `data/search/`: PMID lists per stream and the search log.
- `data/pilot/`: the seeded pilot sample, LLM screening outputs and the human screening sheet.

`inputs/` (private material from the earlier SAR selection) and `data/recall/` (an internal check against it) are not committed.

## Pilot, in order

```sh
python3 src/search.py                 # run the three streams, deduplicate
python3 src/sample.py                 # 500 records: 200 A, 200 B, 100 C (seed 20261110)
python3 src/sample_outside.py         # 100 records outside the routine-data terms (seed 20261111)
python3 src/screen.py --model claude-haiku-5-5
python3 src/screen.py --model claude-sonnet-5-5
python3 src/screening_summary.py
uv run --no-project --with openpyxl python src/build_screening_sheet.py   # 100 records for a person to screen blind
```

`src/screen.py` calls Claude through Claude Code's non-interactive mode (`claude -p`), so it runs on a Claude subscription rather than API credits. Each call is isolated: replaced system prompt, no tools, no MCP servers, no settings files, empty working directory.
