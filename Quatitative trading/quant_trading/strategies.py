"""Trading strategies used by the backtest and the exhaustive search.

The signal formulas and execution phases are inherited from the original
``instance.py`` / ``Strategies.py`` implementations.  ``randomstrategy`` is
deliberately omitted: Monte Carlo simulation is outside this search.
"""


from __future__ import annotations

from copy import deepcopy

import pandas as pd

from fool.core import Stock
from fool.strategy import Strategy
from fool.utils import Helper
from .kline_patterns import (
    gap_buying_signal_at,
    is_crossstar,
    is_trend,
    make_gap_info,
    precompute_swing_level_signals,
)


# Compatibility record for external scripts and pre-migration configuration
# files. New results always serialize the canonical names below.
LEGACY_STRATEGY_ALIASES = {
    "macdstrategy": "MACDStrategy",
    "ma_strategy": "MovingAverageCrossoverStrategy",
    "pursue_trending": "VolumeSurgeMomentumStrategy",
    "limit_prevent_loss_strategy": "StopLossStrategy",
    "limit_sell_profit_strategy": "TakeProfitStrategy",
    "devourstrategy": "OutsideBarReversalStrategy",
    "halfdevourstrategy": "TwoBarContinuationStrategy",
    "adjust": "LoserToWinnerRebalanceStrategy",
    "buy_lowstrategy": "MonthlyDipBuyStrategy",
    "jumpthrough": "SwingLevelBreakoutStrategy",
    "Gap": "OpeningGapStrategy",
    "BreakGap": "DownGapBreakoutStrategy",
}

# Parameter keys renamed together with their owning strategy.
LEGACY_PARAMETER_ALIASES = {
    "SwingLevelBreakoutStrategy": {
        "functionparameter": {"jumpthrough_gauge": "breakout_gauge"},
    },
}

__all__ = [
    "CrossStarStrategy",
    "DownGapBreakoutStrategy",
    "LEGACY_PARAMETER_ALIASES",
    "LEGACY_STRATEGY_ALIASES",
    "LoserToWinnerRebalanceStrategy",
    "MACDStrategy",
    "MonthlyDipBuyStrategy",
    "MovingAverageCrossoverStrategy",
    "OpeningGapStrategy",
    "OutsideBarReversalStrategy",
    "StopLossStrategy",
    "SwingLevelBreakoutStrategy",
    "TakeProfitStrategy",
    "TwoBarContinuationStrategy",
    "VolumeSurgeMomentumStrategy",
    "BullishSellingStrategy",
    "canonical_strategy_name",
    "canonical_strategy_subset_label",
    "normalize_strategy_configuration",
]


def canonical_strategy_name(name: str) -> str:
    """Resolve a current or legacy strategy name to its canonical name."""
    text = str(name)
    return LEGACY_STRATEGY_ALIASES.get(text, text)


def canonical_strategy_subset_label(label: str) -> str:
    """Canonicalize ``A+B+C`` labels used by pre-migration result files."""
    return "+".join(
        canonical_strategy_name(part)
        for part in str(label).split("+")
        if part
    )


def normalize_strategy_configuration(configuration: dict) -> dict:
    """Normalize legacy strategy and parameter keys in a saved configuration."""
    output = {}
    for raw_name, settings in dict(configuration or {}).items():
        name = canonical_strategy_name(raw_name)
        value = deepcopy(settings)
        parameter_aliases = LEGACY_PARAMETER_ALIASES.get(name, {})
        for section_name, aliases in parameter_aliases.items():
            section = value.get(section_name)
            if not isinstance(section, dict):
                continue
            for old_key, new_key in aliases.items():
                if old_key not in section:
                    continue
                if new_key in section and section[new_key] != section[old_key]:
                    raise ValueError(
                        f"Conflicting {name}.{section_name} keys: "
                        f"{old_key} and {new_key}"
                    )
                section[new_key] = section.pop(old_key)
        if name in output and output[name] != value:
            raise ValueError(
                f"Conflicting legacy and current configuration entries for {name}"
            )
        output[name] = value
    return output


