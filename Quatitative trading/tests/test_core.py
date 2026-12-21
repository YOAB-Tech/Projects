from __future__ import annotations

import unittest
from types import SimpleNamespace

import pandas as pd

from quant_trading.instance import TakeProfitStrategy
from quant_trading.strategies import TwoBarContinuationStrategy
from fool.analysis import Analyzer
from fool.core import Portfolio, Stock
from fool.strategy import Sizer
from fool.utils import Helper


def make_stock() -> Stock.Stock:
    dates = pd.bdate_range("2026-01-05", periods=5)
    data = pd.DataFrame(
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
        data=data,
        database_activation=False,
    )


class CoreTests(unittest.TestCase):
    def make_portfolio(self):
        stock = make_stock()
        portfolio = Portfolio.Portfolio([stock])
        portfolio.settimespan("1y")
        portfolio.initialize()
        portfolio.setcash(100_000)
        return stock, portfolio

    def test_t_plus_one_blocks_same_day_exit(self):
        stock, portfolio = self.make_portfolio()
        first_date = stock.data.index[0]

        self.assertTrue(
            portfolio.buy(stock, 100, 10.0, first_date)
        )
        portfolio.set_settlement_mode("t+1")

        self.assertFalse(
            portfolio.can_close_position(stock, first_date)
        )
        self.assertTrue(
            portfolio.can_close_position(stock, stock.data.index[1])
        )
        self.assertFalse(
            portfolio.sell(stock, first_date, 10.0, 100)
        )

    def test_t_plus_one_only_blocks_the_buy_made_today(self):
        stock, portfolio = self.make_portfolio()
        first_date = stock.data.index[0]
        second_date = stock.data.index[1]

        self.assertTrue(
            portfolio.buy(stock, 100, 10.0, first_date)
        )
        self.assertTrue(
            portfolio.buy(stock, 100, 10.2, second_date)
        )
        portfolio.set_settlement_mode("t+1")

        self.assertEqual(
            portfolio.get_sellable_volume(stock, second_date),
            100,
        )
        self.assertFalse(
            portfolio.sell(stock, second_date, 10.3, 200)
        )
        self.assertEqual(stock.getheldvolume(), 200)
        self.assertTrue(
            portfolio.sell(stock, second_date, 10.3, 100)
        )
        self.assertEqual(stock.getheldvolume(), 100)
        self.assertFalse(
            portfolio.can_close_position(stock, second_date)
        )
        self.assertTrue(
            portfolio.can_close_position(stock, stock.data.index[2])
        )

    def test_t_plus_zero_allows_same_day_exit(self):
        stock, portfolio = self.make_portfolio()
        first_date = stock.data.index[0]

        self.assertTrue(
            portfolio.buy(stock, 100, 10.0, first_date)
        )
        portfolio.set_settlement_mode("t+0")

        self.assertTrue(
            portfolio.can_close_position(stock, first_date)
        )

    def test_sizer_sizes_weight_from_portfolio_value(self):
        stock, portfolio = self.make_portfolio()
        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        date = stock.data.index[0]

        sizer.addweight(stock, 0.2, date, 10.0, "open", "entry", 0)
        sizer.addweight(stock, 0.3, date, 10.0, "open", "entry", 0)
        sizer.operate(date)
        portfolio.finalize_operations()

        self.assertEqual(len(portfolio.operations), 2)
        self.assertEqual(stock.getheldvolume(), 5_000)

    def test_sizer_sells_only_the_t_plus_one_sellable_volume(self):
        stock, portfolio = self.make_portfolio()
        first_date = stock.data.index[0]
        second_date = stock.data.index[1]
        portfolio.buy(stock, 100, 10.0, first_date)
        portfolio.buy(stock, 900, 10.2, second_date)

        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        sizer.adddirect(stock, -1_000, second_date, 10.3, "middle", "exit", 1)
        sizer.operate(second_date)

        self.assertEqual(stock.getheldvolume(), 900)

    def test_sizer_caps_oversized_sell_to_sellable_volume(self):
        stock, portfolio = self.make_portfolio()
        first_date, second_date = stock.data.index[:2]
        portfolio.buy(stock, 250, 10.0, first_date)

        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        sizer.adddirect(
            stock,
            -500,
            second_date,
            10.2,
            "middle",
            "exit",
            1,
        )
        sizer.operate(second_date)

        self.assertEqual(stock.getheldvolume(), 0)

    def test_profit_target_survives_partial_sale(self):
        stock, portfolio = self.make_portfolio()
        stock.Engine = SimpleNamespace(portfolio=portfolio)
        first_date, second_date, third_date, fourth_date = (
            stock.data.index[:4]
        )
        portfolio.buy(stock, 100, 10.0, first_date)
        portfolio.buy(stock, 100, 12.0, second_date)
        stock.data.loc[third_date, "High"] = 15.0
        stock.data.loc[fourth_date, "High"] = 18.0

        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        strategy = Helper.build_strategy(TakeProfitStrategy)
        strategy.functionparameter["run_profit"] = 1.3
        strategy.sizerparameter["selllimit"] = 0.5
        strategy.addsizer(sizer)

        strategy.applystrategy(
            strategy.functionparameter,
            [stock],
            third_date,
        )
        self.assertAlmostEqual(stock.getattribute("target_price"), 14.3)
        sizer.operate(third_date)

        self.assertEqual(stock.getheldvolume(), 100)
        self.assertAlmostEqual(stock.getattribute("target_price"), 18.59)
        self.assertAlmostEqual(stock.getboughtprice(), 11.0)

        strategy.applystrategy(
            strategy.functionparameter,
            [stock],
            fourth_date,
        )
        self.assertAlmostEqual(stock.getattribute("target_price"), 18.59)

    def test_exit_phase_allows_multiple_sells_per_stock_per_day(self):
        stock, portfolio = self.make_portfolio()
        first_date, second_date = stock.data.index[:2]
        portfolio.buy(stock, 100, 10.0, first_date)

        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        sizer.adddirect(stock, -50, second_date, 10.2, "middle", "exit", 1)
        sizer.adddirect(stock, -50, second_date, 10.2, "middle", "exit", 2)
        sizer.operate(second_date)

        self.assertEqual(stock.getheldvolume(), 0)

    def test_sell_applies_stamp_duty_and_slippage(self):
        stock, portfolio = self.make_portfolio()
        first_date, second_date = stock.data.index[:2]
        portfolio.setcommision(0.0)
        portfolio.setstampduty(0.001)
        portfolio.setslippage(0.01)

        portfolio.buy(stock, 100, 10.0, first_date)
        portfolio.sell(stock, second_date, 10.0, 100)

        self.assertAlmostEqual(portfolio.cash, 99_979.01)
        self.assertEqual(stock.getheldvolume(), 0)

    def test_max_drawdown_uses_equity_peak(self):
        analyzer = Analyzer.Analyzer()
        index = pd.date_range("2026-01-01", periods=4, freq="D")
        analyzer.equity_curve = pd.DataFrame(
            {
                "portfolio_value": [100.0, 120.0, 90.0, 95.0],
                "profit": [0.0, 20.0, -10.0, -5.0],
            },
            index=index,
        )

        result = analyzer.maxdrawdown()

        self.assertAlmostEqual(result["value"], -0.25)
        self.assertEqual(result["date"], index[2])

    def test_two_bar_continuation_partial_sell_falls_back_for_small_position(self):
        dates = pd.bdate_range("2026-12-01", periods=5)
        data = pd.DataFrame(
            {
                "Open": [10.0, 8.5, 7.5, 7.4, 7.3],
                "High": [10.2, 8.7, 7.7, 7.6, 7.5],
                "Low": [8.8, 7.8, 7.1, 7.2, 7.1],
                "Close": [9.0, 8.0, 7.2, 7.2, 7.2],
                "Volume": [1000, 1100, 1200, 900, 1300],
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
        self.assertTrue(portfolio.buy(stock, 100, 10.0, dates[0]))

        sizer = Sizer.Sizer()
        sizer.initialize(portfolio)
        strategy = Helper.build_strategy(TwoBarContinuationStrategy)
        strategy.addsizer(sizer)
        strategy.applystrategy(strategy.functionparameter, [stock], dates[2])
        sizer.operate(dates[2])

        self.assertEqual(stock.getheldvolume(), 0)


if __name__ == "__main__":
    unittest.main()
