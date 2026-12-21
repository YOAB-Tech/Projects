"""Comparisons against reference backtests without merging their histories."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re

import pandas as pd

from fool.core import Engine, Stock
from quant_trading import analyze
from quant_trading.forward.execution import (
    StrategyCompatibilityError,
    configured_strategy,
    engine_fingerprint,
)
from quant_trading.forward.market import bars_to_frame
from studio.analytics import derive_trades


COMMON_METRICS = (
    "total_return",
    "max_drawdown",
    "sharpe",
    "sortino",
    "closed_trades",
    "trades_per_100_sessions",
    "win_rate",
    "average_trade_return",
    "transaction_costs",
    "average_exposure",
    "turnover",
)


def _finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _difference(left: dict, right: dict):
    output = {}
    for key in COMMON_METRICS:
        left_value = _finite(left.get(key))
        right_value = _finite(right.get(key))
        output[key] = (
            left_value - right_value
            if left_value is not None and right_value is not None
            else None
        )
    return output


def _trade_stats_from_operations(operations, settings):
    trades, _, _ = derive_trades(operations, settings)
    closed = [item for item in trades if item.get("exit_date")]
    returns = [
        float(item["return"])
        for item in closed
        if item.get("return") is not None
    ]
    wins = [
        item for item in closed if float(item.get("net_pnl") or 0.0) > 0
    ]
    return {
        "closed_trades": len(closed),
        "win_rate": len(wins) / len(closed) if closed else None,
        "average_trade_return": (
            sum(returns) / len(returns) if returns else None
        ),
    }

def compare_with_reference_backtest(
    service,
    instance_id: str,
    *,
    end_date=None,
):
    """Run the original batch engine on the same frozen configuration/data.

    This is an in-sample historical reconstruction for diagnostics. It is
    deliberately returned in a separate block and never appended to the
    forward equity history.
    """
    instance = service._get_instance(instance_id)
    if engine_fingerprint() != instance["engine_fingerprint"]:
        raise StrategyCompatibilityError(
            "Core execution code changed since this instance was created. "
            "Run the comparison in an environment matching the frozen "
            "engine fingerprint or create a new instance."
        )
    products = service.store.get_products(instance_id)
    product_definitions = [
        item for item in products if item["role"] == "product"
    ]
    selected_end = (
        str(end_date)[:10]
        if end_date is not None
        else instance.get("last_processed_session")
    )
    if not selected_end:
        raise ValueError(
            "No processed forward session exists; provide end_date for the "
            "reference backtest."
        )
    bars = service.store.load_market_bars(
        instance_id,
        through_date=selected_end,
    )
    stocks = []
    for product in product_definitions:
        frame = bars_to_frame(bars.get(product["product_key"]) or [])
        stock = Stock.Stock(
            index=product["symbol"],
            name=product["product_key"],
            data=frame,
            database_activation=False,
        )
        stock.table_name = product["product_key"]
        stocks.append(stock)

    assumptions = instance["assumptions"]
    engine = Engine.Engine()
    engine.setup(
        products=stocks,
        timespan=None,
        start_date=instance["start_date"],
        end_date=selected_end,
        cash=float(assumptions["initial_capital"]),
        commission=float(assumptions["commission"]),
        stamp=float(assumptions["stamp_duty"]),
        slippage=float(assumptions["slippage"]),
        mode=assumptions["settlement_mode"],
    )
    engine.addstrategy(
        [
            configured_strategy(spec)
            for spec in instance["strategy_specs"]
        ]
    )
    engine.initialize(
        refresh=False,
        calculate_indicators=True,
        copy_data_buffer=False,
    )
    engine.run()
    metrics = dict(
        analyze.evaluate_engine(
            engine,
            score_function=None,
            include_all=True,
        )
    )
    trade_stats = _trade_stats_from_operations(
        engine.portfolio.operations.to_dict("records"),
        {
            "commission": float(assumptions["commission"]),
            "stamp": float(assumptions["stamp_duty"]),
        },
    )
    metrics.update(trade_stats)
    trading_days = int(metrics.get("trading_days") or 0)
    metrics["trades_per_100_sessions"] = (
        trade_stats["closed_trades"] / trading_days * 100.0
        if trading_days
        else None
    )
    forward = service.analytics(instance_id)["metrics"]
    return {
        "forward_instance_id": instance_id,
        "forward": forward,
        "reference_backtest": {
            "start_date": instance["start_date"],
            "end_date": selected_end,
            "metrics": metrics,
        },
        "forward_minus_reference": _difference(forward, metrics),
        "warning": (
            "The reference is an in-sample historical reconstruction using "
            "the original batch Engine on the same frozen symbols and "
            "strategy configuration. It is not part of the live forward "
            "history and does not prove future performance."
        ),
    }


def compare_with_saved_run(
    service,
    instance_id: str,
    run_id: str,
):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", str(run_id)):
        raise ValueError("Invalid backtest run_id")
    instance = service._get_instance(instance_id)
    root = Path(service.settings.RESULTS_ROOT).resolve()
    candidate = (root / "runs" / run_id / "best_strategy.json").resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise ValueError("Backtest run path escapes results root") from error
    if not candidate.is_file():
        raise FileNotFoundError(f"Saved backtest run not found: {run_id}")
    payload = json.loads(candidate.read_text(encoding="utf-8"))
    record = payload.get("record") or {}
    forward = service.analytics(instance_id)["metrics"]
    reference = {
        "total_return": record.get("total_return"),
        "max_drawdown": record.get("max_drawdown"),
        "sharpe": record.get("sharpe"),
        "sortino": record.get("sortino"),
        "closed_trades": record.get("sells"),
        "trades_per_100_sessions": (
            float(record.get("sells") or 0)
            / float(record.get("trading_days") or 1)
            * 100.0
            if record.get("sells") is not None
            else None
        ),
        "win_rate": None,
        "average_trade_return": None,
        "transaction_costs": record.get("transaction_cost"),
        "average_exposure": record.get("average_exposure"),
        "turnover": record.get("turnover"),
    }
    return {
        "forward_instance_id": instance_id,
        "forward": forward,
        "saved_backtest": {
            "run_id": run_id,
            "record": record,
            "metrics": reference,
        },
        "forward_minus_saved_backtest": _difference(forward, reference),
        "warning": (
            "The saved search run may cover different dates, products, costs "
            "or parameters. It is an in-sample historical expectation only "
            "and is kept separate from genuine forward-test results."
        ),
    }

