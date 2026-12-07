"""MkDocs build hook: mirror single-source-of-truth cohort JSON/SQL into site/assets/.

Avoids duplicating ~8 MB of cohort JSON/SQL inside docs/ in git while letting
the in-docs Cohort Viewer fetch definitions same-origin on both `mkdocs serve`
and GitHub Pages (`mkdocs build --strict`).
"""

from __future__ import annotations

import shutil
from pathlib import Path


def on_post_build(config, **kwargs) -> None:
    repo_root = Path(config["config_file_path"]).resolve().parent
    site_dir = Path(config["site_dir"]).resolve()

    # 1. Canonical cohorts (270 JSON + 270 SQL)
    src_cohorts = repo_root / "pkg" / "inst" / "cohorts"
    dst_cohorts = site_dir / "assets" / "cohorts"
    for sub in ("json", "sql"):
        src = src_cohorts / sub
        dst = dst_cohorts / sub
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)

    # 2. Classic OHDSI PLP studies cohorts (50 JSON + 50 SQL)
    src_classic = repo_root / "pkg" / "inst" / "classic_studies"
    dst_classic = site_dir / "assets" / "classic_studies"
    if src_classic.is_dir():
        if dst_classic.exists():
            shutil.rmtree(dst_classic)
        for study_dir in sorted(src_classic.iterdir()):
            cohorts_dir = study_dir / "cohorts"
            if not cohorts_dir.is_dir():
                continue
            for sub in ("json", "sql"):
                s = cohorts_dir / sub
                if s.is_dir():
                    shutil.copytree(s, dst_classic / study_dir.name / sub)
