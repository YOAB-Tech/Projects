from __future__ import annotations

from types import SimpleNamespace
import unittest

import pandas as pd

from fool.core import Portfolio, Stock
from fool.strategy import Sizer, Strategy
from studio import analytics


def make_stock():
    dates = pd.bdate_range("2026-01-05", periods=5)
    frame = pd.DataFrame(
        {
            "Open": [10.0, 10.2, 10.4, 10.1, 10.3],
            "High": [10.4, 10.5, 10.7, 10.5, 10.8],
            "Low": [9.8, 10.0, 10.1, 9.9, 10.0],
            "Close": [10.2, 10.3, 10.5, 10.2, 10.6],
            "Volume": [1000, 1100, 1200, 900, 1300],
        },
        index=dates,
    )
    return Stock.Stock(
        index="TEST",
        name="test",
        data=frame,
        database_activation=False,
    )


class AttributionStrategy(Strategy.Strategy):
    version = "2.1"


class StrategyAttributionTests(unittest.TestCase):
    def make_portfolio(self):
        stock = make_stock()
        portfolio = Portfolio.Portfolio([stock])
        portfolio.settimespan("1y")
        portfolio.initialize()
        portfolio.setcash(100_000)
        return stock, portfolio

    def test_strategy_a_opens_and_strategy_b_closes_with_stable_ids(self):
        stock, portfolio = self.make_portfolio()
        dates = stock.data.index
        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        entry = AttributionStrategy("Momentum V2")
        entry.param = ("single", "direct")
        entry.phase = "entry"
        entry.addsizer(sizer)
        exit_strategy = AttributionStrategy("Risk Exit V1")
        exit_strategy.param = ("single", "direct")
        exit_strategy.phase = "exit"
        exit_strategy.addsizer(sizer)

        self.assertTrue(entry.order(stock, dates[0], 10.0, volume=100))
        sizer.operate(dates[0])
        sizer.orders = []
        self.assertTrue(exit_strategy.close(stock, dates[1], 11.0, volume=100))
        sizer.operate(dates[1])

        operations = portfolio.finalize_operations()
        self.assertEqual(len(operations), 2)
        buy = operations.iloc[0]
        sell = operations.iloc[1]
        self.assertEqual(buy["strategy_id"], "AttributionStrategy")
        self.assertEqual(buy["strategy_name"], "Momentum V2")
        self.assertEqual(buy["strategy_version"], "2.1")
        self.assertEqual(sell["strategy_name"], "Risk Exit V1")
        self.assertNotEqual(buy["signal_id"], sell["signal_id"])
        self.assertNotEqual(buy["order_id"], sell["order_id"])
        self.assertNotEqual(buy["execution_id"], sell["execution_id"])

        trades, _, _ = analytics.derive_trades(
            operations.to_dict("records"),
            {"commission": 0.0, "stamp": 0.0},
        )
        self.assertEqual(trades[0]["entry_strategy_name"], "Momentum V2")
        self.assertEqual(trades[0]["exit_strategy_name"], "Risk Exit V1")
        self.assertTrue(trades[0]["attribution_available"])

    def test_multiple_entry_strategies_preserve_allocated_provenance(self):
        stock, portfolio = self.make_portfolio()
        dates = stock.data.index
        portfolio.buy(
            stock,
            100,
            10.0,
            dates[0],
            attribution={
                "strategy_id": "StrategyA",
                "strategy_name": "Entry A",
                "strategy_version": "1",
                "signal_id": "sig_a",
                "order_id": "ord_a",
                "order_phase": "entry",
            },
        )
        portfolio.buy(
            stock,
            100,
            10.0,
            dates[0],
            attribution={
                "strategy_id": "StrategyB",
                "strategy_name": "Entry B",
                "strategy_version": "1",
                "signal_id": "sig_b",
                "order_id": "ord_b",
                "order_phase": "entry",
            },
        )
        portfolio.sell(
            stock,
            dates[1],
            11.0,
            100,
            attribution={
                "strategy_id": "StrategyC",
                "strategy_name": "Exit C",
                "strategy_version": "3",
                "signal_id": "sig_c",
                "order_id": "ord_c",
                "order_phase": "exit",
            },
        )
        trades, _, _ = analytics.derive_trades(
            portfolio.finalize_operations().to_dict("records"),
            {"commission": 0.0, "stamp": 0.0},
        )
        trade = trades[0]
        self.assertEqual(trade["entry_strategy_id"], "mixed")
        self.assertEqual(
            {item["strategy_id"] for item in trade["entry_attributions"]},
            {"StrategyA", "StrategyB"},
        )
        self.assertEqual(
            sum(item["quantity"] for item in trade["entry_attributions"]),
            100.0,
        )
        self.assertEqual(trade["exit_strategy_name"], "Exit C")

    def test_legacy_operations_are_marked_attribution_unavailable(self):
        trades, _, _ = analytics.derive_trades(
            [
                {
                    "name": "legacy",
                    "date": "2026-01-02",
                    "price": 10.0,
                    "volume": 100,
                    "buy": True,
                },
                {
                    "name": "legacy",
                    "date": "2026-01-05",
                    "price": 11.0,
                    "volume": 100,
                    "buy": False,
                },
            ],
            {"commission": 0.0, "stamp": 0.0},
        )
        self.assertFalse(trades[0]["attribution_available"])
        self.assertIsNone(trades[0]["entry_strategy_name"])
        self.assertIsNone(trades[0]["exit_strategy_name"])


if __name__ == "__main__":
    unittest.main()