class MACDStrategy(Strategy.Strategy):
    """MACD golden-cross entry with a zero-axis and volume-trend filter."""

    phase = "managed"
    juncture = "open"
    priority = 0
    name = "MACD Golden Cross"
    param = ("single", "signal")
    functionparameter = {"macd": 0.1, "macdbefore": 0.7}
    sizerparameter = {"buy_parameter": 0.3, "sell_parameter": 1}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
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
        if not (
            pd.notna(previous_goldencross)
            and pd.notna(previous_dif)
            and pd.notna(previous_dea)
            and pd.notna(previous_vma5)
            and pd.notna(previous_vma20)
            and pd.notna(previous_open)
            and pd.notna(previous_close)
            and pd.notna(before_dif)
            and pd.notna(before_dea)
            and pd.notna(before_vma5)
            and pd.notna(before_vma20)
        ):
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
        held_volume = st.getheldvolume()

        if held_volume > 0:
            sellingsignal = bool(st.deadcross(previous_index)) and (
                previous_dea < -before_threshold
                or previous_dea > before_threshold
            )
            if sellingsignal:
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


class MovingAverageCrossoverStrategy(Strategy.Strategy):
    """MA5 / MA20 crossover strategy."""

    phase = "managed"
    priority = 5
    juncture = "open"
    name = "Moving Average Crossover"
    param = ("single", "signal")
    sizerparameter = {"buy_parameter": 0.1, "sell_parameter": 1}
    functionparameter = {}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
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

        if signal:
            self.order(
                st,
                date=date,
                parameter=self.sizerparameter["buy_parameter"],
                price=openprice,
            )


class VolumeSurgeMomentumStrategy(Strategy.Strategy):
    """Momentum entry: strong previous-day return on a volume surge."""

    phase = "entry"
    priority = 4
    name = "Volume Surge Momentum"
    juncture = "open"
    param = ("single", "signal")
    sizerparameter = {"buy_parameter": 0.2}
    functionparameter = {"pct_change": 0.06, "volume_proportion": 1.6}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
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


class StopLossStrategy(Strategy.Strategy):
    """Intraday stop loss triggered when the low breaches the stop level."""

    phase = "exit"
    priority = 1
    name = "Stop Loss"
    juncture = "middle"
    param = ("single", "direct")
    sizerparameter = {"selllimit": 1}
    functionparameter = {"selllimit": 0.88, "stop_price": 0.0}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        realindex = st.getiindex(date)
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


class TakeProfitStrategy(Strategy.Strategy):
    """Laddered profit target that advances after a successful partial sale."""

    phase = "exit"
    priority = 2
    name = "Take Profit"
    juncture = "middle"
    param = ("single", "direct")
    sizerparameter = {"selllimit": 1}
    functionparameter = {"run_profit": 1.5}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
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
        if highprice <= targetprice:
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


class OutsideBarReversalStrategy(Strategy.Strategy):
    """Bullish / bearish engulfing pattern on the previous two bars."""

    phase = "entry"
    priority = 3
    name = "Outside Bar Reversal"
    juncture = "open"
    param = ("single", "signal")
    sizerparameter = {"sell_parameter": 1, "buy_parameter": 0.35}
    functionparameter = {"body_length": 0.04}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        iindex = self.getiindex(st, date)
        if iindex is None or iindex < 2:
            return
        gauge = self.functionparameter["body_length"]
        previousopen = st.openprice(iindex - 1)
        previousclose = st.closeprice(iindex - 1)
        if previousopen*(1-gauge) < previousclose < previousopen*(1+gauge):
            return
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

