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
        self.orders = []
        self.cash = None
        self.weight = None
    def initialize(self,portfolio:Portfolio.Portfolio):
        self.portfolio = portfolio
        self.weight = pd.DataFrame(
            0.0,
            columns = [self.portfolio.stocks],
            index = self.portfolio.all_dates,
            dtype = [("float64","string","float64")]
        )
        self.strategy = self.portfolio.strategy
        self.cash = self.portfolio.cash
    def addweight(self,stock:Stock.Stock,weight:float,date:pd.Timestamp,price):
        if weight > 1:
            raise ValueError("infeasible parameter")
        realindex = stock.data.index.get_loc(date)
        highprice = stock.highprice(realindex)
        lowprice = stock.lowprice(realindex)
        if price < lowprice or price > highprice:
            return
        self.weight.loc[date,stock].append((weight,"signal",price))
    def adddirect(self,stock:Stock.Stock,volume:int,date:pd.Timestamp,price):
        realindex = stock.data.index.get_loc(date)
        highprice = stock.highprice(realindex)
        lowprice = stock.lowprice(realindex)
        if price < lowprice or price > highprice:
            return
        self.weight.loc[date,stock].append((volume,"direct",price))
    def addproportion_loss(self,stock:Stock.Stock,parameter:float,date:pd.Timestamp,price):
        if parameter > 1:
            raise ValueError("infeasible parameter")
        self.weight.loc[date,stock].append((parameter,"proportion_loss",price))
    def addproportion_profit(self,stock:Stock.Stock,parameter:float,date:pd.Timestamp,price):
        if parameter > 1:
            raise ValueError("infeasible parameter")
        self.weight.loc[date,stock].append((parameter,"proportion_profit",price))
    def operate(self,date:pd.Timestamp):
        for stock in self.portfolio.stocks:
            for (stat,tag,price) in self.weight[date,stock]:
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
                elif tag == "proportion_loss":
                    if stat >= 0:
                        buyingvolume = Helper.volumetransformation(volume = self.cash // price, ratio = stat)
                        if low <= price <= high:
                            self.portfolio.buy(stock,date,price,volume =buyingvolume )
                        if open <= price:
                            self.portfolio.buy(stock,date,open,volume =buyingvolume )

                    ##todo:refine buying and selling logics, and restructure stock and port a bit
                    else:
                        sellingvolume = Helper.volumetransformation(volume = self.portfolio.transactions.loc[stock,"volume"], ratio = abs(stat))
                        if low<= price <= high:
                            self.portfolio.sell(stock,date,price,volume =sellingvolume )
                        if open <= price:
                            self.portfolio.sell(stock,date,open,volume =sellingvolume )
                elif tag == "proportion_profit":
                    if stat>=0:
                        buyingvolume = Helper.volumetransformation(volume = self.cash // price, ratio = stat)
                        if low <= price <= high:
                            self.portfolio.buy(stock,date,price,volume =buyingvolume )
                        if open >= price:
                            self.portfolio.buy(stock,date,open,volume =buyingvolume )
                    else:
                        sellingvolume = Helper.volumetransformation(volume = self.portfolio.transactions.loc[stock,"volume"], ratio = abs(stat))
                        if low <= price <= high:
                            self.portfolio.sell(stock,date,price,volume =sellingvolume )
                        if open >= price:
                            self.portfolio.sell(stock,date,open,volume =sellingvolume )
    def runstrategy(self,date:pd.Timestamp):
        for strategy in self.strategy:
            if strategy.param[0] == "single":
                for st in self.portfolio.stocks:
                    strategy.applystrategy(strategy.functionparameter,list(st),date)
            else:
                strategy.applystrategy(strategy.functionparameter,self.portfolio.stocks,date)
    def reset(self):
        self.weight = self.weight = pd.DataFrame(
            (0.0,"signal",0.0),
            columns = [self.portfolio.stocks],
            index = self.portfolio.all_dates,
            dtype = ("float64","string","float64")
        )
        self.cash = self.portfolio.cash
        
