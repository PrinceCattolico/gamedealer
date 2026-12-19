from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from deal_scout.cli import main as cli_main
from deal_scout.db import (
    add_watchlist_item,
    get_game_price_history,
    ingest_deals,
    query_deals,
    run_named_query,
    seed_demo_data,
)


class TestDealScout(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_deals.db"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_seed_and_window_analytics(self) -> None:
        inserted = seed_demo_data(self.db_path)
        self.assertGreaterEqual(inserted, 10)

        hades_deals = query_deals(search="Hades", store_name="Steam", db_path=self.db_path)
        self.assertEqual(len(hades_deals), 1)
        hades = hades_deals[0]
        self.assertEqual(hades["sale_price"], 8.74)
        self.assertEqual(hades["is_all_time_low"], 1)
        self.assertLess(hades["price_delta"], 0.0)

        hk_steam = query_deals(search="Hollow Knight", store_name="Steam", db_path=self.db_path)[0]
        self.assertEqual(hk_steam["is_all_time_low"], 0)
        self.assertGreater(hk_steam["price_delta"], 0.0)

    def test_watchlist_target_alerts(self) -> None:
        seed_demo_data(self.db_path)
        add_watchlist_item("Celeste", target_price=5.00, notes="Indie classic", db_path=self.db_path)
        matches = run_named_query("watchlist_matches", self.db_path)
        by_query = {m["game_title_query"]: m for m in matches}
        self.assertEqual(by_query["Hades"]["target_hit"], 1)
        self.assertEqual(by_query["Celeste"]["target_hit"], 1)
        self.assertEqual(by_query["Cyberpunk 2077"]["target_hit"], 0)

    def test_ingest_new_snapshot_and_history(self) -> None:
        seed_demo_data(self.db_path)
        ingest_deals(
            [
                {
                    "game_id": "247545",
                    "title": "Cyberpunk 2077",
                    "store_id": "3",
                    "deal_id": "new-cp-deal",
                    "sale_price": 19.99,
                    "normal_price": 59.99,
                    "savings_pct": 66.7,
                    "deal_rating": 9.5,
                }
            ],
            db_path=self.db_path,
        )
        game, snapshots = get_game_price_history("247545", self.db_path)
        self.assertIsNotNone(game)
        self.assertEqual(len(snapshots), 3)
        self.assertEqual(snapshots[-1]["sale_price"], 19.99)

        matches = {m["game_title_query"]: m for m in run_named_query("watchlist_matches", self.db_path)}
        self.assertEqual(matches["Cyberpunk 2077"]["target_hit"], 1)

    def test_cli_export_csv(self) -> None:
        seed_demo_data(self.db_path)
        out_csv = Path(self.tmp.name) / "deals.csv"
        rc = cli_main(["--db", str(self.db_path), "export", "--out", str(out_csv)])
        self.assertEqual(rc, 0)
        self.assertIn("Hades", out_csv.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
