import Stock
import Portfolio
import math
import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import re
import Helper
import random
import seaborn as sns
import matplotlib.pyplot as plt
from google.protobuf import timestamp
from matplotlib.font_manager import weight_dict
from matplotlib.style import available
import Strategy
import Sizer
import Indicators
from collections import defaultdict
class Engine:
    def __init__(self):
        self.portfolio = Portfolio.Portfolio()
        self.timespan = None
        self.Indicators = Indicators(engine = self)
        self.start_date = None
        self.sizer = None
        self.all_dates = None
        self.databuffer = defaultdict(set)
        self.result = []
    def addstock(self,stock):
        if type(stock) == Stock.Stock:
            self.portfolio.addStock(stock)
        elif type(stock) == list:
            for s in stock:
                self.portfolio.addStock(s)
    def settimespan(self,timespan:str):
        self.timespan = timespan
        self.start_date = Helper.period_start(timespan)
        self.portfolio.settimespan(self.start_date)
    def setcash(self,amount:int):
        self.portfolio.setcash(amount)
    def setcommision(self,commision:float):
        self.portfolio.setcommision(commision)
    def addstrategy(self,strategy:Strategy.Strategy):
        if type(strategy) == list:
            for s in strategy:
                self.portfolio.addstrategy(strategy)
        else:
            self.portfolio.addstrategy(strategy)
    def initialize(self):
        self.portfolio.initialize()
        self.sizer = Sizer.Sizer()
        self.sizer.initialize(self.portfolio)
        for stock in self.portfolio.stocks:
            self.databuffer[stock].add(stock.data.copy())
        self.all_dates = self.portfolio.all_dates
        self.Indicators.calculateallindex()
    def run(self):
        for date in self.all_dates:
            self.sizer.runstrategy(date)
        for date in self.all_dates:
            self.sizer.operate(date)
    def record(self):
        self.result.append((self.portfolio.strategy, self.portfolio.equity_curve))
    def reset(self):
        self.portfolio.reset()
        self.sizer.reset()


