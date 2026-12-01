import pandas as pd
import numpy as np
import datetime
import Strategy
import Stock
import Portfolio
import Helper
class Sizer:
    def __init__(self):
        self.portfolio = None
        self.cash = None
        self.weight = None
    def initialize(self,portfolio:Portfolio.Portfolio):
        self.portfolio = portfolio
        self.weight = pd.DataFrame(
            0.0,
            columns = [self.portfolio.stocks],
            index = self.portfolio.all_dates,
            dtype = ("float64","string")
        )
        self.cash = self.portfolio.cash
    def addweight(self,stock:Stock.Stock,weight:float,date:pd.Timestamp):
        self.weight.loc[date,stock] = (weight,"signal")
    def adddirect(self,stock:Stock.Stock,volume:int,date:pd.Timestamp):
        self.weight.loc[date,stock] = (volume,"direct")
    def addlimitparameter(self,stock:Stock.Stock,parameter:float,date:pd.Timestamp):
        self.weight.loc[date,stock] = (parameter,"limitsignal")
    def addlimitdirect(self,stock:Stock.Stock,volume:int,date:pd.Timestamp):
        self.weight.loc[date,stock] = (volume,"limitdirect")
    def operate(self,date:pd.Timestamp,price:float):
        for stock in self.portfolio.stocks:
            (stat,tag) = self.weight[date,stock]
            intindex = stock.data.index.get_loc(date)
            close = stock.closeprice(intindex)
            open = stock.openprice(intindex)
            high = stock.highprice(intindex)
            low = stock.lowprice(intindex)
            if tag == "signal":
                if stat >= 0:
                    buyingvolume = Helper.volumetransformation(volume = self.cash // price, ratio = stat)
                    self.portfolio.buy(stock,date,price,volume =buyingvolume )
                else:
                    sellingvolume = Helper.volumetransformation(volume = self.portfolio.transactions.loc[stock,"volume"], ratio = abs(stat))
                    self.portfolio.sell(stock,date,price,volume =sellingvolume)
            elif tag == "direct":
                volume = abs(stat)
                if stat >= 0:
                    self.portfolio.buy(stock,date,price,volume =volume )
                else:
                    self.portfolio.sell(stock,date,price,volume =volume )
            elif tag == "limitparameter":
                if stat >= 0:
                    buyingvolume = Helper.volumetransformation(volume = self.cash // price, ratio = stat)
                ##todo:refine buying and selling logics, and restructure stock and port a bit
                else:
                    sellingvolume = Helper.volumetransformation(volume = self.portfolio.transactions.loc[stock,"volume"], ratio = abs(stat))
            elif tag == "limitdirect":
                volume = abs(stat)


