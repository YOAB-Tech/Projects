import Stock
import Helper
import math
import yfinance as yf
import pandas as pd
import Helper
import matplotlib.pyplot as plt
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
    def addStock(self,stock):
        self.stocks.append(stock)




