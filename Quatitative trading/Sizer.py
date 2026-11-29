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
            dtype = "float64",
        )
        self.cash = self.portfolio.cash
    def addweight(self,stock:Stock.Stock,weight:float,date:datetime.date):
        self.weight.loc[date,stock] += weight
    def buy(self,date:datetime.date,price:float):
        for stock in self.portfolio.stocks:
            if self.weight.loc[date,stock] >= 0:
                buyingvolume = Helper.volumetransformation(volume = self.cash // price, ratio = self.weight.loc[date,stock])
                self.portfolio.buy(stock,date,price,volume =buyingvolume )
            else:
                sellingvolume = Helper.volumetransformation(volume = self.cash // price, ratio = abs(self.weight.loc[date,stock]))
                self.portfolio.sell(stock,date,price,volume =sellingvolume )

