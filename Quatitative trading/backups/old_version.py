from __future__ import annotations

import random

import pandas as pd

from fool.core import Engine
from fool.core import Stock
from fool.strategy import Strategy
from fool.utils import Helper
stockdic = {}
stocks = ['601138.SS', '601600.SS','002475.SZ','000988.SZ','603920.SS']
stockdic['gyfl'] = stocks[0]
stockdic['zgly'] = stocks[1]
stockdic['lxjm'] = stocks[2]
stockdic['hgkj'] = stocks[3]
stockdic['sydl'] = stocks[4]
stockdic['jjwc'] = '300724.SZ'
stockdic['wehc'] = '002130.SZ'
stockdic['zjky'] = '601899.SS'
stockdic['gsyh'] = '601398.SS'
stockdic['jhgf'] = '600160.SS'
stockdic['dzsk'] = '301200.SZ'
stockdic['zgrs'] = '601628.SS'

#stockdic['zgsh'] = '600028.SS'
#stockdic['jdfa'] = '000725.SZ'
#stockdic['wskj'] = '300017.SZ'


indexstock = {'szzs': '000001.SS','szcz': '399001.SZ'}

class macdstrategy(Strategy.Strategy):  ##an example of how to use strategy class
    phase = "managed"
    juncture = "open"
    priority = 0
    name = "macd"
    param = ("single", "signal")
    functionparameter = {"macd": 0.1, "macdbefore": 0.7}
    sizerparameter = {"buy_parameter": 0.3,"sell_parameter":1}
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
                and st.openprice(realindex) >= previous["Close"] * 0.99
        )
        sellingsignal = (
            bool(previous["deadcross"])
            and (
                previous["DEA"] < -parameter["macdbefore"]
                or previous["DEA"] > parameter["macdbefore"]
            )
        )
        held_volume = st.getheldvolume()

        if held_volume > 0 and sellingsignal:
            self.close(
                st,
                date,
                st.openprice(realindex),
                parameter=self.sizerparameter["sell_parameter"],
            )
            return

        if signal:
            self.order(st, date, st.openprice(realindex), parameter=self.sizerparameter["buy_parameter"])

class ma_strategy(Strategy.Strategy):
    phase = "managed"
    priority = 5
    juncture = "open"
    name = "ma"
    param = ("single", "signal")
    sizerparameter = {"buy_parameter": 0.3, "sell_parameter": 1}
    functionparameter = {}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None:
            return
        if date not in st.data.index:
            return
        realindex = st.getiindex(date)
        if realindex < 2:
            return
        previousma5 = st.ma(date = realindex-1, parameter = 5)
        p20 = st.ma(date = realindex-1, parameter = 20)
        bp5 = st.ma(date = realindex-2, parameter = 5)
        bp20 = st.ma(date = realindex-2, parameter = 20)
        openprice = st.openprice(realindex)
        signal = (
            previousma5>p20
            and
            bp5 < bp20
        )
        sellsignal = (
            previousma5 < p20
            and
            bp20 < bp5
        )
        held_volume = st.getheldvolume()

        if held_volume > 0 and sellsignal:
            self.close(st,date = date,price = openprice, parameter = self.sizerparameter["sell_parameter"])
            return

        if held_volume == 0 and signal:
            self.order(st,date = date, parameter = self.sizerparameter["buy_parameter"],price = openprice)

class pursue_trending(Strategy.Strategy):
    phase = "entry"
    priority = 4
    name = "trending"
    juncture = "open"
    param = ("single","signal")
    sizerparameter = {"buy_parameter":0.2}
    functionparameter = {"pct_change": 0.06,"volume_proportion":1.6}
    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        st: Stock.Stock = product[0]
        intindex = st.getiindex(date)
        if intindex < 2:
            return
        pct_change = st.daily_pct_change(intindex-1)
        previousvolume = st.volume(intindex-1)
        beforepreviousvolume = st.volume(intindex-2)
        signal = (
            previousvolume >= self.functionparameter["volume_proportion"]*beforepreviousvolume
            and pct_change >= self.functionparameter["pct_change"]
        )
        if signal:
            self.order(stock = st, date = date, parameter = self.sizerparameter["buy_parameter"], price = st.openprice(intindex))



