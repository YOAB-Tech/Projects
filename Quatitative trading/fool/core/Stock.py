from __future__ import annotations

import yfinance as yf
import sqlite3
import numpy as np
import pandas as pd
from numbers import Integral
from typing import Any, TYPE_CHECKING
from curl_cffi import requests
from ..utils import Helper

if TYPE_CHECKING:
    from .Engine import Engine

session = requests.Session(impersonate='chrome')


class Stock:
    def __init__(
            self,
            index: str,
            name: str,
            data: pd.DataFrame | None = None,
            databasename: str = 'stocks.db',
            engine: Engine | None = None,
            loaded: bool = False,
            table_name: str | None = None,
            database_activation: bool = True,
    ):
        self.data = data
        self._column_cache: dict[str, pd.Series] = {}
        self._array_cache: dict[str, np.ndarray] = {}
        self._date_position_cache: dict[pd.Timestamp, int] | None = None
        # Consecutive strategy calls reuse the same engine date for a stock.
        # Keep that lookup so every strategy does not convert and hash it again.
        self._last_lookup_date: pd.Timestamp | None = None
        self._last_lookup_position = -1
        self.symbol = index
        self.name = name  ## use as repr
        self.conn = (sqlite3.connect(databasename) if database_activation else None)
        self.related_index = []
        self.indexname = []
        self.timespan = None
        self.Engine = engine
        self.start_date = None
        self.end_date = None
        self.strategy = []
        self.loaded = False
        self.attributes: dict[str, Any] = {}
        self.held_volume = 0
        self.price = 0
        self.table_name = table_name or name or index
        self.database_activation = database_activation

    ##add related index stock name to self.related_index
    def addrelated(self, related: list[Stock]) -> None:
        self.related_index.extend(related)

    def setattribute(self, name: str, value: Any) -> None:
        self.attributes[name] = value

    def getattribute(self, name: str) -> Any:
        return self.attributes[name]

    def checkattribute(self, name:str) -> bool:
        return name in self.attributes.keys()

    def deleteattribute(self, name:str) -> None:
        self.attributes.pop(name)

    def _normalize_boolean_columns(self):
        if self.data is None:
            return

        for column in ("goldencross", "deadcross"):
            if column in self.data.columns:
                self.data[column] = (
                    self.data[column]
                    .fillna(False)
                    .astype(bool)
                )
        self._clear_data_caches()

    def _column(self, name: str) -> pd.Series:
        """Cache a column Series for fast scalar reads without changing data."""
        series = self._column_cache.get(name)
        if series is None:
            series = self.data[name]
            self._column_cache[name] = series
        return series

    def _array(self, name: str) -> np.ndarray:
        """Cache a column's underlying values for fast numeric scalar reads."""
        values = self._array_cache.get(name)
        if values is None:
            values = self.data[name].to_numpy(copy=False)
            self._array_cache[name] = values
        return values

    def _clear_data_caches(self) -> None:
        self._column_cache.clear()
        self._array_cache.clear()
        self._date_position_cache = None
        self._last_lookup_date = None
        self._last_lookup_position = -1

    def latest_price(self, column: str, date: pd.Timestamp) -> float:
        """Return the latest value at or before ``date`` using a cached Series."""
        if (
            date is self._last_lookup_date
            or (
                isinstance(date, pd.Timestamp)
                and self._last_lookup_date is not None
                and date == self._last_lookup_date
            )
        ) and self._last_lookup_position >= 0:
            return float(self._array(column)[self._last_lookup_position])
        series = self._column(column)
        position = series.index.searchsorted(pd.Timestamp(date), side="right") - 1
        if position < 0:
            return float("nan")
        return float(series.iat[position])

    def column_values(self, column: str) -> np.ndarray:
        """Return cached read-only numeric values for an indicator column."""
        return self._array(column)
    # refresh timespan
    def anewtimespan(self, newtimespan: str | None) -> None:
        self.timespan = newtimespan

    ##commit current data to database
    def committodatabase(self) -> None:
        if self.conn is None or self.data is None or self.data.empty:
            return
        self.data.to_sql(self.table_name, self.conn, if_exists='replace', index=True, index_label="Date")
        self.conn.commit()

    def download(self, timespan: str) -> None:  ##imput the string of time span, ##download new data (purely)
        data = yf.download(
            self.symbol,
            period=timespan,
            multi_level_index=False,
            auto_adjust=True,
            progress=True, session=session)
        if data is None or data.empty:
            raise RuntimeError(f'Stock {self.symbol} not available')
        self.data = data.sort_index()
        self._clear_data_caches()

    def download_range(self, start_date, end_date):
        data = yf.download(
            self.symbol,
            start=pd.Timestamp(start_date),
            end=pd.Timestamp(end_date) + pd.Timedelta(days=1),
            multi_level_index=False,
            auto_adjust=True,
            progress=False,
            session=session,
        )

        if data is None or data.empty:
            raise RuntimeError(
                f"Stock {self.symbol} not available for "
                f"{start_date} to {end_date}"
            )

        self.data = data.sort_index()
        self._clear_data_caches()

    def getiindex(self, date: pd.Timestamp) -> int:
        if self.data is None:
            raise RuntimeError(f'Stock {self.symbol} not available')
        timestamp = date if isinstance(date, pd.Timestamp) else pd.Timestamp(date)
        if (
            timestamp is self._last_lookup_date
            or (
                self._last_lookup_date is not None
                and timestamp == self._last_lookup_date
            )
        ):
            if self._last_lookup_position < 0:
                raise KeyError(timestamp)
            return self._last_lookup_position
        if self.data.empty:
            raise RuntimeError(f'Stock {self.symbol} not available')
        positions = self._date_positions()
        if positions is not None:
            position = positions.get(timestamp, -1)
            self._last_lookup_date = timestamp
            self._last_lookup_position = position
            if position < 0:
                raise KeyError(timestamp)
            return int(position)
        location = self.data.index.get_loc(timestamp)
        if not isinstance(location, Integral):
            raise ValueError(f"Date {date} does not identify a unique row for {self.symbol}")
        position = int(location)
        self._last_lookup_date = timestamp
        self._last_lookup_position = position
        return position

    def _date_positions(self):
        """Cache unique trading-date row positions; fall back if non-unique."""
        if self.data is None or self.data.empty:
            return None
        if self._date_position_cache is None:
            if self.data.index.is_unique:
                self._date_position_cache = {
                    timestamp: position
                    for position, timestamp in enumerate(self.data.index)
                }
            else:
                return None
        return self._date_position_cache

    def hasdate(self, date: pd.Timestamp) -> bool:
        """Fast membership check equivalent to ``date in self.data.index``."""
        if self.data is None:
            return False
        timestamp = date if isinstance(date, pd.Timestamp) else pd.Timestamp(date)
        if (
            timestamp is self._last_lookup_date
            or (
                self._last_lookup_date is not None
                and timestamp == self._last_lookup_date
            )
        ):
            return self._last_lookup_position >= 0
        if self.data.empty:
            return False
        positions = self._date_positions()
        if positions is not None:
            position = positions.get(timestamp, -1)
            self._last_lookup_date = timestamp
            self._last_lookup_position = position
            return position >= 0
        return timestamp in self.data.index


    def loadfromdatabase(self,
                         database_activation: bool | None = None) -> bool:  ##load the stock data from stock.db, return False if there's now existing corresponding table
        if database_activation is None:
            database_activation = self.database_activation
        connection = self.conn
        if not database_activation or connection is None:
            return False
        table_exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (self.table_name,),
        ).fetchone()
        if table_exists is None:
            return False
        safe_table = self.table_name.replace('"', '""')
        data = pd.read_sql_query(
            f'SELECT * FROM "{safe_table}"',
            connection,
            parse_dates=["Date"],
            index_col="Date",
        )
        if data.empty:
            return False
        self.data = data.sort_index()
        self._clear_data_caches()
        self.loaded = True
        return True

    def update(self, start_date, end_date = None) -> bool:  ##handle the case where the data is stale
        if self.data is None and not self.loadfromdatabase(self.database_activation):
            return False
        if self.data is None or self.data.empty:
            return False
        data = self.data
        latest_date = data.index.max()
        earliest_date = data.index.min()
        changed = False
        next_date = latest_date + pd.Timedelta(days=1)
        target_end = (
            pd.Timestamp(end_date).normalize()
            if end_date is not None
            else pd.Timestamp.today().normalize()
        )
        if next_date <= target_end:
            new_data = yf.download(
                self.symbol,
                start=next_date,
                end=(target_end + pd.Timedelta(days=1)),
                multi_level_index=False,
                auto_adjust=True,
                progress=False,
                session=session,
            )
            if not new_data.empty:
                new_data = new_data[new_data.index > latest_date]
                if not new_data.empty:
                    data = pd.concat([data, new_data])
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
                    data = pd.concat([data, forwarddata])
                    changed = True
        if changed:
            self.data = data.sort_index()
            self._clear_data_caches()
        return changed

    ## add stock data manually
    def adddata(self, data: pd.DataFrame) -> None:
        self.data = data
        self._clear_data_caches()

    ##initialize stock data

    def initialize(self, timespan = None, start_date = None, end_date = None, refresh: bool = True, warmup_days = 300) -> None:
        self.timespan = timespan
        self.start_date = (
            pd.Timestamp(start_date) - pd.Timedelta(days=warmup_days)
            if start_date is not None
            else None
        )
        self.end_date = (
            pd.Timestamp(end_date)
            if end_date is not None
            else pd.Timestamp.today().normalize()
        )
        start_date_timespan = Helper.period_start(period=timespan) if timespan else self.start_date
        last_date = start_date_timespan
        if self.start_date and last_date >= self.start_date:
            last_date = self.start_date
        if self.data is None or self.data.empty:
            if self.database_activation:
                loaded = self.loadfromdatabase(database_activation=self.database_activation)
                if loaded:
                    if refresh and self.update(last_date):
                        self.committodatabase()
                        self.committodatabuffer()
                else:
                    if timespan is not None:
                        self.download(timespan=timespan)
                    else:
                        self.download_range(start_date = self.start_date, end_date = pd.Timestamp.today())
                    self.committodatabase()
                    self.committodatabuffer()
            elif self.Engine is not None:
                self.data = self.loadfromdatabuffer()
            else:
                raise RuntimeError(f"No available data for {self.symbol}")
        elif refresh and self.update(last_date):
            self.committodatabase()
            self.committodatabuffer()
        if self.data is None or self.data.empty:
            raise RuntimeError(f"No available data for {self.symbol}")

    def committodatabuffer(self) -> None:
        if self.Engine is not None and self.data is not None:
            self.Engine.databuffer[self] = self.data.copy()

    def loadfromdatabuffer(self) -> pd.DataFrame:
        if self.Engine is None:
            raise ValueError(f"No available data for {self.symbol}")
        data = self.Engine.databuffer.get(self)
        if data is None:
            raise ValueError(f"No buffered data for {self.symbol}")
        return data

    ## add index data to self.data
    def addindex(self, name: str, indexdata: pd.Series) -> None:
        if self.data is None:
            return
        if name in self.data.columns:
            self.data[name] = indexdata.combine_first(self.data[name])
        else:
            self.data = pd.concat([self.data, indexdata], axis=1)
            self.indexname.append(name)
        self._clear_data_caches()

    def addstrategy(self, strategy) -> None:
        self.strategy.append(strategy)

    def addvolume(self, amount: int) -> None:
        new_volume = self.held_volume + int(amount)
        if new_volume < 0:
            raise ValueError("stock position cannot become negative")
        self.held_volume = new_volume

    def _get_row(self, date: int) -> pd.Series:
        if self.data is None or self.data.empty:
            raise RuntimeError(f"No data loaded for {self.symbol}")
        if not isinstance(date, Integral):
            raise TypeError("Date must be an integer row index")
        date = int(date)
        if date < 0:
            raise IndexError("Negative row indexes are not allowed")
        if date >= len(self.data):
            raise IndexError("Row index is outside the available data")
        return self.data.iloc[date]

    def _scalar(self, column: str, date: int):
        """Fast scalar lookup through a cached column Series."""
        values = self._array_cache.get(column)
        if values is not None and type(date) is int and 0 <= date < len(values):
            return values[date]
        data = self.data
        if data is None or len(data) == 0:
            raise RuntimeError(f"No data loaded for {self.symbol}")
        if not isinstance(date, Integral):
            raise TypeError("Date must be an integer row index")
        date = int(date)
        if date < 0 or date >= len(data):
            raise IndexError("Row index is outside the available data")
        return self._array(column)[date]

    ##==========================================get data section
    def closeprice(self, date: int) -> float:
        return float(self._scalar("Close", date))

    def openprice(self, date: int) -> float:
        return float(self._scalar("Open", date))

    def highprice(self, date: int) -> float:
        return float(self._scalar("High", date))

    def lowprice(self, date: int) -> float:
        return float(self._scalar("Low", date))

    def volume(self, date: int) -> int:
        return int(self._scalar("Volume", date))

    def dif(self, date):
        return self._scalar("DIF", date)

    def dea(self, date):
        return self._scalar("DEA", date)

    def macd_value(self, date):
        return self._scalar("MACD", date)

    def goldencross(self, date) -> bool:
        return bool(self._scalar("goldencross", date))

    def deadcross(self, date) -> bool:
        return bool(self._scalar("deadcross", date))

    def ma(self, date, parameter):
        return self._scalar(f"MA{parameter}", date)

    def vma(self, date, parameter):
        return self._scalar(f"VMA{parameter}", date)

    def rsi(self, date, parameter=14):
        return self._scalar(f"RSI{parameter}", date)

    def indicator(self, date, column):
        return self._scalar(column, date)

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
        return self._scalar("Daily_pct_change", date)

    def weekly_pct_change(self, date):
        return self._scalar("Weekly_pct_change", date)

    def monthly_pct_change(self, date):
        return self._scalar("Monthly_pct_change", date)

    def getheldvolume(self) -> int:
        return self.held_volume

    def getboughtprice(self) -> float:
        if self.Engine is None:
            raise RuntimeError(f"No engine attached to {self.symbol}")
        return float(self.Engine.portfolio.getboughtprice(self))

    def getboughtdate(self) -> pd.Timestamp:
        if self.Engine is None:
            raise RuntimeError(f"No engine attached to {self.symbol}")
        return pd.Timestamp(self.Engine.portfolio.getboughtdate(self))

    def getprofitpct(self, date:int) -> float:
        if self.Engine is None:
            raise RuntimeError(f"No engine attached to {self.symbol}")
        closeprice = self.closeprice(date)
        boughtprice = self.getboughtprice()
        if boughtprice <=0:
            return 0
        return round((closeprice - boughtprice) / boughtprice,4)
