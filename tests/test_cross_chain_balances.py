from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_cross_chain_balances import sample_row, wallet_samples


class CrossChainBalanceTests(unittest.TestCase):
    def test_ethereum_uses_block_log_order_and_tron_unknown_order_is_skipped(self):
        for chain in ("ethereum", "tron"):
            with self.subTest(chain=chain):
                base = {"chain": chain, "token": "USDT", "address": "0x" + "a" * 40, "block_number": 2}
                rows = [
                    {**base, "transaction_hash": "ff", "log_index": 1, "event_type": "unfreezing"},
                    {**base, "transaction_hash": "aa", "log_index": 2, "event_type": "freezing"},
                ]
                self.assertEqual(wallet_samples(rows, 8)[1], 1 if chain == "ethereum" else 0)

    def test_changed_tron_read_is_excluded_and_zero_is_a_valid_balance(self):
        row = {"transaction_hash": "aa", "block_number": 1}
        excluded = sample_row("tron", "test", row, 1, 12000000, changed=True)
        self.assertIsNone(excluded["balance_raw"])
        self.assertEqual(excluded["status"], "changed_after_cutoff")
        valid = sample_row("tron", "test", row, 1, 0)
        self.assertEqual(valid["balance_raw"], "0")
        self.assertEqual(valid["status"], "included")


if __name__ == "__main__":
    unittest.main()
