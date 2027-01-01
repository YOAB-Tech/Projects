from __future__ import annotations

import unittest

import pandas as pd

from quant_trading import config
from quant_trading import execute
from quant_trading import kline_patterns as patterns
from fool.core import Portfolio, Stock
from fool.strategy import Sizer
from fool.utils import Helper
from quant_trading.strategies import CrossStarStrategy, SwingLevelBreakoutStrategy


class KLinePatternTests(unittest.TestCase):
    def test_trend_preserves_bar_spacing_and_requires_two_valid_prices(self):
        data = pd.DataFrame({"Open": [100, None, 104], "Close": [100, None, 104]})
        self.assertFalse(patterns.is_trend(0, 1, data, 1, 0.01))
        self.assertFalse(patterns.is_trend(0, 2, data, 1, 0.03))
        self.assertTrue(patterns.is_trend(0, 2, data, 1, 0.01))

    def test_cross_star_requires_both_wicks_relative_to_open(self):
        for price in (5, 10, 100):
            with self.subTest(price=price):
                self.assertTrue(patterns.is_crossstar(price, price, price * 1.01, price * 0.99))
                self.assertFalse(patterns.is_crossstar(price, price, price * 1.009, price * 0.99))
                self.assertFalse(patterns.is_crossstar(price, price, price * 1.01, price * 0.991))
        self.assertFalse(patterns.is_crossstar(100, 100.5, 103, 97))
        self.assertTrue(patterns.is_crossstar(100, 100.2, 101, 99, min_wick_pct=0.005))

    def test_candle_measurements(self):
        self.assertAlmostEqual(patterns.body_size(10, 12), 2.0)
        self.assertAlmostEqual(patterns.candle_range(15, 9), 6.0)
        self.assertAlmostEqual(patterns.upper_wick(10, 15, 12), 3.0)
        self.assertAlmostEqual(patterns.lower_wick(10, 9, 12), 1.0)
        self.assertAlmostEqual(patterns.body_ratio(10, 15, 9, 12), 2 / 6)
        self.assertAlmostEqual(patterns.close_location(15, 9, 12), 0.5)

    def test_pivot_high_and_low_confirmation(self):
        highs = [105, 110, 112, 111, 114, 116]
        lows = [100, 95, 90, 94, 87.5, 86]
        self.assertEqual(
            patterns.find_pivot_highs(highs, 0, 5, pivot_width=1),
            [2],
        )
        self.assertEqual(
            patterns.find_pivot_lows(lows, 0, 5, pivot_width=1),
            [2],
        )

    def test_breakout_uses_only_current_open_and_completed_history(self):
        opens = [100, 101, 103, 109, 110, 116]
        highs = [105, 110, 112, 111, 114, 116]
        lows = [99, 100, 102, 107, 108, 115]
        closes = [101, 106, 111, 110, 113.5, 116]
        signal = patterns.detect_swing_level_signals(
            opens, highs, lows, closes,
            current_index=5,
            effective_span=5,
            breakout_gauge=0.03,
            pivot_width=1,
        )
        self.assertTrue(signal.is_breakout)
        self.assertEqual(signal.level_index, 2)
        self.assertAlmostEqual(signal.level, 112.0)
        self.assertAlmostEqual(signal.threshold, 112.0 * 1.03)
        self.assertAlmostEqual(signal.open_price, 116.0)

        # Future/current intraday extremes must not change the decision.
        changed = patterns.detect_swing_level_signals(
            opens,
            highs[:-1] + [999.0],
            lows[:-1] + [0.0],
            closes[:-1] + [1.0],
            current_index=5,
            effective_span=5,
            breakout_gauge=0.03,
            pivot_width=1,
        )
        self.assertEqual(changed, signal)

    def test_support_breakdown_signal(self):
        opens = [100, 96, 92, 95, 89, 86]
        highs = [101, 98, 94, 96, 90, 87]
        lows = [100, 95, 90, 94, 87.5, 86]
        closes = [100.5, 96.5, 92.5, 95.5, 87.6, 86.2]
        signal = patterns.detect_swing_level_signals(
            opens, highs, lows, closes,
            current_index=5,
            effective_span=5,
            breakout_gauge=0.03,
            pivot_width=1,
        )
        self.assertTrue(signal.is_breakdown)
        self.assertEqual(signal.level_index, 2)
        self.assertAlmostEqual(signal.level, 90.0)
        self.assertAlmostEqual(signal.threshold, 90.0 * 0.97)

    def test_precomputed_series_matches_per_day_detector(self):
        opens = [100, 96, 92, 95, 89, 86, 91, 96]
        highs = [101, 98, 94, 96, 90, 87, 93, 99]
        lows = [100, 95, 90, 94, 87.5, 86, 90, 94]
        closes = [100.5, 96.5, 92.5, 95.5, 87.6, 86.2, 92.5, 98]
        series = patterns.precompute_swing_level_signals(
            opens, highs, lows, closes,
            effective_span=5,
            breakout_gauge=0.03,
            pivot_width=1,
        )
        for index in range(len(opens)):
            expected = patterns.detect_swing_level_signals(
                opens, highs, lows, closes,
                current_index=index,
                effective_span=5,
                breakout_gauge=0.03,
                pivot_width=1,
            )
            self.assertEqual(series.signal_at(index), expected)


