"""Derived analytics and daily-snapshot replay data for saved runs.

Inputs are limited to files already saved by the existing engine. Derived
fields are explicitly identified so the frontend never presents them as
original engine outputs.
"""

from __future__ import annotations

import json

from collections import defaultdict
from datetime import datetime
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from fool.core.Stock import cache_path
from quant_trading import analyze as gauges, config, snapshots
from quant_trading.analyze import TRADING_DAYS, YEAR_DAYS
from studio import catalog



def _number(value, digits=8):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _engine_settings(detail):
    run_config = detail.get("run_config") or {}
    return (
        run_config.get("engine_settings")
        or run_config.get("settings", {}).get("engine_settings")
        or run_config.get("current_config", {}).get("engine_settings")
        or {}
    )


def derive_trades(operations, settings, *, actions=()):
    """Reconstruct closed trades with the engine's average-cost convention.

    The portfolio records execution prices and volumes, while commission and
    stamp duty come from the saved run settings. Buy commission is capitalized
    into average cost and sell costs reduce realized P&L, matching Portfolio.
    Exit reason is not present in saved operations and is therefore not
    fabricated.
    """
    commission_rate = max(float(settings.get("commission") or 0.0), 0.0)
    stamp_rate = max(float(settings.get("stamp") or 0.0), 0.0)
    positions = {}
    trades = []
    total_costs = 0.0
    sequence = 0

    pending = {}
    if actions:
        timeline = [(str(op.get("date",""))[:10], 2, i, op) for i,op in enumerate(operations)]
        timeline += [(str(event["date"])[:10], 0 if event["kind"]=="bonus_entitlement" else 1, i,
                      {"action":event}) for i,event in enumerate(actions)
                     if event["kind"] in {"bonus_entitlement","bonus_listing"}]
        operations = [row[-1] for row in sorted(timeline,key=lambda row: row[:3])]

    def position_for(name):
        return positions.setdefault(name, {"volume":0,"average_price":0.0,"entry_date":None,
            "entry_sequence":None,"entry_contributions":[],"entries":[],"buy_fees":0.0})

    for operation in operations:
        action = operation.get("action")
        if action:
            name = action["stock"]
            key=(name,action["event_id"])
            shares=int(action["quantity"])
            pos=position_for(name)
            if action["kind"]=="bonus_entitlement":
                held=pos["volume"]
                if held!=int(action["record_quantity"]) or held<=0:
                    raise ValueError("Trade ledger does not reconcile with bonus entitlement")
                unit=pos["average_price"]*held/(held+shares)
                allocated_fee=pos["buy_fees"]*shares/(held+shares)
                pos["average_price"]=unit
                pos["buy_fees"]-=allocated_fee
                pending[key]=(shares, shares*unit, allocated_fee)
            else:
                quantity,basis,fee=pending.pop(key)
                if shares!=quantity:
                    raise ValueError("Bonus listing quantity differs from entitlement")
                if not quantity:
                    continue
                old=pos["volume"]
                pos["average_price"]=(pos["average_price"]*old+basis)/(old+quantity)
                pos["volume"]=old+quantity
                pos["buy_fees"]+=fee
                if old==0:
                    pos["entry_date"]=action["date"]
                    pos["entry_sequence"]=sequence
                pos["entry_contributions"].append({"strategy_id":"corporate_action",
                    "strategy_name":"Corporate action", "strategy_version":None,
                    "quantity":quantity,"execution_ids":[]})
            continue
        name = str(operation.get("name") or "")
        side = "BUY" if operation.get("buy") else "SELL"
        price = float(operation.get("price") or 0.0)
        volume = int(operation.get("volume") or 0)
        if not name or price <= 0 or volume <= 0:
            continue
        day = str(operation.get("date") or "")
        position = position_for(name)
        if side == "BUY":
            gross = price * volume
            fee = gross * commission_rate
            total_costs += fee
            old_volume = position["volume"]
            new_volume = old_volume + volume
            position["average_price"] = (
                position["average_price"] * old_volume + gross + fee
            ) / new_volume
            position["volume"] = new_volume
            position["entries"].append({key: operation.get(key) for key in (
                "date", "price", "volume", "strategy_id", "strategy_name", "execution_id"
            )})
            position["buy_fees"] += fee
            strategy_id = operation.get("strategy_id")
            if strategy_id or operation.get("strategy_name"):
                contribution = next(
                    (
                        item
                        for item in position["entry_contributions"]
                        if item["strategy_id"] == strategy_id
                        and item["strategy_name"] == operation.get("strategy_name")
                        and item["strategy_version"] == operation.get("strategy_version")
                    ),
                    None,
                )
                if contribution is None:
                    contribution = {
                        "strategy_id": strategy_id,
                        "strategy_name": operation.get("strategy_name"),
                        "strategy_version": operation.get("strategy_version"),
                        "quantity": 0.0,
                        "execution_ids": [],
                    }
                    position["entry_contributions"].append(contribution)
                contribution["quantity"] += volume
                if operation.get("execution_id"):
                    contribution["execution_ids"].append(operation["execution_id"])
            if old_volume <= 0:
                position["entry_date"] = day
                position["entry_sequence"] = sequence
            sequence += 1
            continue

        if position["volume"] <= 0:
            continue
        volume = min(volume, position["volume"])
        sell_gross = price * volume
        sell_fee = sell_gross * (commission_rate + stamp_rate)
        total_costs += sell_fee
        entry_price = float(position["average_price"])
        buy_fee = position["buy_fees"] * volume / position["volume"]
        position["buy_fees"] -= buy_fee
        net_pnl = (price - entry_price) * volume - sell_fee
        gross_pnl = net_pnl + buy_fee + sell_fee
        entry_date = position["entry_date"] or day
        held_before_sale = position["volume"]
        entry_contributions = []
        for contribution in position["entry_contributions"]:
            allocated_quantity = (
                volume
                * contribution["quantity"]
                / held_before_sale
                if held_before_sale
                else 0.0
            )
            entry_contributions.append(
                {
                    "strategy_id": contribution["strategy_id"],
                    "strategy_name": contribution["strategy_name"],
                    "strategy_version": contribution["strategy_version"],
                    "quantity": _number(allocated_quantity, 4),
                    "allocated_net_pnl": _number(
                        net_pnl * allocated_quantity / volume
                        if volume
                        else None,
                        4,
                    ),
                }
            )
        attributed_entries = [
            item for item in entry_contributions if item["strategy_id"] or item["strategy_name"]
        ]
        entry_strategy_id = (
            attributed_entries[0]["strategy_id"]
            if len(attributed_entries) == 1
            else "mixed"
            if len(attributed_entries) > 1
            else None
        )
        try:
            holding_days = max(
                0,
                (pd.Timestamp(day) - pd.Timestamp(entry_date)).days,
            )
        except (TypeError, ValueError):
            holding_days = None
        trades.append(
            {
                "trade_id": len(trades) + 1,
                "symbol": name,
                "direction": "LONG",
                "entry_date": entry_date,
                "entry_fills": list(position["entries"]),
                "entry_fees": _number(buy_fee, 6),
                "exit_date": day,
                "entry_price": _number(entry_price, 6),
                "exit_price": _number(price, 6),
                "quantity": volume,
                "gross_pnl": _number(gross_pnl, 4),
                "net_pnl": _number(net_pnl, 4),
                "return": _number(
                    net_pnl / (entry_price * volume)
                    if entry_price * volume
                    else None,
                    8,
                ),
                "fees": _number(sell_fee, 4),
                "holding_days": holding_days,
                "exit_reason": None,
                "entry_strategy_id": entry_strategy_id,
                "entry_strategy_name": (
                    attributed_entries[0]["strategy_name"]
                    if len(attributed_entries) == 1
                    else "Multiple strategies"
                    if len(attributed_entries) > 1
                    else None
                ),
                "entry_strategy_version": (
                    attributed_entries[0]["strategy_version"]
                    if len(attributed_entries) == 1
                    else None
                ),
                "entry_attributions": entry_contributions,
                "exit_strategy_id": operation.get("strategy_id"),
                "exit_strategy_name": operation.get("strategy_name"),
                "exit_strategy_version": operation.get("strategy_version"),
                "exit_signal_id": operation.get("signal_id"),
                "exit_order_id": operation.get("order_id"),
                "exit_execution_id": operation.get("execution_id"),
                "attribution_available": bool(
                    attributed_entries
                    or operation.get("strategy_id")
                    or operation.get("strategy_name")
                ),
                "_entry_sequence": position["entry_sequence"] or 0,
            }
        )
        position["volume"] -= volume
        if position["volume"] > 0 and held_before_sale > 0:
            remaining_ratio = position["volume"] / held_before_sale
            for contribution in position["entry_contributions"]:
                contribution["quantity"] *= remaining_ratio
        elif position["volume"] == 0:
            position["entry_contributions"] = []
            position["entries"] = []
        sequence += 1
        if position["volume"] == 0:
            position["average_price"] = 0.0
            position["entry_date"] = None
            position["entry_sequence"] = None

    trades.sort(
        key=lambda item: (
            item["entry_date"] or "",
            item["_entry_sequence"],
            item["trade_id"],
        )
    )
    for index, trade in enumerate(trades, start=1):
        trade["trade_id"] = index
        trade.pop("_entry_sequence", None)
    return trades, total_costs, positions


