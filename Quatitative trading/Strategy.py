from datetime import date
from math import inf

import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import Helper
import Stock
import Portfolio
import Sizer
class Strategy:
    def __init__(self,name:str):
        self.sizer = None
        self.name = name
        self.param = ("single","signal")
        self.functionparameter = {}
        self.sizerparameter = {}
        self.availableexecution = inf
        self.priority = 0
        ## single, global -- signal, direct, limit
    def addsizer(self,sizer:Sizer.Sizer):
        self.sizer = sizer
    def applystrategy(self,parameter:dict,product:list[Stock.Stock],date:pd.Timestamp):
        return None
    def calculatedate(self,date:pd.Timestamp,days:int):
        return date - pd.Timedelta(days=days)
    def order(self,stock:Stock.Stock,date:pd.Timestamp,price:float,volume=0, parameter=0.0 ):
        if self.availableexecution <=0 :
            print("execution volume exceeds")
            return
        if self.param[1] == "signal":
            self.sizer.addweight(stock,date,parameter,price)
            self.availableexecution -=1
        if self.param[1] == "direct":
            self.sizer.adddirect(stock,date,volume,price)
            self.availableexecution -=1
        if self.param[1] == "proportion_loss":
            self.sizer.addproportion_loss(stock,date,parameter,price)
            self.availableexecution -=1
        if self.param[1] == "proportion_profit":
            self.sizer.addproportion_profit(stock,date,parameter,price)
            self.availableexecution -= 1
    def close(self,stock:Stock.Stock,date:pd.Timestamp,price:float,volume=0, parameter=0.0):
        if self.availableexecution <=0 :
            print("execution volume exceeds")
            return
        if date <= stock.getboughtdate():
            return False
        if self.param[1] == "signal":
            self.sizer.addweight(stock,date,-parameter,price)
            self.availableexecution -=1
        elif self.param[1] == "direct":
            self.sizer.adddirect(stock,date,-volume,price)
            self.availableexecution -=1
        elif self.param[1] == "proportion_loss":
            self.sizer.addproportion_loss(stock,date,-parameter,price)
            self.availableexecution -=1
        elif self.param[1] == "proportion_profit":
            self.sizer.addproportion_profit(stock,date,-parameter,price)
            self.availableexecution -= 1

class macdstrategy(Strategy): ##an example of how to use strategy class
    priority = 0
    name = "macd"
    param = ("single","signal")
    functionparameter = {"macd":0.1, "macdbefore":0.5}
    sizerparameter = {"buy_parameter": 0.3}
    def applystrategy(self,parameter:dict,product,date:pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        realindex = st.data.index.get_loc(date)
        if realindex < 2 :
            return
        previous = st.data.iloc[realindex-1]
        before_previous = st.data.iloc[realindex-2]
        signal = (
                previous["goldencross"].fillna(False).astype(bool)
                & ( -parameter["macd"]< previous["DIF"])
                & (previous["DIF"] < parameter["macd"])
                & (before_previous["DEA"] < parameter["macdbefore"])
                & (before_previous["DIF"] < parameter["macdbefore"])
                & (
                        previous[f"VMA5"]
                        > previous[f"VMA20"]
                )
                & (
                        before_previous[f"VMA5"]
                        <= before_previous[f"VMA20"]
                )
                & (previous["Open"] >= previous["Close"] * 0.99)
        )
        if signal:
            self.order(st,date,st.openprice(realindex),parameter=self.sizerparameter["buy_parameter"])
class limitstrategy(Strategy):
    priority = 1
    name = "limit"
    param = ("single","proportion_loss")
    sizerparameter = {"selllimit": 0.7, "run_profit": 0.5}
    functionparameter = {"selllimit": 0.92, "run_profit": 1.15,"targetprice":0.0}
    def applystrategy(self,parameter:dict,product,date:pd.Timestamp):
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        selllimit = self.functionparameter["selllimit"]
        run_profit = self.functionparameter["run_profit"]
        realindex = st.data.index.get_loc(date)
        volume = st.getheldvolume()
        price = st.getboughtprice()
        date = st.getboughtdate()
        currentprice = st.openprice(realindex)
        self.functionparameter["targetprice"] = price * run_profit
        if currentprice > price * run_profit:
            self.close(st,date,price*run_profit,parameter = self.sizerparameter["run_profit"])
            self.availableexecution -= 1
        if currentprice < price * selllimit:
            self.close(st,date,price = price*self.sizerparameter,parameter = self.sizerparameter["selllimit"])
            self.availableexecution -= 1


        ##todo:complete this strategy
