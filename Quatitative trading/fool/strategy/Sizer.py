import pandas as pd
from ..core import Portfolio
from ..core import Stock
from ..utils import Helper


class Sizer:
    def __init__(self):
        self.portfolio = None
        self.orders = []
        self.strategy = None
        self.max_entry_weight = 0.6
        self.allow_position_add = False
        self.sold_today = set()

    def initialize(self, portfolio: Portfolio.Portfolio):
        self.portfolio = portfolio
        self.orders = []
        self.sold_today = set()
        self.strategy = sorted(self.portfolio.strategy, key=lambda strategy: strategy.priority)

    def _buying_volume(self, price, weight):
        if self.portfolio is None:
            raise ValueError("No portfolio")
        commission = max(float(self.portfolio.commission), 0.0)
        cost_per_share = float(price) * (1 + commission)
        affordable_volume = int(self.portfolio.cash // cost_per_share)
        return Helper.volumetransformation(
            volume=affordable_volume,
            ratio=abs(weight),
        )

    def _queue(self, stock: Stock.Stock, date: pd.Timestamp, size, tag, price):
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
            float(price)
        ))
        return True

    def addweight(self, stock, weight, date, price):
        return self._queue(stock, date, weight, "signal", price)

    def adddirect(self, stock, volume, date, price):
        return self._queue(stock, date, int(volume), "direct", price)

    def addproportion_loss(self, stock, parameter, date, price):
        return self._queue(
            stock, date, parameter, "proportion_loss", price
        )

    def addproportion_profit(self, stock, parameter, date, price):
        return self._queue(
            stock, date, parameter, "proportion_profit", price
        )

    def operate(self, date: pd.Timestamp):
        date = pd.Timestamp(date)
        pending = self.orders
        self.orders = []
        if self.portfolio is None:
            raise ValueError("No portfolio")

        entry_weights = {}
        non_entry_orders = []

        for order in pending:
            stock, order_date, size, tag, price = order
            if order_date != date:
                continue

            if tag == "signal" and size > 0:
                held = self.portfolio.transactions.loc[stock, "volume"]
                if self.allow_position_add or held <= 0:
                    entry_weights[stock] = entry_weights.get(stock, 0.0) + size
                continue

            non_entry_orders.append(order)

        for stock, order_date, size, tag, price in non_entry_orders:
            realindex = stock.data.index.get_loc(date)
            openprice = stock.openprice(realindex)
            lowprice = stock.lowprice(realindex)
            highprice = stock.highprice(realindex)
            if tag == "signal":
                held = int(self.portfolio.transactions.loc[stock, "volume"])
                volume = Helper.volumetransformation(held, abs(size))
                if self.portfolio.sell(
                    stock,
                    date=date,
                    volume=volume,
                    price=price,
                ):
                    self.sold_today.add(stock)
            elif tag == "direct":
                if size > 0:
                    self.portfolio.buy(stock, date=date, volume=abs(int(size)), price=price)
                else:
                    if self.portfolio.sell(
                        stock,
                        date=date,
                        volume=abs(int(size)),
                        price=price,
                    ):
                        self.sold_today.add(stock)
            elif tag == "proportion_loss":
                if lowprice <= price:
                    fill_price = min(price,openprice)
                    if size > 0:
                        volume = self._buying_volume(fill_price, size)
                        self.portfolio.buy(stock, date=date, volume=volume, price=fill_price)
                    else:
                        held = int(self.portfolio.transactions.loc[stock, "volume"])
                        volume = Helper.volumetransformation(held, abs(size))
                        if self.portfolio.sell(
                            stock,
                            date=date,
                            volume=volume,
                            price=fill_price,
                        ):
                            self.sold_today.add(stock)

            elif tag == "proportion_profit":
                if highprice >= price:
                    fill_price = max(price,openprice)
                    if size > 0:
                        volume = self._buying_volume(fill_price, size)
                        self.portfolio.buy(stock, date=date, volume=volume, price=fill_price)
                    else:
                        held = int(self.portfolio.transactions.loc[stock, "volume"])
                        volume = Helper.volumetransformation(held, abs(size))
                        if self.portfolio.sell(
                            stock,
                            date=date,
                            volume=volume,
                            price=fill_price,
                        ):
                            self.sold_today.add(stock)

        if not entry_weights:
            return

        entry_weights = {
            stock: min(weight, self.max_entry_weight)
            for stock, weight in entry_weights.items()
            if weight > 0
        }

        total_weight = sum(entry_weights.values())
        scale = min(1.0, 1.0 / total_weight) if total_weight > 0 else 0.0

        for stock, weight in sorted(
            entry_weights.items(),
            key=lambda item: item[1],
            reverse=True,
        ):
            held = self.portfolio.transactions.loc[stock, "volume"]
            if not self.allow_position_add and held > 0:
                continue
            if (
                stock in self.sold_today
                and self.portfolio.settlement_mode != "t+0"
            ):
                continue

            realindex = stock.data.index.get_loc(date)
            price = stock.openprice(realindex)
            volume = self._buying_volume(price, weight * scale)
            self.portfolio.buy(
                stock,
                date=date,
                volume=volume,
                price=price,
            )

    def runstrategy(self, date: pd.Timestamp):
        if self.strategy is None:
            return
        if self.portfolio is None:
            raise ValueError("No portfolio")
        self.sold_today = set()

        def evaluate(strategy):
            if strategy.param[0] == "single":
                for st in self.portfolio.stocks:
                    strategy.applystrategy(strategy.functionparameter, [st], date)
            else:
                strategy.applystrategy(strategy.functionparameter, self.portfolio.stocks, date)

        for phase in ("exit", "managed", "entry", "rebalance"):
            phase_strategies = [
                strategy
                for strategy in self.strategy
                if getattr(strategy, "phase", "entry") == phase
            ]

            if phase == "entry":
                self.orders = []
                for strategy in phase_strategies:
                    evaluate(strategy)
                if self.orders:
                    self.operate(date)
                continue

            for strategy in phase_strategies:
                self.orders = []
                evaluate(strategy)
                if self.orders:
                    self.operate(date)

    def reset(self):
        self.orders = []
        self.sold_today = set()
        if self.strategy is not None:
            for strategy in self.strategy:
                strategy.reset()
