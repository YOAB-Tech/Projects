from __future__ import annotations
import pandas as pd
from ..utils import Helper
from . import Stock


class Portfolio:
    def __init__(self, stocks=None):
        self.stocks = list(stocks or [])
        self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
            "totalprice": pd.Series(dtype="float64"),
        })
        self.timespan = None
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"),  ##flunctuating profit
            "realizedprofit": pd.Series(dtype="float64"),  ##the profit obtained from selling
        })
        self.equity_curve = pd.DataFrame(columns=["cash", "position_value", "portfolio_value", "profit", "returnrate"])
        self.initialcash = 0
        self.cash = 0.0
        self.commission = 0.0
        self.settlement_mode = "t+1"
        self.indexstock = None
        self.startdate : pd.Timestamp =  pd.Timestamp.today()
        self.totalprofit = 0.0
        self.commissioncost = 0.0
        self.strategy = []
        self.all_dates = None

    ## add stocks into portfolio
    def addStock(self, stock):
        self.stocks.append(stock)

    def setcommision(self, commission):
        self.commission = commission

    def set_settlement_mode(self, mode: str) -> None:
        normalized = mode.lower()
        if normalized not in {"t+0", "t+1"}:
            raise ValueError("settlement mode must be 't+0' or 't+1'")
        self.settlement_mode = normalized

    def can_close_position(self, stock, date: pd.Timestamp) -> bool:
        if self.transactions.loc[stock, "volume"] <= 0:
            return False
        if self.settlement_mode == "t+1":
            if pd.Timestamp(date) <= self.getboughtdate(stock):
                return False
        return True

    def settimespan(self, timespan: str):
        self.timespan = timespan
        self.startdate = Helper.period_start(timespan)

    ##setting cash
    def initialize(self, timespan=None, refresh=False):
        if timespan is not None:
            self.settimespan(timespan)
        if self.timespan is None:
            raise ValueError("timespan not set")
        for stock in self.stocks:
            stock.initialize(timespan=self.timespan, refresh=refresh)
            self.transactions.loc[stock] = [0.0, 0, pd.Timestamp.today().normalize(), 0.0, 0.0]
        seen = set()
        unique_indexes = []
        for stock in self.stocks:
            for index_stock in stock.related_index:
                if id(index_stock) not in seen:
                    seen.add(id(index_stock))
                    unique_indexes.append(index_stock)
        for index_stock in unique_indexes:
            index_stock.initialize(timespan=self.timespan, refresh=refresh)
        self.indexstock = unique_indexes
        self.all_dates = sorted(
            {
                date
                for stock in self.stocks
                for date in stock.data.index
                if date >= self.startdate
            }
        )
        if not self.all_dates:
            raise ValueError("No trading dates available")

    def setcash(self, cash):
        self.cash = cash
        self.initialcash = cash

    def getprofit(self, date: pd.Timestamp):
        return self.equity_curve.loc[date, "profit"]

    def getposition_value(self, date: pd.Timestamp):
        return self.equity_curve.loc[date, "position_value"]

    def getportfolio_value(self, date: pd.Timestamp):
        return self.equity_curve.loc[date, "portfolio_value"]

    def buy(self, stock, volume: int, price: float, date: pd.Timestamp, show=False) -> bool:
        volume = int(volume)
        price = float(price)
        if volume <= 0 or price <= 0:
            return False
        gross_cost = volume * price
        commission = self.commission * gross_cost
        if self.cash + 1e-9 < gross_cost + commission:
            return False
        commission = self.commission * price * volume
        self.commissioncost += commission
        self.cash -= (price * volume + commission)
        sn = stock
        ## modifying transactions
        newrow = {"name": stock.name, "date": date, "price": price, "volume": volume,
                  "buy": True}
        self.operations.loc[len(self.operations)] = [
            newrow["name"],
            newrow["date"],
            newrow["price"],
            newrow["volume"],
            newrow["buy"],
            price * volume,
        ]
        old_volume = self.transactions.loc[sn, "volume"]
        old_price = self.transactions.loc[sn, "averageprice"]
        self.transactions.loc[sn, "volume"] += volume
        self.transactions.loc[sn, "averageprice"] = (
                                                            old_price * old_volume
                                                            + gross_cost
                                                            + commission
                                                    ) / (old_volume + volume)
        self.transactions.loc[sn, "date"] = date ##todo:solve bought date issue
        name = stock.name
        actualdate = date
        if show:
            print(f"Buy {name} at {actualdate}, {volume} in price {price}, total price {volume * price + commission}")
            print(self.totalprofit)
        stock.addvolume(volume)
        return True

    def sell(self, stock, date: int, price: float, volume: int, show=False) -> bool:
        if volume == 0:
            return False
        sn = stock
        if volume > self.transactions.loc[sn, "volume"]:
            if show:
                print("volume exceeds")
            return False
        commission = self.commission * price * volume
        self.commissioncost += commission
        self.cash += (price * volume - commission)
        newrow = {"name": stock.name, "date": date, "price": price, "volume": volume, "buy": False}
        self.operations.loc[len(self.operations)] = [
            newrow["name"],
            newrow["date"],
            newrow["price"],
            newrow["volume"],
            newrow["buy"],
            -price * volume,
        ]
        old_volume = self.transactions.loc[sn, "volume"]
        old_price = self.transactions.loc[sn, "averageprice"]
        realized = (
                (price - old_price) * volume - commission
        )
        self.transactions.loc[sn, "realizedprofit"] += realized
        self.transactions.loc[sn, "volume"] -= volume
        if volume == old_volume:
            self.transactions.loc[sn, "averageprice"] = 0
        name = stock.name
        actualdate = date
        if show:
            print(f"Sell {name} at {actualdate}, {volume} in price {price}, total price {volume * price}")
            print(f"Current profit{int(self.totalprofit)}, {int(self.cash)}remains")
        stock.addvolume(-volume)
        return True

    def reset(self):
        self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
            "totalprice": pd.Series(dtype="float64"),
        })
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"),
            "realizedprofit": pd.Series(dtype="float64"),
        })
        for stock in self.stocks:
            stock.held_volume = 0
            stock.attributes.clear()
        self.equity_curve = pd.DataFrame(columns=["cash", "position_value", "portfolio_value", "profit", "returnrate"])
        self.cash = self.initialcash
        self.totalprofit = 0
        self.commissioncost = 0

    def addstrategy(self, strategy):
        self.strategy.append(strategy)

    def getboughtdate(self, stock):
        return self.transactions.loc[stock, "date"]

    def getboughtprice(self, stock):
        return self.transactions.loc[stock, "averageprice"]

    def record_equity(self, date):
        date = pd.Timestamp(date)
        position_value = 0.0
        unrealized_profit = 0.0
        for stock in self.stocks:
            volume = int(self.transactions.loc[stock, "volume"])
            if volume <= 0:
                self.transactions.loc[stock, "unrealizedprofit"] = 0.0
                continue
            prices = stock.data.loc[:date,"Close"]
            if prices.empty:
                continue
            close = float(prices.iloc[-1])
            averageprice = float(
                self.transactions.loc[stock, "averageprice"]
            )
            unrealized = (close - averageprice) * volume
            self.transactions.loc[stock, "unrealizedprofit"] = unrealized
            position_value += close * volume
            unrealized_profit += unrealized
        realized_profit = float(
            self.transactions["realizedprofit"].sum()
        )
        self.totalprofit = realized_profit + unrealized_profit
        portfolio_value = self.cash + position_value
        self.equity_curve.loc[date] = [
            self.cash,
            position_value,
            portfolio_value,
            portfolio_value - self.initialcash,
            (portfolio_value - self.initialcash) / self.initialcash if self.initialcash else 0.0,
        ]
        return

