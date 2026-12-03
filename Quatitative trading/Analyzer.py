import Engine
import Strategy
import Portfolio
import Indicators
import Sizer
import matplotlib
import pandas
import Stock
class Analyzer:
    def __init__(self):
        self.portfolio = None
        self.Engine = None
        self.equity_curve = None
    def initialize(self,engine:Engine.Engine):
        self.Engine = engine
        self.portfolio = engine.portfolio
        self.equity_curve = self.portfolio.equity_curve
    def phase_analyze(self,timespan : int):
        phasepd = self.equity_curve