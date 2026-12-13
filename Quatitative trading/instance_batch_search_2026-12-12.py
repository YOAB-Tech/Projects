from __future__ import annotations

from copy import deepcopy
from itertools import combinations
import json
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd

from fool.analysis import Analyzer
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


##stockdic['jdfa'] = '000725.SZ'
##stockdic['wskj'] = '300017.SZ'


indexstock = {'szzs': '000001.SS','szcz': '399001.SZ'}

class macdstrategy(Strategy.Strategy):  ##an example of how to use strategy class
    phase = "managed"
    juncture = "open"
    priority = 0
    name = "macd"
    param = ("single", "signal")
    functionparameter = {"macd": 0.1, "macdbefore": 0.5}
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
    sizerparameter = {"buy_parameter":0.3}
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
    functionparameter = {"selllimit": 0.9, "stop_price": 0.0}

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
    functionparameter = {"buy_low":-0.7}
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

FACTOR_STRATEGIES = (
    macdstrategy,
    devourstrategy,
    pursue_trending,
    adjust,
    buy_lowstrategy,
    ma_strategy,
)

SEARCH_RANGES = {
    macdstrategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5,0.6],
        },
        "functionparameter": {
            "macd": [0.05, 0.1, 0.15],
            "macdbefore": [0.3, 0.5, 0.7],
        },
    },
    devourstrategy: {
        "sizerparameter": {
            "buy_parameter": [0.2, 0.3, 0.4, 0.5, 0.6],
        },
        "functionparameter": {},
    },
    pursue_trending: {
        "sizerparameter": {
            "buy_parameter": [0.1,0.2, 0.3, 0.4,0.5],
        },
        "functionparameter": {
            "pct_change": [0.04, 0.05, 0.06,0.07],
            "volume_proportion": [1.5, 1.8, 2.0, 2.2],
        },
    },
    adjust: {
        "sizerparameter": {
            "adjust_lossing": [0.5, 0.6, 0.7, 0.8, 0.9,1.0],
        },
        "functionparameter": {
            "run_profit": [1.1,1.15,1.2, 1.3, 1.4],
            "loss_limit": [0.90, 0.93, 0.95, 0.97],
        },
    },
    buy_lowstrategy: {
        "sizerparameter": {
            "buy": [0.1, 0.2, 0.3,0.4],
        },
        "functionparameter": {
            "buy_low": [-0.3, -0.4, -0.5, -0.6,-0.7,-0.8],
        },
    },
    ma_strategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
        "functionparameter": {},
    },
    limit_prevent_loss_strategy: {
        "sizerparameter": {"selllimit":[0.7,0.8,0.9,1.0]},
        "functionparameter": {
            "selllimit": [0.85, 0.88, 0.90, 0.92, 0.95],
        },
    },
    limit_sell_profit_strategy: {
        "sizerparameter": {
            "selllimit": [0.5, 0.6,0.7,0.8,0.9,1.0],
        },
        "functionparameter": {
            "run_profit": [1.2, 1.3, 1.4, 1.5, 1.6],
        },
    },
}

SEARCH_RESULTS_DIR = Path("backtest_results")
TOP_SUBSET_COUNT = 2
COORDINATE_PASSES = 1


def _default_configuration(strategy_classes):
    return {
        strategy_class: {
            "sizerparameter": deepcopy(strategy_class.sizerparameter),
            "functionparameter": deepcopy(
                strategy_class.functionparameter
            ),
        }
        for strategy_class in strategy_classes
    }


def _build_configured_strategy(strategy_class, configuration):
    strategy = Helper.build_strategy(strategy_class)
    settings = configuration[strategy_class]
    strategy.sizerparameter.update(settings["sizerparameter"])
    strategy.functionparameter.update(settings["functionparameter"])
    return strategy


def _make_stock_universe(stock_templates=None, index_templates=None):
    stocklist = []
    for name, symbol in stockdic.items():
        data = (
            stock_templates[name].copy()
            if stock_templates is not None
            else None
        )
        stocklist.append(
            Stock.Stock(
                name=name,
                index=symbol,
                data=data,
                database_activation=stock_templates is None,
            )
        )

    indexstocklist = []
    for name, symbol in indexstock.items():
        data = (
            index_templates[name].copy()
            if index_templates is not None
            else None
        )
        indexstocklist.append(
            Stock.Stock(
                name=name,
                index=symbol,
                data=data,
                database_activation=index_templates is None,
            )
        )

    for stock in stocklist:
        stock.addrelated(indexstocklist)
    return stocklist, indexstocklist


def _clean_market_data(data):
    required = data[["Open", "High", "Low", "Close","Volume"]]
    return data.loc[required.notna().all(axis=1)].copy()


