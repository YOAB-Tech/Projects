"""Trading strategies used by the backtest and the exhaustive search.

The signal formulas and execution phases are inherited from the original
``instance.py`` / ``Strategies.py`` implementations.  ``randomstrategy`` is
deliberately omitted: Monte Carlo simulation is outside this search.
"""

from __future__ import annotations

import pandas as pd

from fool.core import Stock
from fool.strategy import Strategy


class macdstrategy(Strategy.Strategy):
    """MACD golden-cross entry with a zero-axis and volume-trend filter."""

    phase = "managed"
    juncture = "open"
    priority = 0
    name = "macd"
    param = ("single", "signal")
    functionparameter = {"macd": 0.1, "macdbefore": 0.7}
    sizerparameter = {"buy_parameter": 0.3, "sell_parameter": 1}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or date not in st.data.index:
            return
        realindex = st.getiindex(date)
        if realindex < 2:
            return
        current_index = realindex
        previous_index = realindex - 1
        before_index = realindex - 2
        previous_goldencross = st.goldencross(previous_index)
        previous_dif = st.dif(previous_index)
        previous_dea = st.dea(previous_index)
        previous_vma5 = st.vma(previous_index, 5)
        previous_vma20 = st.vma(previous_index, 20)
        previous_open = st.openprice(previous_index)
        previous_close = st.closeprice(previous_index)
        before_dif = st.dif(before_index)
        before_dea = st.dea(before_index)
        before_vma5 = st.vma(before_index, 5)
        before_vma20 = st.vma(before_index, 20)
        required_values = [
            previous_goldencross,
            previous_dif,
            previous_dea,
            previous_vma5,
            previous_vma20,
            previous_open,
            previous_close,
            before_dif,
            before_dea,
            before_vma5,
            before_vma20,
        ]
        if not all(pd.notna(value) for value in required_values):
            return

        macd_threshold = self.functionparameter["macd"]
        before_threshold = self.functionparameter["macdbefore"]
        signal = (
            bool(previous_goldencross)
            and -macd_threshold < previous_dif < macd_threshold
            and before_dea < before_threshold
            and before_dif < before_threshold
            and previous_vma5 > previous_vma20
            and before_vma5 <= before_vma20
            and st.openprice(current_index) >= previous_close * 0.99
        )
        sellingsignal = bool(st.deadcross(previous_index)) and (
            previous_dea < -before_threshold
            or previous_dea > before_threshold
        )
        held_volume = st.getheldvolume()

        if held_volume > 0 and sellingsignal:
            self.close(
                st,
                date,
                st.openprice(current_index),
                parameter=self.sizerparameter["sell_parameter"],
            )
            return

        if signal:
            self.order(
                st,
                date,
                st.openprice(current_index),
                parameter=self.sizerparameter["buy_parameter"],
            )


class ma_strategy(Strategy.Strategy):
    """MA5 / MA20 crossover strategy."""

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
        if st.data is None or date not in st.data.index:
            return
        realindex = st.getiindex(date)
        if realindex < 2:
            return
        previousma5 = st.ma(date=realindex - 1, parameter=5)
        p20 = st.ma(date=realindex - 1, parameter=20)
        bp5 = st.ma(date=realindex - 2, parameter=5)
        bp20 = st.ma(date=realindex - 2, parameter=20)
        if pd.isna(previousma5) or pd.isna(p20) or pd.isna(bp5) or pd.isna(bp20):
            return
        openprice = st.openprice(realindex)
        signal = previousma5 > p20 and bp5 < bp20
        sellsignal = previousma5 < p20 and bp20 < bp5
        held_volume = st.getheldvolume()

        if held_volume > 0 and sellsignal:
            self.close(
                st,
                date=date,
                price=openprice,
                parameter=self.sizerparameter["sell_parameter"],
            )
            return

        if held_volume == 0 and signal:
            self.order(
                st,
                date=date,
                parameter=self.sizerparameter["buy_parameter"],
                price=openprice,
            )


class pursue_trending(Strategy.Strategy):
    """Momentum entry: strong previous-day return on a volume surge."""

    phase = "entry"
    priority = 4
    name = "trending"
    juncture = "open"
    param = ("single", "signal")
    sizerparameter = {"buy_parameter": 0.2}
    functionparameter = {"pct_change": 0.06, "volume_proportion": 1.6}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or date not in st.data.index:
            return
        intindex = st.getiindex(date)
        if intindex < 2:
            return
        pct_change = st.daily_pct_change(intindex - 1)
        previousvolume = st.volume(intindex - 1)
        beforepreviousvolume = st.volume(intindex - 2)
        if pd.isna(pct_change):
            return
        signal = (
            previousvolume
            >= self.functionparameter["volume_proportion"]
            * beforepreviousvolume
            and pct_change >= self.functionparameter["pct_change"]
        )
        if signal:
            self.order(
                stock=st,
                date=date,
                parameter=self.sizerparameter["buy_parameter"],
                price=st.openprice(intindex),
            )