class CrossStarStrategyTests(unittest.TestCase):
    def test_search_includes_cross_star_and_its_defaults(self):
        self.assertIn(CrossStarStrategy, config.FACTOR_STRATEGIES)
        self.assertIn(CrossStarStrategy, config.ALL_STRATEGIES)
        for other in config.ALL_STRATEGIES:
            if other is not CrossStarStrategy:
                self.assertNotEqual(CrossStarStrategy.priority, other.priority)
        ranges = config.SEARCH_RANGES[CrossStarStrategy]
        for group in ("sizerparameter", "functionparameter"):
            for name, default in getattr(CrossStarStrategy, group).items():
                self.assertIn(default, ranges[group][name])

    def test_reversals_trade_at_next_open_after_full_history(self):
        for direction, weight in [(-1, 0.2), (1, -0.5)]:
            with self.subTest(direction=direction):
                trend = [100 + direction * 2 * i for i in range(16)]
                prior = trend[-1]
                star = prior + direction * 4
                dates = pd.bdate_range("2026-01-01", periods=19)
                data = pd.DataFrame({
                    "Open": trend + [star, prior, prior - direction * 8],
                    "Close": trend + [star, prior - direction * 6, prior],
                }, index=dates)
                # The star clears the prior close but overlaps the prior wick.
                data["High"] = data.max(axis=1) + 2
                data["Low"] = data[["Open", "Close"]].min(axis=1) - 2
                data.loc[dates[15], ["High", "Low"]] = [prior + 3, prior - 3]
                stock = Stock.Stock("TEST", "test", data=data, database_activation=False)
                strategy = Helper.build_strategy(CrossStarStrategy)
                sizer = Sizer.Sizer()
                strategy.addsizer(sizer)
                for date in dates[:-1]:
                    strategy.applystrategy(strategy.functionparameter, [stock], date)
                self.assertEqual(sizer.orders, [])
                strategy.applystrategy(strategy.functionparameter, [stock], dates[-1])
                self.assertEqual(len(sizer.orders), 1)
                self.assertEqual(sizer.orders[0][1:5], (dates[-1], weight, "signal", prior - direction * 8))


class SwingLevelBreakoutStrategyTests(unittest.TestCase):
    def test_registered_with_search_grid(self):
        self.assertIn(SwingLevelBreakoutStrategy, config.FACTOR_STRATEGIES)
        self.assertIn(SwingLevelBreakoutStrategy, config.ALL_STRATEGIES)
        self.assertIn(SwingLevelBreakoutStrategy, config.SEARCH_RANGES)
        expected = 1
        for group in config.SEARCH_RANGES[SwingLevelBreakoutStrategy].values():
            for choices in group.values():
                expected *= len(choices)
        self.assertEqual(execute._strategy_grid_size(SwingLevelBreakoutStrategy), expected)

    def test_breakout_queues_and_executes_entry(self):
        dates = pd.bdate_range("2026-12-01", periods=8)
        opens = [100, 101, 103, 109, 110, 118, 118.5, 118]
        highs = [105, 110, 114, 112, 114, 118.5, 119, 119]
        lows = [99, 100, 102, 107, 108, 117, 117.5, 117]
        closes = [101, 106, 111, 110, 113.5, 118, 118.2, 118]
        data = pd.DataFrame(
            {
                "Open": opens,
                "High": highs,
                "Low": lows,
                "Close": closes,
                "Volume": [1000] * len(dates),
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
        strategy = Helper.build_strategy(SwingLevelBreakoutStrategy)
        strategy.functionparameter["pivot_width"] = 2
        strategy.addsizer(sizer)
        strategy.applystrategy(strategy.functionparameter, [stock], dates[5])
        sizer.operate(dates[5])
        self.assertGreater(stock.getheldvolume(), 0)
        self.assertEqual(len(strategy._signal_cache), 1)


if __name__ == "__main__":
    unittest.main()
