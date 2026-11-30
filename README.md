# Prediction task catalogue

A literature-driven scoping review and versioned OMOP CDM clinical prediction task catalogue (**132 unique causal tasks** across **`185` pre-compiled OHDSI Circe JSON & multi-dialect SQL cohorts**), shipped with matching **R** (`pkg/`) and **Python** (`python/`) APIs reading from a single source of truth (`pkg/inst/`).

## Quickstart (v0.5.0)

### Python API (zero external dependencies)
```bash
pip install .
```
```python
import prediction_task_catalogue as ptc

ptc.list_waves()  # ipci (35 GP tasks), wave1 (44 Big-Six), wave2 (53 Big-Six), wave1c (18 polish)
tasks = ptc.get_tasks("ipci")  # ranked #1 -> #35 by plug-and-play quality
target, outcome = ptc.get_task_cohorts("af_to_mortality_1y", wave="ipci")
ptc.export_cohorts("./my_cohorts", wave="ipci", only_tasks=["af_to_mortality_1y"])
```
CLI: `ptc-catalogue waves` · `ptc-catalogue tasks --wave ipci --top 10` · `ptc-catalogue export --wave ipci --tasks af_to_mortality_1y --out ./out`

### R API (`CohortGenerator` / `PatientLevelPrediction`-ready)
```r
install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")
library(PredictionTaskCatalogue)

listCatalogueWaves()
tasks   <- getCatalogueTasks(wave = "ipci")
cohorts <- getCatalogueCohorts(wave = "ipci", onlyTasks = "af_to_mortality_1y")
exportCatalogueCohorts("./my_cohorts", wave = "ipci", onlyTasks = "af_to_mortality_1y")
```

### Catalogue Docs
- **IPCI (Dutch GP) 35-task colleague catalogue:** `data/confirmatory_selection/IPCI_GP_TASK_CATALOGUE.md`
- **US Big-Six Wave-1 final 6-DB report (44/44 ready):** `data/us_big6_catalogue/wave1_pl44/us_big6_wave1c_results/WAVE1_FINAL_BIG6_PRODUCTION_REPORT.md`
- **Production Databricks screening guide:** `pkg/README_PRODUCTION.md`

## Layout

- `pkg/`: standalone pure-R `PredictionTaskCatalogue` package + single-source-of-truth cohorts (`pkg/inst/cohorts/`) and task tables (`pkg/inst/tasks/`).
- `python/`: pure-stdlib Python `prediction_task_catalogue` package & CLI (`ptc-catalogue`) sharing `pkg/inst/`.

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