def _rolling_stats(points, window=60, initial=None):
    if len(points) < 2:
        return []
    values = pd.Series(
        [float(point["portfolio_value"]) for point in points],
        index=pd.to_datetime([point["date"] for point in points]),
        dtype=float,
    )
    returns = gauges.period_returns(values, initial)
    rolling_mean = returns.rolling(window).mean()
    rolling_std = returns.rolling(window).std(ddof=0)
    rolling_sharpe = (
        rolling_mean / rolling_std.replace(0, np.nan)
    ) * math.sqrt(TRADING_DAYS)
    return [
        {
            "date": date.strftime("%Y-%m-%d"),
            "return_20d": _number(values.iloc[index] / values.iloc[index - 20] - 1, 8)
            if index >= 20
            else None,
            "return_60d": _number(values.iloc[index] / values.iloc[index - 60] - 1, 8)
            if index >= 60
            else None,
            "sharpe_60d": _number(rolling_sharpe.iloc[index], 8),
        }
        for index, date in enumerate(values.index)
    ]


def _period_returns(values, frequency, initial=None):
    if frequency == "M":
        periods = values.groupby(
            [values.index.year, values.index.month]
        ).last()
        output = []
        previous = values.iloc[0] if initial is None else initial
        for (year, month), value in periods.items():
            output.append(
                {
                    "year": int(year),
                    "month": int(month),
                    "equity_pnl": _number(value - previous, 4),
                    "return": _number(value / previous - 1, 8)
                    if previous
                    else None,
                }
            )
            previous = value
        return output
    periods = values.groupby(values.index.year).last()
    output = []
    previous = values.iloc[0] if initial is None else initial
    for year, value in periods.items():
        output.append(
            {
                "year": int(year),
                "return": _number(value / previous - 1, 8)
                if previous
                else None,
            }
        )
        previous = value
    return output


