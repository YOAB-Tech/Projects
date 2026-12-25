import pandas as pd
from ..core import Stock
from . import Sizer


class Strategy:
    phase = "entry"
    scope = None

    def accepts(self, stock):
        if self.scope is None:
            return True
        scope = (self.scope,) if isinstance(self.scope, str) else self.scope
        return not stock.tags.isdisjoint(scope)

    def __init__(self, name: str):
        self.sizer = None
        self.name = name
        self.strategy_id = type(self).__name__
        self.strategy_version = str(getattr(type(self), "version", "1"))
        self.juncture = "open" #open, middle, close
        self.param = ("single", "signal")
        self.functionparameter = {}
        self.sizerparameter = {}
        self.priority = 0
        ## single, global -- signal, direct, limit

    def __repr__(self):
        return f"Strategy {self.name}, param{self.param}, functionparameter{self.functionparameter}, sizerparameter{self.sizerparameter}"

    def addsizer(self, sizer: Sizer.Sizer):
        self.sizer = sizer

    def applystrategy(self, parameter: dict, product: list[Stock.Stock], date: pd.Timestamp):
        return None

    def reset(self):
        return None

    def adjustfunctionparameter(self,parametername:str,value):
        if parametername not in self.functionparameter:
            return
        else:
            self.functionparameter[parametername] = value

    def adjustsizerparameter(self,parametername:str,value):
        if parametername not in self.sizerparameter:
            return
        else:
            self.sizerparameter[parametername] = value

    def calculatedate(self, date: pd.Timestamp, days: int):
        return date - pd.Timedelta(days=days)

    def getiindex(self,stock: Stock.Stock,date: pd.Timestamp):
        if stock.data is None:
            return None
        return stock.getiindex(date)

    def order(self, stock: Stock.Stock, date: pd.Timestamp, price: float, volume=0, parameter=0.0, on_fill=None):
        if self.sizer is None or not self.accepts(stock):
            return False
        attribution = {
            "strategy_id": self.strategy_id,
            "strategy_name": self.name,
            "strategy_version": self.strategy_version,
            "order_phase": self.phase,
        }
        if self.param[1] == "signal":
            queued = self.sizer.addweight(stock, parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        elif self.param[1] == "direct":
            queued = self.sizer.adddirect(stock, volume, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        elif self.param[1] == "proportion_loss":
            queued = self.sizer.addproportion_loss(stock, parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        elif self.param[1] == "proportion_profit":
            queued = self.sizer.addproportion_profit(stock, parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        else:
            return False

        return queued

    def close(self, stock: Stock.Stock, date: pd.Timestamp, price: float, volume=0, parameter=0.0, on_fill=None):
        if self.sizer is None or not self.accepts(stock):
            return False
        attribution = {
            "strategy_id": self.strategy_id,
            "strategy_name": self.name,
            "strategy_version": self.strategy_version,
            "order_phase": self.phase,
        }
        if self.param[1] == "signal":
            queued = self.sizer.addweight(stock, -parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        elif self.param[1] == "direct":
            queued = self.sizer.adddirect(stock, -volume, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        elif self.param[1] == "proportion_loss":
            queued = self.sizer.addproportion_loss(stock, -parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        elif self.param[1] == "proportion_profit":
            queued = self.sizer.addproportion_profit(stock, -parameter, date, price, juncture = self.juncture, strategytag = self.phase, strategy_priority = self.priority, on_fill=on_fill, attribution=attribution)
        else:
            return False

        return queued


