# Prediction task catalogue

A literature-driven scoping review of patient-level prediction tasks that can be defined in OMOP CDM data, as the basis of a versioned task catalogue for prediction-methods developers. The protocol lives in a shared doc; this repository holds the search, screening and extraction code.

## Layout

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