class limit_prevent_loss_strategy(Strategy.Strategy):
    """Intraday stop loss triggered when the low breaches the stop level."""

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
        st: Stock.Stock = product[0]
        if st.data is None or date not in st.data.index:
            return
        realindex = st.data.index.get_loc(date)
        volume = st.getheldvolume()
        if volume <= 0:
            return
        price = st.getboughtprice()
        if price <= 0:
            return
        lowprice = st.lowprice(realindex)
        currentprice = st.openprice(realindex)
        stop_price = price * self.functionparameter["selllimit"]
        if lowprice <= stop_price:
            self.close(
                st,
                date,
                price=min(currentprice, stop_price),
                volume=volume,
            )


class limit_sell_profit_strategy(Strategy.Strategy):
    """Laddered profit target that advances after a successful partial sale."""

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
        st: Stock.Stock = product[0]
        if st.data is None or date not in st.data.index:
            return
        realindex = st.getiindex(date)
        heldvolume = st.getheldvolume()
        if heldvolume <= 0:
            return
        bought_price = st.getboughtprice()
        if bought_price <= 0:
            return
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
            heldvolume * self.sizerparameter["selllimit"] // 100 * 100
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
    """Bullish / bearish engulfing pattern on the previous two bars."""

    phase = "entry"
    priority = 3
    name = "devour"
    juncture = "open"
    param = ("single", "signal")
    sizerparameter = {"sell_parameter": 1, "buy_parameter": 0.5}
    functionparameter = {}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or date not in st.data.index:
            return
        iindex = self.getiindex(st, date)
        if iindex is None or iindex < 2:
            return
        previousopen = st.openprice(iindex - 1)
        previousclose = st.closeprice(iindex - 1)
        beforeprevioushigh = st.highprice(iindex - 2)
        beforepreviouslow = st.lowprice(iindex - 2)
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
            self.close(
                st,
                date,
                st.openprice(iindex),
                parameter=self.sizerparameter["sell_parameter"],
            )
            return

        if signal:
            self.order(
                st,
                date,
                st.openprice(iindex),
                parameter=self.sizerparameter["buy_parameter"],
            )


class adjust(Strategy.Strategy):
    """Loser-to-winner rebalancer run as a global strategy."""

    phase = "rebalance"
    priority = 6
    juncture = "open"
    name = "adjust"
    param = ("global", "direct")
    sizerparameter = {"adjust_lossing": 0.7}
    functionparameter = {"run_profit": 1.3, "loss_limit": 0.95}

    def applystrategy(self, parameter, product, date):
        profit_st = {}
        loss_st = []

        for st in product:
            if st.data is None or date not in st.data.index:
                continue
            dateindex = st.getiindex(date)
            if dateindex < 1:
                continue
            held_volume = st.getheldvolume()
            if held_volume <= 0:
                continue
            previous_pct = st.getprofitpct(dateindex - 1)
            if previous_pct > self.functionparameter["run_profit"] - 1:
                profit_st[st] = previous_pct
            elif previous_pct + 1 < self.functionparameter["loss_limit"]:
                loss_st.append(st)

        available_money = 0.0
        for st in loss_st:
            dateindex = st.getiindex(date)
            open_price = st.openprice(dateindex)
            held_volume = st.getheldvolume()
            loss_volume = int(
                held_volume * self.sizerparameter["adjust_lossing"] // 100 * 100
            )
            if loss_volume <= 0:
                continue
            sellable_volume = self.sizer.portfolio.get_sellable_volume(st, date)
            loss_volume = min(loss_volume, sellable_volume)
            if loss_volume <= 0:
                continue
            execution_price = open_price * (
                1 - self.sizer.portfolio.slippage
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
            profit_st.keys(), key=lambda item: profit_st[item], reverse=True
        ):
            dateindex = st.getiindex(date)
            open_price = st.openprice(dateindex)
            execution_price = open_price * (
                1 + self.sizer.portfolio.slippage
            )
            money_usage = available_money * profit_st[st] / totalpct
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


class buy_lowstrategy(Strategy.Strategy):
    """Contrarian entry after a large monthly drawdown."""

    phase = "entry"
    juncture = "open"
    priority = 7
    name = "buy_low"
    param = ("single", "signal")
    sizerparameter = {"buy": 0.2}
    functionparameter = {"buy_low": -0.3}

    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or date not in st.data.index:
            return
        realindex = max(st.getiindex(date) - 1, 0)
        monthlyfluctuation = st.monthly_pct_change(realindex)
        if pd.isna(monthlyfluctuation):
            return
        if monthlyfluctuation < self.functionparameter["buy_low"]:
            self.order(
                st,
                date,
                st.openprice(realindex + 1),
                parameter=self.sizerparameter["buy"],
            )