class TwoBarContinuationStrategy(Strategy.Strategy):
    """Two-candle continuation pattern with a partial profit exit.

    Bullish entry signal (uses two completed bars only):
      * bar[-2] is bullish: close[-2] > open[-2]
      * bar[-1] is bullish and closes above bar[-2]: close[-1] > close[-2]
      * bar[-1] opens inside and above bar[-2]'s open:
        open[-2] < open[-1] < close[-1]

    Bearish selling signal is the exact mirror. Entry executes at the current
    open after the completed signal. On a bearish signal, ``sell_parameter``
    determines the fraction of the position to sell. If that fraction rounds
    to zero 100-share lots, an eligible position is closed in full instead.
    """

    phase = "entry"
    priority = 8
    name = "Two-Bar Continuation"
    juncture = "open"
    param = ("single", "signal")
    sizerparameter = {"sell_parameter": 0.5, "buy_parameter": 0.1}
    functionparameter = {}

    def applystrategy(self, parameter: dict, product, date: pd.Timestamp):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        iindex = self.getiindex(st, date)
        if iindex is None or iindex < 2:
            return
        previousopen = st.openprice(iindex - 1)
        previousclose = st.closeprice(iindex - 1)
        beforepreviousclose = st.closeprice(iindex - 2)
        beforepreviousopen = st.openprice(iindex - 2)
        signal = (
                previousclose > beforepreviousclose > beforepreviousopen
                and beforepreviousopen < previousopen < previousclose
        )
        sellingsignal = (
                previousclose < beforepreviousclose < beforepreviousopen
                and beforepreviousopen > previousopen > previousclose
        )
        held_volume = st.getheldvolume()

        if held_volume > 0 and sellingsignal:
            sell_parameter = float(self.sizerparameter["sell_parameter"])
            sell_volume = Helper.volumetransformation(
                held_volume,
                abs(sell_parameter),
            )
            if sell_volume <= 0:
                # Positions below 200 shares make .25/.5/.75 round to zero
                # lots. Close all eligible shares rather than ignoring exit.
                sell_parameter = 1.0
            self.close(
                st,
                date,
                st.openprice(iindex),
                parameter=sell_parameter,
            )
            return

        if signal:
            self.order(
                st,
                date,
                st.openprice(iindex),
                parameter=self.sizerparameter["buy_parameter"],
            )

class LoserToWinnerRebalanceStrategy(Strategy.Strategy):
    """Loser-to-winner rebalancer run as a global strategy."""

    phase = "rebalance"
    priority = 6
    juncture = "open"
    name = "Loser-to-Winner Rebalance"
    param = ("global", "direct")
    sizerparameter = {"adjust_lossing": 0.7}
    functionparameter = {"run_profit": 1.3, "loss_limit": 0.95}

    def applystrategy(self, parameter, product, date):
        profit_st = {}
        loss_st = []

        for st in product:
            if st.data is None or not st.hasdate(date):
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


class MonthlyDipBuyStrategy(Strategy.Strategy):
    """Contrarian entry after a large monthly drawdown."""

    phase = "entry"
    juncture = "open"
    priority = 7
    name = "Monthly Dip Buy"
    param = ("single", "signal")
    sizerparameter = {"buy": 0.2}
    functionparameter = {"buy_low": -0.3}

    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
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


class CrossStarStrategy(Strategy.Strategy):
    """Trade at the open after a gapped cross star and a reversal candle."""

    juncture = "open"
    name = "Cross-Star"
    param = ("single", "signal")
    phase = "entry"
    sizerparameter = {"buy": 0.1, "sell": 0.5}
    functionparameter = {
        "effective_span": 15,
        "up_pct": 0.1,
        "down_pct": -0.1,
        "body_size": 0.03,
        "min_wick_pct": 0.005,
    }
    priority = 12

    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        realindex = st.getiindex(date)
        params = self.functionparameter
        span = params["effective_span"]
        trend_end = realindex - 3
        if trend_end < span:
            return

        star = realindex - 2
        star_high = st.highprice(star)
        star_low = st.lowprice(star)
        prior_close = st.closeprice(trend_end)
        if star_low <= prior_close <= star_high:
            return
        if not is_crossstar(
            st.openprice(star), st.closeprice(star), star_high, star_low, params["min_wick_pct"]
        ):
            return

        previous_open = st.openprice(realindex - 1)
        previous_close = st.closeprice(realindex - 1)
        change = st.window_return(trend_end, span)
        buysignal = (
            star_high < prior_close
            and previous_open > star_high
            and previous_close > previous_open * (1 + params["body_size"])
            and change < params["down_pct"]
            and is_trend(trend_end - span, trend_end, st.data, 0, params["down_pct"] / span)
        )
        sellsignal = (
            star_low > prior_close
            and previous_open < star_low
            and previous_close < previous_open * (1 - params["body_size"])
            and change > params["up_pct"]
            and is_trend(trend_end - span, trend_end, st.data, 1, params["up_pct"] / span)
        )
        if buysignal:
            self.order(
                st,
                date,
                st.openprice(realindex),
                parameter=self.sizerparameter["buy"],
            )
        elif sellsignal:
            self.close(
                st,
                date,
                st.openprice(realindex),
                parameter=self.sizerparameter["sell"],
            )


