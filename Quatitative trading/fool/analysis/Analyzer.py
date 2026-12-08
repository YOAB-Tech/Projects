from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from ..core import Engine

import matplotlib.pyplot as plt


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
        operations = self.portfolio.operations.copy()
        operations["date"] = pd.to_datetime(operations["date"])
        monthly = (
            operations.groupby(pd.Grouper(key = "date", freq = "ME")).size().rename("operations")
        )
        self.result["monthly_operations"] = monthly
        monthly_value = (
            self.equity_curve["portfolio_value"].copy().resample("ME").last().dropna()
        )
        monthly_profit = monthly_value.diff().rename("monthly_profit")
        monthly_profit.iloc[0] = self.equity_curve["profit"].iloc[0]
        self.result["monthly_profit"] = monthly_profit
        if show:
            print(pd.concat([monthly_profit,monthly],axis=1))
        return pd.concat([monthly_profit,monthly],axis=1)

    def maxprofit(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        else:
            maxprofit = max(self.equity_curve["profit"])
            print(f"maxprofit{maxprofit}")

    def maxdrawdown(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        profitdiff = self.equity_curve["profit"].diff()
        print(f"maxdrawdown{profitdiff.min()}, maxstride{profitdiff.max()}")

    def operations(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if self.portfolio is None:
            raise ValueError("No portfolio")
        print(f"operations {len(self.portfolio.operations)}")

    ##parameter example: "szzs" : 0.8, "szcz": 0.2
    def monthly_performance_comparison_index_related(self, parameter: dict[str, float]):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if not isinstance(self.equity_curve.index, pd.DatetimeIndex):
            raise ValueError("must use datatime index")
        if not self.indexstock:
            raise ValueError("No indexstock")
        start_date = self.equity_curve.index.min()
        end_date = self.equity_curve.index.max()
        portfolio_value = self.equity_curve["portfolio_value"].copy().sort_index()
        daily_return = portfolio_value.pct_change(fill_method=None)
        monthly_return = (1 + daily_return).resample("ME").prod() - 1
        indexstock_return = {}
        weight_index_name = []
        for ind in self.indexstock:
            if ind.name not in parameter.keys():
                continue
            weight_index_name.append(ind.name)
            ind_dailyreturn = ind.data.loc[start_date:end_date, "Close"].pct_change(fill_method=None)
            ind_monthlyreturn = (1 + ind_dailyreturn).resample("ME").prod() - 1
            indexstock_return[ind.name] = ind_monthlyreturn
        indexstock_return = pd.concat(indexstock_return, axis=1)
        if indexstock_return is None and indexstock_return.empty:
            raise ValueError("No indexstock")
        weights = pd.Series(data=parameter, index=weight_index_name, dtype="float64")
        if weights.isna().any() or weights.sum() == 0:
            raise ValueError("No weights")
        weights = weights / weights.sum()
        available_weights = weights.reindex(indexstock_return.columns)
        weighted_index_return = indexstock_return.mul(available_weights, axis=1).sum(axis=1,
                                                                                     min_count=len(available_weights))
        comparison = pd.concat([weighted_index_return.rename("index_return"), monthly_return.rename("port_return")],
                               axis=1)
        comparison["excess_return"] = (
                comparison["port_return"] - comparison["index_return"]
        )
        self.result["monthly_return_comparison"] = comparison
        self.result["weighted_indexstock_return"] = weighted_index_return
        return comparison

    def yearly_returnrate(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if not isinstance(self.equity_curve.index, pd.DatetimeIndex):
            raise ValueError("must use datatime index")
        portfolio_value = self.equity_curve["portfolio_value"].copy().sort_index()
        return(
            portfolio_value.resample("YE").last().pct_change(fill_method=None).rename("yearly_return")
        )

    def monthly_returnrate(self):
        if self.equity_curve is None or self.equity_curve.empty:
            raise ValueError("No equity curve")
        if not isinstance(self.equity_curve.index, pd.DatetimeIndex):
            raise ValueError("must use datatime index")
        portfolio_value = self.equity_curve["portfolio_value"].copy().sort_index()
        return (
            portfolio_value
            .resample("ME")
            .last()
            .pct_change(fill_method=None)
            .rename("monthly_returnrate")
        )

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
        ax.set_title("Portfolio perfomance")
        ax.set_xlabel("Date")
        ax.set_ylabel("Value")
        ax.legend()
        plt.tight_layout()
        plt.show()
        plt.close(fig)
