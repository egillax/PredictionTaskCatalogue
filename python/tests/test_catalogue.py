"""Unit tests for prediction_task_catalogue Python API, CLI, and docs hygiene (stdlib-only)."""

from __future__ import annotations

import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import prediction_task_catalogue as ptc
from prediction_task_catalogue.cli import main as cli_main

FORBIDDEN_DOC_JARGON = re.compile(
    r"\b(duckyS|Wave-1C|ONE_IN_PL|Big-Six|Big Six|IpciBenchmark|IpciBench|SignalAdaptiveStudy|"
    r"CLEAN_TIMESTAMP|restrictedByVisit|SAR-\d+|Stream\s+[A-CX])\b|\(SAS\)|\(SAS\b|\bSAS\s+\d{4}|;\s*N\d+\)|\(N\d+\)",
    re.IGNORECASE,
)

BANNED_CIRCULAR_DEVIATIONS = re.compile(
    r"reuses stock|reuses generic|reusing a generic|reuses an expanded|harmonizes with|"
    r"matches standardized adult|standard adult OMOP|standardized OMOP PLP|standardized PLP|"
    r"standardized catalogue|increase event counts|for automated EHR execution|"
    r"imported adult study cohort|imported study phenotype|solely to share|lazily",
    re.IGNORECASE,
)