class limit_prevent_loss_strategy(Strategy.Strategy):
    phase = "exit"
    priority = 1
    name = "limit"
    juncture = "middle"
    param = ("single", "direct")
    sizerparameter = {"selllimit": 1}
    functionparameter = {"selllimit": 0.88, "stop_price": 0.0}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
        selllimit = self.functionparameter["selllimit"]
        realindex = st.data.index.get_loc(date)
        volume = st.getheldvolume()
        if volume <=0:
            return
        price = st.getboughtprice()
        lowprice = st.lowprice(realindex)
        currentprice = st.openprice(realindex)
        if lowprice <= price * self.functionparameter["selllimit"]:
            stop_price = price * self.functionparameter["selllimit"]
            self.close(
                st,
                date,
                price=min(currentprice, stop_price),
                volume=volume,
            )



class limit_sell_profit_strategy(Strategy.Strategy):
    phase = "exit"
    priority = 2
    name = "limit"
    juncture = "middle"
    param = ("single", "direct")
    sizerparameter = {"selllimit": 1}
    functionparameter = {"run_profit": 1.5}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st: Stock.Stock = product[0]
        realindex = st.getiindex(date)
        heldvolume = st.getheldvolume()
        if heldvolume <= 0:
            return
        bought_price = st.getboughtprice()
        if not st.checkattribute("target_price"):
            targetprice = bought_price * self.functionparameter["run_profit"]
            st.setattribute("target_price", targetprice)
        else:
            targetprice = st.getattribute("target_price")
        openprice = st.openprice(realindex)
        highprice = st.highprice(realindex)
        if highprice < targetprice:
            return
        sell_volume = int(
            heldvolume
            * self.sizerparameter["selllimit"]
            // 100
            * 100
        )
        if sell_volume <= 0:
            sell_volume = heldvolume

        def advance_target():
            if st.getheldvolume() > 0:
                st.setattribute(
                    "target_price",
                    targetprice * self.functionparameter["run_profit"],
                )

        self.close(
            st,
            date,
            price=max(openprice, targetprice),
            volume=sell_volume,
            on_fill=advance_target,
        )


class devourstrategy(Strategy.Strategy):
    phase = "entry"
    priority = 3
    name = "devour"
    juncture = "open"
    param = ("single","signal")
    sizerparameter = {"sell_parameter": 1, "buy_parameter": 0.5}
    functionparameter = {}
    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        if date not in product[0].data.index:
            return
        st = product[0]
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
        sellingsignal = (
            previousclose < beforepreviouslow
            and previousopen > beforeprevioushigh
        )
        held_volume = st.getheldvolume()

        if held_volume > 0 and sellingsignal:
            self.close(st,date,st.openprice(iindex),parameter=self.sizerparameter["sell_parameter"])
            return

        if signal:
            self.order(st,date,st.openprice(iindex),parameter=self.sizerparameter["buy_parameter"])

class adjust(Strategy.Strategy):
    phase = "rebalance"
    priority = 6
    juncture = "open"
    name = "adjust"
    param = ("global", "direct")
    sizerparameter = {"adjust_lossing": 0.7}
    functionparameter = {"run_profit": 1.3, "loss_limit":0.95}

    def applystrategy(self, parameter, product, date):
        profit_st = {}
        loss_st = []

        for st in product:
            dateindex = st.getiindex(date)

            if dateindex < 1:
                continue

            held_volume = st.getheldvolume()

            if held_volume <= 0:
                continue

            previous_pct = st.getprofitpct(dateindex - 1)

            if previous_pct > self.functionparameter["run_profit"] - 1:
                profit_st[st] = previous_pct
            elif previous_pct+1 < self.functionparameter["loss_limit"]:
                loss_st.append(st)

        available_money = 0.0

        for st in loss_st:
            dateindex = st.getiindex(date)
            open_price = st.openprice(dateindex)
            held_volume = st.getheldvolume()

            loss_volume = int(
                held_volume
                * self.sizerparameter["adjust_lossing"]
                // 100
                * 100
            )

            if loss_volume <= 0:
                continue
            sellable_volume = self.sizer.portfolio.get_sellable_volume(
                st,
                date,
            )
            loss_volume = min(loss_volume, sellable_volume)
            if loss_volume <= 0:
                continue

            execution_price = (
                open_price
                * (1 - self.sizer.portfolio.slippage)
            )
            gross_proceeds = loss_volume * execution_price
            transaction_cost = (
                self.sizer.portfolio.commission
                + self.sizer.portfolio.stamp_duty
            ) * gross_proceeds

            queued = self.close(
                stock=st,
                date=date,
                price=open_price,
                volume=loss_volume,
            )

            if queued:
                available_money += gross_proceeds - transaction_cost

        if not profit_st or available_money <= 0:
            return

        totalpct = sum(profit_st.values())

        if totalpct <= 0:
            return

        remaining_money = available_money

        for st in sorted(
            profit_st.keys(),
            key=lambda x: profit_st[x],
            reverse=True,
        ):
            dateindex = st.getiindex(date)
            open_price = st.openprice(dateindex)
            execution_price = (
                open_price
                * (1 + self.sizer.portfolio.slippage)
            )

            money_usage = (
                available_money
                * profit_st[st]
                / totalpct
            )
            money_usage = min(money_usage, remaining_money)

            buy_volume = int(
                money_usage
                // (
                    execution_price
                    * (1 + self.sizer.portfolio.commission)
                )
                // 100
                * 100
            )

            if buy_volume <= 0:
                continue

            actual_cost = (
                buy_volume
                * execution_price
                * (1 + self.sizer.portfolio.commission)
            )

            queued = self.order(
                stock=st,
                date=date,
                price=open_price,
                volume=buy_volume,
            )

            if queued:
                remaining_money -= actual_cost

            if remaining_money <= 0:
                break
