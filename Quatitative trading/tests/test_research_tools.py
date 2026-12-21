from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import pandas as pd

from studio import research, research_store


class ResearchCalculationTests(unittest.TestCase):
    def test_configuration_diff_reports_added_removed_and_changed_paths(self):
        rows = research.configuration_diff(
            {
                "strategy": {"buy": 0.2, "removed": 1},
                "engine": {"commission": 0.0002},
            },
            {
                "strategy": {"buy": 0.3, "added": 2},
                "engine": {"commission": 0.0002},
            },
        )
        by_path = {row["path"]: row for row in rows}
        self.assertEqual(by_path["strategy.buy"]["status"], "changed")
        self.assertEqual(by_path["strategy.added"]["status"], "added")
        self.assertEqual(by_path["strategy.removed"]["status"], "removed")
        self.assertNotIn("engine.commission", by_path)

    def test_configuration_diff_normalizes_legacy_strategy_names(self):
        rows = research.configuration_diff(
            {
                "macdstrategy": {
                    "sizerparameter": {"buy_parameter": 0.3},
                    "functionparameter": {},
                }
            },
            {
                "MACDStrategy": {
                    "sizerparameter": {"buy_parameter": 0.3},
                    "functionparameter": {},
                }
            },
        )
        self.assertEqual(rows, [])

    def test_risk_metrics_are_derived_with_documented_frequency(self):
        values = pd.Series(
            [100.0, 102.0, 99.0, 101.0, 105.0, 103.0],
            index=pd.date_range("2026-01-01", periods=6, freq="B"),
        )
        benchmark = [
            {"date": date.strftime("%Y-%m-%d"), "value": value}
            for date, value in zip(
                values.index,
                [100.0, 100.5, 100.2, 101.0, 102.0, 102.5],
            )
        ]
        result = research._risk_metrics(values, benchmark, [])
        self.assertAlmostEqual(
            result["maximum_drawdown"],
            -3.0 / 102.0,
            places=8,
        )
        self.assertGreater(result["annualized_volatility"], 0)
        self.assertIn("cvar_95", result)
        self.assertEqual(
            len(result["underwater_curve"]),
            len(values),
        )

    def test_trade_analytics_tracks_streaks_and_largest_trades(self):
        trades = [
            {"trade_id": 1, "net_pnl": 10.0, "return": 0.1, "exit_date": "2026-01-05"},
            {"trade_id": 2, "net_pnl": 20.0, "return": 0.2, "exit_date": "2026-01-06"},
            {"trade_id": 3, "net_pnl": -5.0, "return": -0.05, "exit_date": "2026-02-02"},
            {"trade_id": 4, "net_pnl": -4.0, "return": -0.04, "exit_date": "2026-02-03"},
        ]
        result = research._trade_analytics(
            trades,
            pd.Series([100.0, 121.0]),
        )
        self.assertEqual(result["maximum_winning_streak"], 2)
        self.assertEqual(result["maximum_losing_streak"], 2)
        self.assertEqual(result["largest_winners"][0]["trade_id"], 2)
        self.assertEqual(result["largest_losers"][0]["trade_id"], 3)


class ResearchStoreTests(unittest.TestCase):
    def test_collections_notebook_and_lineage_round_trip(self):
        original = research_store.STORE_PATH
        with tempfile.TemporaryDirectory(prefix="research-store-") as temp:
            research_store.STORE_PATH = Path(temp) / "research.json"
            try:
                collection = research_store.save_collection(
                    {
                        "name": "Momentum",
                        "tags": ["trend"],
                        "run_keys": ["search:run_1"],
                    }
                )
                note = research_store.save_notebook(
                    {
                        "title": "Hypothesis",
                        "question": "Does lookback help?",
                        "observations": "**Draft** finding",
                        "run_keys": ["search:run_1"],
                    }
                )
                edge = research_store.save_lineage(
                    {
                        "parent": "search:run_1",
                        "child": "replay:run_2",
                        "rationale": "Cost sensitivity replay",
                    }
                )
                payload = research_store.load()
                self.assertEqual(len(payload["collections"]), 1)
                self.assertEqual(len(payload["notebook"]), 1)
                self.assertEqual(len(payload["lineage"]), 1)
                research_store.delete_item("collections", collection["id"])
                research_store.delete_item("notebook", note["id"])
                research_store.delete_item("lineage", edge["id"])
                self.assertEqual(research_store.load()["collections"], [])
            finally:
                research_store.STORE_PATH = original


if __name__ == "__main__":
    unittest.main()
