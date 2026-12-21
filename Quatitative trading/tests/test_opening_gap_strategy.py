from __future__ import annotations

import unittest

import pandas as pd

from quant_trading import config
from fool.core import Portfolio, Stock
from fool.strategy import Sizer
from fool.utils import Helper
from quant_trading.strategies import OpeningGapStrategy


class OpeningGapStrategyTests(unittest.TestCase):
    def make_engine(self):
        dates = pd.bdate_range("2026-12-01", periods=5)
        data = pd.DataFrame(
            {
                "Open": [10.0, 10.4, 10.0, 9.6, 10.0],
                "High": [10.2, 10.6, 10.1, 9.8, 10.2],
                "Low": [9.8, 10.1, 9.8, 9.4, 9.9],
                "Close": [10.0, 10.5, 10.0, 9.5, 10.0],
                "Volume": [1000] * 5,
            },
            index=dates,
        )
        stock = Stock.Stock(
            index="TEST",
            name="test",
            data=data,
            database_activation=False,
        )
        portfolio = Portfolio.Portfolio([stock])
        portfolio.settimespan("1y")
        portfolio.initialize()
        portfolio.setcash(100_000)
        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        strategy = Helper.build_strategy(OpeningGapStrategy)
        strategy.functionparameter["gauge"] = 0.03
        strategy.addsizer(sizer)
        return dates, stock, sizer, strategy

    def test_percentage_gap_up_enters_and_gap_down_partially_exits(self):
        dates, stock, sizer, strategy = self.make_engine()

        # 10.4 >= 10.0 * 1.03: percentage gap-up entry while flat.
        strategy.applystrategy(strategy.functionparameter, [stock], dates[1])
        sizer.operate(dates[1])
        bought = stock.getheldvolume()
        self.assertEqual(bought, 900)
        sizer.orders = []

        # 9.6 <= 10.0 * 0.97: gap-down exit of 80%, rounded to 700 shares.
        strategy.applystrategy(strategy.functionparameter, [stock], dates[3])
        sizer.operate(dates[3])
        self.assertEqual(stock.getheldvolume(), bought - 700)

    def test_gap_up_can_add_to_existing_position(self):
        dates, stock, sizer, strategy = self.make_engine()
        strategy.applystrategy(strategy.functionparameter, [stock], dates[1])
        sizer.operate(dates[1])
        first_volume = stock.getheldvolume()
        self.assertGreater(first_volume, 0)
        sizer.orders = []

        updated = stock.data.copy()
        updated.loc[dates[2], ["Open", "High", "Low", "Close"]] = [
            10.9, 11.1, 10.8, 10.9
        ]
        stock.adddata(updated)
        strategy.applystrategy(strategy.functionparameter, [stock], dates[2])
        sizer.operate(dates[2])

        self.assertGreater(stock.getheldvolume(), first_volume)

    def test_registered_in_factor_search(self):
        self.assertIn(OpeningGapStrategy, config.FACTOR_STRATEGIES)
        self.assertIn(OpeningGapStrategy, config.ALL_STRATEGIES)
        self.assertIn(OpeningGapStrategy, config.SEARCH_RANGES)
        self.assertEqual(OpeningGapStrategy.priority, 10)


if __name__ == "__main__":
    unittest.main()