def _histogram(values, edges, kind="percent"):
    counts = [0] * (len(edges) + 1)
    def format_edge(edge):
        if kind == "percent":
            return f"{edge * 100:.1f}%"
        if kind == "currency":
            return f"¥{edge:,.0f}"
        if kind == "days":
            return f"{edge:.0f}d"
        return f"{edge:g}"

    labels = []
    for index, edge in enumerate(edges):
        if index == 0:
            labels.append(f"< {format_edge(edge)}")
        else:
            labels.append(
                f"{format_edge(edges[index - 1])} to {format_edge(edge)}"
            )
    labels.append(f">= {format_edge(edges[-1])}")
    for value in values:
        if value is None or not math.isfinite(float(value)):
            continue
        position = 0
        while position < len(edges) and value >= edges[position]:
            position += 1
        counts[position] += 1
    return [{"label": label, "count": count} for label, count in zip(labels, counts)]


def saved_prices(detail, group):
    config_data = detail.get("run_config") or {}
    payload = config_data.get("settings", config_data)
    if not payload.get("input_snapshot"):
        return None
    run = detail["run"]
    _, directory = catalog.resolve_run(run["source"], run["id"])
    return snapshots.load(directory, payload, group=group)[group]


def _benchmark_curve(points, detail):
    run_config = detail.get("run_config") or {}
    saved = run_config.get("settings", run_config)
    weights = saved.get("benchmark_index_weights", config.BENCHMARK_INDEX_WEIGHTS)
    indexes = saved.get("indexes", config.INDEX_DICTIONARY)
    weights = {
        key: float(weight)
        for key, weight in dict(weights).items()
        if key in indexes and float(weight) > 0
    }
    if not weights or not points:
        return []
    total_weight = sum(weights.values())
    weights = {key: weight / total_weight for key, weight in weights.items()}
    dates = pd.to_datetime([point["date"] for point in points])
    curves = {}
    frozen = saved_prices(detail, 1)
    if frozen is not None:
        curves = {key: frame["Close"] for key, frame in frozen.items()}
    else:
        provider = run_config.get("settings", run_config).get("data_provider", "yfinance")
        database = cache_path(config.DATABASE_PATH, provider)
        if not database.is_file():
            return []
        connection = sqlite3.connect(str(database))
        try:
            for key in weights:
                safe = key.replace('"', '""')
                frame = pd.read_sql_query(
                    f'SELECT Date, Close FROM "{safe}" ORDER BY Date',
                    connection,
                )
                series = pd.Series(
                    pd.to_numeric(frame["Close"], errors="coerce").to_numpy(),
                    index=pd.to_datetime(frame["Date"], errors="coerce"),
                ).dropna()
                series = series.loc[dates[0]:dates[-1]]
                if series.empty or (series <= 0).any():
                    return []
                curves[key] = series
        except (pd.errors.DatabaseError, sqlite3.Error):
            return []
        finally:
            connection.close()
    try:
        weighted = gauges.benchmark_levels(dates, curves, weights) * 100
    except ValueError:
        return []
    return [
        {"date": date.strftime("%Y-%m-%d"), "value": float(value)}
        for date, value in weighted.items()
    ]


