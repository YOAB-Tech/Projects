"""Forward-performance analytics, daily reports and export helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from studio.analytics import derive_trades


TRADING_DAYS = 252
MIN_RATIO_OBSERVATIONS = 60
MIN_CAGR_DAYS = 365


def _number(value, digits=8):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def operations_from_executions(executions: list[dict]) -> list[dict]:
    operations = []
    for execution in executions:
        buy = execution["side"] == "BUY"
        price = float(execution["fill_price"])
        volume = int(execution["quantity"])
        operations.append(
            {
                "name": execution["product_key"],
                "date": execution["trading_date"],
                "price": price,
                "volume": volume,
                "buy": buy,
                "totalprice": price * volume if buy else -price * volume,
                "strategy_id": execution.get("strategy_id"),
                "strategy_name": execution.get("strategy_name"),
                "strategy_version": execution.get("strategy_version"),
                "signal_id": execution.get("signal_id"),
                "order_id": execution.get("order_id"),
                "execution_id": execution.get("execution_id"),
                "order_phase": execution.get("order_phase"),
                "reason": execution.get("reason"),
            }
        )
    return operations


def derive_forward_trades(instance: dict, executions: list[dict], actions=()):
    assumptions = instance["assumptions"]
    settings = {
        "commission": float(assumptions.get("commission") or 0.0),
        "stamp": float(
            assumptions.get("stamp_duty")
            or assumptions.get("stamp")
            or 0.0
        ),
    }
    return derive_trades(operations_from_executions(executions), settings, actions=actions)


def benchmark_comparison(
    snapshots: list[dict],
    benchmark_bars: list[dict] | None,
    benchmark_key: str | None = None,
) -> dict | None:
    if not snapshots or not benchmark_bars:
        return None
    snapshot_dates = [item["trading_date"] for item in snapshots]
    frame = pd.DataFrame(benchmark_bars)
    frame["date"] = frame["date"].astype(str).str[:10]
    frame = frame.drop_duplicates("date", keep="first").sort_values("date")
    frame = frame.set_index("date")
    start_date = snapshot_dates[0]
    end_date = snapshot_dates[-1]
    available = frame.loc[(frame.index >= start_date) & (frame.index <= end_date)]
    if len(available) < 2 or not set(snapshot_dates).issubset(available.index):
        return None
    first_open = float(available.iloc[0]["open"])
    last_close = float(available.iloc[-1]["close"])
    if first_open <= 0:
        return None
    benchmark_return = last_close / first_open - 1.0
    strategy_return = (
        float(snapshots[-1]["ending_equity"])
        / float(snapshots[0]["start_equity"])
        - 1.0
    )
    common = []
    running_lookup = available["close"].astype(float)
    for snapshot in snapshots:
        day = snapshot["trading_date"]
        benchmark_value = float(running_lookup.loc[day]) / first_open * 100.0
        strategy_value = (
            float(snapshot["ending_equity"])
            / float(snapshots[0]["start_equity"])
            * 100.0
        )
        common.append(
            {
                "date": day,
                "strategy_index": _number(strategy_value, 6),
                "benchmark_index": _number(benchmark_value, 6),
            }
        )
    return {
        "benchmark": benchmark_key or "buy_and_hold",
        "method": (
            "Buy-and-hold from the first processed session open through the "
            "last processed session close; both indexes normalized to 100."
        ),
        "start_date": start_date,
        "end_date": end_date,
        "benchmark_return": _number(benchmark_return),
        "strategy_return": _number(strategy_return),
        "excess_return": _number(strategy_return - benchmark_return),
        "points": common,
    }


def performance_metrics(
    instance: dict,
    snapshots: list[dict],
    executions: list[dict],
    benchmark: dict | None = None,
) -> dict:
    warnings: list[str] = []
    lot = int(instance["assumptions"].get("risk", {}).get("lot_size", 100))
    off_lot = sum(1 for fill in executions if fill["side"] == "BUY" and int(fill["quantity"]) % lot)
    if off_lot:
        warnings.append(f"{off_lot} buy fills were not multiples of the configured lot size ({lot}).")
    trades, derived_costs, open_positions = derive_forward_trades(
        instance,
        executions,
        [event for snap in snapshots for event in (snap.get("payload") or {}).get("corporate_actions", [])],
    )
    if not snapshots:
        return {
            "sample": {"sessions": 0},
            "metrics": {},
            "trades": [],
            "open_positions": [],
            "warnings": [
                "No completed forward-testing sessions are available yet."
            ],
        }

    initial = float(instance["initial_capital"])
    values = pd.Series(
        [float(item["ending_equity"]) for item in snapshots],
        index=pd.to_datetime([item["trading_date"] for item in snapshots]),
        dtype=float,
    )
    daily_returns = pd.Series(
        [float(item["daily_return"]) for item in snapshots],
        index=values.index,
        dtype=float,
    )
    ending = float(values.iloc[-1])
    total_return = ending / initial - 1.0 if initial else 0.0
    running_peak = values.cummax().clip(lower=initial)
    drawdown = values / running_peak - 1.0
    max_drawdown = float(drawdown.min())
    first_date = pd.Timestamp(snapshots[0]["trading_date"])
    last_date = pd.Timestamp(snapshots[-1]["trading_date"])
    calendar_days = max(0, int((last_date - first_date).days))
    return_std = float(daily_returns.std(ddof=0)) if len(daily_returns) else 0.0
    downside = daily_returns[daily_returns < 0]
    downside_std = float(downside.std(ddof=0)) if len(downside) else 0.0

    cagr = None
    if calendar_days >= MIN_CAGR_DAYS and len(daily_returns) >= MIN_RATIO_OBSERVATIONS:
        if ending > 0 and initial > 0:
            cagr = (ending / initial) ** (365.0 / calendar_days) - 1.0
    else:
        warnings.append(
            "CAGR is withheld until at least 60 sessions and 365 calendar "
            "days of forward observations exist."
        )

    sharpe = None
    sortino = None
    if len(daily_returns) >= MIN_RATIO_OBSERVATIONS:
        if return_std > 0:
            sharpe = (
                float(daily_returns.mean())
                / return_std
                * math.sqrt(TRADING_DAYS)
            )
        if downside_std > 0:
            sortino = (
                float(daily_returns.mean())
                / downside_std
                * math.sqrt(TRADING_DAYS)
            )
    else:
        warnings.append(
            "Annualized Sharpe and Sortino ratios are withheld until at least "
            "60 daily forward returns exist."
        )
    if len(snapshots) < 20:
        warnings.append(
            "The forward-testing observation window is short; drawdown, "
            "exposure and win-rate estimates are unstable."
        )

    closed = [trade for trade in trades if trade.get("exit_date")]
    wins = [trade for trade in closed if float(trade.get("net_pnl") or 0.0) > 0]
    gross_profit = sum(
        max(0.0, float(trade.get("net_pnl") or 0.0)) for trade in closed
    )
    gross_loss = sum(
        max(0.0, -float(trade.get("net_pnl") or 0.0)) for trade in closed
    )
    average_trade_return = (
        float(
            np.mean(
                [
                    float(trade["return"])
                    for trade in closed
                    if trade.get("return") is not None
                ]
            )
        )
        if any(trade.get("return") is not None for trade in closed)
        else None
    )
    exposure_values = [
        float(item.get("exposure") or 0.0) for item in snapshots
    ]
    turnover = (
        sum(float(item.get("gross_value") or 0.0) for item in executions)
        / initial
        if initial
        else 0.0
    )
    traded_costs = sum(
        float(item.get("commission") or 0.0)
        + float(item.get("stamp_duty") or 0.0)
        for item in executions
    )
    slippage = sum(
        float(item.get("slippage_cost") or 0.0) for item in executions
    )

    metrics = {
        "initial_capital": _number(initial, 4),
        "ending_equity": _number(ending, 8),
        "total_pnl": _number(ending - initial, 8),
        "total_return": _number(total_return),
        "cumulative_return": _number(total_return),
        "max_drawdown": _number(max_drawdown),
        "daily_return": _number(snapshots[-1]["daily_return"]),
        "average_daily_return": _number(daily_returns.mean()),
        "daily_volatility": _number(return_std),
        "cagr": _number(cagr),
        "sharpe": _number(sharpe),
        "sortino": _number(sortino),
        "win_rate": _number(len(wins) / len(closed)) if closed else None,
        "profit_factor": (
            _number(gross_profit / gross_loss)
            if gross_loss > 0
            else None
        ),
        "closed_trades": len(closed),
        "fills": len(executions),
        "trades_per_100_sessions": _number(
            len(closed) / len(snapshots) * 100.0
            if snapshots
            else None
        ),
        "average_trade_return": _number(average_trade_return),
        "average_exposure": _number(float(np.mean(exposure_values))),
        "turnover": _number(turnover),
        "transaction_costs": _number(traded_costs + slippage),
        "commissions_and_stamp": _number(traded_costs),
        "slippage_cost": _number(slippage),
        "benchmark_return": _number(
            (benchmark or {}).get("benchmark_return")
        ),
        "excess_return": _number((benchmark or {}).get("excess_return")),
    }
    if benchmark:
        metrics["benchmark"] = benchmark["benchmark"]
    return {
        "sample": {
            "sessions": len(snapshots),
            "calendar_days": calendar_days,
            "first_session": snapshots[0]["trading_date"],
            "last_session": snapshots[-1]["trading_date"],
            "minimum_ratio_observations": MIN_RATIO_OBSERVATIONS,
            "minimum_cagr_days": MIN_CAGR_DAYS,
        },
        "metrics": metrics,
        "benchmark": benchmark,
        "trades": trades,
        "open_positions": positions_without_private(open_positions),
        "derived_costs": _number(derived_costs, 4),
        "warnings": warnings,
    }


def positions_without_private(positions: dict) -> list[dict]:
    output = []
    for product_key, item in positions.items():
        output.append(
            {
                "product_key": product_key,
                "quantity": int(item.get("volume") or 0),
                "average_entry_price": _number(item.get("average_price"), 8),
                "entry_date": item.get("entry_date"),
                "entry_attributions": item.get("entry_contributions") or [],
            }
        )
    return output


def build_daily_report(
    instance: dict,
    snapshot: dict,
    positions: list[dict],
    signals: list[dict],
    orders: list[dict],
    executions: list[dict],
    trades: list[dict],
    *,
    processing_ms: float,
    data_timestamp: str | None,
) -> dict:
    trading_date = snapshot["trading_date"]
    initial = float(instance["initial_capital"])
    ending = float(snapshot["ending_equity"])
    cumulative_return = ending / initial - 1.0 if initial else 0.0
    closed_today = [
        trade for trade in trades if str(trade.get("exit_date")) == trading_date
    ]
    status_counts = {}
    for order in orders:
        status_counts[order["status"]] = status_counts.get(order["status"], 0) + 1
    events = [{"type":"corporate_action","id":event["event_id"],
               "message":f"{event['kind']} {event['stock']} {event.get('amount',event.get('quantity'))}"}
              for event in (snapshot.get("payload") or {}).get("corporate_actions", [])]
    for signal in signals:
        events.append(
            {
                "type": "signal",
                "id": signal["signal_id"],
                "message": (
                    f"{signal['strategy_name']} {signal['side']} "
                    f"{signal['product_key']}"
                ),
            }
        )
    for order in orders:
        events.append(
            {
                "type": "order",
                "id": order["order_id"],
                "status": order["status"],
                "message": order.get("reason") or order["status"],
            }
        )
    for execution in executions:
        events.append(
            {
                "type": "execution",
                "id": execution["execution_id"],
                "message": (
                    f"{execution['side']} {execution['quantity']} "
                    f"{execution['product_key']} @ {execution['fill_price']}"
                ),
            }
        )
    for position in positions:
        events.append(
            {
                "type": "position_update",
                "id": position["product_key"],
                "message": (
                    f"quantity={position['quantity']} "
                    f"average_entry={position['average_entry_price']:.6f} "
                    f"valuation={position['valuation_price']:.6f}"
                ),
            }
        )
    return {
        "session": {
            "instance_id": instance["instance_id"],
            "market": instance["market"],
            "trading_date": trading_date,
            "data_timestamp": data_timestamp,
            "processing_time_ms": _number(processing_ms, 4),
            "status": "completed",
        },
        "portfolio": {
            "initial_capital": _number(initial, 4),
            "current_equity": _number(ending, 4),
            "cash": _number(snapshot["cash"], 4),
            "position_value": _number(snapshot["position_value"], 4),
            "daily_pnl": _number(snapshot["daily_pnl"], 4),
            "cumulative_pnl": _number(ending - initial, 4),
            "daily_return": _number(snapshot["daily_return"]),
            "cumulative_return": _number(cumulative_return),
            "current_drawdown": _number(snapshot["drawdown"]),
        },
        "activity": {
            "new_signals": len(signals),
            "new_orders": len(orders),
            "executed_orders": status_counts.get("filled", 0),
            "cancelled_orders": status_counts.get("cancelled", 0),
            "rejected_orders": status_counts.get("rejected", 0),
            "expired_orders": status_counts.get("expired", 0),
            "closed_trades": len(closed_today),
            "open_positions": len(positions),
        },
        "positions": positions,
        "events": events,
        "warnings": [],
    }


def render_report_markdown(report: dict) -> str:
    session = report["session"]
    portfolio = report["portfolio"]
    activity = report["activity"]
    lines = [
        f"# Forward-test daily report: {session['trading_date']}",
        "",
        f"- Instance: `{session['instance_id']}`",
        f"- Market: `{session['market']}`",
        f"- Data timestamp: `{session.get('data_timestamp')}`",
        f"- Processing time: {session.get('processing_time_ms')} ms",
        "",
        "## Portfolio",
        "",
        f"- Equity: {portfolio['current_equity']}",
        f"- Cash: {portfolio['cash']}",
        f"- Position value: {portfolio['position_value']}",
        f"- Daily P&L: {portfolio['daily_pnl']}",
        f"- Cumulative P&L: {portfolio['cumulative_pnl']}",
        f"- Daily return: {portfolio['daily_return']}",
        f"- Cumulative return: {portfolio['cumulative_return']}",
        f"- Current drawdown: {portfolio['current_drawdown']}",
        "",
        "## Trading activity",
        "",
        f"- New signals: {activity['new_signals']}",
        f"- New orders: {activity['new_orders']}",
        f"- Filled: {activity['executed_orders']}",
        f"- Rejected: {activity['rejected_orders']}",
        f"- Expired: {activity['expired_orders']}",
        f"- Closed trades: {activity['closed_trades']}",
        f"- Open positions: {activity['open_positions']}",
        "",
        "## Positions",
        "",
    ]
    if report["positions"]:
        lines.extend(
            [
                "| Symbol | Quantity | Average entry | Valuation | Unrealized |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for position in report["positions"]:
            lines.append(
                "| {symbol} | {quantity} | {average_entry_price:.6f} | "
                "{valuation_price:.6f} | {unrealized_pnl:.4f} |".format(
                    **position
                )
            )
    else:
        lines.append("No open positions.")
    lines.extend(["", "## Events", ""])
    if report["events"]:
        for event in report["events"]:
            lines.append(
                f"- **{event['type']}** `{event.get('id')}`: "
                f"{event.get('message') or event.get('status')}"
            )
    else:
        lines.append("No trading events in this session.")
    if report.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {item}" for item in report["warnings"])
    return "\n".join(lines) + "\n"


def write_export(
    output_directory,
    *,
    instance: dict,
    sessions: list[dict],
    signals: list[dict],
    orders: list[dict],
    executions: list[dict],
    snapshots: list[dict],
    positions: list[dict],
    analytics: dict,
    corrections: list[dict],
    engine_history=(),
) -> dict:
    directory = Path(output_directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)

    def clean_for_json(value):
        if isinstance(value, dict):
            return {
                key: clean_for_json(item)
                for key, item in value.items()
                if not key.endswith("_json")
            }
        if isinstance(value, list):
            return [clean_for_json(item) for item in value]
        if isinstance(value, (datetime, pd.Timestamp)):
            return value.isoformat()
        if isinstance(value, (np.integer,)):
            return int(value)
        if isinstance(value, (np.floating,)):
            return _number(value)
        return value

    manifest = {
        "instance.json": clean_for_json(instance),
        "engine_history.json": clean_for_json(list(engine_history)),
        "sessions.json": clean_for_json(sessions),
        "signals.json": clean_for_json(signals),
        "orders.json": clean_for_json(orders),
        "executions.json": clean_for_json(executions),
        "snapshots.json": clean_for_json(snapshots),
        "positions.json": clean_for_json(positions),
        "analytics.json": clean_for_json(analytics),
        "corrections.json": clean_for_json(corrections),
    }
    for filename, payload in manifest.items():
        (directory / filename).write_text(
            json.dumps(
                payload,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
                default=str,
            ),
            encoding="utf-8",
        )
    pandas_tables = {
        "sessions.csv": sessions,
        "signals.csv": signals,
        "orders.csv": orders,
        "executions.csv": executions,
        "snapshots.csv": snapshots,
        "positions.csv": positions,
        "trades.csv": analytics.get("trades") or [],
    }
    for filename, rows in pandas_tables.items():
        frame = pd.DataFrame(rows)
        if frame.empty:
            frame = pd.DataFrame(columns=["empty"])
        frame.to_csv(directory / filename, index=False)
    reports = directory / "reports"
    reports.mkdir(exist_ok=True)
    for session in sessions:
        report = session.get("report")
        if not report:
            continue
        day = session["trading_date"]
        (reports / f"{day}.json").write_text(
            json.dumps(
                clean_for_json(report),
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )
        (reports / f"{day}.md").write_text(
            render_report_markdown(report),
            encoding="utf-8",
        )
    summary_path = directory / "forward_test_summary.md"
    latest = analytics.get("metrics") or {}
    summary_lines = [
        f"# Forward test {instance['instance_id']}",
        "",
        f"- Strategy: {instance['strategy_name']}",
        f"- Market: {instance['market']}",
        f"- Status: {instance['status']}",
        f"- Created: {instance['created_at']}",
        f"- Last processed session: {instance.get('last_processed_session')}",
        "",
        "## Performance",
        "",
        f"- Total return: {latest.get('total_return')}",
        f"- Ending equity: {latest.get('ending_equity')}",
        f"- Max drawdown: {latest.get('max_drawdown')}",
        f"- Benchmark return: {latest.get('benchmark_return')}",
        f"- Closed trades: {latest.get('closed_trades')}",
        "",
        "Historical backtest figures are intentionally not mixed into this "
        "genuine forward-test history.",
    ]
    if analytics.get("warnings"):
        summary_lines.extend(
            ["", "## Warnings", ""]
            + [f"- {item}" for item in analytics["warnings"]]
        )
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    return {
        "directory": str(directory),
        "files": sorted(path.name for path in directory.iterdir()),
    }
