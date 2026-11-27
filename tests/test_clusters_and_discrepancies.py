import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import analyze_clusters_and_discrepancies as audit_mod


CORE_EVENTS = ROOT / "data/recon/core_64c8c7f9452291663926113a2b1ecc20/events.csv"


@unittest.skipUnless(CORE_EVENTS.is_file(), "delivered core data not present (see ARTIFACTS.md)")
class ClusterJudicialAndTrackerAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.audit = audit_mod.compute_audit()

    def test_batch_clustering_shares_and_totals_reconcile(self) -> None:
        bc = self.audit["batch_clustering"]
        self.assertEqual(bc["eth_usdt_freeze_starts_6_4y"]["n_events"], 3174)
        self.assertEqual(bc["eth_usdc_freeze_starts_6_4y"]["n_events"], 903)
        self.assertEqual(bc["tron_usdt_additions_33m_aligned"]["n_events"], 8064)
        self.assertGreater(bc["eth_usdt_freeze_starts_6_4y"]["same_day"]["multi_addr_ge2_pct"], 90.0)
        self.assertGreater(bc["eth_usdc_freeze_starts_6_4y"]["same_day"]["multi_addr_ge2_pct"], 90.0)
        self.assertGreater(bc["tron_usdt_additions_33m_aligned"]["same_day"]["multi_addr_ge2_pct"], 98.0)
        self.assertEqual(bc["eth_usdc_unfreezes_6_4y"]["top_5_utc_days"][0], {"utc_date": "2025-03-22", "count": 90})

    def test_dual_blacklist_329_timing_and_tornado_cash_overlap(self) -> None:
        dual = self.audit["cross_issuer_dual_blacklist"]
        self.assertEqual(dual["dual_address_count"], 329)
        self.assertEqual(dual["circle_first_count"], 288)
        self.assertEqual(dual["tether_first_count"], 41)
        self.assertEqual(dual["within_24h_count"], 79)

        tc = self.audit["judicial_and_public_linkage"]["van_loon_tornado_cash_delisting"]
        self.assertEqual(tc["usdc_unfrozen_2025_03_22"], 90)
        self.assertEqual(tc["usdt_unfrozen_2025_03_24"], 95)
        self.assertEqual(tc["exact_dual_issuer_overlap"], 90)
        self.assertEqual(tc["known_tornado_anchors_in_overlap"], tc["known_tornado_anchors_total"])

    def test_doj_225m_freeze_burn_unfreeze_lifecycle(self) -> None:
        doj = self.audit["judicial_and_public_linkage"]["doj_ddc_225m_civil_forfeiture"]
        self.assertEqual(doj["frozen_address_count"], 37)
        self.assertEqual(doj["burned_address_count"], 7)
        self.assertEqual(doj["unfrozen_address_count"], 30)
        self.assertEqual(doj["burned_address_count"] + doj["unfrozen_address_count"], 37)
        self.assertAlmostEqual(doj["burned_usd_millions"], 225.36, places=2)

    def test_tracker_discrepancy_reconciles_with_aligned_summary(self) -> None:
        td = self.audit["tracker_discrepancies"]
        naive = td["naive_raw_log_tracker_errors"]
        ext = td["aligned_33m_external_trackers"]
        self.assertEqual(naive["r9_duplicate_non_transitions_total"], 61)
        self.assertEqual(naive["burned_still_frozen_usdt_omitted_count"], 1174)
        self.assertEqual(naive["static_post_delisting_sdn_missed_tornado_addresses"], 90)
        self.assertEqual(ext["eth_usdt_lawyer_observations"], 1702)
        self.assertEqual(ext["eth_usdt_lawyer_balance_differ"], 666)
        self.assertEqual(ext["tron_tronscan_observations"], 7129)
        self.assertEqual(ext["tron_usdt_lawyer_observations"], 7477)
        self.assertEqual(ext["tron_overlap_differ"], 1074)
        self.assertTrue(audit_mod.OUT_JSON.is_file())
        saved = json.loads(audit_mod.OUT_JSON.read_text(encoding="utf-8"))
        self.assertEqual(saved, self.audit)


if __name__ == "__main__":
    unittest.main()