def inspect_run(source, run_id, candidate=None):
    resolved = catalog.resolve_run(source, run_id)
    detail = catalog.run_detail(source, run_id, candidate, resolved=resolved)
    selected = detail.get("candidate", candidate)
    equity = catalog.run_equity(source, run_id, candidate_run=selected, resolved=resolved)
    operations = catalog.run_operations(source, run_id, candidate_run=selected, resolved=resolved)
    directory = resolved[1]
    action_path = None
    if source == "studio":
        action_path = directory / "corporate_actions.json"
    elif source == "search" and (selected is None or str(selected) == str(detail["run"].get("best_run"))):
        action_path = directory / "best_corporate_actions.json"
    elif source == "replay":
        try:
            action_path = catalog._replay_path(directory, "operations", selected).with_suffix(".corporate_actions.json")
        except FileNotFoundError:
            pass
    actions = json.loads(action_path.read_text(encoding="utf8")) if action_path and action_path.is_file() else []
    analysis = analyze_records(detail, equity, operations, selected, actions=actions)
    analysis["corporate_actions"] = actions
    if ((source == "search" and selected is not None and str(selected) != str(detail["run"].get("best_run")))
            or (not operations and (detail.get("metrics") or {}).get("operations"))):
        analysis["fills_unavailable"] = True
        analysis["symbol_pnl"] = []
        for month in analysis["monthly_returns"]:
            month.update(trade_count=None, win_rate=None, realized_pnl=None, stocks=[])
        analysis["derived_metrics"] = {k: v for k, v in analysis["derived_metrics"].items()
                                       if k in {"volatility", "annualized_return", "initial_cash"}}
    return {"detail": detail, "equity": equity, "operations": operations, "analytics": analysis}


def analyze_run(source, run_id, candidate=None):
    return inspect_run(source, run_id, candidate)["analytics"]


