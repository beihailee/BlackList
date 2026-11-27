import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from collect_tracker_snapshots import save_snapshot, summarise


FIXTURE = {
    "data": [
        {"chain_id": 1, "event_type": "freeze"},
        {"chain_id": 1, "event_type": "unfreeze"},
        {"chain_id": 8453, "event_type": "freeze"},
        {"chain_id": 42161, "event_type": "freeze"},
    ]
}


class TrackerSnapshotTests(unittest.TestCase):
    def test_summarise_counts(self):
        summary = summarise("blocksec_usdc", FIXTURE)
        self.assertEqual(summary["rows"], 4)
        self.assertEqual(summary["by_chain_id"], {"1": 2, "8453": 1, "42161": 1})
        self.assertEqual(summary["by_event_type"], {"freeze": 3, "unfreeze": 1})

    def test_snapshot_writes_raw_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            entry = save_snapshot(
                "blocksec_usdc", FIXTURE, output,
                "https://blocksec.ai/usdc-freeze/api/v1/events?limit=100&stablecoin=usdc",
            )
            raw = output / entry["raw_file"]
            self.assertTrue(raw.is_file())
            self.assertEqual(len(entry["raw_sha256"]), 64)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["snapshots"]), 1)

            save_snapshot(
                "blocksec_usdc", FIXTURE, output,
                "https://blocksec.ai/usdc-freeze/api/v1/events?limit=100&stablecoin=usdc",
            )
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["snapshots"]), 2)


if __name__ == "__main__":
    unittest.main()