def _prepare_data_templates():
    stocklist, _ = _make_stock_universe()
    engine = Engine.Engine()
    engine.setup(
        products=stocklist,
        timespan="2y",
        cash=100000,
        commission=0.0002,
        stamp=0.0,
        slippage=0.0,
        mode="t+1",
    )
    engine.initialize(refresh=False, calculate_indicators=True)

    stock_templates = {
        stock.name: _clean_market_data(stock.data)
        for stock in stocklist
    }
    index_templates = {
        stock.name: _clean_market_data(stock.data)
        for stock in engine.portfolio.indexstock
    }
    return stock_templates, index_templates


def _single_parameter_variants(strategy_class, settings):
    ranges = SEARCH_RANGES.get(strategy_class, {})
    for group_name, parameters in ranges.items():
        for parameter_name, values in parameters.items():
            for value in values:
                candidate_settings = deepcopy(settings)
                candidate_settings[group_name][parameter_name] = value
                if candidate_settings == settings:
                    continue
                yield (
                    f"{strategy_class.name}.{parameter_name}={value}",
                    candidate_settings,
                )


def _configuration_json(factor_classes, configuration):
    payload = {
        strategy_class.__name__: configuration[strategy_class]
        for strategy_class in (*factor_classes, *EXIT_STRATEGIES)
    }
    return json.dumps(payload, sort_keys=True, default=str)


def _evaluate_engine(engine):
    equity = engine.portfolio.equity_curve.copy()
    if equity.empty:
        raise ValueError("Backtest produced an empty equity curve")

    values = equity["portfolio_value"].dropna()
    if values.empty:
        raise ValueError("Backtest produced no valid portfolio values")

    initial_cash = float(engine.portfolio.initialcash)
    final_value = float(values.iloc[-1])
    final_profit = final_value - initial_cash
    total_return = final_profit / initial_cash if initial_cash else 0.0

    running_peak = values.cummax()
    drawdown = values / running_peak - 1.0
    max_drawdown = float(drawdown.min())

    daily_returns = values.pct_change(fill_method=None).dropna()
    daily_std = float(daily_returns.std(ddof=0))
    sharpe = (
        float(daily_returns.mean()) / daily_std * np.sqrt(252)
        if daily_std > 0
        else 0.0
    )

    operations = engine.portfolio.operations
    buys = int(operations["buy"].sum()) if not operations.empty else 0
    sells = int((~operations["buy"]).sum()) if not operations.empty else 0

    score = total_return / max(abs(max_drawdown), 0.01)
    return {
        "final_value": final_value,
        "final_profit": final_profit,
        "total_return": total_return,
        "max_profit": float(equity["profit"].max()),
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
        "operations": len(operations),
        "buys": buys,
        "sells": sells,
        "score": score,
    }


def _run_candidate(
    factor_classes,
    configuration,
    phase,
    stock_templates,
    index_templates,
    run_number,
):
    label = "+".join(
        strategy_class.name for strategy_class in factor_classes
    ) or "exit_only"
    started = time.perf_counter()

    try:
        stocklist, _ = _make_stock_universe(
            stock_templates=stock_templates,
            index_templates=index_templates,
        )
        engine = Engine.Engine()
        engine.setup(
            products=stocklist,
            timespan="2y",
            cash=100000,
            commission=0.0002,
            stamp=0.0,
            slippage=0.0,
            mode="t+1",
        )

        strategy_classes = (*factor_classes, *EXIT_STRATEGIES)
        strategies = [
            _build_configured_strategy(strategy_class, configuration)
            for strategy_class in strategy_classes
        ]
        engine.addstrategy(strategies)
        engine.initialize(
            refresh=False,
            calculate_indicators=False,
        )
        engine.run(printcontents=False)

        return {
            "run": run_number,
            "phase": phase,
            "strategy": label,
            "configuration_json": _configuration_json(
                factor_classes,
                configuration,
            ),
            **_evaluate_engine(engine),
            "runtime_seconds": time.perf_counter() - started,
            "error": "",
        }, engine
    except Exception as error:
        return {
            "run": run_number,
            "phase": phase,
            "strategy": label,
            "configuration_json": _configuration_json(
                factor_classes,
                configuration,
            ),
            "final_value": np.nan,
            "final_profit": -np.inf,
            "total_return": np.nan,
            "max_profit": np.nan,
            "max_drawdown": np.nan,
            "sharpe": np.nan,
            "operations": 0,
            "buys": 0,
            "sells": 0,
            "score": -np.inf,
            "runtime_seconds": time.perf_counter() - started,
            "error": f"{type(error).__name__}: {error}",
        }, None


def _is_better(record, current_best):
    if current_best is None:
        return bool(np.isfinite(record["score"]))
    if not np.isfinite(record["score"]):
        return False
    return (
        record["score"],
        record["final_profit"],
    ) > (
        current_best["score"],
        current_best["final_profit"],
    )


