"""Tests for rolling archive compaction, watchlist screening, and address lifecycle lookup."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from merge_live_archive import build_merged, norm_tx
from recon.explorer import lookup_query


DATA = ROOT / "data/observations/ethereum-study/ethereum-logs.json"


class RollingAndExplorerTests(unittest.TestCase):
    def test_tx_normalization_unifies_ethereum_and_tron(self):
        self.assertEqual(norm_tx("ethereum", "ABCDEF1234"), "0xabcdef1234")
        self.assertEqual(norm_tx("ethereum", "0xABCDEF1234"), "0xabcdef1234")
        self.assertEqual(norm_tx("tron", "0xABCDEF1234"), "abcdef1234")

    @unittest.skipUnless(DATA.is_file(), "delivered data/ not present (see ARTIFACTS.md)")
    def test_rolling_archive_compaction_deduplicates_and_writes_sha256(self):
        with tempfile.TemporaryDirectory(prefix="rolling-test-") as td:
            out = Path(td)
            res = build_merged(archive_dir=out, write=True)
            cp = res["checkpoint"]
            self.assertGreaterEqual(cp["total_events"], 16221)
            self.assertTrue((out / "merged_events.csv").is_file())
            self.assertTrue((out / "rolling_checkpoint.json").is_file())
            self.assertEqual(len(cp["merged_csv_sha256"]), 64)
            # Re-running compaction over existing merged file must not duplicate rows
            res2 = build_merged(archive_dir=out, write=False)
            self.assertEqual(res2["checkpoint"]["total_events"], cp["total_events"])

    @unittest.skipUnless(DATA.is_file(), "delivered data/ not present (see ARTIFACTS.md)")
    def test_explorer_lookup_finds_binance_dual_freeze_wallet(self):
        res = lookup_query("0x28c6c06298d514db089934071355e5743bf21d60")
        self.assertTrue(res["matched"])
        self.assertEqual(res["chain"], "ethereum")
        self.assertEqual(res["event_count"], 2)
        self.assertEqual({e["token"] for e in res["events"]}, {"USDT", "USDC"})
        self.assertIsNotNone(res["watchlist"])
        self.assertEqual(res["watchlist"]["category"], "disclosed_exchange_wallet")


if __name__ == "__main__":
    unittest.main()
