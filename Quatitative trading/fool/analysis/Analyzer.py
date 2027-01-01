from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from ..core import Engine

import matplotlib.pyplot as plt

import pandas as pd

pd.set_option("display.max_columns", None)
pd.set_option("display.max_rows", None)
pd.set_option("display.width", None)
pd.set_option("display.expand_frame_repr", False)
pd.set_option("display.max_colwidth", None)

class Analyzer:
    def __init__(self):
        self.portfolio = None
        self.Engine = None
        self.equity_curve = None
        self.indexstock = None
        self.result = {}

    def initialize(self, engine: Engine.Engine):
        self.Engine = engine
        self.portfolio = engine.portfolio
        self.indexstock = self.portfolio.indexstock
        self.equity_curve = self.portfolio.equity_curve.copy()

    def monthly_profit(self,show = False):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if not isinstance(self.equity_curve.index, pd.DatetimeIndex):
            raise ValueError("must use datatime index")
        if self.portfolio is None:
            raise ValueError("No portfolio")
        monthly_value = self.equity_curve["portfolio_value"].copy().resample("ME").last().dropna()
        monthly_profit = monthly_value.diff().rename("monthly_profit")
        if not monthly_profit.empty:
            monthly_profit.iloc[0] = float(monthly_value.iloc[0]) - float(self.portfolio.initialcash)
        operations = self.portfolio.operations.copy()
        if operations.empty:
            monthly_operations = pd.Series(
                dtype = "int64",
                name = "operations",
            )
        else:
            operations["date"] = pd.to_datetime(operations["date"])
            monthly_operations = operations.groupby(pd.Grouper(key = "date", freq = "ME")).size().astype("int64").rename("operations")
        result = pd.concat([monthly_profit, monthly_operations], axis = 1)
        self.result["monthly_profit"] = monthly_profit
        self.result["monthly_operations"] = monthly_operations
        if show:
            print(result)
            print(f"final profit{self.equity_curve.iloc[-1]['profit']}")
        return result

    def summarizeoperations(self):
        if self.portfolio is None:
            raise ValueError("No portfolio")
        operations: pd.DataFrame = self.portfolio.operations.copy()
        operations["size"] = operations["buy"].map({
            True: "buy",
            False: "sell",
        })
        summary = operations.groupby(["name",'size']).agg(
            operations_count = ("volume","size"),
        ).unstack(fill_value = 0).reset_index()
        summary = summary.rename(columns={"name": "stocks"})

        profits = self.portfolio.transactions[[
            "realizedprofit",
            "unrealizedprofit",
        ]].copy()
        summary.columns = [
            "_".join(str(part) for part in column if part)
            if isinstance(column, tuple)
            else str(column)
            for column in summary.columns
        ]
        profits.index = pd.Index([stock.name for stock in profits.index], name = "stocks")
        profits = profits.reset_index()
        summary = summary.merge(profits, on = "stocks", how = "left")
        print(summary)

    def printoperations(self):
        if self.portfolio is None:
            raise ValueError("No portfolio")
        print(self.portfolio.operations)
    def printprofit(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        print(self.equity_curve["profit"].iloc[-1])

    def maxprofit(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")

        maxprofit = float(self.equity_curve["profit"].max())
        peak_date = self.equity_curve["profit"].idxmax()
        self.result["maxprofit"] = {
            "value": maxprofit,
            "date": peak_date,
        }
        print(f"maxprofit {maxprofit} on {peak_date}")
        return self.result["maxprofit"]

    def maxdrawdown(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")

        equity = self.equity_curve["portfolio_value"].dropna().sort_index()
        running_peak = equity.cummax()
        if "profit" in self.equity_curve:
            running_peak = running_peak.clip(lower=equity.iloc[0] - self.equity_curve.loc[equity.index[0], "profit"])
        drawdown = equity / running_peak - 1
        result = {
            "value": float(drawdown.min()),
            "amount": float((equity - running_peak).min()),
            "date": drawdown.idxmin(),
        }
        self.result["maxdrawdown"] = result
        print(
            f"maxdrawdown {result['value']:.2%} "
            f"({result['amount']:.2f}) on {result['date']}"
        )
        return result
    ##TODO:add functions to compare strategy performance
    def operations(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if self.portfolio is None:
            raise ValueError("No portfolio")
        operations = self.portfolio.operations
        result = {
            "total": len(operations),
            "buys": int(operations["buy"].sum()),
            "sells": int((~operations["buy"]).sum()),
        }
        self.result["operations"] = result
        print(f"operations {result}")
        return result

    ##parameter example: "szzs" : 0.8, "szcz": 0.2
    def monthly_performance_comparison_index_related(self, parameter: dict[str, float]):
        from quant_trading.analyze import monthly_performance_comparison_index_related

        comparison = monthly_performance_comparison_index_related(self.equity_curve, self.indexstock, parameter)
        self.result["monthly_return_comparison"] = comparison
        self.result["weighted_indexstock_return"] = comparison["index_return"]
        return comparison

    def yearly_returnrate(self):
        from quant_trading.analyze import yearly_returnrate
        return yearly_returnrate(self.equity_curve)

    def monthly_returnrate(self):
        from quant_trading.analyze import monthly_returnrate
        return monthly_returnrate(self.equity_curve)

    def compare_index(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if not isinstance(self.equity_curve.index, pd.DatetimeIndex):
            raise ValueError("must use datatime index")
        portfolio_value = self.equity_curve["portfolio_value"].copy().sort_index()


    def plot(self):
        if self.equity_curve is None or self.equity_curve.empty:
            return
        fig, ax = plt.subplots(figsize=(12, 6))
        ax.plot(
            self.equity_curve.index,
            self.equity_curve["portfolio_value"],
            label="Portfolio Value",
        )
        ax.plot(
            self.equity_curve.index,
            self.equity_curve["cash"],
            label="Cash",
        )
        ax.plot(
            self.equity_curve.index,
            self.equity_curve["profit"],
            label="Profit",
        )
        ax.set_title("Portfolio performance")
        ax.set_xlabel("Date")
        ax.set_ylabel("Value")
        ax.legend()
        plt.tight_layout()
        plt.show()
        plt.close(fig)
