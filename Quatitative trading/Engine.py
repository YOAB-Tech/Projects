import Stock
import Portfolio
import math
import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import re
import Helper
import random
import seaborn as sns
import matplotlib.pyplot as plt
from google.protobuf import timestamp
from matplotlib.font_manager import weight_dict
from matplotlib.style import available
class Engine:
    def __init__(self,portfolio:Portfolio):
        self.portfolio = portfolio
        self.cash = 0
        self.__initialcash = self.cash
    def addCash(self,amount):
        self.cash +=amount
        self.__initialcash += amount
