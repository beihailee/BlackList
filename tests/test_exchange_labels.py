import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from import_exchange_labels import import_labels


FIELDS = "chain,address,entity,label_date,label_date_basis,wallet_type,source_name,source_url,snapshot_sha256"


def write_csv(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def defaults(source="fixture", url="https://example.org/source", digest="a" * 64):
    return {"source_name": source, "source_url": url, "snapshot_sha256": digest, "basis": ""}


class ExchangeLabelTests(unittest.TestCase):
    def test_canonical_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write_csv(
                root / "labels.csv",
                FIELDS + "\n"
                + "ethereum,0xABCdef0000000000000000000000000000000001,Binance,2024-01-01,added_date,deposit,fixture,https://example.org/source,"
                + "a" * 64 + "\n",
            )
            out = root / "exchange_labels.csv"
            summary = import_labels([source], out, defaults())
            self.assertEqual(summary["labels"], 1)
            self.assertEqual(summary["dated_labels"], 1)
            rows = list(csv.DictReader(out.open(encoding="utf-8")))
            self.assertEqual(rows[0]["address"], "0xabcdef0000000000000000000000000000000001")
            self.assertEqual(rows[0]["label_date"], "2024-01-01")

    def test_dune_style_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write_csv(
                root / "dune.csv",
                "blockchain,address,cex_name,added_date,wallet_type\n"
                "base,0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913,Binance,2024-02-03,deposit\n",
            )
            out = root / "exchange_labels.csv"
            summary = import_labels([source], out, defaults("dune_cex", "https://dune.com/source"))
            self.assertEqual(summary["by_chain"], {"base": 1})
            row = list(csv.DictReader(out.open(encoding="utf-8")))[0]
            self.assertEqual(row["label_date_basis"], "added_date")
            self.assertEqual(row["entity"], "Binance")

    def test_undated_label_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write_csv(
                root / "labels.csv",
                FIELDS + "\n"
                + "ethereum,0xabcdef0000000000000000000000000000000001,Binance,,,deposit,fixture,https://example.org/source,"
                + "a" * 64 + "\n",
            )
            summary = import_labels([source], root / "out.csv", defaults())
            self.assertEqual(summary["undated_labels"], 1)

    def test_basis_without_date_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write_csv(
                root / "labels.csv",
                FIELDS + "\n"
                + "ethereum,0xabcdef0000000000000000000000000000000001,Binance,,added_date,deposit,fixture,https://example.org/source,"
                + "a" * 64 + "\n",
            )
            with self.assertRaises(ValueError):
                import_labels([source], root / "out.csv", defaults())

    def test_invalid_address_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write_csv(
                root / "labels.csv",
                FIELDS + "\n"
                + "ethereum,not-an-address,Binance,2024-01-01,added_date,deposit,fixture,https://example.org/source,"
                + "a" * 64 + "\n",
            )
            with self.assertRaises(ValueError):
                import_labels([source], root / "out.csv", defaults())

    def test_duplicate_rows_are_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = (
                "ethereum,0xabcdef0000000000000000000000000000000001,Binance,2024-01-01,added_date,"
                "deposit,fixture,https://example.org/source," + "a" * 64 + "\n"
            )
            source = write_csv(root / "labels.csv", FIELDS + "\n" + row + row)
            summary = import_labels([source], root / "out.csv", defaults())
            self.assertEqual(summary["labels"], 1)


if __name__ == "__main__":
    unittest.main()
