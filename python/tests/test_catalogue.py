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
    r"\b(Wave-1C|ONE_IN_PL|Big-Six|Big Six|IpciBenchmark|IpciBench|SignalAdaptiveStudy|"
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

    def test_gp_incident_targets_enforce_ignore_observation_period_exclusions(self):
        # Every non-mortality remove_prior_outcome=True GP task must include at least one
        # IgnoreObservationPeriod=True exclusion rule (Count=0) in its target JSON so migrated
        # pre-observation-period diagnoses in EHR CDMs cannot escape removePriorOutcome.
        gp_tasks = ptc.get_tasks("general_practice")
        cohorts = {c.cohort_id: c for c in ptc.get_cohorts(wave="general_practice")}
        checked = 0
        for t in gp_tasks:
            if not t.remove_prior_outcome or t.outcome_id == 25:
                continue
            checked += 1
            tj = cohorts[t.target_id].json
            has_pre_op_excl = False
            for ir in tj.get("InclusionRules", []):
                for crit in ir.get("expression", {}).get("CriteriaList", []):
                    occ = crit.get("Occurrence") or {}
                    if (
                        crit.get("IgnoreObservationPeriod") is True
                        and occ.get("Type") == 0
                        and occ.get("Count") == 0
                    ):
                        has_pre_op_excl = True
            self.assertTrue(
                has_pre_op_excl,
                f"GP incident task {t.task_id} (#{t.target_id}) missing IgnoreObservationPeriod=True exclusion rule",
            )
        self.assertEqual(checked, 20)

    def test_circe_silent_trap_invariants(self):
        # Enforce machine-checkable OHDSI Circe silent-trap invariants across all bundled cohorts:
        # 1. Explicit PrimaryCriteriaLimit and ExpressionLimit (never rely on parser defaults).
        # 2. Never pair EraPad > 0 with default observationExit (EndStrategy absent), which
        #    stretches the first event to observation end and swallows all recurrences.
        valid_limits = {"First", "All", "Last"}
        cohorts = ptc.get_cohorts()
        self.assertGreaterEqual(len(cohorts), 252)
        for c in cohorts:
            j = c.json
            pcl = (j.get("PrimaryCriteria") or {}).get("PrimaryCriteriaLimit", {}).get("Type")
            el = (j.get("ExpressionLimit") or {}).get("Type")
            self.assertIn(
                pcl,
                valid_limits,
                f"Cohort #{c.cohort_id} missing explicit PrimaryCriteriaLimit",
            )
            self.assertIn(
                el,
                valid_limits,
                f"Cohort #{c.cohort_id} missing explicit ExpressionLimit",
            )
            era_pad = (j.get("CollapseSettings") or {}).get("EraPad", 0) or 0
            end_strategy = j.get("EndStrategy")
            if era_pad > 0:
                self.assertTrue(
                    bool(end_strategy),
                    f"Cohort #{c.cohort_id} pairs EraPad={era_pad} with unbounded observationExit()",
                )

        # Also validate all bundled cohort JSONs on disk (including superseded/auxiliary definitions)
        json_dir = Path(__file__).resolve().parents[2] / "pkg" / "inst" / "cohorts" / "json"
        if json_dir.is_dir():
            json_files = sorted(json_dir.glob("*.json"))
            self.assertGreaterEqual(len(json_files), 278)
            for jf in json_files:
                j = json.loads(jf.read_text(encoding="utf-8"))
                pcl = (j.get("PrimaryCriteria") or {}).get("PrimaryCriteriaLimit", {}).get("Type")
                el = (j.get("ExpressionLimit") or {}).get("Type")
                self.assertIn(pcl, valid_limits, f"{jf.name} missing explicit PrimaryCriteriaLimit")
                self.assertIn(el, valid_limits, f"{jf.name} missing explicit ExpressionLimit")
                era_pad = (j.get("CollapseSettings") or {}).get("EraPad", 0) or 0
                if era_pad > 0:
                    self.assertTrue(
                        bool(j.get("EndStrategy")),
                        f"{jf.name} pairs EraPad={era_pad} with unbounded observationExit()",
                    )

        # 3. Every lifetime all-prior non-overlap Count==0 exclusion on any target cohort must
        #    set IgnoreObservationPeriod=True so pre-observation EHR history cannot escape.
        def _check_lifetime_exclusions(group, cid: int, ctx: str):
            if not isinstance(group, dict):
                return
            for crit in group.get("CriteriaList", []):
                occ = crit.get("Occurrence") or {}
                sw = crit.get("StartWindow") or {}
                ew = crit.get("EndWindow")
                if occ.get("Type") == 0 and occ.get("Count") == 0 and not ew:
                    start = sw.get("Start") or {}
                    if start.get("Days") is None and start.get("Coeff") == -1:
                        self.assertTrue(
                            crit.get("IgnoreObservationPeriod") is True,
                            f"Target #{cid} lifetime exclusion '{ctx}' missing IgnoreObservationPeriod=True",
                        )
            for idx, sub in enumerate(group.get("Groups", [])):
                _check_lifetime_exclusions(sub, cid, f"{ctx}/Group[{idx}]")

        target_ids = {t.target_id for t in ptc.get_tasks()}
        cohort_map = {c.cohort_id: c for c in cohorts}
        for tid in sorted(target_ids):
            tj = cohort_map[tid].json
            _check_lifetime_exclusions(tj.get("AdditionalCriteria"), tid, "AdditionalCriteria")
            for ir in tj.get("InclusionRules", []):
                _check_lifetime_exclusions(ir.get("expression"), tid, ir.get("name", "?"))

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

        # Classic studies CLI
        buf_cl = io.StringIO()
        with redirect_stdout(buf_cl):
            self.assertEqual(cli_main(["classic", "list", "--json"]), 0)
        cl_parsed = json.loads(buf_cl.getvalue())
        self.assertEqual(len(cl_parsed), 5)

        buf_show = io.StringIO()
        with redirect_stdout(buf_show):
            self.assertEqual(cli_main(["classic", "show", "seek_cover_2022"]), 0)
        self.assertIn("flu_proxy", buf_show.getvalue())
        self.assertIn("hypertension", buf_show.getvalue())

        with tempfile.TemporaryDirectory() as td:
            buf_exp = io.StringIO()
            with redirect_stdout(buf_exp):
                self.assertEqual(
                    cli_main(["classic", "export", "john_2022_walters_dementia", "--out", td]), 0
                )
            self.assertTrue((Path(td) / "CohortsToCreate.csv").is_file())
            self.assertTrue((Path(td) / "manifest.json").is_file())

    def test_classic_studies_isolation_structure_and_lookahead_audit(self):
        cs = ptc.classic_studies

        # Classic studies NEVER leak into canonical 170-task zero-lookahead API
        self.assertEqual(len(ptc.get_tasks()), 170)
        self.assertEqual(len(ptc.list_settings()), 4)
        self.assertNotIn("classic_studies", {w.wave for w in ptc.list_waves()})

        studies = cs.list_studies()
        self.assertEqual(len(studies), 5)
        by_id = {s.study_id: s for s in studies}
        expected_counts = {
            "reps_2018_depression": (1, 21, 0, 21, True),
            "seek_cover_2022": (2, 3, 7, 6, False),
            "reps_2020_afib_stroke": (2, 1, 0, 2, True),
            "reps_2021_ltfu_nausea": (1, 1, 0, 1, True),
            "john_2022_walters_dementia": (1, 1, 9, 1, False),
        }
        self.assertEqual(set(by_id.keys()), set(expected_counts.keys()))

        for sid, (nt, no, np_, ntasks, has_la) in expected_counts.items():
            info = by_id[sid]
            self.assertEqual(
                (
                    info.n_targets,
                    info.n_outcomes,
                    info.n_predictors,
                    info.n_tasks,
                    info.has_lookahead,
                ),
                (nt, no, np_, ntasks, has_la),
                f"Mismatch in study summary for {sid}",
            )
            st = cs.get_study(sid)
            self.assertEqual(len(st.targets), nt)
            self.assertEqual(len(st.outcomes), no)
            self.assertEqual(len(st.predictors), np_)
            self.assertEqual(len(st.tasks), ntasks)
            self.assertEqual(st.has_lookahead, has_la)
            self.assertLess(len(repr(info)), 220)
            self.assertLess(len(repr(st)), 220)

            # Exact AST look-ahead audit enforcement on EVERY cohort
            for c in st.all_cohorts():
                self.assertIn("PrimaryCriteria", c.json)
                self.assertTrue(len(c.sql) > 50)
                self.assertLess(len(repr(c)), 240)
                actual_la = cs.find_lookahead(c.json)
                self.assertEqual(
                    actual_la,
                    list(c.lookahead_findings),
                    f"Look-ahead findings drift in {sid}/{c.key}",
                )
                self.assertEqual(bool(actual_la), c.has_lookahead)
                if c.has_lookahead:
                    self.assertGreaterEqual(
                        len(c.lookahead_note),
                        20,
                        f"Missing lookahead_note for {sid}/{c.key}",
                    )
            self.assertEqual(
                st.has_lookahead,
                any(t.has_lookahead for t in st.targets.values()),
            )

        # Aliases & single-target / multi-target convenience properties
        cover = cs.get_study("seek_cover")
        self.assertEqual(cover.study_id, "seek_cover_2022")
        with self.assertRaises(ValueError):
            _ = cover.target
        self.assertEqual(list(cover.predictor_groups.keys()), ["comorbidities"])
        cg = cover.predictor_groups["comorbidities"]
        self.assertEqual((cg.window_start, cg.window_end), (None, -1))
        self.assertEqual(
            [c.cohort_name for c in cg.cohorts],
            [
                "Hypertension",
                "Heart disease",
                "Kidney disease",
                "Diabetes",
                "Hyperlipidemia",
                "COPD",
                "Cancer",
            ],
        )

        walters = cs.get_study("walters")
        self.assertEqual(walters.study_id, "john_2022_walters_dementia")
        self.assertEqual(walters.target.cohort_id, 18210)
        self.assertEqual(walters.outcome.cohort_id, 7414)
        self.assertEqual(
            list(walters.predictor_groups.keys()),
            ["history_any", "history_1y", "smoking_5y"],
        )
        self.assertEqual(
            [
                (g.name, g.window_start, g.window_end, len(g.cohorts))
                for g in walters.predictor_groups.values()
            ],
            [
                ("history_any", None, 0, 4),
                ("history_1y", -365, 0, 3),
                ("smoking_5y", -1825, 0, 2),
            ],
        )
        self.assertEqual(walters.cohort(18208).key, "alcohol_problems")
        self.assertEqual(walters.cohort("smoking_current").cohort_id, 18206)

        # Shared Reps 2018 & 2021 depression + nausea JSONs stay byte-identical
        r18 = cs.get_study("reps_2018_depression")
        r21 = cs.get_study("reps_2021_ltfu_nausea")
        self.assertEqual(r18.target.json_str, r21.target.json_str)
        self.assertEqual(r18.outcomes["nausea"].json_str, r21.outcome.json_str)

        # Export & error hints
        with tempfile.TemporaryDirectory() as td:
            exp = cs.export_study("seek_cover_2022", td, role="predictor")
            self.assertEqual(len(exp["json_files"]), 7)
            self.assertEqual(len(exp["sql_files"]), 7)
            self.assertIsNone(exp["tasks_file"])
            self.assertTrue(exp["cohorts_file"].is_file())
            self.assertTrue(exp["manifest_file"].is_file())

        with self.assertRaises(KeyError) as cm:
            cs.get_study("seek_covr_2022")
        self.assertIn("seek_cover_2022", str(cm.exception))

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

    def test_repo_privacy_hygiene_no_local_paths_or_small_cells(self):
        import csv
        import subprocess

        repo_root = Path(__file__).resolve().parents[2]
        if not (repo_root / ".git").exists():
            return  # wheel-only test outside repo checkout

        tracked = subprocess.check_output(
            ["git", "ls-files"], cwd=repo_root, text=True
        ).splitlines()
        local_path_re = re.compile(
            r"(?:/home/[a-z0-9._-]+/|/Users/[a-z0-9._-]+/|/data/[a-z0-9._-]+/"
            r"|file:///|erasmusmc\.nl)",
            re.IGNORECASE,
        )
        # Exclude regex definitions in test/docs sanitizer scripts themselves
        self_exempt = {
            "python/tests/test_catalogue.py",
            "src/docs/build_docs_content.py",
        }
        for rel in tracked:
            if rel in self_exempt:
                continue
            p = repo_root / rel
            if not p.is_file() or p.suffix.lower() in (".xlsx", ".png", ".jpg", ".gz", ".zip"):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            m = local_path_re.search(txt)
            self.assertIsNone(m, f"Private path/URI/host '{m.group(0) if m else ''}' in {rel}")

        # Verify ZERO patient/event cells in 1..9 across all tracked CSVs under data/
        count_cols = {
            "CCAE_events",
            "HEALTHVERITY_events",
            "MDCD_events",
            "MDCR_events",
            "OPTUM_CLAIMS_events",
            "OPTUM_EHR_events",
            "any_n",
            "cohort_entries",
            "cohort_subjects",
            "events",
            "events_in_tar",
            "ipci_events",
            "mimic_events",
            "n_cases",
            "n_persons",
            "n_rows",
            "person_count",
            "population",
            "post_obs_deaths_in_tar",
            "raw_target_persons",
        }
        for rel in tracked:
            if not (rel.startswith("data/") and rel.endswith(".csv")):
                continue
            p = repo_root / rel
            with p.open("r", encoding="utf-8", errors="ignore", newline="") as f:
                r = csv.DictReader(f)
                cols = [c for c in (r.fieldnames or []) if c in count_cols]
                if not cols:
                    continue
                for line_no, row in enumerate(r, 2):
                    for col in cols:
                        raw = (row.get(col) or "").strip()
                        if not raw or raw.upper() == "NA":
                            continue
                        try:
                            fv = float(raw)
                        except ValueError:
                            continue
                        if fv.is_integer():
                            iv = int(fv)
                            self.assertFalse(
                                1 <= iv < 10,
                                f"Uncensored cell {col}={iv} (<10) in {rel}:{line_no}",
                            )


if __name__ == "__main__":
    unittest.main()