class SwingLevelBreakoutStrategy(Strategy.Strategy):
    """Trade openings that break through prior confirmed swing levels.

    Levels are confirmed pivot highs/lows from at most ``effective_span``
    completed bars before the current date. The current bar supplies only its
    opening price, so the signal has no lookahead.

    Breakout entry (when flat or adding to an existing position):
        previous close < pivot_high * (1 + breakout_gauge) <= current open

    Breakdown exit (when holding):
        previous close > pivot_low * (1 - breakout_gauge) >= current open

    ``sell`` is the fraction of the held position to exit on breakdown. If
    that fraction rounds to zero lots, all eligible shares are sold instead.
    """

    phase = "entry"
    juncture = "open"
    name = "Swing Level Breakout"
    param = ("single", "signal")
    priority = 9
    sizerparameter = {"buy": 0.2, "sell": 0.8}
    functionparameter = {
        "breakout_gauge": 0.03,
        "effective_span": 100,
        "pivot_width": 7,
    }

    def __init__(self, name):
        super().__init__(name)
        self._signal_cache = {}

    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        current_index = st.getiindex(date)
        effective_span =self.functionparameter["effective_span"]

        gauge = float(self.functionparameter["breakout_gauge"])
        pivot_width = int(
            self.functionparameter.get("pivot_width", 7))
        cache_key = (st.name, effective_span, gauge, pivot_width)
        signals = self._signal_cache.get(cache_key)
        if signals is None:
            signals = precompute_swing_level_signals(
                st.column_values("Open"),
                st.column_values("High"),
                st.column_values("Low"),
                st.column_values("Close"),
                effective_span=effective_span,
                breakout_gauge=gauge,
                pivot_width=pivot_width,
            )
            self._signal_cache[cache_key] = signals
        signal = signals.signal_at(current_index)
        if not signal:
            return

        openprice = float(signal.open_price)
        held_volume = st.getheldvolume()
        if held_volume > 0 and signal.is_breakdown:
            sell_parameter = float(self.sizerparameter["sell"])
            sell_volume = Helper.volumetransformation(
                held_volume,
                abs(sell_parameter),
            )
            if sell_volume <= 0:
                sell_parameter = 1.0
            self.close(
                st,
                date,
                openprice,
                parameter=sell_parameter,
            )
            return

        if signal.is_breakout:
            self.order(
                st,
                date,
                openprice,
                parameter=self.sizerparameter["buy"],
            )

