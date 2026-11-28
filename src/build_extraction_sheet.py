"""Build the extraction-check spreadsheet: 25 extracted records for a person to check against the abstract.

Usage: uv run --no-project --with openpyxl python src/build_extraction_sheet.py
"""
import json
import pathlib
import random

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parents[1]
PILOT = ROOT / "data" / "pilot"
SEED = 20261113
SIZE = 25
INSTRUCTIONS = [
    ("What to do", True),
    ("1. Go to the Check tab. Each row is one paper, with its abstract and what the model extracted (column E).", False),
    ("2. Compare column E with the abstract and answer columns F to I from the dropdowns:", False),
    ("    F  Tasks right? yes = targets, moments, outcomes and horizons match the abstract; partly = small errors; no = wrong.", False),
    ("    G  Tasks missing? yes if the abstract reports a prediction task the model left out.", False),
    ("    H  Computable right? Is the yes/partly/no call on each task correct? Only the target, moment and outcome count, not the predictors.", False),
    ("    I  Study details right? study type, validation, data type, sample size, events, c-statistic.", False),
    ("3. Column J (Notes) is optional: say what was wrong when you answer partly or no.", False),
    ("4. Save the file under the same name, as .xlsx, and tell Claude you are done.", False),
    ("Do not change, add or reorder rows or other columns.", False),
]


def describe(row):
    lines = []
    for i, t in enumerate(row["tasks"], start=1):
        lines.append(f"Task {i}: {t['target_population']} | moment: {t['prediction_moment']} ({t['moment_type']}) | "
                     f"outcome: {t['outcome']} | horizon: {t['horizons']} | setting: {t['setting']}, {t['age_group']} | "
                     f"computable: {t['computable']}" + (f" ({t['computable_reason']})" if t["computable_reason"] else "")
                     + (f" | labels: {', '.join(t['labels'])}" if t["labels"] else ""))
    if not lines:
        lines.append("No prediction task extracted.")
    lines.append(f"Study: {row['study_type']}; validation {row['validation']} (external cohorts: {row['external_cohorts']}); "
                 f"data {row['data_type']}; country {row['country']}; n {row['sample_size']}; events {row['events']}; "
                 f"c-statistic {row['c_statistic']}; named model {row['named_model']}"
                 + (f"; reviewed {row['n_reviewed']}" if row["study_type"] == "systematic_review" else ""))
    return "\n".join(lines)


def main():
    records = {r["pmid"]: r for r in map(json.loads, (PILOT / "sample.jsonl").read_text().splitlines())}
    rows = [json.loads(line) for line in (PILOT / "extraction" / "claude-sonnet-5-5.jsonl").read_text().splitlines()]
    rows.sort(key=lambda r: int(r["pmid"]))
    chosen = random.Random(SEED).sample(rows, SIZE)

    wb = Workbook()
    howto = wb.active
    howto.title = "Instructions"
    howto.column_dimensions["A"].width = 150
    for text, bold in INSTRUCTIONS:
        howto.append([text])
        howto.cell(howto.max_row, 1).font = Font(bold=bold, size=12 if bold else 11)

    ws = wb.create_sheet("Check")
    headers = ["#", "PMID", "Title", "Abstract", "What the model extracted", "Tasks right?", "Tasks missing?",
               "Computable right?", "Study details right?", "Notes"]
    widths = [5, 11, 35, 80, 80, 12, 12, 14, 14, 30]
    ws.append(headers)
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = width
        ws.cell(1, col).font = Font(bold=True)
    for i, row in enumerate(chosen, start=1):
        r = records[row["pmid"]]
        ws.append([i, int(row["pmid"]), r["title"], r["abstract"] or "(no abstract)", describe(row)])
        ws.cell(i + 1, 2).hyperlink = f"https://pubmed.ncbi.nlm.nih.gov/{row['pmid']}/"
        for col in range(1, len(headers) + 1):
            ws.cell(i + 1, col).alignment = Alignment(wrap_text=True, vertical="top")
    last = SIZE + 1
    for col, options in [("F", "yes,partly,no"), ("G", "yes,no"), ("H", "yes,partly,no"), ("I", "yes,partly,no")]:
        dv = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}{last}")
    ws.freeze_panes = "C2"

    out = PILOT / "extraction_check_25.xlsx"
    wb.save(out)
    print(f"Wrote {out} with {SIZE} records (streams: {', '.join(sorted(r['stream'] for r in chosen))})")


if __name__ == "__main__":
    main()
