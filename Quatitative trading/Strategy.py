import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import Helper
import Stock
class Strategy:
    def __init__(self,stocks:list,portfolio:pd.DataFrame):
        self.stocks = stocks
        self.portfolio = portfolio
    def execute(self):
        for st in self.stocks:

    def strategy(self,stockdata = None):
        return