class OpeningGapStrategy(Strategy.Strategy):
    """Trade percentage gaps between the previous close and today's open.

    Gap-up entry (when flat or adding to an existing position):
        current_open >= previous_close * (1 + gauge)
    Gap-down partial exit (when holding):
        current_open <= previous_close * (1 - gauge)

    Only the completed previous close and today's opening price are used.
    If the partial-sell fraction rounds to zero lots, all eligible shares are
    sold instead.
    """

    phase = "entry"
    juncture = "open"
    name = "Opening Gap"
    priority = 10
    param = ("single", "signal")
    sizerparameter = {"buy": 0.1, "sell": 0.8}
    functionparameter = {
        "gauge":0.03
    }
    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        current_index = st.getiindex(date)
        previousclose = st.closeprice(current_index-1)
        open = st.openprice(current_index)
        gauge = float(self.functionparameter["gauge"])
        signal = (
            open >= previousclose * (1 + gauge)
        )
        sellingsignal = (
            open <= previousclose * (1 - gauge)
        )
        held_volume = st.getheldvolume()
        if signal:
            self.order(
                st,
                date,
                open,
                parameter=self.sizerparameter["buy"],
            )
        elif held_volume > 0 and sellingsignal:
            sell_parameter = float(self.sizerparameter["sell"])
            sell_volume = Helper.volumetransformation(
                held_volume,
                abs(sell_parameter),
            )
            if sell_volume <= 0:
                sell_parameter = 1.0
            self.close(
                st,
                date,
                open,
                parameter=sell_parameter,
            )

class BullishSellingStrategy(Strategy.Strategy):
    phase = "exit"
    juncture = 'open'
    name = "Bullish Selling"
    priority = 10
    param = ("single", "signal")
    sizerparameter = {"sell": 1}
    functionparameter = {'pct_change':0.05}
    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        gauge = self.functionparameter["pct_change"]
        current_index = st.getiindex(date)
        if current_index < 1:
            return
        previousclose = st.closeprice(current_index-1)
        previousopen = st.openprice(current_index-1)
        open = st.openprice(current_index)
        signal = (
            previousopen <= previousclose * (1 - gauge)
        )
        if signal:
            self.close(
                st,
                date,
                open,
                parameter = self.sizerparameter["sell"],
            )
        return

class DownGapBreakoutStrategy(Strategy.Strategy):
    """Buy when an opening price breaks upward through a prior down gap.

    A down gap is recorded as ``(gap_date, gap_open, prior_close)`` where
    ``gap_open < prior_close``. The gap's resistance zone is:

        lower edge = gap_open
        upper edge = prior_close

    Buying requires yesterday's close to remain below the lower edge and
    today's open to clear the upper edge by ``gauge``:

        previous_close < gap_open
        current_open >= prior_close * (1 + gauge)

    Only completed gaps inside ``effective_span`` bars before today qualify.
    Gap information is cached per stock for the current candidate.
    """

    phase = "entry"
    juncture = "open"
    name = "Down-Gap Breakout"
    priority = 11
    param = ("single", "signal")
    sizerparameter = {"buy": 0.1, "sell": 1}
    functionparameter = {"gauge": 0.015, "effective_span": 100}

    def __init__(self, name):
        super().__init__(name)
        self._gap_info = {}

    def applystrategy(self, parameter, product, date):
        if not product:
            return
        date = pd.Timestamp(date)
        st: Stock.Stock = product[0]
        if st.data is None or not st.hasdate(date):
            return
        current_index = st.getiindex(date)
        if current_index <= 0:
            return
        cache_key = (st.name, id(st.data))
        gap_info = self._gap_info.get(cache_key)
        if gap_info is None:
            gap_info = make_gap_info(st.data, start_dateindex=1)
            self._gap_info[cache_key] = gap_info

        previous_close = st.closeprice(current_index - 1)
        open_price = st.openprice(current_index)
        gauge = float(self.functionparameter["gauge"])
        effective_span = int(
            round(float(self.functionparameter["effective_span"]))
        )
        if gap_buying_signal_at(
            gap_info,
            previous_close_price=previous_close,
            open_price=open_price,
            gauge=gauge,
            dateindex=current_index,
            effective_span=effective_span,
        ):
            self.order(
                st,
                date,
                open_price,
                parameter=self.sizerparameter["buy"],
            )



##todo: write more strategies


def __getattr__(name: str):
    """Resolve legacy strategy imports without making them canonical names."""
    canonical = LEGACY_STRATEGY_ALIASES.get(name)
    if canonical and canonical in globals():
        return globals()[canonical]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

