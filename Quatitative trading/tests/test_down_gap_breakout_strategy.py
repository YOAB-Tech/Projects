from __future__ import annotations

import unittest

import pandas as pd

from quant_trading import config
from quant_trading import execute
from quant_trading import kline_patterns as patterns
from fool.core import Portfolio, Stock
from fool.strategy import Sizer
from fool.utils import Helper
from quant_trading.strategies import DownGapBreakoutStrategy


class DownGapBreakoutPatternTests(unittest.TestCase):
    def make_data(self):
        dates = pd.bdate_range("2026-12-01", periods=5)
        return pd.DataFrame(
            {
                "Open": [10.2, 9.0, 9.0, 10.2, 10.1],
                "High": [10.4, 9.4, 9.1, 10.5, 10.3],
                "Low": [9.9, 8.8, 8.8, 10.1, 9.8],
                "Close": [10.0, 9.2, 8.9, 10.3, 10.0],
                "Volume": [1000] * 5,
            },
            index=dates,
        )

    def test_make_gap_info_records_lower_and_upper_gap_edges(self):
        self.assertEqual(
            patterns.make_gap_info(self.make_data(), start_dateindex=1),
            [(1, 9.0, 10.0), (2, 9.0, 9.2), (4, 10.1, 10.3)],
        )

    def test_gap_buying_requires_full_gap_break_with_gauge(self):
        gaps = [(2, 90.0, 100.0)]
        threshold = 100.0 * 1.015
        self.assertTrue(
            patterns.gap_buying_signal_at(
                gaps, 89.0, threshold, 0.015, dateindex=5, effective_span=5
            )
        )
        self.assertFalse(
            patterns.gap_buying_signal_at(
                gaps, 89.0, 101.4, 0.015, dateindex=5, effective_span=5
            )
        )
        self.assertFalse(
            patterns.gap_buying_signal_at(
                gaps, 90.5, 102.0, 0.015, dateindex=5, effective_span=5
            )
        )
        self.assertFalse(
            patterns.gap_buying_signal_at(
                gaps, 89.0, 102.0, 0.015, dateindex=5, effective_span=2
            )
        )
        self.assertFalse(
            patterns.gap_buying_signal_at(
                [(5, 90.0, 100.0)],
                89.0,
                102.0,
                0.015,
                dateindex=5,
                effective_span=5,
            )
        )


class DownGapBreakoutStrategyTests(unittest.TestCase):
    def test_registered_with_search_grid(self):
        self.assertIn(DownGapBreakoutStrategy, config.FACTOR_STRATEGIES)
        self.assertIn(DownGapBreakoutStrategy, config.ALL_STRATEGIES)
        self.assertIn(DownGapBreakoutStrategy, config.SEARCH_RANGES)
        self.assertEqual(DownGapBreakoutStrategy.priority, 11)
        expected = 1
        for group in config.SEARCH_RANGES[DownGapBreakoutStrategy].values():
            for choices in group.values():
                expected *= len(choices)
        self.assertEqual(execute._strategy_grid_size(DownGapBreakoutStrategy), expected)

    def test_down_gap_breakout_signal_places_entry_and_caches_gaps(self):
        data = DownGapBreakoutPatternTests().make_data()
        dates = data.index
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
        strategy = Helper.build_strategy(DownGapBreakoutStrategy)
        strategy.addsizer(sizer)

        strategy.applystrategy(strategy.functionparameter, [stock], dates[3])
        sizer.operate(dates[3])

        self.assertGreater(stock.getheldvolume(), 0)
        self.assertEqual(len(strategy._gap_info), 1)


if __name__ == "__main__":
    unittest.main()