def analyze_records(detail, equity, operations, candidate=None, *, actions=()):
    source, run_id = detail["run"]["source"], detail["run"]["id"]
    points = equity.get("points") or []
    settings = _engine_settings(detail)
    trades, derived_costs, positions = derive_trades(operations, settings, actions=actions)
    names = _stock_names(detail)
    for trade in trades:
        key = trade["symbol"]
        trade["stock_name"] = names.get(key) or (key if any("\u4e00" <= c <= "\u9fff" for c in key) else "名称未记录")

    if not points:
        return catalog._json_safe(
            {
                "trades": trades,
                "symbol_pnl": symbol_pnl(trades),
                "monthly_returns": _monthly_trades([], trades),
                "derived_metrics": {"derived": True, "transaction_costs": derived_costs},
                "has_daily_snapshots": False,
            }
        )
    values = pd.Series(
        [float(point["portfolio_value"]) for point in points],
        index=pd.to_datetime([point["date"] for point in points]),
        dtype=float,
    )
    initial = float(detail.get("metrics", {}).get("initial_cash")
                    or values.iloc[0] - (points[0].get("profit") or 0))
    returns = gauges.period_returns(values, initial).dropna()
    final = float(values.iloc[-1])
    elapsed_days = (values.index[-1] - values.index[0]).days
    total_return = final / initial - 1 if initial else None
    annualized = (
        (final / initial) ** (YEAR_DAYS / elapsed_days) - 1
        if initial and final > 0 and elapsed_days > 0
        else total_return
    )
    volatility = float(returns.std(ddof=0) * math.sqrt(TRADING_DAYS)) if len(returns) else 0.0
    winners = [trade for trade in trades if (trade.get("net_pnl") or 0) > 0]
    losers = [trade for trade in trades if (trade.get("net_pnl") or 0) < 0]
    holdings = [trade["holding_days"] for trade in trades if trade.get("holding_days") is not None]
    derived_metrics = {
        "derived": True,
        "trade_count": len(trades),
        "winning_trades": len(winners),
        "losing_trades": len(losers),
        "trade_win_rate": len(winners) / len(trades) if trades else None,
        "average_winning_trade": _number(np.mean([trade["net_pnl"] for trade in winners]), 4) if winners else None,
        "average_losing_trade": _number(np.mean([trade["net_pnl"] for trade in losers]), 4) if losers else None,
        "expectancy": _number(np.mean([trade["net_pnl"] for trade in trades]), 4) if trades else None,
        "average_holding_days": _number(np.mean(holdings), 2) if holdings else None,
        "initial_cash": _number(initial, 8),
        "volatility": _number(volatility, 8),
        "annualized_return": _number(annualized, 8),
        "transaction_costs": _number(derived_costs, 4),
        "open_position_count": sum(1 for item in positions.values() if item["volume"] > 0),
        "calculation_note": (
            "Derived from saved daily equity and execution rows using the run's "
            "saved commission/stamp settings. Exit reason is not recorded."
        ),
    }
    daily_returns = [float(value) for value in returns.dropna()]
    monthly = _monthly_trades(_period_returns(values, "M", initial), trades)
    yearly = _period_returns(values, "Y", initial)
    rolling = _rolling_stats(points, initial=initial)
    exposure = [
        {
            "date": point["date"],
            "value": _number(
                float(point.get("position_value") or 0)
                / float(point["portfolio_value"]),
                6,
            )
            if point.get("portfolio_value")
            else None,
        }
        for point in points
    ]
    normalized_portfolio = [
        {
            "date": point["date"],
            "portfolio": _number(
                float(point["portfolio_value"]) / initial * 100,
                6,
            ),
        }
        for point in points
        if points[0].get("portfolio_value")
    ]
    by_date = defaultdict(list)
    for operation in operations:
        by_date[str(operation.get("date"))].append(operation)
    drawdowns = values / values.cummax().clip(lower=initial) - 1
    benchmark = _benchmark_curve(points, detail)
    return catalog._json_safe(
        {
            "source": source,
            "run_id": run_id,
            "candidate": candidate,
            "trades": trades,
            "derived_metrics": derived_metrics,
            "has_daily_snapshots": True,
            "rolling": rolling,
            "drawdown_episodes": drawdown_episodes(values, initial),
            "symbol_pnl": symbol_pnl(trades),
            "monthly_returns": monthly,
            "yearly_returns": yearly,
            "daily_return_histogram": _histogram(
                daily_returns,
                [-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.03],
            ),
            "trade_pnl_histogram": _histogram(
                [float(trade["net_pnl"]) for trade in trades if trade.get("net_pnl") is not None],
                [-10000, -5000, -1000, 0, 1000, 5000, 10000],
                kind="currency",
            ),
            "holding_histogram": _histogram(
                [float(value) for value in holdings],
                [5, 10, 20, 40, 80, 160],
                kind="days",
            ),
            "exposure": exposure,
            "benchmark": benchmark,
            "normalized_portfolio": normalized_portfolio,
            "replay": {
                "supported": True,
                "resolution": "daily_portfolio_snapshot",
                "timeline": [
                    {
                        "date": point["date"],
                        "portfolio_value": point.get("portfolio_value"),
                        "cash": point.get("cash"),
                        "position_value": point.get("position_value"),
                        "drawdown": _number(drawdowns.iloc[index]),
                        "operations": by_date[str(point["date"])],
                    }
                    for index, point in enumerate(points)
                ],
                "limitations": (
                    "Saved results contain daily portfolio snapshots and fills, "
                    "but not historical signal snapshots or intraday bars. "
                    "Playback reveals only saved information at or before each date."
                ),
            },
        }
    )


