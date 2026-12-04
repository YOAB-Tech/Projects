import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import Helper
session = requests.Session(impersonate='chrome')
class Stock: ##TODO: check index calculation process, and add more needed indexes into consideration
    def __init__(self,index:str,name : str,data = None, databasename = 'stocks.db',engine = None, loaded = False,table_name = None,database_activation = True):
        self.data = data
        self.symbol = index
        self.name = name ## use as repr
        self.conn = (sqlite3.connect(databasename)if database_activation else None)
        self.related_index = []
        self.indexname = []
        self.timespan = None
        self.Engine = engine
        self.strategy = []
        self.loaded = False
        self.held_volume = 0
        self.table_name = table_name or name or index
        self.database_activation = database_activation
    ##add related index stock name to self.related_index
    def addrelated(self,related:list[Stock]):
        self.related_index.extend(related)
    #refresh timespan
    def anewtimespan(self,newtimespan):
        self.timespan = newtimespan
    ##commit current data to database
    def committodatabase(self):
        if self.conn is None or self.data is None:
            return
        self.data.to_sql(self.symbol, self.conn, if_exists='replace', index = True, index_label="Date")
        self.conn.commit()
    def download(self,timespan):##imput the string of time span, ##download new data (purely)
        data = yf.download(
            self.symbol,
            period=timespan,
            multi_level_index=False,
            auto_adjust=True,
            progress=True,session = session)
        if data is None or data.empty:
            raise RuntimeError(f'Stock {self.symbol} not available')
        self.data = data.sort_index()
    def loadfromdatabase(self,database_activation): ##load the stock data from stock.db, return False if there's now existing corresponding table
        if database_activation:
            table_exists = self.conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (self.symbol,)).fetchone()
            if table_exists is None:
                return False
            data = pd.read_sql_query(
                f'SELECT * FROM {self.symbol}',
                self.conn,
                parse_dates = ["Date"],
                index_col = "Date",
            )
            if data.empty:
                return False
            self.data = data.sort_index()
            self.loaded = True
            return True
        else:
            return False
    def update(self,start_date):  ##handle the case where the data is stale
        if self.data is None and not self.loadfromdatabase():
            return False
        latest_date = self.data.index.max()
        earliest_date= self.data.index.min()
        changed = False
        next_date = latest_date + pd.Timedelta(days=1)
        today = pd.Timestamp.today().normalize()
        forwarddata = pd.DataFrame()
        if next_date<=today:
            new_data = yf.download(
                self.symbol,
                start=next_date,
                end=(today + pd.Timedelta(days=1)),
                multi_level_index=False,
                auto_adjust=True,
                progress=False,
                session=session,
            )
            if not new_data.empty:
                new_data = new_data[new_data.index > latest_date]
                if not new_data.empty:
                    self.data = pd.concat([self.data,new_data]).sort_index()
                changed = True
        startdate = pd.Timestamp(start_date)
        if startdate < earliest_date:
            forwarddata = yf.download(
                self.symbol,
                start=startdate,
                end=earliest_date,
                multi_level_index=False,
                auto_adjust=True,
                progress=False,
                session=session,
            )
            if not forwarddata.empty:
                forwarddata = forwarddata[forwarddata.index < earliest_date]
                if not forwarddata.empty:
                    self.data = pd.concat([self.data,forwarddata]).sort_index()
                changed = True
        return changed
    ## add stock data manually
    def adddata(self,data):
        self.data = data
    ##initialize stock data
    ##todo:solve data cache problem
    def initialize(self,timespan,refresh = False):
        start_date = Helper.period_start(period = timespan)
        if self.database_activation:
            loaded = self.loadfromdatabase(database_activation=self.database_activation)
            if loaded:
                self.update(start_date = start_date)
                self.committodatabase()
                self.committodatabuffer()
            else:
                self.download(timespan = timespan)
                self.committodatabase()
                self.committodatabuffer()
        else:
            self.data = self.loadfromdatabuffer
        
    def committodatabuffer(self):
        self.Engine.databuffer[self] = self.data
    def loadfromdatabuffer(self):
        return self.Engine.databuffer[self]
    ## add index data to self.data
    def addindex(self,name,indexdata:pd.Series):
        if name in self.data.columns:
            self.data[name] = indexdata.combine_first(self.data[name])
        else: ##todo:finish stock class
            self.data = pd.concat([self.data,indexdata],axis = 1)
            self.indexname.append(name)
    ## use calculation_function passed in to add index data to self.data, the parameter is strictly 2, data and timespan
    def calculateindex(self,name, calculation_function):
        self.addindex(name = name,indexdata=calculation_function(self.data,timespan = self.timespan))
    def addstrategy(self,strategy):
        self.strategy.append(strategy)

    def addvolume(self, amount):
        new_volume = self.held_volume + int(amount)
        if new_volume < 0:
            raise ValueError("stock position cannot become negative")
        self.held_volume = new_volume
    ##==========================================get data section
    def closeprice(self,date:int):
        return self.data.iloc[date]["Close"]
    def openprice(self,date:int):
        return self.data.iloc[date]["Open"]
    def highprice(self,date:int):
        return self.data.iloc[date]["High"]
    def lowprice(self,date:int):
        return self.data.iloc[date]["Low"]
    def volume(self,date:int):
        return self.data.iloc[date]["Volume"]
    def dif(self,date):
        return self.data.iloc[date]["DIF"]
    def dea(self,date):
        return self.data.iloc[date]["DEA"]
    def goldencross(self,date)->bool:
        return self.data.iloc[date]["GoldenCross"]
    def deadcross(self,date)->bool:
        return self.data.iloc[date]["DeadCross"]
    def ma(self,date,parameter):
        return self.data.iloc[date][f"MA{parameter}"]
    def vma(self,date,parameter):
        return self.data.iloc[date][f"VMA{parameter}"]
    def daily_pct_change(self,date):
        return self.data.iloc[date]["Daily_pct_change"]
    def weekly_pct_change(self,date):
        return self.data.iloc[date]["Weekly_pct_change"]
    def monthly_pct_change(self,date):
        return self.data.iloc[date]["Monthly_pct_change"]
    ##=================================================built in calculate index functions =================================================
    def calculateMACD(self,macd = [10,23,8],start_timestamp = None, warmup = 200):
        self.data = self.data.sort_index()
        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = self.data.index.searchsorted(start_time, side="left")
        if start_pos >= len(self.data):
            return self.data.iloc[0:0].copy()
        calculation_start = max(0, start_pos - warmup)
        calculation_data = self.data.iloc[calculation_start:].copy()
        close = calculation_data["Close"]
        volume = calculation_data["Volume"]
        if len(macd)!=3:
            raise ValueError("MACD requires 3 factors")
        ema_fast = close.ewm(span = macd[0], adjust = False).mean()
        ema_slow = close.ewm(span = macd[1], adjust = False).mean()
        dif = ema_fast - ema_slow
        dea = dif.ewm(span = macd[2], adjust = False).mean()
        calculation_data["DIF"] = dif
        calculation_data["DEA"] = dea
        calculation_data["MACD"] = 2 * (dif-dea)
        calculation_data["goldencross"] = (
        (dif > dea) & (dif.shift(1) <= dea.shift(1))
        )
        calculation_data["deadcross"] = (
        (dif < dea) & (dif.shift(1) >= dea.shift(1))
        )
        for column in ("goldencross", "deadcross"):
            if column in self.data.columns:
                self.data[column] = (
                    self.data[column]
                    .fillna(False)
                    .astype(bool)
                )
        result = calculation_data.iloc[start_pos - calculation_start:].copy()
        for column in result.columns:
            self.data.loc[result.index, column] = result[column]
        self.indexname.append("macd")
        return result
    def calculateMA(self,ma = [5,20],start_timestamp = None, warmup = 200):
        self.data = self.data.sort_index()
        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = self.data.index.searchsorted(start_time, side="left")
        if start_pos >= len(self.data):
            return self.data.iloc[0:0].copy()
        calculation_start = max(0, start_pos - warmup)
        calculation_data = self.data.iloc[calculation_start:].copy()
        close = calculation_data["Close"]
        volume = calculation_data["Volume"]
        for p in ma:
            calculation_data[f"MA{p}"] = close.rolling(window = p).mean()
        result = calculation_data.iloc[start_pos - calculation_start:].copy()
        for column in result.columns:
            self.data.loc[result.index, column] = result[column]
        self.indexname.append("ma")
        return result
    def calculateVMA(self,vma = [5,20],start_timestamp = None, warmup = 200):
        self.data = self.data.sort_index()
        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = self.data.index.searchsorted(start_time, side="left")
        if start_pos >= len(self.data):
            return self.data.iloc[0:0].copy()
        calculation_start = max(0, start_pos - warmup)
        calculation_data = self.data.iloc[calculation_start:].copy()
        close = calculation_data["Close"]
        volume = calculation_data["Volume"]
        for p in vma:
            calculation_data[f"VMA{p}"] = volume.rolling(window = p).mean()
        result = calculation_data.iloc[start_pos - calculation_start:].copy()
        for column in result.columns:
            self.data.loc[result.index, column] = result[column]
        self.indexname.append("vma")
        return result
    def calculatePCTCHANGE(self,start_timestamp = None, warmup = 200):
        self.data = self.data.sort_index()
        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = self.data.index.searchsorted(start_time, side="left")
        if start_pos >= len(self.data):
            return self.data.iloc[0:0].copy()
        calculation_start = max(0, start_pos - warmup)
        calculation_data = self.data.iloc[calculation_start:].copy()
        close = calculation_data["Close"]
        volume = calculation_data["Volume"]
        calculation_data["Daily_pct_change"] = round(
            (calculation_data["Close"] - calculation_data["Close"].shift(1)) / calculation_data["Close"].shift(1), 2)
        calculation_data["Monthly_pct_change"] = round(
            (calculation_data["Close"] - calculation_data["Close"].shift(30)) / calculation_data["Close"].shift(30), 2)
        calculation_data["Weekly_pct_change"] = round(
            (calculation_data["Close"] - calculation_data["Close"].shift(7)) / calculation_data["Close"].shift(7), 2)
        result = calculation_data.iloc[start_pos - calculation_start:].copy()
        for column in result.columns:
            self.data.loc[result.index, column] = result[column]
        self.indexname.append("pct_change")
        return result