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
        self.setbackvolume = 100
        self._signal_sequence = 0
        self._order_sequence = 0

    def initialize(self, portfolio: Portfolio.Portfolio):
        self.portfolio = portfolio
        self.orders = []
        self._signal_sequence = 0
        self._order_sequence = 0
        self.strategy = sorted(self.portfolio.strategy, key=lambda strategy: strategy.priority)
        self._single_products = [
            (stock,) for stock in self.portfolio.stocks
        ]

    def _buying_volume(self, stock:Stock.Stock, price, weight, date:pd.Timestamp):
        if self.portfolio is None:
            raise ValueError("No portfolio")
        position_value = 0
        for st in self.portfolio.stocks:
            volume = int(st.getheldvolume())
            if volume <= 0:
                continue
            open_price = st.latest_price("Open", date)
            if pd.isna(open_price):
                continue
            position_value += volume * open_price
        pending_value, _ = self.portfolio.pending_bonus_value(date, "Open")
        portfolio_value = self.portfolio.cash + position_value + pending_value + self.portfolio.dividend_receivable
        commission = max(float(self.portfolio.commission), 0.0)
        cost_per_share = float(price) * (1 + self.portfolio.slippage) * (1 + commission)
        if not 0 < cost_per_share < float("inf") or self.portfolio.cash <= 0:
            return 0
        buying_volume = Helper.volumetransformation(
            portfolio_value // cost_per_share,
            ratio=weight,
        )
        # Equity includes receivables and shares not yet listed; neither is
        # spendable. Compute the cash cap directly instead of iterating lots.
        cash_lots = int(self.portfolio.cash / (cost_per_share * self.setbackvolume))
        affordable = cash_lots * self.setbackvolume
        if affordable * cost_per_share > self.portfolio.cash:
            affordable = max(0, affordable - self.setbackvolume)
        return min(buying_volume, affordable)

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
        attribution=None,
    ):
        if getattr(stock, "causal_signals", False):
            price = stock.order_quote(price, date)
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
        self._signal_sequence += 1
        self._order_sequence += 1
        attribution = dict(attribution or {})
        attribution["signal_id"] = f"sig_{self._signal_sequence:08d}"
        attribution["order_id"] = f"ord_{self._order_sequence:08d}"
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
            attribution,
        ))
        return True

    def addweight(self, stock, weight, date, price, juncture, strategytag, strategy_priority, on_fill=None, attribution=None):
        return self._queue(stock, date, weight, "signal", price, juncture, strategytag, strategy_priority, on_fill, attribution=attribution)

    def adddirect(self, stock, volume, date, price,juncture, strategytag, strategy_priority, on_fill=None, attribution=None):
        return self._queue(stock, date, int(volume), "direct", price, juncture, strategytag, strategy_priority, on_fill, attribution=attribution)

    def addproportion_loss(self, stock, parameter, date, price,juncture, strategytag, strategy_priority, on_fill=None, attribution=None):
        return self._queue(
            stock, date, parameter, "proportion_loss", price, juncture, strategytag, strategy_priority, on_fill, attribution=attribution
        )

    def addproportion_profit(self, stock, parameter, date, price,juncture, strategytag, strategy_priority, on_fill=None, attribution=None):
        return self._queue(
            stock, date, parameter, "proportion_profit", price, juncture, strategytag, strategy_priority, on_fill, attribution=attribution
        )

    def operate(self, date: pd.Timestamp): ##todo: refine operate logic
        date = pd.Timestamp(date)
        pending = self.orders
        if self.portfolio is None:
            raise ValueError("No portfolio")
        ##we need
        for orders in pending:
            stock, order_date, size, tag, price, juncture, phasetag, strategy_priority, on_fill, attribution = orders
            if tag == "signal":
                if size < 0:
                    held = int(stock.getheldvolume())
                    volume = min(
                        Helper.volumetransformation(held, abs(size)),
                        self.portfolio.get_sellable_volume(stock, date),
                    )
                    if volume <= 0:
                        continue
                    sold = self.portfolio.sell(
                        price=price,
                        date=date,
                        stock=stock,
                        volume=volume,
                        attribution=attribution,
                    )
                    if sold:
                        if on_fill is not None:
                            on_fill()
                else:
                    if size > 1:
                        raise ValueError("Order weight must be between -1 and 1")
                    buying_volume = self._buying_volume(stock = stock,price = price, weight= size, date = date)
                    self.portfolio.buy(price = price, date = date, stock = stock, volume = buying_volume, attribution=attribution)
            elif tag == "direct":
                if size > 0:
                    self.portfolio.buy(stock, date=date, volume=abs(int(size)), price=price, attribution=attribution)
                else:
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
                        attribution=attribution,
                    )
                    if sold:
                        if on_fill is not None:
                            on_fill()
            elif tag == "proportion_loss":
                realindex = stock.getiindex(date)
                openprice = stock.execution_price("Open", realindex)
                lowprice = stock.execution_price("Low", realindex)
                if lowprice <= price:
                    fill_price = min(price, openprice)
                    if size > 0:
                        volume = self._buying_volume(stock, fill_price, size,date)
                        self.portfolio.buy(stock, date=date, volume=volume, price=fill_price, attribution=attribution)
                    else:
                        held = int(stock.getheldvolume())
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
                                attribution=attribution,
                        )
                        if sold:
                            if on_fill is not None:
                                on_fill()

            elif tag == "proportion_profit":
                realindex = stock.getiindex(date)
                openprice = stock.execution_price("Open", realindex)
                highprice = stock.execution_price("High", realindex)
                if highprice >= price:
                    fill_price = max(price, openprice)
                    if size > 0:
                        volume = self._buying_volume(stock,fill_price, size,date)
                        self.portfolio.buy(stock, date=date, volume=volume, price=fill_price, attribution=attribution)
                    else:
                        held = int(stock.getheldvolume())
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
                                attribution=attribution,
                        )
                        if sold:
                            if on_fill is not None:
                                on_fill()

    def runstrategy(self, date: pd.Timestamp):
        self.orders = []
        if self.strategy is None:
            return
        if self.portfolio is None:
            raise ValueError("No portfolio")
        stocks = self.portfolio.stocks
        for strategy in self.strategy:
            limited = getattr(strategy, "scope", None) is not None
            if strategy.param[0] == "single":
                apply = strategy.applystrategy
                parameter = strategy.functionparameter
                for product in self._single_products:
                    if not limited or strategy.accepts(product[0]):
                        apply(parameter, product, date)
            else:
                eligible = [s for s in stocks if strategy.accepts(s)] if limited else stocks
                if eligible:
                    # Portfolio-wide allocation compares actual proceeds across
                    # symbols. Open quotes and orders must share currency units.
                    for stock in eligible:
                        stock.cash_quotes = True
                    try:
                        strategy.applystrategy(strategy.functionparameter, eligible, date)
                    finally:
                        for stock in eligible:
                            stock.cash_quotes = False
        #now we have a bunch of messy orders
        #we need to sort it in the priority here: juncture: open> middle > close, phase: exit, managed, entry, rebalance, strategy priority
        #on the top of these, juncture > phase > strategy priority
        #C-level stable sort is equivalent to the previous insertion sort
        #because tuple order is (juncture, phase, strategy priority).
        if self.orders:
            self.orders.sort(key=lambda order: (order[5], order[6], order[7]))
        ##now our orders is sorted
            self.operate(date)

        self.orders = []

    def reset(self):
        self.orders = []
        self._signal_sequence = 0
        self._order_sequence = 0
        if self.strategy is not None:
            for strategy in self.strategy:
                strategy.reset()
