# CLI Reference (`ptc-catalogue`)

Installing `prediction-task-catalogue` registers the `ptc-catalogue` console command (also runnable via `python -m prediction_task_catalogue`).

```bash
ptc-catalogue --version
ptc-catalogue --help
```

---

## Subcommands

### `ptc-catalogue settings`
List all canonical care settings, primary/total task counts, cohort counts, and accepted aliases.

| Option | Description |
|---|---|
| `--json` | Emit machine-readable JSON array |

```bash
ptc-catalogue settings
```

```text
general_practice   |  35 primary ( 41 total) |  60 cohorts | aliases: primary_care, gp, ipci
hospital_icu       |  38 primary ( 38 total) |  41 cohorts | aliases: icu, mimic, inpatient_icu
claims             |  97 primary ( 97 total) | 134 cohorts | aliases: us_claims
hospital_ehr       |  96 primary ( 96 total) | 132 cohorts | aliases: ehr, idn_ehr
```

---

### `ptc-catalogue waves`
List all versioned catalogue waves.

| Option | Description |
|---|---|
| `--json` | Emit machine-readable JSON array |

---

### `ptc-catalogue tasks`
Browse and filter tasks by care setting, wave, domain, precedent grade, horizon, or validated database.

| Option | Description |
|---|---|
| `--setting SETTING` | Care setting or alias (`general_practice`, `hospital_icu`, `claims`, `hospital_ehr`) |
| `--wave WAVE` | Specific wave (`general_practice`, `hospital_icu`, `wave1`, `wave2`) |
| `--domain DOMAIN` | Clinical domain filter (case-insensitive) |
| `--grade {A,B}` | Literature precedent grade filter |
| `--min-horizon DAYS` | Minimum horizon (`risk_window_end >= DAYS`) |
| `--max-horizon DAYS` | Maximum horizon (`risk_window_end <= DAYS`) |
| `--validated-on DB` | Filter by empirically validated database (`IPCI_vS`, `MIMIC_IV_v3.1`, `CCAE`, etc.) |
| `--include-cross-setting` | Include 6 cross-setting GP-viable tasks when `--setting general_practice` |
| `--top N` | Limit output to first `N` tasks |
| `--json` | Emit machine-readable JSON array |

```bash
ptc-catalogue tasks --setting general_practice --domain cardiovascular --grade A --top 5
```

---

### `ptc-catalogue show <task_id>`
Print full JSON metadata plus target and outcome cohort IDs, names, and provenance for a single task.

```bash
ptc-catalogue show af_to_mortality_1y
```

---

### `ptc-catalogue export`
Write Circe JSONs (`json/<id>.json`), OHDSI SQL templates (`sql/<id>.sql`), `CohortsToCreate.csv`, and `tasks_<label>.csv` to a destination directory.

| Option | Description |
|---|---|
| `--out DIR` *(required)* | Output directory (created automatically) |
| `--setting SETTING` | Export all tasks in a care setting |
| `--wave WAVE` | Export all tasks in a wave |
| `--tasks ID [ID ...]` | Export specific task IDs (searches across all settings if `--setting`/`--wave` omitted) |

```bash
# Export two tasks from different care settings in a single command
ptc-catalogue export --tasks af_to_mortality_1y mimic_admit_to_mort_30d --out ./exported
```

Invalid task IDs, settings, or waves print a concise `error: ...` message with close-match suggestions to `stderr` and exit with status code `2`.
