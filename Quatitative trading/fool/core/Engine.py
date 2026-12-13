import pandas as pd
from . import Portfolio
from . import Stock
from ..analysis import Analyzer
from ..analysis import Indicators
from ..strategy import Sizer

from ..utils import Helper

class Engine:
    def __init__(self):
        self.portfolio = Portfolio.Portfolio()
        self.timespan = None
        self.indicators = None
        self.start_date = None
        self.sizer = None
        self.all_dates = None
        self.databuffer = {}
        self.result = []
        self.initialized = False
        self.analyzer = None

    def addstock(self, stock):
        if isinstance(stock, Stock.Stock):
            stock.Engine = self
            self.portfolio.addStock(stock)
        elif isinstance(stock, (list, tuple, set)):
            for item in stock:
                self.addstock(item)
        else:
            raise TypeError("Expected Stock or list[Stock]")

    def setup(self,products,timespan:str,cash:int,commission:float,stamp:float,slippage:float,mode:str):
        self.addanalyzer(Analyzer.Analyzer())
        self.addstock(products)
        self.settimespan(timespan)
        self.setcash(cash)
        self.setcommision(commission)
        self.setstampduty(stamp)
        self.setslippage(slippage)
        self.set_settlement_mode(mode)

    def settimespan(self, timespan: str):
        self.timespan = timespan
        self.start_date = Helper.period_start(timespan)
        if self.portfolio is not None:
            self.portfolio.settimespan(timespan)


    def setcash(self, amount: int):
        self.portfolio.setcash(amount)

    def setcommision(self, commision: float):
        self.portfolio.setcommision(commision)

    def setstampduty(self, stamp_duty: float):
        self.portfolio.setstampduty(stamp_duty)

    def setslippage(self, slippage: float):
        self.portfolio.setslippage(slippage)

    def set_settlement_mode(self, mode: str):
        self.portfolio.set_settlement_mode(mode)

    def addstrategy(self, strategy):
        if type(strategy) == list:
            for s in strategy:
                self.portfolio.addstrategy(s)
        else:
            self.portfolio.addstrategy(strategy)

    def initialize(self, refresh=False, calculate_indicators=True):
        if self.timespan is None:
            raise ValueError("Timespan is required")
        self.portfolio.initialize(refresh = refresh)
        self.sizer = Sizer.Sizer()
        self.sizer.initialize(self.portfolio)
        for strategy in self.portfolio.strategy:
            strategy.addsizer(self.sizer)
        if calculate_indicators:
            self.indicators = Indicators.Indicators(engine=self)
            self.indicators.calculateallindex()
        self.databuffer = {
            stock: stock.data.copy()
            for stock in self.portfolio.stocks
        }
        self.all_dates = self.portfolio.all_dates
        self.initialized = True
        return self

    def run(self,printcontents = None):
        if not self.initialized:
            self.initialize()
        if not self.all_dates or not self.sizer:
            raise ValueError("Not initialized")
        for date in self.all_dates:
            self.sizer.runstrategy(date)
            self.portfolio.record_equity(date)
        self.portfolio.finalize_operations()
        if self.analyzer is not None:
            self.analyzer.initialize(self)
        self.record()
        if printcontents:
            print(f"running with parameter{printcontents}done")
        return self.portfolio.equity_curve.copy()

    def record(self):
        self.result.append(
            (
                list(self.portfolio.strategy),
                self.portfolio.equity_curve.copy(),
            )
        )

    def reset(self):
        self.portfolio.reset()
        if self.sizer is not None:
            self.sizer.reset()
        self.result.clear()
        self.initialized = False

    def addanalyzer(self, analyzer: Analyzer.Analyzer):
        self.analyzer = analyzer
