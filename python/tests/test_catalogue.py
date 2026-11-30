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
    def test_waves_and_task_counts(self):
        waves = {w.wave: w for w in ptc.list_waves()}
        for expected in ("wave1", "wave1c", "wave2", "ipci", "wave1a", "wave1b"):
            self.assertIn(expected, waves)

        self.assertEqual(len(ptc.get_tasks("wave1")), 44)
        self.assertEqual(len(ptc.get_tasks("wave1c")), 18)
        self.assertEqual(len(ptc.get_tasks("wave2")), 53)
        self.assertEqual(len(ptc.get_tasks("ipci")), 35)

    def test_ipci_ranking_and_provenance(self):
        tasks = ptc.get_tasks("ipci")
        ranks = [t.recommended_rank for t in tasks]
        self.assertEqual(ranks, list(range(1, 36)))
        self.assertEqual(tasks[0].task_id, "af_to_mortality_1y")
        self.assertEqual(tasks[0].target_id, 405)
        self.assertEqual(tasks[0].outcome_id, 25)
        self.assertIn("Stock PhenotypeLibrary", tasks[0].target_provenance)
        self.assertIn("Stock PhenotypeLibrary", tasks[0].outcome_provenance)

    def test_get_task_and_cohorts(self):
        t = ptc.get_task("hf_to_mortality_1y")
        self.assertEqual(t.wave, "ipci")
        tc, oc = ptc.get_task_cohorts("hf_to_mortality_1y")
        self.assertEqual(tc.cohort_id, t.target_id)
        self.assertEqual(oc.cohort_id, 25)
        self.assertIsInstance(tc.json, dict)
        self.assertIn("PrimaryCriteria", tc.json)
        self.assertTrue(len(tc.sql.strip()) > 20)
        self.assertTrue(len(oc.sql.strip()) > 20)

    def test_all_cohorts_valid_json_and_zero_lookahead_targets(self):
        for wave in ("wave1", "wave2", "ipci"):
            tasks = ptc.get_tasks(wave)
            cohorts = {c.cohort_id: c for c in ptc.get_cohorts(wave)}
            for t in tasks:
                self.assertIn(t.target_id, cohorts)
                self.assertIn(t.outcome_id, cohorts)
                target_json = cohorts[t.target_id].json
                la = _find_lookahead(target_json)
                self.assertEqual(
                    la,
                    [],
                    f"Target look-ahead found in {wave}/{t.task_id} (#{t.target_id}): {la}",
                )
                # Outcome JSON must also parse cleanly
                self.assertIsInstance(cohorts[t.outcome_id].json, dict)

    def test_render_sql(self):
        tc, _ = ptc.get_task_cohorts("af_to_mortality_1y", wave="ipci")
        rendered = ptc.render_sql(
            tc.sql,
            cdm_database_schema="ipci.main",
            target_database_schema="scratch",
            target_cohort_table="cohorts",
            target_cohort_id=405,
        )
        self.assertNotIn("@cdm_database_schema", rendered)
        self.assertNotIn("@target_cohort_id", rendered)
        self.assertIn("ipci.main", rendered)
        self.assertIn("scratch.cohorts", rendered)

    def test_export_cohorts(self):
        with tempfile.TemporaryDirectory() as td:
            res = ptc.export_cohorts(td, wave="ipci", only_tasks=["af_to_mortality_1y", "hf_to_mortality_1y"])
            self.assertTrue(Path(res["tasks_file"]).is_file())
            self.assertTrue(Path(res["cohorts_file"]).is_file())
            self.assertEqual(len(res["json_files"]), 3)  # 405, 94002, 25
            for p in res["json_files"]:
                self.assertIsInstance(json.loads(Path(p).read_text(encoding="utf-8")), dict)
            for p in res["sql_files"]:
                self.assertTrue(len(Path(p).read_text(encoding="utf-8").strip()) > 20)

    def test_error_handling(self):
        with self.assertRaises(ValueError):
            ptc.get_tasks("does_not_exist")
        with self.assertRaises(ValueError):
            ptc.get_tasks("ipci", only_tasks=["not_a_task"])
        with self.assertRaises(KeyError):
            ptc.get_task("not_a_task")

    def test_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["waves"])
        self.assertEqual(rc, 0)
        self.assertIn("ipci", buf.getvalue())

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = cli_main(["tasks", "--wave", "ipci", "--top", "3"])
        self.assertEqual(rc2, 0)
        self.assertIn("af_to_mortality_1y", buf2.getvalue())

        buf3 = io.StringIO()
        with redirect_stdout(buf3):
            rc3 = cli_main(["show", "af_to_mortality_1y"])
        self.assertEqual(rc3, 0)
        parsed = json.loads(buf3.getvalue())
        self.assertEqual(parsed["target_cohort"]["cohort_id"], 405)

        with tempfile.TemporaryDirectory() as td:
            buf4 = io.StringIO()
            with redirect_stdout(buf4):
                rc4 = cli_main(["export", "--wave", "ipci", "--tasks", "af_to_mortality_1y", "--out", td])
            self.assertEqual(rc4, 0)
            self.assertTrue((Path(td) / "json" / "405.json").is_file())


if __name__ == "__main__":
    unittest.main()
