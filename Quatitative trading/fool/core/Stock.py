import yfinance as yf
import sqlite3
import pandas as pd
from numbers import Integral
from curl_cffi import requests
from ..utils import Helper

session = requests.Session(impersonate='chrome')


class Stock:  ##TODO: check index calculation process, and add more needed indexes into consideration
    def __init__(self, index: str, name: str, data=None, databasename='stocks.db', engine=None, loaded=False,
                 table_name=None, database_activation=True):
        self.data = data
        self.symbol = index
        self.name = name  ## use as repr
        self.conn = (sqlite3.connect(databasename) if database_activation else None)
        self.related_index = []
        self.indexname = []
        self.timespan = None
        self.Engine = engine
        self.strategy = []
        self.loaded = False
        self.held_volume = 0
        self.price = 0
        self.table_name = table_name or name or index
        self.database_activation = database_activation

    ##add related index stock name to self.related_index
    def addrelated(self, related: list[Stock]):
        self.related_index.extend(related)

    # refresh timespan
    def anewtimespan(self, newtimespan):
        self.timespan = newtimespan

    ##commit current data to database
    def committodatabase(self):
        if self.conn is None or self.data is None:
            return
        self.data.to_sql(self.table_name, self.conn, if_exists='replace', index=True, index_label="Date")
        self.conn.commit()

    def download(self, timespan):  ##imput the string of time span, ##download new data (purely)
        data = yf.download(
            self.symbol,
            period=timespan,
            multi_level_index=False,
            auto_adjust=True,
            progress=True, session=session)
        if data is None or data.empty:
            raise RuntimeError(f'Stock {self.symbol} not available')
        self.data = data.sort_index()

    def loadfromdatabase(self,
                         database_activation=None):  ##load the stock data from stock.db, return False if there's now existing corresponding table
        if database_activation is None:
            database_activation = self.database_activation
        if database_activation:
            table_exists = self.conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                                             (self.table_name,)).fetchone()
            if table_exists is None:
                return False
            safe_table = self.table_name.replace('"', '""')
            data = pd.read_sql_query(
                f'SELECT * FROM "{safe_table}"',
                self.conn,
                parse_dates=["Date"],
                index_col="Date",
            )
            if data.empty:
                return False
            self.data = data.sort_index()
            self.loaded = True
            return True
        else:
            return False

    def update(self, start_date):  ##handle the case where the data is stale
        if self.data is None and not self.loadfromdatabase(self.database_activation):
            return False
        latest_date = self.data.index.max()
        earliest_date = self.data.index.min()
        changed = False
        next_date = latest_date + pd.Timedelta(days=1)
        today = pd.Timestamp.today().normalize()
        forwarddata = pd.DataFrame()
        if next_date <= today:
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
                    self.data = pd.concat([self.data, new_data]).sort_index()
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
                    self.data = pd.concat([self.data, forwarddata]).sort_index()
                changed = True
        return changed

    ## add stock data manually
    def adddata(self, data):
        self.data = data

    ##initialize stock data
    ##todo:solve data cache problem
    def initialize(self, timespan, refresh=False):
        self.timespan = timespan
        start_date = Helper.period_start(period=timespan)
        if self.data is None or self.data.empty:
            if self.database_activation:
                loaded = self.loadfromdatabase(database_activation=self.database_activation)
                if loaded:
                    if refresh and self.update(start_date):
                        self.committodatabase()
                        self.committodatabuffer()
                else:
                    self.download(timespan=timespan)
                    self.committodatabase()
                    self.committodatabuffer()
            elif self.Engine is not None:
                self.data = self.loadfromdatabuffer()
            else:
                raise RuntimeError(f"No available data for {self.symbol}")
        elif refresh and self.update(start_date):
            self.committodatabase()
            self.committodatabuffer()

    def committodatabuffer(self):
        if self.Engine is not None and self.data is not None:
            self.Engine.databuffer[self] = self.data.copy()

    def loadfromdatabuffer(self):
        return self.Engine.databuffer[self]

    ## add index data to self.data
    def addindex(self, name, indexdata: pd.Series):
        if name in self.data.columns:
            self.data[name] = indexdata.combine_first(self.data[name])
        else:  ##todo:finish stock class
            self.data = pd.concat([self.data, indexdata], axis=1)
            self.indexname.append(name)

    def addstrategy(self, strategy):
        self.strategy.append(strategy)

    def addvolume(self, amount):
        new_volume = self.held_volume + int(amount)
        if new_volume < 0:
            raise ValueError("stock position cannot become negative")
        self.held_volume = new_volume

    def _get_row(self, date: int):
        if self.data is None:
            raise RuntimeError(f"No data loaded for {self.symbol}")
        if not isinstance(date, Integral):
            raise TypeError("Date must be an integer row index")
        date = int(date)
        if date < 0:
            raise IndexError("Negative row indexes are not allowed")
        if date >= len(self.data):
            raise IndexError("Row index is outside the available data")
        return self.data.iloc[date]

    ##==========================================get data section
    def closeprice(self, date: int):
        return self._get_row(date)["Close"]

    def openprice(self, date: int):
        return self._get_row(date)["Open"]

    def highprice(self, date: int):
        return self._get_row(date)["High"]

    def lowprice(self, date: int):
        return self._get_row(date)["Low"]

    def volume(self, date: int):
        return self._get_row(date)["Volume"]

    def dif(self, date):
        return self._get_row(date)["DIF"]

    def dea(self, date):
        return self._get_row(date)["DEA"]

    def macd_value(self, date):
        return self._get_row(date)["MACD"]

    def goldencross(self, date) -> bool:
        return bool(self._get_row(date)["goldencross"])

    def deadcross(self, date) -> bool:
        return bool(self._get_row(date)["deadcross"])

    def ma(self, date, parameter):
        return self._get_row(date)[f"MA{parameter}"]

    def vma(self, date, parameter):
        return self._get_row(date)[f"VMA{parameter}"]

    def rsi(self, date, parameter=14):
        return self._get_row(date)[f"RSI{parameter}"]

    def indicator(self, date, column):
        return self._get_row(date)[column]

    def ema(self, date, parameter=20):
        return self.indicator(date, f"EMA{parameter}")

    def wma(self, date, parameter=20):
        return self.indicator(date, f"WMA{parameter}")

    def bollinger_middle(self, date, parameter=20):
        return self.indicator(date, f"BBM{parameter}")

    def bollinger_upper(self, date, parameter=20):
        return self.indicator(date, f"BBU{parameter}")

    def bollinger_lower(self, date, parameter=20):
        return self.indicator(date, f"BBL{parameter}")

    def bollinger_percent_b(self, date, parameter=20):
        return self.indicator(date, f"BBPB{parameter}")

    def bollinger_bandwidth(self, date, parameter=20):
        return self.indicator(date, f"BBW{parameter}")

    def atr(self, date, parameter=14):
        return self.indicator(date, f"ATR{parameter}")

    def natr(self, date, parameter=14):
        return self.indicator(date, f"NATR{parameter}")

    def donchian_upper(self, date, parameter=20):
        return self.indicator(date, f"DCU{parameter}")

    def donchian_middle(self, date, parameter=20):
        return self.indicator(date, f"DCM{parameter}")

    def donchian_lower(self, date, parameter=20):
        return self.indicator(date, f"DCL{parameter}")

    def keltner_upper(self, date, parameter=20):
        return self.indicator(date, f"KCU{parameter}")

    def keltner_middle(self, date, parameter=20):
        return self.indicator(date, f"KCM{parameter}")

    def keltner_lower(self, date, parameter=20):
        return self.indicator(date, f"KCL{parameter}")

    def stochastic_k(self, date, parameter=9):
        return self.indicator(date, f"STOCHK{parameter}")

    def stochastic_d(self, date, parameter=9):
        return self.indicator(date, f"STOCHD{parameter}")

    def stochastic_j(self, date, parameter=9):
        return self.indicator(date, f"STOCHJ{parameter}")

    def stochastic_rsi_k(self, date, parameter=14):
        return self.indicator(date, f"STOCHRSIK{parameter}")

    def stochastic_rsi_d(self, date, parameter=14):
        return self.indicator(date, f"STOCHRSID{parameter}")

    def williams_r(self, date, parameter=14):
        return self.indicator(date, f"WILLR{parameter}")

    def cci(self, date, parameter=20):
        return self.indicator(date, f"CCI{parameter}")

    def roc(self, date, parameter=12):
        return self.indicator(date, f"ROC{parameter}")

    def momentum(self, date, parameter=10):
        return self.indicator(date, f"MOM{parameter}")

    def adx(self, date, parameter=14):
        return self.indicator(date, f"ADX{parameter}")

    def plus_di(self, date, parameter=14):
        return self.indicator(date, f"PLUS_DI{parameter}")

    def minus_di(self, date, parameter=14):
        return self.indicator(date, f"MINUS_DI{parameter}")

    def aroon_up(self, date, parameter=25):
        return self.indicator(date, f"AROONU{parameter}")

    def aroon_down(self, date, parameter=25):
        return self.indicator(date, f"AROOND{parameter}")

    def aroon_oscillator(self, date, parameter=25):
        return self.indicator(date, f"AROONOSC{parameter}")

    def obv(self, date):
        return self.indicator(date, "OBV")

    def ad_line(self, date):
        return self.indicator(date, "AD")

    def adosc(self, date):
        return self.indicator(date, "ADOSC")

    def mfi(self, date, parameter=14):
        return self.indicator(date, f"MFI{parameter}")

    def cmf(self, date, parameter=20):
        return self.indicator(date, f"CMF{parameter}")

    def vwap(self, date):
        return self.indicator(date, "VWAP")

    def trix(self, date, parameter=15):
        return self.indicator(date, f"TRIX{parameter}")

    def trix_signal(self, date, parameter=15):
        return self.indicator(date, f"TRIXSIGNAL{parameter}")

    def tsi(self, date, parameter=25):
        return self.indicator(date, f"TSI{parameter}")

    def tsi_signal(self, date, parameter=25):
        return self.indicator(date, f"TSISIGNAL{parameter}")

    def awesome_oscillator(self, date, fast=5, slow=34):
        return self.indicator(date, f"AO{fast}_{slow}")

    def ultimate_oscillator(self, date):
        return self.indicator(date, "ULTOSC")

    def vortex_plus(self, date, parameter=14):
        return self.indicator(date, f"VORTEXP{parameter}")

    def vortex_minus(self, date, parameter=14):
        return self.indicator(date, f"VORTEXM{parameter}")

    def bop(self, date):
        return self.indicator(date, "BOP")

    def linear_regression(self, date, parameter=14):
        return self.indicator(date, f"LINEARREG{parameter}")

    def linear_regression_slope(self, date, parameter=14):
        return self.indicator(date, f"LINEARREGSLOPE{parameter}")

    def time_series_forecast(self, date, parameter=14):
        return self.indicator(date, f"TSF{parameter}")

    def daily_pct_change(self, date):
        return self._get_row(date)["Daily_pct_change"]

    def weekly_pct_change(self, date):
        return self._get_row(date)["Weekly_pct_change"]

    def monthly_pct_change(self, date):
        return self._get_row(date)["Monthly_pct_change"]

    def getheldvolume(self):
        return self.held_volume

    def getboughtprice(self):
        return self.Engine.portfolio.getboughtprice(self)

    def getboughtdate(self):
        return self.Engine.portfolio.getboughtdate(self)
