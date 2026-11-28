import json
import tempfile
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from recon.provenance import max_time_in_csv, min_time, parse_time, previous_generated_at, stamps


class ProvenanceTest(unittest.TestCase):
    def test_parse_time_accepts_iso_seconds_and_milliseconds(self):
        self.assertEqual(parse_time("2026-09-30T16:14:24Z").isoformat(timespec="seconds"),
                         "2026-09-30T16:14:24+00:00")
        self.assertEqual(parse_time(1790784864).isoformat(timespec="seconds"),
                         "2026-09-30T16:14:24+00:00")
        self.assertEqual(parse_time(1790784864000).isoformat(timespec="seconds"),
                         "2026-09-30T16:14:24+00:00")
        self.assertIsNone(parse_time(""))
        self.assertIsNone(parse_time("not-a-time"))

    def test_stamps_preserve_generated_and_add_refreshed_and_cutoff(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "out.json"
            path.write_text(json.dumps({"generated_at_utc": "2026-11-27T13:09:29+00:00"}), encoding="utf-8")
            result = stamps(path, "2026-09-30T14:42:56+00:00", now="2026-11-28T04:36:07+00:00",
                            by_chain={"tron": "2026-09-30T16:14:24+00:00"})
        self.assertEqual(result["generated_at_utc"], "2026-11-27T13:09:29+00:00")
        self.assertEqual(result["refreshed_at_utc"], "2026-11-28T04:36:07+00:00")
        self.assertEqual(result["data_as_of_utc"], "2026-09-30T14:42:56+00:00")
        self.assertEqual(result["data_as_of_by_chain"], {"tron": "2026-09-30T16:14:24+00:00"})

    def test_stamps_fall_back_to_now_for_new_output(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "missing.json"
            result = stamps(path, "2026-09-30T00:00:00+00:00", now="2026-11-28T00:00:00+00:00")
        self.assertEqual(result["generated_at_utc"], "2026-11-28T00:00:00+00:00")
        self.assertIsNone(previous_generated_at(Path("/nonexistent/out.json")))

    def test_csv_max_and_min_time(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "events.csv"
            path.write_text("timestamp_ms,block_time_utc\n1790784864000,\n,2026-10-01T00:00:00Z\n",
                            encoding="utf-8")
            self.assertEqual(max_time_in_csv(path, ["timestamp_ms", "block_time_utc"]),
                             "2026-10-01T00:00:00+00:00")
        self.assertEqual(min_time("2026-10-01T00:00:00Z", "2026-09-30T00:00:00Z"),
                         "2026-09-30T00:00:00+00:00")
        self.assertIsNone(min_time(None, ""))


if __name__ == "__main__":
    unittest.main()
