from __future__ import annotations

from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from quant_trading import analyze
from quant_trading import plots


class AnalyzeGaugeTests(unittest.TestCase):
    def make_equity(self):
        dates = pd.date_range("2025-01-01", periods=4, freq="D")
        return pd.DataFrame(
            {
                "cash": [100.0, 100.0, 100.0, 100.0],
                "position_value": [0.0, 20.0, 0.0, 0.0],
                "portfolio_value": [100.0, 120.0, 90.0, 95.0],
                "profit": [0.0, 20.0, -10.0, -5.0],
                "returnrate": [0.0, 0.2, -0.1, -0.05],
            },
            index=dates,
        )

    def test_drawdown_and_profit_gauges(self):
        equity = self.make_equity()
        dd = analyze.drawdown_series(equity)
        self.assertAlmostEqual(float(dd.min()), -0.25)
        result = analyze.max_drawdown(equity)
        self.assertAlmostEqual(result["value"], -0.25)
        self.assertAlmostEqual(result["amount"], -30.0)
        self.assertEqual(result["date"], equity.index[2])
        self.assertEqual(result["peak_date"], equity.index[1])
        self.assertEqual(analyze.max_profit(equity)["value"], 20.0)

    def test_evaluate_engine_uses_analyze_metrics_and_custom_score(self):
        equity = self.make_equity()
        operations = pd.DataFrame(
            {
                "name": ["a", "a"],
                "date": pd.to_datetime(["2025-01-02", "2025-01-03"]),
                "price": [10.0, 11.0],
                "volume": [100, 100],
                "buy": [True, False],
                "totalprice": [1000.0, -1100.0],
            }
        )
        engine = SimpleNamespace(
            portfolio=SimpleNamespace(
                initialcash=100.0,
                equity_curve=equity,
                operations=operations,
                indexstock=[],
                commissioncost=2.5,
            )
        )
        metrics = analyze.evaluate_engine(engine)
        # Optional gauges are lazy until requested.
        self.assertNotIn("sharpe", metrics)
        self.assertNotIn("benchmark_return", metrics)
        self.assertAlmostEqual(metrics["total_return"], -0.05)
        self.assertAlmostEqual(metrics["max_drawdown"], -0.25)
        self.assertAlmostEqual(metrics["max_drawdown_amount"], -30.0)
        self.assertAlmostEqual(metrics["score"], -0.2)
        self.assertEqual(metrics["operations"], 2)
        self.assertEqual(metrics["buys"], 1)
        self.assertEqual(metrics["sells"], 1)
        self.assertAlmostEqual(metrics["turnover"], 2100.0 / 100.0)
        self.assertAlmostEqual(
            metrics["average_exposure"],
            (0.0 + 20.0 / 120.0 + 0.0 + 0.0) / 4.0,
        )
        self.assertIsNone(metrics["benchmark_return"])
        self.assertIn("benchmark_warning", metrics)

        custom = analyze.evaluate_engine(
            engine, score_function=lambda values: values["sharpe"]
        )
        self.assertAlmostEqual(custom["score"], custom["sharpe"])
        self.assertNotIn("benchmark_return", custom)

        full = analyze.evaluate_engine(engine, include_all=True)
        self.assertIn("sharpe", full)
        self.assertIn("benchmark_return", full)
        self.assertIn("win_day_rate", full)
        self.assertIn("monthly_return", full)
        self.assertAlmostEqual(full["monthly_return"], 95.0 / 100.0 - 1)

    def test_weighted_related_index_comparison(self):
        dates = pd.bdate_range("2024-01-02", periods=260)
        equity = pd.DataFrame(
            {"portfolio_value": np.linspace(100.0, 130.0, len(dates))},
            index=dates,
        )
        index_a = SimpleNamespace(
            name="a",
            data=pd.DataFrame(
                {"Close": np.linspace(100.0, 110.0, len(dates))},
                index=dates,
            ),
        )
        index_b = SimpleNamespace(
            name="b",
            data=pd.DataFrame(
                {"Close": np.linspace(100.0, 120.0, len(dates))},
                index=dates,
            ),
        )
        comparison = analyze.monthly_performance_comparison_index_related(
            equity,
            [index_a, index_b],
            {"a": 1.0, "b": 3.0},
        )
        self.assertEqual(
            list(comparison.columns),
            ["index_return", "port_return", "excess_return"],
        )
        # Legacy method forms a weighted sum of each index's period return.
        expected_index = 0.25 * 0.10 + 0.75 * 0.20
        self.assertAlmostEqual(float(comparison["index_return"].iloc[0]), expected_index)
        self.assertAlmostEqual(
            float(comparison["port_return"].iloc[0]), 0.30, places=6
        )

    def test_monthly_and_operation_reports(self):
        dates = pd.date_range("2025-01-01", periods=70, freq="D")
        values = np.linspace(100.0, 170.0, len(dates))
        equity = pd.DataFrame(
            {
                "portfolio_value": values,
                "profit": values - 100.0,
            },
            index=dates,
        )
        operations = pd.DataFrame(
            {
                "name": ["a", "a"],
                "date": [dates[2], dates[35]],
                "price": [10.0, 11.0],
                "volume": [100, 100],
                "buy": [True, False],
                "totalprice": [1000.0, -1100.0],
            }
        )
        monthly = analyze.monthly_profit(equity, operations, 100.0)
        self.assertIn("monthly_profit", monthly.columns)
        self.assertIn("operations", monthly.columns)
        self.assertEqual(int(monthly["operations"].sum()), 2)
        summary = analyze.summarize_operations(operations)
        self.assertEqual(len(summary), 1)
        self.assertEqual(summary.iloc[0]["stocks"], "a")

    def test_visualization_and_printing_are_owned_by_plots(self):
        for name in (
            "plot_best_strategy",
            "plot_result_equity_curves",
            "print_strategy_statistics",
            "print_performance_metrics",
            "print_profit",
            "SearchProgressPrinter",
        ):
            self.assertTrue(hasattr(plots, name), name)
        for name in (
            "plot_best_strategy",
            "print_strategy_statistics",
            "print_profit",
            "SearchProgressPrinter",
        ):
            self.assertFalse(hasattr(analyze, name), name)


if __name__ == "__main__":
    unittest.main()
