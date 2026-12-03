import Engine
import Strategy
import Portfolio
import Indicators
import Sizer
import matplotlib
import pandas as pd
import Stock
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
        self.equity_curve = self.portfolio.equity_curve
    def monthly_profit(self):
        monthly_cumultive_profit = self.equity_curve["profit"].resample("ME").last()
        monthly_profit = monthly_cumultive_profit.diff()
        monthly_profit.iloc[0] = monthly_cumultive_profit.iloc[0]
        self.result["monthly_profit"] = monthly_profit
        return monthly_profit
    def performance_comparison(self,parameter:list[float]):
        return