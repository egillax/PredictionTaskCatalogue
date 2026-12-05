"""Build the human screening spreadsheet: 100 pilot records, blind to the models' decisions.

Half are records that at least one model included or marked uncertain, half are records both models excluded.
The key (pool and stream per record) goes to a separate file, not into the spreadsheet.
Usage: uv run --no-project --with openpyxl python src/build_screening_sheet.py
"""
import csv
import json
import pathlib
import random

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parents[1]
PILOT = ROOT / "data" / "pilot"
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5"]
SEED = 20261112
PER_POOL = 50
REASONS = ["eligible", "no_individual_model", "current_condition", "continuous_outcome", "not_codable",
           "no_target_or_moment", "publication_type", "off_topic", "insufficient_information"]
INSTRUCTIONS = [
    ("What to do", True),
    ("1. Go to the Screen tab. Each row is one paper: its title and abstract.", False),
    ("2. Read the title and abstract. Click the PMID if you want to see the paper on PubMed.", False),
    ("3. In column G (Your decision), pick include, exclude or uncertain from the dropdown.", False),
    ("4. If you picked exclude, pick the first reason that applies in column H (Reason). For include, leave it blank.", False),
    ("5. Column I (Notes) is optional: a few words on borderline cases help later.", False),
    ("6. Save the file under the same name, as .xlsx, and tell Claude you are done.", False),
    ("Do not change, add or reorder rows or other columns. You can stop and continue later.", False),
    ("", False),
    ("How to decide", True),
    ("include: the paper builds, validates or reviews a model that predicts a patient's risk of something that happens later,", False),
    ("    and you could find those patients and that outcome in coded health data (diagnoses, drugs, procedures, visits, lab values, death).", False),
    ("exclude: anything else.", False),
    ("uncertain: the title and abstract don't let you decide. Use reason insufficient_information.", False),
    ("Judge the task, not the model: the predictors used, the study's data and the model's quality do not matter.", False),
    ("Still include: in-hospital or ICU tasks, children, pregnancy, death as the outcome, lab-defined outcomes,", False),
    ("    and a later recorded diagnosis after a symptom (for example cancer within 12 months of haematuria).", False),
    ("", False),
    ("Reasons for exclude", True),
    ("no_individual_model: no model of an individual's risk (association, risk factors, incidence, treatment effect, cost).", False),
    ("current_condition: detects something already present (diagnostic accuracy, screening tests, image classification).", False),
    ("continuous_outcome: the outcome is a number, such as cost or length of stay, and is not split into yes/no.", False),
    ("not_codable: defining the patients or the outcome needs imaging, genomics, free text or questionnaires.", False),
    ("no_target_or_moment: you can't tell who the prediction is for, or when it is made.", False),
    ("publication_type: protocol without results, editorial, letter, case report, animal study, methods paper with no clinical task.", False),
    ("off_topic: not about predicting health outcomes in people.", False),
    ("", False),
    ("The Criteria tab has the full wording the models were given.", False),
]


def main():
    records = {r["pmid"]: r for r in map(json.loads, (PILOT / "sample.jsonl").read_text().splitlines())}
    decisions = {}
    for model in MODELS:
        for row in map(json.loads, (PILOT / "screening" / f"{model}.jsonl").read_text().splitlines()):
            decisions.setdefault(row["pmid"], {})[model] = row["decision"]
    both = [p for p, d in decisions.items() if len(d) == len(MODELS)]
    positive = sorted((p for p in both if any(v != "exclude" for v in decisions[p].values())), key=int)
    negative = sorted((p for p in both if all(v == "exclude" for v in decisions[p].values())), key=int)
    rng = random.Random(SEED)
    take_pos = rng.sample(positive, min(PER_POOL, len(positive)))
    take_neg = rng.sample(negative, min(2 * PER_POOL - len(take_pos), len(negative)))
    chosen = [(p, "positive") for p in take_pos] + [(p, "negative") for p in take_neg]
    rng.shuffle(chosen)

    wb = Workbook()
    ws = wb.active
    ws.title = "Screen"
    headers = ["#", "PMID", "Title", "Journal (year)", "Publication types", "Abstract", "Your decision", "Reason", "Notes"]
    widths = [5, 11, 45, 22, 20, 100, 14, 24, 30]
    ws.append(headers)
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = width
        ws.cell(1, col).font = Font(bold=True)
    for i, (pmid, _) in enumerate(chosen, start=1):
        r = records[pmid]
        ws.append([i, int(pmid), r["title"], f"{r['journal']} ({r['year']})", ", ".join(r["publication_types"]),
                   r["abstract"] or "(no abstract)", None, None, None])
        ws.cell(i + 1, 2).hyperlink = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        for col in range(1, len(headers) + 1):
            ws.cell(i + 1, col).alignment = Alignment(wrap_text=True, vertical="top")
    last = len(chosen) + 1
    decision = DataValidation(type="list", formula1='"include,exclude,uncertain"', allow_blank=True)
    reason = DataValidation(type="list", formula1=f'"{",".join(REASONS)}"', allow_blank=True)
    ws.add_data_validation(decision)
    ws.add_data_validation(reason)
    decision.add(f"G2:G{last}")
    reason.add(f"H2:H{last}")
    ws.freeze_panes = "C2"

    guide = wb.create_sheet("Criteria")
    guide.column_dimensions["A"].width = 140
    lines = ["Screen each record on its title and abstract. Choose a decision and, for excludes, the first reason that applies.",
             "These are the same criteria the models were given.", ""]
    lines += (ROOT / "prompts" / "screening_v1.md").read_text().splitlines()
    for line in lines:
        guide.append([line])
        guide.cell(guide.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")

    howto = wb.create_sheet("Instructions", 0)
    howto.column_dimensions["A"].width = 150
    for text, bold in INSTRUCTIONS:
        howto.append([text])
        howto.cell(howto.max_row, 1).font = Font(bold=bold, size=12 if bold else 11)
    wb.active = 0

    out = PILOT / "human_screening_100.xlsx"
    wb.save(out)
    with open(PILOT / "human_screening_key.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["row", "pmid", "stream", "pool"] + MODELS)
        for i, (pmid, pool) in enumerate(chosen, start=1):
            writer.writerow([i, pmid, records[pmid]["stream"], pool] + [decisions[pmid][m] for m in MODELS])
    print(f"Positive pool {len(positive)}, negative pool {len(negative)}; sheet has {len(take_pos)} + {len(take_neg)} records")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
