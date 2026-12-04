from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    import Stock
    import Engine
class Indicators:
    def __init__(self,engine:Engine.Engine,start_date = None):
        self.start_date = start_date
        self.engine = engine
        self.parameters = {"macd":[10,23,8],"vma":[5,20],"ma":[5,20]}

    @property
    def allstocks(self):
        port = self.engine.portfolio
        indexes = port.indexstock or []
        return list(port.stocks) + list(indexes)

    def adjustparameter(self,parametername:str,parameter:list):
        self.parameters[parametername] = parameter
    def calculateallindex(self):
        for stock in self.allstocks:
            self.calculateMACD(stock,self.parameters["macd"])
    def calculateMACD(self,product:Stock.Stock,macd = [10,23,8],start_timestamp = None, warmup = 200):
        product.data = product.data.sort_index()
        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = product.data.index.searchsorted(start_time, side="left")
        if start_pos >= len(product.data):
            return  product.data.iloc[0:0].copy()
        calculation_start = max(0, start_pos - warmup)
        calculation_data = product.data.iloc[calculation_start:].copy()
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
            calculation_data[column] = (
                calculation_data[column]
                .fillna(False)
                .astype(bool)
            )
        result = calculation_data.iloc[start_pos - calculation_start:].copy()
        for column in result.columns:
            product.data.loc[result.index, column] = result[column]
        product.indexname.append("macd")
        return result