#

class randomstrategy(Strategy.Strategy):
    phase = "entry"
    name = "random"
    priority = 0
    juncture = "open"
    param = ("single", "signal")
    sizerparameter = {"buy":0.0}
    functionparameter = {}
    def applystrategy(self, parameter, product, date):
        st = product[0]
        signal = random.randint(1,8)
        self.sizerparameter["buy"] = round(random.uniform(0,0.1),2)
        realindex = st.getiindex(date)
        if signal == 1: ##todo: finish monte carlo simulation
            self.order(st,date,st.openprice(realindex),parameter = self.sizerparameter["buy"])

class buy_lowstrategy(Strategy.Strategy):
    phase = "entry"
    juncture = "open"
    priority = 7
    name = "buy_low"
    param = ("single", "signal")
    sizerparameter = {"buy":0.2}
    functionparameter = {"buy_low":-0.3}
    def applystrategy(self,parameter,product,date):
        st: Stock.Stock = product[0]
        realindex = st.getiindex(date)
        realindex -=1
        realindex = max(realindex,0)
        monthlyflunctuation = st.monthly_pct_change(realindex)
        if monthlyflunctuation < self.functionparameter["buy_low"]:
            self.order(st,date,st.openprice(realindex+1),parameter = self.sizerparameter["buy"])


EXIT_STRATEGIES = (
    limit_prevent_loss_strategy,
    limit_sell_profit_strategy,
)

ACTIVE_STRATEGIES = (
    macdstrategy,
    pursue_trending,
    buy_lowstrategy,

)

start_date, end_date = Helper.generateseasondate([1,3],[2026])

def main():
    stocklist = [
        Stock.Stock(name=name, index=symbol)
        for name, symbol in stockdic.items()
    ]
    indexstocklist = [
        Stock.Stock(name=name, index=symbol)
        for name, symbol in indexstock.items()
    ]
    for stock in stocklist:
        stock.addrelated(indexstocklist)

    my_engine = Engine.Engine()
    my_engine.setup(
        products=stocklist,
        timespan='2y',
        start_date=None,
        end_date=None,
        cash=100000,
        commission=0.0002,
        stamp=0.0,
        slippage=0.0,
        mode="t+1",
    )
    strategies = [
        Helper.build_strategy(strategy_class)
        for strategy_class in (*ACTIVE_STRATEGIES, *EXIT_STRATEGIES)
    ]
    my_engine.addstrategy(strategies)
    my_engine.initialize(refresh=False)
    result = my_engine.run()
    if my_engine.analyzer is not None:
        my_engine.analyzer.printprofit()
        my_engine.analyzer.plot()
        my_engine.analyzer.maxprofit()
        my_engine.analyzer.maxdrawdown()
        monthly = my_engine.analyzer.monthly_profit()
        print("\nMonthly profit")
        print(monthly.to_string())

        comparison = (
            my_engine.analyzer
            .monthly_performance_comparison_index_related({
                "szzs": 0.5,
                "szcz": 0.5,
            })
        )
        print("\nMonthly performance comparison")
        print(comparison.to_string())
        my_engine.analyzer.summarizeoperations()
    return result


if __name__ == "__main__":
    main()
