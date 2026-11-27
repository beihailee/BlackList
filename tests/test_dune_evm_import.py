import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from import_dune_evm_blacklist import import_events


HEADER = "chain,block_time,block_number,block_hash,tx_hash,log_index,topic0,topic1,contract_address"


class DuneEvmImportTests(unittest.TestCase):
    def test_import_decodes_address_and_splits_chains(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "dune.csv"
            source.write_text(
                HEADER + "\n"
                "base,2024-02-06 21:13:59.000 UTC,1.78128127e+08,0xaa,0xbb,2,"
                "0xffa4e6181777692565cf28528fc88fd1516ea86b56da075235fa575af6a4b855,"
                "0x0000000000000000000000006acdfba02d390b97ac2b2d42a63e85293bcc160e,"
                "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913\n",
                encoding="utf-8",
            )
            summary = import_events(source, root / "out", "https://dune.com/queries/1", "exec")
            self.assertEqual(summary["chains"]["base"]["events"], 1)
            rows = list(csv.DictReader((root / "out/base/events.csv").open(encoding="utf-8")))
            self.assertEqual(rows[0]["address"], "0x6acdfba02d390b97ac2b2d42a63e85293bcc160e")
            self.assertEqual(rows[0]["event_type"], "freezing")
            self.assertEqual(rows[0]["block_number"], "178128127")
            self.assertEqual(rows[0]["block_time_utc"], "2024-02-06T21:13:59Z")

    def test_unknown_contract_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "dune.csv"
            source.write_text(
                HEADER + "\n"
                "base,2024-02-06 21:13:59.000 UTC,100,0xaa,0xbb,2,"
                "0xffa4e6181777692565cf28528fc88fd1516ea86b56da075235fa575af6a4b855,"
                "0x0000000000000000000000006acdfba02d390b97ac2b2d42a63e85293bcc160e,"
                "0x0000000000000000000000000000000000000000\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                import_events(source, root / "out", "https://dune.com/queries/1", "exec")


if __name__ == "__main__":
    unittest.main()
