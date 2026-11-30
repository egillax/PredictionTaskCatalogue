"""Unit tests for prediction_task_catalogue Python API and CLI (stdlib-only)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout

import prediction_task_catalogue as ptc
from prediction_task_catalogue.cli import main as cli_main


def _find_lookahead(obj, path="") -> list[str]:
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

        waves = {w.wave: w for w in ptc.list_waves()}
        for expected in ("general_practice", "hospital_icu", "wave1", "wave1c", "wave2", "wave1a", "wave1b"):
            self.assertIn(expected, waves)

        self.assertEqual(len(ptc.get_tasks()), 170)
        self.assertEqual(len(ptc.get_tasks("general_practice")), 35)
        self.assertEqual(len(ptc.get_tasks("general_practice", include_cross_setting=True)), 41)
        self.assertEqual(len(ptc.get_tasks("hospital_icu")), 38)
        self.assertEqual(len(ptc.get_tasks("claims")), 97)
        self.assertEqual(len(ptc.get_tasks("hospital_ehr")), 96)
        self.assertEqual(len(ptc.get_tasks(wave="wave1")), 44)
        self.assertEqual(len(ptc.get_tasks(wave="wave2")), 53)

    def test_aliases_and_filters(self):
        gp = ptc.get_tasks("general_practice")
        self.assertEqual([t.task_id for t in ptc.get_tasks("ipci")], [t.task_id for t in gp])
        self.assertEqual([t.task_id for t in ptc.get_tasks("gp")], [t.task_id for t in gp])
        self.assertEqual([t.task_id for t in ptc.get_tasks("primary_care")], [t.task_id for t in gp])

        icu = ptc.get_tasks("hospital_icu")
        self.assertEqual([t.task_id for t in ptc.get_tasks("icu")], [t.task_id for t in icu])
        self.assertEqual([t.task_id for t in ptc.get_tasks("mimic")], [t.task_id for t in icu])

        cv_gp = ptc.get_tasks("general_practice", domain="cardiovascular", grade="A")
        self.assertGreater(len(cv_gp), 0)
        self.assertTrue(all(t.domain == "cardiovascular" and t.precedent_grade == "A" for t in cv_gp))

        short_icu = ptc.get_tasks("hospital_icu", max_horizon_days=30)
        self.assertGreater(len(short_icu), 10)
        self.assertTrue(all(t.risk_window_end <= 30 for t in short_icu))

        ccae_val = ptc.get_tasks("claims", validated_on="CCAE")
        self.assertGreaterEqual(len(ccae_val), 35)

    def test_ranking_and_provenance(self):
        gp = ptc.get_tasks("general_practice")
        self.assertEqual([t.recommended_rank for t in gp], list(range(1, 36)))
        self.assertEqual(gp[0].task_id, "af_to_mortality_1y")
        self.assertEqual(gp[0].target_id, 405)
        self.assertEqual(gp[0].outcome_id, 25)
        self.assertIn("Stock PhenotypeLibrary", gp[0].target_provenance)
        self.assertIn("IPCI_vS", gp[0].validated_databases)

        icu = ptc.get_tasks("hospital_icu")
        self.assertEqual([t.recommended_rank for t in icu], list(range(1, 39)))
        self.assertIn("MIMIC_IV_v3.1", icu[0].validated_databases)

    def test_get_task_and_cohorts(self):
        t = ptc.get_task("hf_to_mortality_1y")
        self.assertEqual(t.wave, "general_practice")
        tc, oc = ptc.get_task_cohorts("hf_to_mortality_1y")
        self.assertEqual(tc.cohort_id, t.target_id)
        self.assertEqual(oc.cohort_id, 25)
        self.assertIsInstance(tc.json, dict)
        self.assertIn("PrimaryCriteria", tc.json)
        self.assertTrue(len(tc.sql.strip()) > 20)

        t_icu = ptc.get_task("mimic_admit_to_mort_30d")
        self.assertEqual(t_icu.wave, "hospital_icu")
        tc2, oc2 = ptc.get_task_cohorts("mimic_admit_to_mort_30d")
        self.assertTrue(len(tc2.sql.strip()) > 20)
        self.assertTrue(len(oc2.sql.strip()) > 20)

    def test_all_170_tasks_valid_json_and_zero_lookahead_targets(self):
        for wave in ("general_practice", "hospital_icu", "wave1", "wave2"):
            tasks = ptc.get_tasks(wave=wave)
            cohorts = {c.cohort_id: c for c in ptc.get_cohorts(wave=wave)}
            for t in tasks:
                self.assertIn(t.target_id, cohorts)
                self.assertIn(t.outcome_id, cohorts)
                la = _find_lookahead(cohorts[t.target_id].json)
                self.assertEqual(
                    la,
                    [],
                    f"Target look-ahead found in {wave}/{t.task_id} (#{t.target_id}): {la}",
                )
                self.assertIsInstance(cohorts[t.outcome_id].json, dict)

    def test_render_and_export(self):
        tc, _ = ptc.get_task_cohorts("af_to_mortality_1y", setting="general_practice")
        rendered = ptc.render_sql(
            tc.sql,
            cdm_database_schema="ipci.main",
            target_database_schema="scratch",
            target_cohort_table="cohorts",
            target_cohort_id=405,
        )
        self.assertNotIn("@cdm_database_schema", rendered)
        self.assertIn("scratch.cohorts", rendered)

        with tempfile.TemporaryDirectory() as td:
            res = ptc.export_cohorts(
                td,
                setting="general_practice",
                only_tasks=["af_to_mortality_1y", "hf_to_mortality_1y"],
            )
            self.assertTrue(Path(res["tasks_file"]).is_file())
            self.assertEqual(Path(res["tasks_file"]).name, "tasks_general_practice.csv")
            self.assertEqual(len(res["json_files"]), 3)

    def test_error_handling_and_cli(self):
        with self.assertRaises(ValueError):
            ptc.get_tasks("does_not_exist")
        with self.assertRaises(KeyError):
            ptc.get_task("not_a_task")

        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(cli_main(["settings"]), 0)
        self.assertIn("general_practice", buf.getvalue())
        self.assertIn("hospital_icu", buf.getvalue())

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            self.assertEqual(cli_main(["tasks", "--setting", "general_practice", "--top", "3"]), 0)
        self.assertIn("af_to_mortality_1y", buf2.getvalue())

        buf3 = io.StringIO()
        with redirect_stdout(buf3):
            self.assertEqual(cli_main(["show", "mimic_admit_to_mort_30d"]), 0)
        self.assertIn("MIMIC_IV_v3.1", buf3.getvalue())


if __name__ == "__main__":
    unittest.main()
