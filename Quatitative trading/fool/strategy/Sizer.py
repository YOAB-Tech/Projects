import pandas as pd
from ..core import Portfolio
from ..core import Stock
from ..utils import Helper


class Sizer:
    def __init__(self):
        self.portfolio = None
        self.orders = []
        self.strategy = None
        self.juncturepriority = {
            "open": 0,
            "close": 2,
            "middle": 1,
        }
        self.phasepriority = {
            "exit":0,
            "managed":1,
            "entry":2,
            "rebalance":3,
        }
        self.setbackrate = 0.7

    def initialize(self, portfolio: Portfolio.Portfolio):
        self.portfolio = portfolio
        self.orders = []
        self.strategy = sorted(self.portfolio.strategy, key=lambda strategy: strategy.priority)

    def _buying_volume(self, stock:Stock.Stock, price, weight, date:pd.Timestamp):
        if self.portfolio is None:
            raise ValueError("No portfolio")
        realindex = stock.getiindex(date)
        position_value = sum(
            int(self.portfolio.transactions.loc[st, "volume"])
            * st.openprice(realindex)
            for st in self.portfolio.stocks
            if self.portfolio.transactions.loc[st, "volume"] > 0
        )
        portfolio_value = self.portfolio.cash + position_value
        commission = max(float(self.portfolio.commission),0.0)
        cost_per_share = float(price) * (1+commission)
        buying_volume = Helper.volumetransformation(portfolio_value // cost_per_share, ratio=weight)
        buying_cost = cost_per_share * buying_volume
        while buying_cost > self.portfolio.cash:
            buying_volume = Helper.volumetransformation(buying_volume, ratio = self.setbackrate)
            buying_cost = cost_per_share * buying_volume
        return buying_volume

    def _queue(
        self,
        stock: Stock.Stock,
        date: pd.Timestamp,
        size,
        tag,
        price,
        juncture: str,
        phasetag: str,
        strategy_priority: int,
        on_fill=None,
    ):
        if price <= 0:
            raise ValueError("Order price must be positive")
        if tag == "direct":
            size = int(size)
        elif tag in {
            "signal",
            "proportion_loss",
            "proportion_profit",
        }:
            if abs(size) > 1:
                raise ValueError("Order weight must be between -1 and 1")
        else:
            raise ValueError("Unknown order tag {}".format(tag))
        if size == 0:
            return False
        self.orders.append((
            stock,
            pd.Timestamp(date),
            size,
            tag,
            float(price),
            self.juncturepriority[juncture],
            self.phasepriority[phasetag],
            strategy_priority,
            on_fill,
        ))
        return True

    def addweight(self, stock, weight, date, price, juncture, strategytag, strategy_priority, on_fill=None):
        return self._queue(stock, date, weight, "signal", price, juncture, strategytag, strategy_priority, on_fill)

    def adddirect(self, stock, volume, date, price,juncture, strategytag, strategy_priority, on_fill=None):
        return self._queue(stock, date, int(volume), "direct", price, juncture, strategytag, strategy_priority, on_fill)

    def addproportion_loss(self, stock, parameter, date, price,juncture, strategytag, strategy_priority, on_fill=None):
        return self._queue(
            stock, date, parameter, "proportion_loss", price, juncture, strategytag, strategy_priority, on_fill
        )

    def addproportion_profit(self, stock, parameter, date, price,juncture, strategytag, strategy_priority, on_fill=None):
        return self._queue(
            stock, date, parameter, "proportion_profit", price, juncture, strategytag, strategy_priority, on_fill
        )

    def operate(self, date: pd.Timestamp): ##todo: refine operate logic
        date = pd.Timestamp(date)
        pending = self.orders
        if self.portfolio is None:
            raise ValueError("No portfolio")
        exited = set()
        ##we need
        for orders in pending:
            stock, order_date, size, tag, price, juncture, phasetag, strategy_priority, on_fill = orders
            realindex = stock.getiindex(date)
            openprice = stock.openprice(realindex)
            closeprice = stock.closeprice(realindex)
            highprice = stock.highprice(realindex)
            lowprice = stock.lowprice(realindex)
            if tag == "signal":
                if size < 0:
                    if phasetag == self.phasepriority["exit"] and stock in exited:
                        continue
                    held = int(self.portfolio.transactions.loc[stock, "volume"])
                    volume = min(
                        Helper.volumetransformation(held, abs(size)),
                        self.portfolio.get_sellable_volume(stock, date),
                    )
                    if volume <= 0:
                        continue
                    sold = self.portfolio.sell(price = price, date = date, stock = stock, volume = volume)
                    if sold:
                        if phasetag == self.phasepriority["exit"]:
                            exited.add(stock)
                        if on_fill is not None:
                            on_fill()
                else:
                    if size > 1:
                        raise ValueError("Order weight must be between -1 and 1")
                    buying_volume = self._buying_volume(stock = stock,price = price, weight= size, date = date)
                    self.portfolio.buy(price = price, date = date, stock = stock, volume = buying_volume)
            elif tag == "direct":
                if size > 0:
                    self.portfolio.buy(stock, date=date, volume=abs(int(size)), price=price)
                else:
                    if phasetag == self.phasepriority["exit"] and stock in exited:
                        continue
                    volume = min(
                        abs(int(size)),
                        self.portfolio.get_sellable_volume(stock, date),
                    )
                    if volume <= 0:
                        continue
                    sold = self.portfolio.sell(
                        stock,
                        date=date,
                        volume=volume,
                        price=price,
                    )
                    if sold:
                        if phasetag == self.phasepriority["exit"]:
                            exited.add(stock)
                        if on_fill is not None:
                            on_fill()
            elif tag == "proportion_loss":
                if lowprice <= price:
                    fill_price = min(price, openprice)
                    if size > 0:
                        volume = self._buying_volume(stock, fill_price, size,date)
                        self.portfolio.buy(stock, date=date, volume=volume, price=fill_price)
                    else:
                        if phasetag == self.phasepriority["exit"] and stock in exited:
                            continue
                        held = int(self.portfolio.transactions.loc[stock, "volume"])
                        volume = min(
                            Helper.volumetransformation(held, abs(size)),
                            self.portfolio.get_sellable_volume(stock, date),
                        )
                        if volume <= 0:
                            continue
                        sold = self.portfolio.sell(
                                stock,
                                date=date,
                                volume=volume,
                                price=fill_price,
                        )
                        if sold:
                            if phasetag == self.phasepriority["exit"]:
                                exited.add(stock)
                            if on_fill is not None:
                                on_fill()

            elif tag == "proportion_profit":
                if highprice >= price:
                    fill_price = max(price, openprice)
                    if size > 0:
                        volume = self._buying_volume(stock,fill_price, size,date)
                        self.portfolio.buy(stock, date=date, volume=volume, price=fill_price)
                    else:
                        if phasetag == self.phasepriority["exit"] and stock in exited:
                            continue
                        held = int(self.portfolio.transactions.loc[stock, "volume"])
                        volume = min(
                            Helper.volumetransformation(held, abs(size)),
                            self.portfolio.get_sellable_volume(stock, date),
                        )
                        if volume <= 0:
                            continue
                        sold = self.portfolio.sell(
                                stock,
                                date=date,
                                volume=volume,
                                price=fill_price,
                        )
                        if sold:
                            if phasetag == self.phasepriority["exit"]:
                                exited.add(stock)
                            if on_fill is not None:
                                on_fill()

    def runstrategy(self, date: pd.Timestamp):
        if self.strategy is None:
            return
        if self.portfolio is None:
            raise ValueError("No portfolio")
        def evaluate(strategy):
            if strategy.param[0] == "single":
                for st in self.portfolio.stocks:
                    strategy.applystrategy(strategy.functionparameter, [st], date)
            else:
                strategy.applystrategy(strategy.functionparameter, self.portfolio.stocks, date)

        for strategy in self.strategy:
            evaluate(strategy)
        #now we have a bunch of messy orders
        #we need to sort it in the priority here: juncture: open> middle > close, phase: exit, managed, entry, rebalance, strategy priority
        #on the top of these, juncture > phase > strategy priority
        #do an insert sort
        if self.orders:
            for i in range(1,len(self.orders)):
                current = self.orders[i]
                j = i
                while(
                    j>0
                    and Helper.compareorders(order1 = current, order2 = self.orders[j-1])
                ):
                    self.orders[j] = self.orders[j-1]
                    self.orders[j-1] = current
                    j-=1
        ##now our orders is sorted
            self.operate(date)

        self.orders = []

    def reset(self):
        self.orders = []
        if self.strategy is not None:
            for strategy in self.strategy:
                strategy.reset()
