from datetime import date

import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import Helper
import Stock
import Portfolio
import Sizer
class Strategy:
    def __init__(self):
        self.sizer = None
        self.param = ("single","signal")
        ## single, global -- signal, direct, limit
    def addsizer(self,sizer:Sizer.Sizer):
        self.sizer = sizer
    def strategy(self,parameter:list,property:Stock.Stock,date:pd.Timestamp):
        return None
    def calculatedate(self,date:pd.Timestamp,days:int):
        return date - pd.Timedelta(days=days)
    def order(self,stock:Stock.Stock,date:pd.Timestamp,volume=0, parameter=0.0 ):
        if self.param[1] == "signal":
            self.sizer.addweight(stock,date,parameter)
        if self.param[1] == "direct":
            self.sizer.adddirect(stock,date,volume)
        if self.param[1] == "limit_parameter":
            self.sizer.addlimitparameter(stock,date,parameter)
        if self.param[1] == "limit_direct":
            self.sizer.addlimitdirect(stock,date,volume)
    def close(self,stock:Stock.Stock,date:pd.Timestamp,volume=0, parameter=0.0):
        if self.param[1] == "signal":
            self.sizer.addweight(stock,date,-parameter)
        elif self.param[1] == "direct":
            self.sizer.adddirect(stock,date,-volume)
        elif self.param[1] == "limit_parameter":
            self.sizer.addlimitparameter(stock,date,-parameter)
        elif self.param[1] == "limit_direct":
            self.sizer.addlimitdirect(stock,date,-volume)