def drawdown_episodes(values, initial=None):
    peak = initial if initial is not None else values.iloc[0]
    peak_date = values.index[0]
    episodes = []
    current = None
    for day, value in values.items():
        if value >= peak:
            if current:
                current["recovery"] = str(day.date())
                current = None
            peak, peak_date = value, day
        elif peak > 0:
            depth = value / peak - 1
            if current is None:
                current = {"peak": str(peak_date.date()), "depth": 0, "recovery": None}
                episodes.append(current)
            if depth < current["depth"]:
                current.update(depth=depth, trough=str(day.date()))
            current["underwater_days"] = (day - peak_date).days
    return sorted(episodes, key=lambda row: row["depth"])


def _stock_names(detail):
    """Resolve display names without changing the keys used to fetch prices or fills."""
    names = {}
    for item in catalog.products_catalog(include_inactive=True):
        for key in (item["key"], item["symbol"], item["canonical"]):
            names[key] = item["name"]
    saved = detail.get("run_config") or {}
    saved = saved.get("settings") or saved
    mapping = saved.get("stocks") or saved.get("products")
    if isinstance(mapping, dict):
        for key, ticker in mapping.items():
            if isinstance(ticker, str) and ticker in names:
                names.setdefault(key, names[ticker])
    return names


def _trade_stats(rows):
    return {
        "trade_count": len(rows),
        "win_rate": _number(sum(t["net_pnl"] > 0 for t in rows) / len(rows)) if rows else None,
        "net_pnl": _number(math.fsum(t["net_pnl"] for t in rows), 4),
    }


def symbol_pnl(trades):
    grouped = defaultdict(list)
    for trade in trades:
        grouped[trade["symbol"]].append(trade)
    rows = [{"symbol": key, "name": group[0].get("stock_name", key), **_trade_stats(group)}
            for key, group in grouped.items()]
    return sorted(rows, key=lambda item: -item["net_pnl"])


def _monthly_trades(periods, trades):
    """One trade per matched sell, attributed to exit month, including partial exits."""
    months = {(row["year"], row["month"]): row for row in periods}
    groups = defaultdict(list)
    for trade in trades:
        try:
            date = datetime.fromisoformat(trade["exit_date"])
        except (TypeError, ValueError):
            continue
        key = date.year, date.month
        groups[key].append(trade)
        months.setdefault(key, {"year": date.year, "month": date.month, "return": None, "equity_pnl": None})
    for key, month in months.items():
        rows = groups[key]
        stats = _trade_stats(rows)
        month.update(trade_count=stats["trade_count"], win_rate=stats["win_rate"],
                     realized_pnl=stats["net_pnl"], stocks=symbol_pnl(rows))
    return [months[key] for key in sorted(months)]
