from datetime import date
from math import inf

import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
from ..core import Portfolio
from ..core import Stock
from ..utils import Helper
from . import Sizer


class Strategy:
    phase = "entry"

    def __init__(self, name: str):
        self.sizer = None
        self.name = name
        self.juncture = "open" #open, middle, close
        self.param = ("single", "signal")
        self.functionparameter = {}
        self.sizerparameter = {}
        self.availableexecution = inf
        self.priority = 0
        self.initialavailableexecution = self.availableexecution
        ## single, global -- signal, direct, limit

    def __repr__(self):
        return f"Strategy {self.name}, param{self.param}, functionparameter{self.functionparameter}, sizerparameter{self.sizerparameter}"

    def addsizer(self, sizer: Sizer.Sizer):
        self.sizer = sizer

    def applystrategy(self, parameter: dict, product: list[Stock.Stock], date: pd.Timestamp):
        return None

    def reset(self):
        self.availableexecution = self.initialavailableexecution

    def adjustfunctionparameter(self,parametername:str,value):
        if parametername not in self.functionparameter:
            return
        else:
            self.functionparameter[parametername] = value

    def adjustsizerparameter(self,parametername:str,value):
        if parametername not in self.sizerparameter:
            return
        else:
            self.sizerparameter[parametername] = value

    def calculatedate(self, date: pd.Timestamp, days: int):
        return date - pd.Timedelta(days=days)

    def getiindex(self,stock: Stock.Stock,date: pd.Timestamp):
        if stock.data is None:
            return None
        return stock.data.index.get_loc(date)

    def order(self, stock: Stock.Stock, date: pd.Timestamp, price: float, volume=0, parameter=0.0):
        if self.availableexecution <= 0:
            print("execution volume exceeds")
            return False
        if self.sizer is None:
            return False
        if self.param[1] == "signal":
            queued = self.sizer.addweight(stock, parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        elif self.param[1] == "direct":
            queued = self.sizer.adddirect(stock, volume, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        elif self.param[1] == "proportion_loss":
            queued = self.sizer.addproportion_loss(stock, parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        elif self.param[1] == "proportion_profit":
            queued = self.sizer.addproportion_profit(stock, parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        else:
            return False

        if queued:
            self.availableexecution -= 1
        return queued

    def close(self, stock: Stock.Stock, date: pd.Timestamp, price: float, volume=0, parameter=0.0):
        if self.availableexecution <= 0:
            print("execution volume exceeds")
            return False
        if self.sizer is None:
            return False
        if not self.sizer.portfolio.can_close_position(stock, date):
            return False
        if self.param[1] == "signal":
            queued = self.sizer.addweight(stock, -parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        elif self.param[1] == "direct":
            queued = self.sizer.adddirect(stock, -volume, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        elif self.param[1] == "proportion_loss":
            queued = self.sizer.addproportion_loss(stock, -parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        elif self.param[1] == "proportion_profit":
            queued = self.sizer.addproportion_profit(stock, -parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority)
        else:
            return False

        if queued:
            self.availableexecution -= 1
        return queued


