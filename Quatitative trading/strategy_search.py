from __future__ import annotations

from copy import deepcopy
from itertools import combinations
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from fool.core import Engine
from fool.core import Stock
from fool.utils import Helper
from instance import (
    adjust,
    buy_lowstrategy,
    devourstrategy,
    indexstock,
    limit_prevent_loss_strategy,
    limit_sell_profit_strategy,
    macdstrategy,
    ma_strategy,
    pursue_trending,
    stockdic,
)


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
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5],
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
            "buy_parameter": [0.2, 0.3, 0.4],
        },
        "functionparameter": {
            "pct_change": [0.04, 0.05, 0.06],
            "volume_proportion": [1.5, 1.8, 2.0, 2.2],
        },
    },
    adjust: {
        "sizerparameter": {
            "adjust_lossing": [0.5, 0.6, 0.7, 0.8, 0.9],
        },
        "functionparameter": {
            "run_profit": [1.2, 1.3, 1.4],
            "loss_limit": [0.93, 0.95, 0.97],
        },
    },
    buy_lowstrategy: {
        "sizerparameter": {
            "buy": [0.1, 0.2, 0.3],
        },
        "functionparameter": {
            "buy_low": [-0.3, -0.4, -0.5, -0.6],
        },
    },
    ma_strategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
        "functionparameter": {},
    },
    limit_prevent_loss_strategy: {
        "sizerparameter": {},
        "functionparameter": {
            "selllimit": [0.85, 0.88, 0.90, 0.92, 0.95],
        },
    },
    limit_sell_profit_strategy: {
        "sizerparameter": {
            "selllimit": [0.5, 1.0],
        },
        "functionparameter": {
            "run_profit": [1.2, 1.3, 1.4, 1.5, 1.6],
        },
    },
}

SEARCH_RESULTS_DIR = Path("backtest_results")
TOP_SUBSET_COUNT = 2
COORDINATE_PASSES = 1
SAVED_EQUITY_COUNT = 10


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
    for name, symbol in stockdic.items(): ##todo: generalize stockdic(data fetching method)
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
        timespan="2y", ##todo: change seting up function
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
                yield ( ##todo: implement exhausive searching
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
    ##todo: add more parameter to refine evaluation logic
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


def _save_search_results(
    results,
    best_record,
    best_engine,
    equity_curves,
):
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

    equity_dir = SEARCH_RESULTS_DIR / "equity_curves"
    equity_dir.mkdir(exist_ok=True)
    for _, row in leaderboard.head(SAVED_EQUITY_COUNT).iterrows():
        run = int(row["run"])
        curve = equity_curves.get(run)
        if curve is None:
            continue
        curve.to_csv(equity_dir / f"run_{run:05d}.csv") ##todo: refine this logic
    return leaderboard


def load_result_equity_curves(results_dir, top_n=5):
    results_dir = Path(results_dir)
    leaderboard = pd.read_csv(results_dir / "leaderboard.csv")
    curves = {}

    for _, row in leaderboard.head(top_n).iterrows():
        run = int(row["run"])
        path = (
            results_dir
            / "equity_curves"
            / f"run_{run:05d}.csv"
        )
        if not path.exists():
            continue
        curve = pd.read_csv(
            path,
            index_col=0,
            parse_dates=True,
        )
        label = f"run {run}: {row['strategy']}"
        curves[label] = curve
    return leaderboard, curves

##todo: understand functions below
def rebuild_equity_curves_from_leaderboard(
    results_dir,
    top_n=5,
):
    results_dir = Path(results_dir)
    leaderboard = pd.read_csv(results_dir / "leaderboard.csv")
    stock_templates, index_templates = _prepare_data_templates()
    class_by_name = {
        strategy_class.__name__: strategy_class
        for strategy_class in (*FACTOR_STRATEGIES, *EXIT_STRATEGIES)
    }
    equity_dir = results_dir / "equity_curves"
    equity_dir.mkdir(parents=True, exist_ok=True)
    rebuilt = 0

    for _, row in leaderboard.head(top_n).iterrows():
        payload = json.loads(row["configuration_json"])
        configuration = {
            class_by_name[name]: settings
            for name, settings in payload.items()
        }
        factor_classes = tuple(
            strategy_class
            for strategy_class in FACTOR_STRATEGIES
            if strategy_class.__name__ in payload
        )
        run = int(row["run"])
        _, engine = _run_candidate(
            factor_classes,
            configuration,
            phase=f"replay_run_{run}",
            stock_templates=stock_templates,
            index_templates=index_templates,
            run_number=run,
        )
        if engine is None:
            continue
        engine.portfolio.equity_curve.to_csv(
            equity_dir / f"run_{run:05d}.csv"
        )
        rebuilt += 1
    return rebuilt


def plot_result_equity_curves(
    curves,
    column="portfolio_value",
    output_path=None,
    show=False,
):
    import matplotlib.pyplot as plt

    if not curves:
        raise ValueError("No equity curves were loaded")

    figure, axis = plt.subplots(figsize=(14, 7))
    for label, curve in curves.items():
        if column not in curve.columns:
            raise ValueError(
                f"Column {column!r} is not present in {label}"
            )
        axis.plot(
            curve.index,
            curve[column],
            label=label,
            linewidth=1.5,
        )

    axis.set_title(f"Strategy Comparison: {column}")
    axis.set_xlabel("Date")
    axis.set_ylabel(column.replace("_", " ").title())
    axis.legend()
    axis.grid(alpha=0.25)
    figure.tight_layout()

    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output_path, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    plt.close(figure)
    return output_path


def run_strategy_search():
    stock_templates, index_templates = _prepare_data_templates()
    results = []
    subset_best_records = {}
    subset_best_engines = {}
    global_best_record = None
    global_best_engine = None
    equity_curves = {}
    run_number = 1

    for subset_size in range(len(FACTOR_STRATEGIES) + 1):
        for factor_classes in combinations(
            FACTOR_STRATEGIES,
            subset_size,
        ):
            configuration = _default_configuration(
                (*factor_classes, *EXIT_STRATEGIES)
            )
            candidate_run = run_number
            record, engine = _run_candidate(
                factor_classes,
                configuration,
                phase="subset",
                stock_templates=stock_templates,
                index_templates=index_templates,
                run_number=candidate_run,
            )
            run_number += 1
            results.append(record)
            if engine is not None:
                equity_curves[candidate_run] = (
                    engine.portfolio.equity_curve.copy()
                )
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
                    candidate_run = run_number
                    record, engine = _run_candidate(
                        factor_classes,
                        candidate_configuration,
                        phase=(
                            f"tune_{subset_rank}_pass_{pass_number}_"
                            f"{parameter_label}"
                        ),
                        stock_templates=stock_templates,
                        index_templates=index_templates,
                        run_number=candidate_run,
                    )
                    run_number += 1
                    results.append(record)
                    if engine is not None:
                        equity_curves[candidate_run] = (
                            engine.portfolio.equity_curve.copy()
                        )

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
        equity_curves,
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

    _, curves = load_result_equity_curves(
        results_dir,
        top_n=5,
    )
    plot_result_equity_curves(
        curves,
        output_path=results_dir / "equity_comparison.png",
        show=False,
    )
    print(
        f"Equity comparison saved to "
        f"{(results_dir / 'equity_comparison.png').resolve()}"
    )
    return best_engine.portfolio.equity_curve.copy()

if __name__ == "__main__":
    main()
