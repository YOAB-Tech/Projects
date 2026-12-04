from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    import Engine
class Analyzer:
    def __init__(self):
        self.portfolio = None
        self.Engine = None
        self.equity_curve = None
        self.indexstock = None
        self.result = {}
    def initialize(self,engine:Engine.Engine):
        self.Engine = engine
        self.portfolio = engine.portfolio
        self.indexstock = self.portfolio.indexstock
        self.equity_curve = self.portfolio.equity_curve.copy()
    def monthly_profit(self):
        if self.equity_curve.empty or self.equity_curve is None:
            raise ValueError("No equity curve")
        if not isinstance(self.equity_curve.index, pd.DatetimeIndex):
            raise ValueError("must use datatime index")

        monthly_cumultive_profit = self.equity_curve["profit"].resample("ME").last().dropna()
        if monthly_cumultive_profit.empty:
            return monthly_cumultive_profit
        monthly_profit = monthly_cumultive_profit.diff()
        monthly_profit.iloc[0] = monthly_cumultive_profit.iloc[0]
        self.result["monthly_profit"] = monthly_profit
        return monthly_profit
    def performance_comparison(self,parameter:list[float]):
        return