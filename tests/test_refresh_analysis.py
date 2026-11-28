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
