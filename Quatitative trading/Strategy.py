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
    def __init__(self,name:str):
        self.sizer = None
        self.name = name
        self.param = ("single","signal")
        self.functionparameter = {}
        self.sizerparameter = 0.0
        ## single, global -- signal, direct, limit
    def addsizer(self,sizer:Sizer.Sizer):
        self.sizer = sizer
    def addparameter(self,parameter:dict):
        self.functionparameter = parameter
    def applystrategy(self,parameter:dict,product:list[Stock.Stock],date:pd.Timestamp):
        return None
    def calculatedate(self,date:pd.Timestamp,days:int):
        return date - pd.Timedelta(days=days)
    def order(self,stock:Stock.Stock,date:pd.Timestamp,price:float,volume=0, parameter=0.0 ):
        if self.param[1] == "signal":
            self.sizer.addweight(stock,date,parameter,price)
        if self.param[1] == "direct":
            self.sizer.adddirect(stock,date,volume,price)
        if self.param[1] == "proportion_loss":
            self.sizer.addproportion_loss(stock,date,parameter,price)
        if self.param[1] == "proportion_profit":
            self.sizer.addproportion_profit(stock,date,parameter,price)
    def close(self,stock:Stock.Stock,date:pd.Timestamp,price:float,volume=0, parameter=0.0):
        if self.param[1] == "signal":
            self.sizer.addweight(stock,date,-parameter,price)
        elif self.param[1] == "direct":
            self.sizer.adddirect(stock,date,-volume,price)
        elif self.param[1] == "proportion_loss":
            self.sizer.addproportion_loss(stock,date,-parameter,price)
        elif self.param[1] == "proportion_profit":
            self.sizer.addproportion_profit(stock,date,-parameter,price)

class macdstrategy(Strategy): ##an example of how to use strategy class
    name = "macd"
    param = ("single","signal")
    sizerparameter = 0.3
    def applystrategy(self,parameter:dict,product,date:pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        self.addparameter(parameter)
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
            self.order(st,date,st.openprice(realindex),parameter=0.3)
class limitstrategy(Strategy):
    name = "limit"
    param = ("single","proportion_loss")
    sizerparameter = 0.7
    def applystrategy(self,parameter:dict,product,date:pd.Timestamp):
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        realindex = st.data.index.get_loc(date)
        volume = st.volume(realindex)
        self.addparameter(parameter)
        ##todo:complete this strategy
