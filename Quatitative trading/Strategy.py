from datetime import date

import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import Helper
import Stock
import Portfolio
class Strategy:
    def __init__(self,stocks:list,portfolio:Portfolio,param = "single"):
        self.stocks = stocks
        self.portfolio = portfolio
        self.cash = self.portfolio.cash
        self.param = param ##0 means single stock strategy, otherwise means multiple strategy
        self.strategy = None
    def apply(self,stock:Stock,date:int):
        self.strategy(stock,date)
    def __repr__(self):
        print("")
    def setstrategy(self,strategy):
        self.strategy = strategy



