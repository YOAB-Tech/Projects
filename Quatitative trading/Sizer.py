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
        self.strategy = None
    def initialize(self, portfolio: Portfolio.Portfolio):
        self.portfolio = portfolio
        self.orders = []
        self.strategy = sorted(self.portfolio.strategy, key=lambda strategy: strategy.priority)
    def _queue(self,stock:Stock.Stock,date:pd.Timestamp,size,tag,price):
        if price <= 0:
            raise ValueError("Order price must be positive")
        if tag in {
            "signal",
            "direct",
            "proportion_loss",
            "proportion_profit",
        }:
            if abs(size) > 1:
                raise ValueError("Order weight must be between -1 and 1")
        if size == 0:
            return
        self.orders.append((
            stock,
            pd.Timestamp(date),
            size,
            tag,
            float(price)
        ))

    def addweight(self, stock, weight, date, price):
        self._queue(stock, date, weight, "signal", price)

    def adddirect(self, stock, volume, date, price):
        self._queue(stock, date, int(volume), "direct", price)

    def addproportion_loss(self, stock, parameter, date, price):
        self._queue(
            stock, date, parameter, "proportion_loss", price
        )

    def addproportion_profit(self, stock, parameter, date, price):
        self._queue(
            stock, date, parameter, "proportion_profit", price
        )

    def operate(self,date:pd.Timestamp):
        date = pd.Timestamp(date)
        pending = self.orders
        self.orders = []
        for stock, order_date, size, tag, price in pending:
            if order_date != date:
                continue
            realindex = stock.data.index.get_loc(date)
            closeprice = stock.closeprice(realindex)
            openprice = stock.openprice(realindex)
            lowprice = stock.lowprice(realindex)
            highprice = stock.highprice(realindex)
            if tag == "signal":
                if size > 0:
                    volume = Helper.volumetransformation(volume = self.portfolio.cash // price, ratio = size)
                    self.portfolio.buy(stock,date = date,volume = volume,price = price)
                else:
                    held = int(self.portfolio.transactions.loc[stock,"volume"])
                    volume = Helper.volumetransformation(held,abs(size))
                    self.portfolio.sell(stock,date = date,volume = volume,price = price)
            elif tag == "direct":
                if size > 0:
                    self.portfolio.buy(stock,date = date,volume = abs(int(size)),price = price)
                else:
                    self.portfolio.sell(stock,date = date, volume = abs(int(size)),price = price)
            elif tag == "proportion_loss":
                if size > 0:
                    volume = Helper.volumetransformation(volume = self.portfolio.cash // price, ratio = size)
                    if openprice <= price:
                        self.portfolio.buy(stock,date = date,volume = volume,price = price)
                    if lowprice <=price <= highprice:
                        self.portfolio.buy(stock,date = date,volume = volume,price = price)
                else:
                    volume = Helper.volumetransformation(volume = self.portfolio.transactions[stock,"volume"],ratio = abs(size))
                    if openprice <= price:
                        self.portfolio.sell(stock,date = date,volume = volume,price = price)
                    if lowprice <=price <= highprice:
                        self.portfolio.sell(stock,date = date,volume = volume,price = price)
            elif tag == "proportion_profit":
                if size >= 0:
                    buyingvolume = Helper.volumetransformation(volume=self.portfolio.cash // price, ratio=size)
                    if lowprice <= price <= highprice:
                        self.portfolio.buy(stock, date, price, volume=buyingvolume)
                    if openprice >= price:
                        self.portfolio.buy(stock, date, openprice, volume=buyingvolume)
                else:
                    volume = Helper.volumetransformation(volume=self.portfolio.transactions.loc[stock, "volume"],
                                                                ratio=abs(size))
                    if lowprice <= price <= highprice:
                        self.portfolio.sell(stock, date, price, volume=volume)
                    if openprice >= price:
                        self.portfolio.sell(stock, date, open, volume=volume) ##todo:add strategy counting system


    def runstrategy(self, date: pd.Timestamp):
        for strategy in self.strategy:
            if strategy.param[0] == "single":
                for st in self.portfolio.stocks:
                    strategy.applystrategy(strategy.functionparameter, [st], date)
            else:
                strategy.applystrategy(strategy.functionparameter, self.portfolio.stocks, date)

    def reset(self):
        self.orders = []