def _find_lookahead(obj, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(obj, dict):
        sw = obj.get("StartWindow")
        if isinstance(sw, dict):
            end = sw.get("End")
            if isinstance(end, dict):
                coeff = end.get("Coeff", 1)
                days = end.get("Days", None)
                if (days is None and coeff > 0) or (days is not None and days * coeff > 0):
                    found.append(f"{path}:+{'Inf' if days is None else days * coeff}")
        for k, v in obj.items():
            found.extend(_find_lookahead(v, f"{path}/{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(_find_lookahead(v, f"{path}[{i}]"))
    return found


class TestPredictionTaskCatalogue(unittest.TestCase):
    def test_settings_and_waves(self):
        settings = {s.setting: s for s in ptc.list_settings()}
        for expected in ("general_practice", "hospital_icu", "claims", "hospital_ehr"):
            self.assertIn(expected, settings)
        self.assertEqual(settings["general_practice"].n_primary_tasks, 35)
        self.assertEqual(settings["general_practice"].n_tasks, 41)

        waves = {w.wave: w for w in ptc.list_waves()}
        for expected in ("general_practice", "hospital_icu", "wave1", "wave1c", "wave2", "wave2c"):
            self.assertIn(expected, waves)

        self.assertEqual(len(ptc.get_tasks()), 170)
        self.assertEqual(len(ptc.get_tasks("general_practice")), 35)
        self.assertEqual(len(ptc.get_tasks("general_practice", include_cross_setting=True)), 41)
        self.assertEqual(len(ptc.get_tasks("hospital_icu")), 38)
        self.assertEqual(len(ptc.get_tasks("claims")), 97)
        self.assertEqual(len(ptc.get_tasks("hospital_ehr")), 96)
        self.assertEqual(len(ptc.get_tasks(wave="wave1")), 44)
        self.assertEqual(len(ptc.get_tasks(wave="wave2")), 53)
        self.assertEqual(len(ptc.get_tasks(wave="wave2c")), 8)
        self.assertEqual(len(ptc.get_cohorts(wave="wave2c")), 16)

    def test_aliases_filters_and_concise_repr(self):
        gp = ptc.get_tasks("general_practice")
        self.assertEqual([t.task_id for t in ptc.get_tasks("ipci")], [t.task_id for t in gp])
        self.assertEqual([t.task_id for t in ptc.get_tasks("gp")], [t.task_id for t in gp])
        self.assertEqual(
            [t.task_id for t in ptc.get_tasks("primary_care")], [t.task_id for t in gp]
        )

        icu = ptc.get_tasks("hospital_icu")
        self.assertEqual([t.task_id for t in ptc.get_tasks("icu")], [t.task_id for t in icu])
        self.assertEqual([t.task_id for t in ptc.get_tasks("mimic")], [t.task_id for t in icu])

        cv_gp = ptc.get_tasks("general_practice", domain="cardiovascular", grade="A")
        self.assertGreater(len(cv_gp), 0)
        self.assertTrue(
            all(t.domain == "cardiovascular" and t.precedent_grade == "A" for t in cv_gp)
        )

        short_icu = ptc.get_tasks("hospital_icu", max_horizon_days=30)
        self.assertGreater(len(short_icu), 10)
        self.assertTrue(all(t.risk_window_end <= 30 for t in short_icu))

        ccae_val = ptc.get_tasks("claims", validated_on="CCAE")
        self.assertGreaterEqual(len(ccae_val), 70)
        w2_optum = ptc.get_tasks(wave="wave2", validated_on="OPTUM_CLAIMS")
        self.assertGreaterEqual(len(w2_optum), 40)
        pure_claims = ptc.get_tasks("claims", cohort_mode="Pure Circe")
        self.assertEqual(len(pure_claims), 97)
        self.assertTrue(all(t.cohort_mode == "Pure Circe JSON" for t in pure_claims))

        # REPL-friendly concise repr on CohortDef & TaskSpec (no 50KB JSON dump!)
        tc, _ = ptc.get_task_cohorts("af_to_mortality_1y")
        self.assertLess(len(repr(tc)), 300)
        self.assertLess(len(repr(gp[0])), 220)

    def test_export_only_tasks_cross_setting_without_setting_arg(self):
        # Regression test for Round-1 P0: export_cohorts(only_tasks=[...]) must NOT force general_practice!
        with tempfile.TemporaryDirectory() as td:
            res = ptc.export_cohorts(
                td,
                only_tasks=["af_to_mortality_1y", "mimic_admit_to_mort_30d"],
            )
            self.assertTrue(Path(res["tasks_file"]).is_file())
            self.assertEqual(Path(res["tasks_file"]).name, "tasks_catalogue.csv")
            self.assertGreaterEqual(len(res["json_files"]), 3)

    def test_all_170_tasks_valid_json_and_zero_lookahead_targets(self):
        def _find_ages(obj):
            out = []
            if isinstance(obj, dict):
                if isinstance(obj.get("Age"), dict):
                    out.append(obj["Age"])
                for v in obj.values():
                    out.extend(_find_ages(v))
            elif isinstance(obj, list):
                for v in obj:
                    out.extend(_find_ages(v))
            return out

        for wave in ("general_practice", "hospital_icu", "wave1", "wave2", "wave2c"):
            tasks = ptc.get_tasks(wave=wave)
            cohorts = {c.cohort_id: c for c in ptc.get_cohorts(wave=wave)}
            for t in tasks:
                self.assertIn(t.target_id, cohorts)
                self.assertIn(t.outcome_id, cohorts)
                t_coh = cohorts[t.target_id]
                la = _find_lookahead(t_coh.json)
                self.assertEqual(
                    la,
                    [],
                    f"Target look-ahead found in {wave}/{t.task_id} (#{t.target_id}): {la}",
                )
                self.assertIsInstance(cohorts[t.outcome_id].json, dict)
                # Every task with min_age or max_age must enforce it in BOTH target JSON & SQL!
                if t.min_age is not None or t.max_age is not None:
                    ages = _find_ages(t_coh.json)
                    self.assertTrue(
                        len(ages) >= 1,
                        f"Missing Age rule in JSON for {wave}/{t.task_id} (#{t.target_id})",
                    )
                    self.assertIn(
                        "year_of_birth",
                        t_coh.sql.lower(),
                        f"Missing year_of_birth check in SQL for {wave}/{t.task_id} (#{t.target_id})",
                    )
                    # Guard against v0.9.0 DELETE-clause injection bug
                    first_stmt = t_coh.sql.split(";")[0].lower()
                    if "delete from" in first_stmt:
                        self.assertNotIn(
                            "year_of_birth",
                            first_stmt,
                            f"Invalid year_of_birth inside DELETE statement for #{t.target_id}",
                        )
                    # Guard against Circe AdditionalCriteria.Type == 'ANY' OR-bug with Age
                    ac = t_coh.json.get("AdditionalCriteria")
                    if isinstance(ac, dict) and ac.get("Type") == "ANY":
                        demos = ac.get("DemographicCriteriaList") or []
                        has_ac_age = any(isinstance(d, dict) and "Age" in d for d in demos)
                        n_other = len(ac.get("CriteriaList") or []) + len(ac.get("Groups") or [])
                        self.assertFalse(
                            has_ac_age and n_other > 0,
                            f"AdditionalCriteria.Type=='ANY' turns Age into OR in #{t.target_id}",
                        )
                # Only all-ages sickle cell tasks may omit min_age/max_age
                if t.min_age is None and t.max_age is None:
                    self.assertIn("scd", t.task_id)
                # Every task with a cited primary_pmid must document paper population & deviations
                if t.primary_pmid:
                    self.assertIn(t.paper_alignment, {"aligned", "adapted"})
                    self.assertTrue(
                        len(t.paper_population) >= 20,
                        f"Missing paper_population for {t.task_id}",
                    )
                    self.assertTrue(
                        len(t.paper_deviations) >= 20,
                        f"Missing paper_deviations for {t.task_id}",
                    )
                    m_circ = BANNED_CIRCULAR_DEVIATIONS.search(t.paper_deviations)
                    self.assertIsNone(
                        m_circ,
                        f"Circular rationale '{m_circ.group(0) if m_circ else ''}' in {t.task_id}",
                    )

    def test_consistent_errors_and_close_match_hints(self):
        with self.assertRaises(KeyError) as cm1:
            ptc.get_task("af_to_mortality_1yr")
        self.assertIn("af_to_mortality_1y", str(cm1.exception))

        with self.assertRaises(KeyError) as cm2:
            ptc.get_task("af_to_mortality_1yr", setting="general_practice")
        self.assertIn("af_to_mortality_1y", str(cm2.exception))

        with self.assertRaises(ValueError) as cm3:
            ptc.get_tasks("general_practic")
        self.assertIn("general_practice", str(cm3.exception))

    def test_render_sql(self):
        tc, _ = ptc.get_task_cohorts("af_to_mortality_1y")
        rendered = ptc.render_sql(
            tc.sql,
            cdm_database_schema="ipci.main",
            target_database_schema="scratch",
            target_cohort_table="cohorts",
            target_cohort_id=405,
        )
        self.assertNotIn("@cdm_database_schema", rendered)
        self.assertIn("scratch.cohorts", rendered)

    def test_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(cli_main(["settings", "--json"]), 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(len(parsed), 4)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            self.assertEqual(
                cli_main(
                    [
                        "tasks",
                        "--setting",
                        "general_practice",
                        "--validated-on",
                        "IPCI_vS",
                        "--top",
                        "3",
                    ]
                ),
                0,
            )
        self.assertIn("af_to_mortality_1y", buf2.getvalue())

        # Clean error handling -> exit code 2, stderr error:, no traceback
        err = io.StringIO()
        with redirect_stderr(err):
            rc = cli_main(["show", "af_to_mortality_1yr"])
        self.assertEqual(rc, 2)
        self.assertIn("error:", err.getvalue())
        self.assertIn("af_to_mortality_1y", err.getvalue())

    def test_docs_have_zero_leaked_internal_jargon(self):
        repo_root = Path(__file__).resolve().parents[2]
        docs_dir = repo_root / "docs"
        if not docs_dir.is_dir():
            return  # wheel-only test outside repo checkout
        targets = [
            *sorted(docs_dir.rglob("*.md")),
            docs_dir / "assets" / "catalogue_data.json",
            repo_root / "README.md",
        ]
        for p in targets:
            if p.is_file():
                txt = p.read_text(encoding="utf-8")
                m = FORBIDDEN_DOC_JARGON.search(txt)
                self.assertIsNone(m, f"Leaked internal jargon {m.group(0) if m else ''} in {p}")


if __name__ == "__main__":
    unittest.main()
