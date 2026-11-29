from docutils.nodes import date

import Stock
import Helper
import math
import yfinance as yf
import pandas as pd
import Helper
import matplotlib.pyplot as plt
import Strategy
class Portfolio:
    def __init__(self,stocks = None):
        self.stocks = stocks
        self.operations = self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
        })
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"),  ##flunctuating profit
            "realizedprofit": pd.Series(dtype="float64"),  ##the profit obtained from selling
        })
        self.equity_curve = pd.DataFrame(columns=["cash","position_value","portfolio_value","profit",])
        self.initialcash = 0
        self.cash = 0
        self.commission = 0
        self.indexstock = None
        self.startdate = pd.Timestamp.today()
        self.totalprofit = 0
        self.commissioncost = 0
        self.strategy = []
        self.all_dates = None
    ## add stocks into portfolio
    def addStock(self,stock):
        self.stocks.append(stock)
    def setcommision(self,commission):
        self.commission = commission
    def settimespan(self,start_date):
        self.startdate = start_date
    ##setting cash
    def initialize(self):
        for stock in self.stocks:
            stock.initialize()
            self.transactions.loc[stock] = [0.0,0,pd.Timestamp.today().normalize(),0.0,0.0]
        self.indexstock = (
            indexstock
            for st in self.stocks
            for indexstock in st.related_index
        )
        for indexstock in self.indexstock:
            indexstock.initialize()
        self.all_dates = sorted(
            {
                date
                for stock in self.stocks
                for date in stock.index
                if date >= self.startdate
            }
        )
    def setcash(self,cash):
        self.cash = cash
        self.initialcash = cash
    def getprofit(self,date: pd.Timestamp):
        return self.equity_curve.loc[date,"profit"]
    def getposition_value(self,date: pd.Timestamp):
        return self.equity_curve.loc[date,"position_value"]
    def getportfolio_value(self,date: pd.Timestamp):
        return self.equity_curve.loc[date,"portfolio_value"]
    def buy(self,stock,volume: int, price: float, date: pd.Timestamp, show = False)-> bool:
        if volume == 0:
            return False
        if self.cash < price * volume:
            if show:
                print("run out of money")
            return False
        commission = self.commission*price*volume
        self.commissioncost += commission
        self.cash -= (price * volume + commission)
        self.totalprofit -= (price * volume+commission)
        sn = stock.name
        ## modifying transactions
        newrow = {"name": stock.name, "date": date, "price": price, "volume": volume,
                  "buy": True}
        self.operations = pd.concat([self.operations, pd.DataFrame([newrow])], ignore_index=True)
        lastindex = self.operations.index[-1]
        self.operations.loc[lastindex, "totalprice"] = price * volume
        old_volume = self.transactions.loc[sn, "volume"]
        old_price = self.transactions.loc[sn, "averageprice"]
        self.transactions.loc[sn, "volume"] += volume
        self.transactions.loc[sn, "averageprice"] = (old_price * old_volume + price * volume) / (old_volume + volume)
        self.transactions.loc[sn, "date"] = date
        name = stock.name
        actualdate = date
        if show:
            print(f"Buy {name} at {actualdate}, {volume} in price {price}, total price {volume * price + commission}")
            print(self.totalprofit)
        stock.addvolume(volume)
        return True
    def sell(self, stock, date: int, price: float, volume: int, show =False) -> bool:
        if volume == 0:
            return False
        sn = stock.name
        if volume > self.transactions.loc[sn,"volume"]:
            if show:
                print("volume exceeds")
            return False
        commission = self.commission*price*volume
        self.commissioncost += commission
        self.cash += (price*volume-commission)
        self.totalprofit += (price * volume-commission)
        newrow = {"name": stock.name, "date" : date, "price" : price, "volume" : volume, "buy" : False}
        self.operations = pd.concat([self.operations,pd.DataFrame([newrow])],ignore_index = True)
        lastindex = self.operations.index[-1]
        self.operations.loc[lastindex, "totalprice"] = -price * volume
        old_volume = self.transactions.loc[sn,"volume"]
        old_price = self.transactions.loc[sn,"averageprice"]
        self.transactions.loc[sn,"realizedprofit"] += price*volume - old_price*volume
        self.transactions.loc[sn,"volume"] -=volume
        if volume == old_volume:
            self.transactions.loc[sn,"averageprice"] = 0
        name = stock.name
        actualdate = date
        if show:
            print(f"Sell {name} at {actualdate}, {volume} in price {price}, total price {volume*price}")
            print(f"Current profit{int(self.totalprofit)}, {int(self.cash)}remains")
        stock.addvolume(-volume)
        return True
    def reset(self):
        self.operations = self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
        })
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"),
            "realizedprofit": pd.Series(dtype="float64"),
        })
        self.equity_curve = pd.DataFrame(columns=["cash", "position_value", "portfolio_value", "profit", ])
        self.commissioncost = 0
        self.initialcash = 0
        self.cash = 0
        self.totalprofit = 0
        self.commission = 0
    def addstrategy(self,strategy):
        self.strategy.append(strategy)
    def runstrategy(self,date:int):
        for strategy in self.strategy:
            if strategy.param == "single":
                for st in self.stocks:
                    strategy.apply(st,date)
            else:
                strategy.apply(self.stocks,date)
    def getboughtdate(self,stock):
        return self.transactions.loc[stock,"date"]
    ##todo: finish strategy part



