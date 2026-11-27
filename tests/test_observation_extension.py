import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from backfill_tron_usdt import CONTRACT, events_for_window, tron_address
from check_exchange_wallets import run
from monitor_ethereum import SCHEMA, scan


class EthereumRpc:
    host = "fixture"

    def __init__(self, log=None):
        self.log = log

    def rpc(self, method, args):
        if method == "eth_chainId":
            return "0x1"
        if method == "eth_getLogs":
            return [self.log] if self.log else []
        return {"number": "0x2", "hash": "0xabc", "timestamp": "0x0"}


class TronApi:
    def __init__(self):
        self.pages = []

    def request(self, path):
        self.pages.append(path)
        if "RemovedBlackList" in path:
            return {"success": True, "data": [], "meta": {}}
        item = dict(block_timestamp=100, block_number=7, event_name="AddedBlackList",
                    contract_address=CONTRACT, result={"0": "0x" + "21" * 20},
                    transaction_id="a" * 64, event_index=3)
        if "fingerprint=" not in path:
            return {"success": True, "data": [item], "meta": {"fingerprint": "next"}}
        next_item = {**item, "transaction_id": "b" * 64}
        return {"success": True, "data": [item, next_item], "meta": {}}


class ObservationsTest(unittest.TestCase):
    def test_ethereum_mismatch_keeps_cursor_and_retry_commits_once(self):
        contract = "0x" + "01" * 20
        topic = "0x" + "aa" * 32
        log = dict(blockNumber="0x2", address=contract, topics=[topic],
                   data="0x" + "0" * 24 + "bb" * 20, blockHash="0xabc",
                   transactionHash="0xdef", logIndex="0x0")
        args = SimpleNamespace(to_block=2, chunk=10)
        contracts = {contract: ("USDT", {topic: "freezing"})}
        with sqlite3.connect(":memory:") as db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO settings VALUES (1,2,2)")
            with self.assertRaisesRegex(ValueError, "Providers disagree"):
                scan(db, EthereumRpc(log), EthereumRpc(), args, contracts, False)
            self.assertEqual(db.execute("SELECT next FROM settings").fetchone(), (2,))
            self.assertEqual(db.execute("SELECT primary_only FROM checks").fetchone(), (1,))
            db.commit()
            for _ in range(2):
                scan(db, EthereumRpc(log), EthereumRpc(log), args, contracts, True)
            self.assertEqual(db.execute("SELECT next FROM settings").fetchone(), (3,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events").fetchone(), (1,))

    def test_tron_pagination_keeps_fixed_window_and_deduplicates(self):
        api = TronApi()
        rows = events_for_window(api, 100, 105, 7)
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["event_type"] for row in rows.values()}, {"freezing"})
        self.assertEqual({row["timestamp_ms"] for row in rows.values()}, {100})
        self.assertIn("min_timestamp=100&max_timestamp=104&fingerprint=next", api.pages[1])
        self.assertTrue(tron_address(CONTRACT).startswith("0x"))

    def test_exchange_same_day_disclosure_is_not_historical_evidence(self):
        addr = "0x" + "12" * 20
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            labels = out / "labels.csv"
            labels.write_text("chain,exchange,address,label_date,label_date_basis,wallet_type,source_url\n"
                              f"ethereum,Example,{addr},2022-11-11,publication,wallet,https://example.com\n")
            events = out / "events.csv"
            events.write_text("chain,block_number,block_time_utc,token,event_type,address,tx_hash,log_index\n"
                              f"ethereum,1,2022-11-11T23:59:59Z,USDT,freezing,{addr},0xaa,0\n"
                              f"ethereum,2,2022-11-12T00:00:00Z,USDT,freezing,{addr},0xbb,0\n")
            run(events, labels, out)
            result = json.loads((out / "summary.json").read_text())
            self.assertEqual(result["match_status_counts"], {
                "label_not_earlier": 1, "matched_disclosed_wallet": 1,
            })


if __name__ == "__main__":
    unittest.main()
