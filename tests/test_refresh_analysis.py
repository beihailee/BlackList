import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import refresh_analysis


class RefreshAnalysisTest(unittest.TestCase):
    def test_steps_run_in_dependency_order(self):
        steps = refresh_analysis.build_steps()
        names = [step.name for step in steps]
        self.assertEqual(names[0], "merge")
        self.assertLess(names.index("graph"), names.index("overview"))
        self.assertEqual(names[-1], "overview")

    def test_select_steps_honours_only_and_skip(self):
        steps = refresh_analysis.build_steps()
        only = refresh_analysis.select_steps(steps, "sanctions,tracker", "")
        self.assertEqual([step.name for step in only], ["sanctions", "tracker"])
        skipped = refresh_analysis.select_steps(steps, "", "merge,overview")
        self.assertNotIn("merge", [step.name for step in skipped])
        self.assertNotIn("overview", [step.name for step in skipped])
        with self.assertRaises(SystemExit):
            refresh_analysis.select_steps(steps, "nope", "")

    def test_missing_inputs_supports_plain_and_glob_patterns(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            step = refresh_analysis.Step(
                "demo", "demo", ["scripts/demo.py"],
                requires=["data/a.csv", "data/trackers/snap_*.json"],
            )
            original = refresh_analysis.ROOT
            refresh_analysis.ROOT = root
            try:
                self.assertEqual(len(refresh_analysis.missing_inputs(step)), 2)
                (root / "data/trackers").mkdir(parents=True)
                (root / "data/a.csv").write_text("x\n", encoding="utf-8")
                (root / "data/trackers/snap_1.json").write_text("{}", encoding="utf-8")
                self.assertEqual(refresh_analysis.missing_inputs(step), [])
            finally:
                refresh_analysis.ROOT = original

    def test_dry_run_does_not_execute(self):
        step = refresh_analysis.Step("demo", "demo", ["scripts/demo.py"], requires=[], produces="")
        record = refresh_analysis.run_step(step, dry_run=True, timeout=5)
        self.assertEqual(record["status"], "would_run")
        self.assertIsNone(record["sha256_after"])

    def test_normalized_json_ignores_provenance_stamps(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out.json"
            base = {"schema": "x", "value": 1, "generated_at_utc": "2026-01-01T00:00:00+00:00",
                    "nested": {"data_as_of_utc": "2026-01-01T00:00:00+00:00", "n": 2}}
            path.write_text(json.dumps(base), encoding="utf-8")
            first = refresh_analysis.normalized_json(path)
            base["generated_at_utc"] = "2026-02-02T00:00:00+00:00"
            base["nested"]["data_as_of_utc"] = "2026-02-02T00:00:00+00:00"
            base["refreshed_at_utc"] = "2026-02-02T00:00:00+00:00"
            path.write_text(json.dumps(base), encoding="utf-8")
            self.assertEqual(refresh_analysis.normalized_json(path), first)
            base["value"] = 2
            path.write_text(json.dumps(base), encoding="utf-8")
            self.assertNotEqual(refresh_analysis.normalized_json(path), first)

    def test_output_stamps_reads_three_fields(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out.json"
            path.write_text(json.dumps({
                "generated_at_utc": "2026-01-01T00:00:00+00:00",
                "refreshed_at_utc": "2026-02-02T00:00:00+00:00",
                "data_as_of_utc": "2025-12-01T00:00:00+00:00",
            }), encoding="utf-8")
            stamps = refresh_analysis.output_stamps(path)
        self.assertEqual(stamps["generated_at_utc"], "2026-01-01T00:00:00+00:00")
        self.assertEqual(stamps["data_as_of_utc"], "2025-12-01T00:00:00+00:00")

    def test_existing_execution_id_is_reused(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            path = root / "graph.json"
            path.write_text(json.dumps({"source": {"execution_id": "01ABC"}}), encoding="utf-8")
            original = refresh_analysis.ROOT
            refresh_analysis.ROOT = root
            try:
                self.assertEqual(refresh_analysis.existing_execution_id("graph.json"), "01ABC")
                self.assertEqual(refresh_analysis.existing_execution_id("missing.json"), "")
            finally:
                refresh_analysis.ROOT = original


if __name__ == "__main__":
    unittest.main()
