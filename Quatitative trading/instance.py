from __future__ import annotations
from typing import TYPE_CHECKING
import pandas as pd
from fool.analysis import Analyzer
from fool.core import Engine
from fool.core import Stock
from fool.strategy import Strategy
stockdic = {}
stocks = ['601138.SS', '601600.SS','002475.SZ','000988.SZ','603920.SS']
stockdic['gyfl'] = stocks[0]
stockdic['zgly'] = stocks[1]
stockdic['lxjm'] = stocks[2]
stockdic['hgkj'] = stocks[3]
stockdic['sydl'] = stocks[4]
indexstock = {'szzs': '000001.SS','szcz': '399001.SZ'}

stocklist = [Stock.Stock(name = stockname, index=stockindex) for (stockname,stockindex) in stockdic.items()]
indexstocklist = [Stock.Stock(name = indexstockname, index=indexindex) for (indexstockname,indexindex) in indexstock.items()]
for stock in stocklist:
    stock.addrelated(indexstocklist)

my_engine = Engine.Engine()
my_engine.addstock(stocklist)
my_engine.settimespan("2y")
my_engine.setcash(100000)
my_engine.setcommision(0.0002)
my_engine.addanalyzer(Analyzer.Analyzer())


class macdstrategy(Strategy.Strategy):  ##an example of how to use strategy class
    priority = 0
    name = "macd"
    param = ("single", "signal")
    functionparameter = {"macd": 0.1, "macdbefore": 0.5}
    sizerparameter = {"buy_parameter": 0.4,"sell_parameter":0.8}
    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        realindex = st.data.index.get_loc(date)
        if realindex < 2:
            return
        previous = st.data.iloc[realindex - 1]
        before_previous = st.data.iloc[realindex - 2]
        required_values = [
            previous["goldencross"],
            previous["DIF"],
            previous["DEA"],
            previous["VMA5"],
            previous["VMA20"],
            previous["Open"],
            previous["Close"],
            before_previous["DIF"],
            before_previous["DEA"],
            before_previous["VMA5"],
            before_previous["VMA20"],
        ]

        if not all(pd.notna(value) for value in required_values):
            return

        signal = (
                bool(previous["goldencross"])
                and -parameter["macd"] < previous["DIF"] < parameter["macd"]
                and before_previous["DEA"] < parameter["macdbefore"]
                and before_previous["DIF"] < parameter["macdbefore"]
                and previous["VMA5"] > previous["VMA20"]
                and before_previous["VMA5"] <= before_previous["VMA20"]
                and previous["Open"] >= previous["Close"] * 0.99
        )
        if signal:
            self.order(st, date, st.openprice(realindex), parameter=self.sizerparameter["buy_parameter"])

        sellingsignal = (
            bool(previous["deadcross"])
            and (
            previous["DEA"] < -(self.functionparameter["macdbefore"])
            or previous["DEA"] > self.functionparameter["macdbefore"]
            )
        )
        if sellingsignal:
            self.order(st,date,st.openprice(realindex),parameter=self.sizerparameter["sell_parameter"])


class limitstrategy(Strategy.Strategy):
    priority = 1
    name = "limit"
    param = ("single", "proportion_loss")
    sizerparameter = {"selllimit": 0.7, "run_profit": 0.5}
    functionparameter = {"selllimit": 0.92, "run_profit": 1.15, "targetprice": 0.0,"stopprice": 0.0}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        selllimit = self.functionparameter["selllimit"]
        run_profit = self.functionparameter["run_profit"]
        realindex = st.data.index.get_loc(date)
        volume = st.getheldvolume()
        price = st.getboughtprice()
        boughtdate = st.getboughtdate()
        currentprice = st.openprice(realindex)
        self.functionparameter["targetprice"] = price * run_profit
        if currentprice > price * run_profit:
            self.close(st, date, price * run_profit, parameter=self.sizerparameter["run_profit"])
            self.availableexecution -= 1
        if currentprice < price * selllimit:
            self.close(st, date, price=price * self.sizerparameter, parameter=self.sizerparameter["selllimit"])
            self.availableexecution -= 1

class devourstrategy(Strategy.Strategy):
    priority = 2
    name = "devour"
    param = ("single","signal")
    sizerparameter = {"sell_parameter": 1, "buy_parameter": 0.3}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        sellparameter = self.sizerparameter["sell_parameter"]
        buyparameter = self.sizerparameter["buy_parameter"]
        iindex = self.getiindex(st,date)
        if iindex is None or iindex < 2:
            return
        previousopen = st.openprice(iindex-1)
        previousclose = st.closeprice(iindex-1)
        beforeprevioushigh = st.highprice(iindex-2)
        beforepreviouslow = st.lowprice(iindex-2)
        signal = (
            previousclose > beforeprevioushigh
            and previousopen < beforepreviouslow
        )
        if signal:
            self.order(st,date,st.openprice(iindex),parameter=self.sizerparameter["buy_parameter"])

        sellingsignal = (
            previousclose < beforepreviouslow
            and previousopen > beforeprevioushigh
        )
        if sellingsignal:
            self.close(st,date,st.openprice(iindex),parameter=self.sizerparameter["sell_parameter"])