def _save_search_results(results, best_record, best_engine):
    SEARCH_RESULTS_DIR.mkdir(exist_ok=True)
    leaderboard = pd.DataFrame(results).sort_values(
        ["score", "final_profit"],
        ascending=False,
    )
    leaderboard.to_csv(
        SEARCH_RESULTS_DIR / "leaderboard.csv",
        index=False,
    )

    best_payload = {
        "selection_metric": (
            "total_return / max(abs(max_drawdown), 0.01)"
        ),
        "record": {
            key: value.item() if isinstance(value, np.generic) else value
            for key, value in best_record.items()
        },
        "configuration": json.loads(
            best_record["configuration_json"]
        ),
    }
    (SEARCH_RESULTS_DIR / "best_strategy.json").write_text(
        json.dumps(best_payload, indent=2, default=str),
        encoding="utf-8",
    )
    best_engine.portfolio.equity_curve.to_csv(
        SEARCH_RESULTS_DIR / "best_equity_curve.csv"
    )
    best_engine.portfolio.operations.to_csv(
        SEARCH_RESULTS_DIR / "best_operations.csv",
        index=False,
    )
    return leaderboard


def run_strategy_search():
    stock_templates, index_templates = _prepare_data_templates()
    results = []
    subset_best_records = {}
    subset_best_engines = {}
    global_best_record = None
    global_best_engine = None
    run_number = 1

    for subset_size in range(len(FACTOR_STRATEGIES) + 1):
        for factor_classes in combinations(
            FACTOR_STRATEGIES,
            subset_size,
        ):
            configuration = _default_configuration(
                (*factor_classes, *EXIT_STRATEGIES)
            )
            record, engine = _run_candidate(
                factor_classes,
                configuration,
                phase="subset",
                stock_templates=stock_templates,
                index_templates=index_templates,
                run_number=run_number,
            )
            run_number += 1
            results.append(record)
            subset_best_records[factor_classes] = record
            if engine is not None:
                subset_best_engines[factor_classes] = engine
            if _is_better(record, global_best_record):
                global_best_record = record
                global_best_engine = engine

    ranked_subsets = sorted(
        subset_best_records,
        key=lambda subset: (
            subset_best_records[subset]["score"],
            subset_best_records[subset]["final_profit"],
        ),
        reverse=True,
    )[:TOP_SUBSET_COUNT]

    for subset_rank, factor_classes in enumerate(
        ranked_subsets,
        start=1,
    ):
        current_configuration = _default_configuration(
            (*factor_classes, *EXIT_STRATEGIES)
        )
        current_record = subset_best_records[factor_classes]
        current_engine = subset_best_engines.get(factor_classes)

        for pass_number in range(1, COORDINATE_PASSES + 1):
            for strategy_class in (
                *factor_classes,
                *EXIT_STRATEGIES,
            ):
                for parameter_label, candidate_settings in (
                    _single_parameter_variants(
                        strategy_class,
                        current_configuration[strategy_class],
                    )
                ):
                    candidate_configuration = deepcopy(
                        current_configuration
                    )
                    candidate_configuration[strategy_class] = (
                        candidate_settings
                    )
                    record, engine = _run_candidate(
                        factor_classes,
                        candidate_configuration,
                        phase=(
                            f"tune_{subset_rank}_pass_{pass_number}_"
                            f"{parameter_label}"
                        ),
                        stock_templates=stock_templates,
                        index_templates=index_templates,
                        run_number=run_number,
                    )
                    run_number += 1
                    results.append(record)

                    if _is_better(record, current_record):
                        current_record = record
                        current_engine = engine
                        current_configuration = candidate_configuration
                    if _is_better(record, global_best_record):
                        global_best_record = record
                        global_best_engine = engine

        subset_best_records[factor_classes] = current_record
        subset_best_engines[factor_classes] = current_engine

    if global_best_record is None or global_best_engine is None:
        raise RuntimeError("No valid strategy configuration was found")

    leaderboard = _save_search_results(
        results,
        global_best_record,
        global_best_engine,
    )
    return (
        leaderboard,
        global_best_record,
        global_best_engine,
        SEARCH_RESULTS_DIR,
    )


def main():
    leaderboard, best, best_engine, results_dir = run_strategy_search()

    print("\nTop configurations")
    print(leaderboard.head(10).to_string(index=False))
    print("\nBest configuration")
    print(
        json.dumps(
            json.loads(best["configuration_json"]),
            indent=2,
            default=str,
        )
    )
    print(f"\nResults saved to {results_dir.resolve()}")
    return best_engine.portfolio.equity_curve.copy()

if __name__ == "__main__":
    main()
