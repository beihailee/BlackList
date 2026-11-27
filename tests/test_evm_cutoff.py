import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from collect_evm_cutoff_balances import state_at_cutoff


class EvmCutoffStateTests(unittest.TestCase):
    def test_last_transition_wins(self):
        events = [
            {"block_number": "10", "log_index": "1", "event_type": "freezing", "address": "0xAA"},
            {"block_number": "11", "log_index": "2", "event_type": "unfreezing", "address": "0xAA"},
            {"block_number": "12", "log_index": "3", "event_type": "freezing", "address": "0xAA"},
            {"block_number": "9", "log_index": "0", "event_type": "freezing", "address": "0xBB"},
        ]
        state = state_at_cutoff(events)
        self.assertEqual(state["0xaa"], "freezing")
        self.assertEqual(state["0xbb"], "freezing")


if __name__ == "__main__":
    unittest.main()
