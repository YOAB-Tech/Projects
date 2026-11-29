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
class Engine:
    def __init__(self,):
        self.portfolio = Portfolio.Portfolio()
        self.timespan = None
        self.start_date = None
        self.all_dates = None
        self.result = []
    def addstock(self,stock:Stock.Stock):
        self.portfolio.addStock(stock)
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
        self.all_dates = self.portfolio.all_dates
    def run(self):
        self.portfolio.runstrategy()
    def record(self):
        self.result.append((self.portfolio.strategy, self.portfolio.equity_curve))
    def reset(self):
        self.portfolio.reset()


