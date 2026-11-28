import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_study import build, match_wallets
from dashboard import overview
import monitor_ethereum
import monitor_tron


class FakeTron:
    host = "fixture"

    def __init__(self, timestamp):
        self.timestamp = timestamp

    def request(self, path):
        if path != "/walletsolidity/getnowblock":
            raise AssertionError(path)
        return {"blockID": format(7, "016x") + "a" * 48,
                "block_header": {"raw_data": {"number": 7, "timestamp": self.timestamp}}}


def fixture_event(timestamp, tx):
    return dict(chain="tron", token="USDT", event_type="freezing", transaction_hash=tx,
                log_index=1, block_number=7, timestamp_ms=timestamp, address="0x" + "bb" * 20,
                contract="fixture")


class LiveTronTest(unittest.TestCase):
    def test_restart_recovers_empty_windows_late_events_and_failed_receipt(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "monitor.sqlite"
            api = FakeTron(109)
            available = []

            def retrieve(_, start, end, height, **_kwargs):
                self.assertEqual(height, 7)
                return {(item["transaction_hash"], item["log_index"]): item for item in available
                        if start <= item["timestamp_ms"] < end}

            with patch("monitor_tron.events_for_window", side_effect=retrieve), \
                    patch("monitor_tron.receipt_status", return_value="match") as receipt:
                def scan(db, incremental=True):
                    return monitor_tron.scan(db, api, lag_ms=0, overlap_ms=7, window_ms=20,
                                             incremental=incremental)

                with sqlite3.connect(path) as db:
                    monitor_tron.initialize(db, 100)
                    scan(db, False)
                    self.assertEqual(db.execute("SELECT next_ms FROM cursor").fetchone()[0], 110)
                    self.assertEqual(db.execute("SELECT inserted FROM windows").fetchone()[0], 0)

                available.extend([fixture_event(105, "a" * 64), fixture_event(112, "b" * 64)])
                api.timestamp = 119
                with sqlite3.connect(path) as db:
                    monitor_tron.initialize(db, 100)
                    receipt.return_value = "unverifiable"
                    with self.assertRaisesRegex(ValueError, "confirmed receipt"):
                        scan(db, False)
                    self.assertEqual(db.execute("SELECT next_ms FROM cursor").fetchone()[0], 110)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM observed").fetchone()[0], 0)
                    receipt.return_value = "match"
                    scan(db, False)
                    scan(db)
                    self.assertEqual(db.execute("SELECT next_ms FROM cursor").fetchone()[0], 120)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM observed").fetchone()[0], 2)
                    summary = monitor_tron.export(db, Path(temp), api, None, None, "2026-11-21T08:00:00Z")
                    self.assertEqual(summary["incremental_confirmation_count"], 0)

    def test_implicit_default_start_resumes_existing_checkpoint(self):
        with sqlite3.connect(":memory:") as db:
            monitor_tron.initialize(db, 100)
            self.assertEqual(monitor_tron.initialize(db, 200, strict=False), 100)
            with self.assertRaisesRegex(ValueError, "different initial timestamp"):
                monitor_tron.initialize(db, 200, strict=True)

    def test_ethereum_default_start_resumes_existing_checkpoint(self):
        with sqlite3.connect(":memory:") as db:
            self.assertEqual(monitor_ethereum.initialize(db, 10), 10)
            self.assertEqual(monitor_ethereum.initialize(db, 20, strict=False), 10)
            with self.assertRaisesRegex(ValueError, "different initial block"):
                monitor_ethereum.initialize(db, 20, strict=True)

    def test_overlap_index_regression_keeps_last_verified_checkpoint(self):
        api = FakeTron(109)
        record = fixture_event(105, "a" * 64)
        with sqlite3.connect(":memory:") as db:
            monitor_tron.initialize(db, 100)
            with patch("monitor_tron.events_for_window", return_value={("a" * 64, 1): record}), \
                    patch("monitor_tron.receipt_status", return_value="match"):
                monitor_tron.scan(db, api, lag_ms=0, overlap_ms=10, window_ms=50, incremental=False)
            api.timestamp = 118
            with patch("monitor_tron.events_for_window", return_value={}):
                with self.assertRaisesRegex(ValueError, "previously verified"):
                    monitor_tron.scan(db, api, lag_ms=0, overlap_ms=8, window_ms=50, incremental=True)
            self.assertEqual(db.execute("SELECT next_ms FROM cursor").fetchone()[0], 110)


DATA = Path(__file__).resolve().parents[1] / "data/observations/ethereum-study/ethereum-logs.json"


class StudyDeliveryTest(unittest.TestCase):
    @unittest.skipUnless(DATA.is_file(), "delivered data/ not present (see ARTIFACTS.md)")
    def test_bundled_outputs_can_be_regenerated(self):
        with TemporaryDirectory() as temp:
            history, exchanges = build(output=Path(temp))
        self.assertEqual(sum(row["logs"] for row in history), 16221)
        self.assertEqual(exchanges["ethereum"]["matched_logs"], 2)
        self.assertEqual(exchanges["ethereum"]["matched_wallets"], 1)
        self.assertEqual(exchanges["tron"]["matched_logs"], 0)
        view = overview({}, 120)
        self.assertEqual(view["interval_seconds"], 120)
        self.assertFalse(view["live"]["tron"]["worker_active"])
        self.assertEqual(len(view["study"]["cases"]), 2)

    def test_wallet_matching_rejects_same_day_and_undated_hits(self):
        addr = "0x" + "ab" * 20
        pattern = dict(chain="ethereum", address=addr, block_number=7)
        labels = {("ethereum", addr): {"label_date": "2022-11-10", "source_url": "https://example.org"}}
        evidence = {"same": {"block": 7, "time_utc": "2022-11-10T23:00:00Z", "source": "fixture"}}
        matches = match_wallets([dict(pattern, transaction_hash=tx) for tx in ("same", "missing")],
                                labels, evidence)
        self.assertEqual([row["status"] for row in matches],
                         ["disclosure_not_earlier", "timestamp_unavailable"])


if __name__ == "__main__":
    unittest.main()
