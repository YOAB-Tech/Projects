"""Advanced derived research analytics over immutable saved results.

Nothing in this module changes engine behavior or historical run files.
Derived metrics are labeled and carry their calculation conventions.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import threading

import numpy as np
import pandas as pd

from fool.core.Stock import cache_path
from quant_trading import __version__, config, analyze as gauges
from quant_trading.strategies import normalize_strategy_configuration
from studio import analytics, catalog, instruments, market


TRADING_DAYS = 252
_CACHE_LOCK = threading.RLock()
_RESEARCH_CACHE = {}
_CACHE_LIMIT = 24
WARNING_THRESHOLDS = {
    "minimum_closed_trades": 20,
    "annualized_history_days": 252,
    "annualized_history_years": 1.0,
    "drawdown_warning": 0.30,
    "year_dispersion": 0.30,
    "top_five_positive_trade_share": 0.60,
    "top_month_positive_profit_share": 0.50,
    "parameter_value_min_samples": 5,
}


def _num(value, digits=8):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _safe_div(numerator, denominator):
    if denominator in (None, 0) or numerator is None:
        return None
    try:
        return numerator / denominator
    except (TypeError, ZeroDivisionError):
        return None


def _equity_series(equity):
    points = equity.get("points") or []
    if not points:
        return pd.Series(dtype=float)
    return pd.Series(
        [float(point["portfolio_value"]) for point in points],
        index=pd.to_datetime([point["date"] for point in points]),
        dtype=float,
    ).sort_index()


def _daily_returns(values, initial=None):
    return gauges.period_returns(values, initial).dropna()


def _sharpe(returns):
    if len(returns) < 2:
        return None
    std = float(returns.std(ddof=0))
    if not math.isfinite(std) or std == 0:
        return None
    return _num(float(returns.mean()) / std * math.sqrt(TRADING_DAYS))


def _drawdown(values, initial=None):
    return values / values.cummax().clip(lower=initial) - 1.0


def _subperiod_rows(values, trades, frequency, initial=None):
    if values.empty:
        return []
    buckets = defaultdict(list)
    for date, value in values.items():
        bucket = date.to_period("M") if frequency == "month" else (
            date.to_period("Q") if frequency == "quarter" else date.year
        )
        buckets[bucket].append((date, float(value)))
    rows = []
    for bucket in sorted(buckets):
        entries = buckets[bucket]
        period_values = pd.Series(
            [value for _, value in entries],
            index=pd.to_datetime([date for date, _ in entries]),
        )
        prior = values.loc[values.index < period_values.index[0]]
        start_value = float(prior.iloc[-1]) if len(prior) else float(initial or period_values.iloc[0])
        end_value = float(period_values.iloc[-1])
        period_dates = set(period_values.index.strftime("%Y-%m-%d"))
        period_trades = [
            trade
            for trade in trades
            if str(trade.get("exit_date")) in period_dates
        ]
        winners = [trade for trade in period_trades if (trade.get("net_pnl") or 0) > 0]
        period_returns = _daily_returns(period_values, start_value if len(prior) or initial else None)
        drawdown = _drawdown(period_values, start_value)
        label = str(bucket)
        rows.append(
            {
                "label": label,
                "start_date": period_values.index[0].strftime("%Y-%m-%d"),
                "end_date": period_values.index[-1].strftime("%Y-%m-%d"),
                "return": _num(end_value / start_value - 1 if start_value else None),
                "trade_count": len(period_trades),
                "win_rate": _num(len(winners) / len(period_trades) if period_trades else None),
                "max_drawdown": _num(drawdown.min()),
                "sharpe": _sharpe(period_returns),
                "period_return": _num(end_value / start_value - 1 if start_value else None),
                "observations": len(period_values),
            }
        )
    return rows


def _custom_period(values, trades, start_date, end_date, initial=None):
    if not start_date or not end_date:
        return None
    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    if start > end:
        raise ValueError("Custom period start_date must not be after end_date")
    sliced = values.loc[(values.index >= start) & (values.index <= end)]
    if len(sliced) < 2:
        return {
            "start_date": start_date,
            "end_date": end_date,
            "sufficient_data": False,
            "warning": "Fewer than two saved daily equity observations.",
        }
    prior = values.loc[values.index < sliced.index[0]]
    start_value = float(prior.iloc[-1]) if len(prior) else float(initial or sliced.iloc[0])
    period_trades = [
        trade
        for trade in trades
        if start_date <= str(trade.get("exit_date")) <= end_date
    ]
    winners = [trade for trade in period_trades if (trade.get("net_pnl") or 0) > 0]
    returns = _daily_returns(sliced, start_value)
    return {
        "start_date": start_date,
        "end_date": end_date,
        "sufficient_data": True,
        "return": _num(float(sliced.iloc[-1]) / start_value - 1 if start_value else None),
        "trade_count": len(period_trades),
        "win_rate": _num(len(winners) / len(period_trades) if period_trades else None),
        "max_drawdown": _num(_drawdown(sliced, start_value).min()),
        "sharpe": _sharpe(returns),
        "observations": len(sliced),
        "warning": "Small sample: interpret this custom window cautiously."
        if len(period_trades) < WARNING_THRESHOLDS["minimum_closed_trades"]
        else None,
    }


def _trade_analytics(trades, equity_values):
    if not trades:
        return {
            "available": False,
            "reason": "No closed trades can be derived from saved fills.",
        }
    pnls = [float(trade.get("net_pnl") or 0) for trade in trades]
    returns = [float(trade["return"]) for trade in trades if trade.get("return") is not None]
    streaks = []
    current_kind = None
    current_count = 0
    max_wins = 0
    max_losses = 0
    for pnl in pnls:
        kind = "win" if pnl > 0 else "loss" if pnl < 0 else "flat"
        if kind == current_kind:
            current_count += 1
        else:
            current_kind, current_count = kind, 1
        if kind == "win":
            max_wins = max(max_wins, current_count)
        elif kind == "loss":
            max_losses = max(max_losses, current_count)
        streaks.append(
            {
                "length": current_count,
                "kind": kind,
                "net_pnl": sum(pnls[: len(streaks) + 1])
                if False
                else None,
            }
        )
    by_weekday = defaultdict(list)
    by_month = defaultdict(list)
    for trade in trades:
        exit_date = pd.Timestamp(trade["exit_date"])
        by_weekday[exit_date.day_name()].append(float(trade.get("net_pnl") or 0))
        by_month[exit_date.month].append(float(trade.get("net_pnl") or 0))
    initial = float(equity_values.iloc[0]) if len(equity_values) else 0.0
    cumulative = initial
    trade_equity = []
    for index, trade in enumerate(trades, start=1):
        cumulative += float(trade.get("net_pnl") or 0)
        trade_equity.append(
            {"trade_id": index, "value": _num(cumulative, 4)}
        )
    return {
        "available": True,
        "distribution": {
            "minimum": _num(np.min(pnls), 4),
            "q1": _num(np.quantile(pnls, 0.25), 4),
            "median": _num(np.median(pnls), 4),
            "q3": _num(np.quantile(pnls, 0.75), 4),
            "maximum": _num(np.max(pnls), 4),
            "mean_return": _num(np.mean(returns)) if returns else None,
            "return_std": _num(np.std(returns)) if returns else None,
        },
        "largest_winners": sorted(trades, key=lambda item: item.get("net_pnl") or 0, reverse=True)[:5],
        "largest_losers": sorted(trades, key=lambda item: item.get("net_pnl") or 0)[:5],
        "maximum_winning_streak": max_wins,
        "maximum_losing_streak": max_losses,
        "exit_weekday": [
            {"label": day, "trades": len(values), "net_pnl": _num(sum(values), 4)}
            for day, values in sorted(by_weekday.items())
        ],
        "exit_month": [
            {"label": month, "trades": len(values), "net_pnl": _num(sum(values), 4)}
            for month, values in sorted(by_month.items())
        ],
        "trade_equity": trade_equity,
        "entry_hour_available": False,
        "direction_analysis_available": False,
    }


def _mae_mfe(trades, provider="yfinance", prices=None):
    symbols = sorted({str(trade["symbol"]) for trade in trades if trade.get("symbol")})
    if not symbols:
        return {"available": False, "reason": "No trade symbols are available."}
    if prices is None:
        database = cache_path(config.DATABASE_PATH, provider)
        if not database.is_file():
            return {"available": False, "reason": f"No local {provider} prices."}
        connection = sqlite3.connect(str(database))
        prices = {}
        try:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            registered = instruments.symbols(include_inactive=True)
            for symbol in symbols:
                if symbol not in registered or symbol not in tables:
                    continue
                safe = symbol.replace('"', '""')
                frame = pd.read_sql_query(
                    f'SELECT Date, High, Low FROM "{safe}" ORDER BY Date',
                    connection,
                    parse_dates=["Date"],
                )
                prices[symbol] = frame.set_index("Date")
        finally:
            connection.close()
    rows = []
    for trade in trades:
        frame = prices.get(str(trade["symbol"]))
        if frame is None or frame.empty:
            continue
        entry = pd.Timestamp(trade["entry_date"])
        exit_date = pd.Timestamp(trade["exit_date"])
        window = frame.loc[(frame.index >= entry) & (frame.index <= exit_date)]
        if window.empty:
            continue
        entry_price = float(trade["entry_price"])
        return_rate = float(trade.get("return") or 0)
        mae = float(window["Low"].min()) / entry_price - 1
        mfe = float(window["High"].max()) / entry_price - 1
        rows.append(
            {
                "trade_id": trade["trade_id"],
                "symbol": trade["symbol"],
                "entry_date": trade["entry_date"],
                "exit_date": trade["exit_date"],
                "mae": _num(mae),
                "mfe": _num(mfe),
                "net_return": _num(return_rate),
                "mfe_giveback": _num(max(0.0, mfe - return_rate)),
                "bars_observed": int(len(window)),
            }
        )
    if not rows:
        return {
            "available": False,
            "reason": "No overlapping saved daily OHLC rows were found.",
        }
    return {
        "available": True,
        "convention": (
            "Long trades only: MAE uses the lowest daily low and MFE uses the "
            "highest daily high between saved entry and exit dates, divided by "
            "derived average entry price. Daily bars cannot identify intraday ordering."
        ),
        "sample_size": len(rows),
        "average_mae": _num(np.mean([row["mae"] for row in rows])),
        "average_mfe": _num(np.mean([row["mfe"] for row in rows])),
        "profitable_giveback_average": _num(
            np.mean(
                [
                    row["mfe_giveback"]
                    for row in rows
                    if row["net_return"] > 0
                ]
            )
        )
        if any(row["net_return"] > 0 for row in rows)
        else None,
        "trades": rows,
    }


def _risk_metrics(values, benchmark_points, exposure, initial=None):
    returns = _daily_returns(values, initial)
    drawdown = _drawdown(values, initial) if len(values) else pd.Series(dtype=float)
    underwater = [
        {"date": date.strftime("%Y-%m-%d"), "value": _num(value)}
        for date, value in drawdown.items()
    ]
    longest = 0
    current = 0
    recovery_days = 0
    running_recovery = None
    for date, dd in drawdown.items():
        if dd < 0:
            current += 1
            longest = max(longest, current)
            if running_recovery is None:
                running_recovery = date
        else:
            if running_recovery is not None:
                recovery_days = max(recovery_days, (date - running_recovery).days)
                running_recovery = None
            current = 0
    downside = returns[returns < 0]
    rolling_vol = returns.rolling(20).std(ddof=0) * math.sqrt(TRADING_DAYS)
    quantile = float(returns.quantile(0.05)) if len(returns) else None
    tail = returns[returns <= quantile] if quantile is not None else pd.Series(dtype=float)
    benchmark = {}
    if benchmark_points:
        bench = pd.Series(
            [float(point["value"]) for point in benchmark_points],
            index=pd.to_datetime([point["date"] for point in benchmark_points]),
        ).sort_index()
        aligned = pd.concat(
            [returns.rename("portfolio"), _daily_returns(bench).rename("benchmark")],
            axis=1,
            join="inner",
        ).dropna()
        if len(aligned) >= 20:
            covariance = aligned["portfolio"].cov(aligned["benchmark"])
            variance = aligned["benchmark"].var()
            beta = covariance / variance if variance else None
            correlation = aligned["portfolio"].corr(aligned["benchmark"])
            active = aligned["portfolio"] - aligned["benchmark"]
            benchmark = {
                "observations": len(aligned),
                "beta": _num(beta),
                "correlation": _num(correlation),
                "tracking_error": _num(active.std(ddof=0) * math.sqrt(TRADING_DAYS)),
                "alpha_annualized": _num(
                    (
                        aligned["portfolio"].mean()
                        - (beta or 0) * aligned["benchmark"].mean()
                    )
                    * TRADING_DAYS
                ),
                "methodology": (
                    "Daily simple returns; beta=cov(portfolio,benchmark)/var(benchmark); "
                    "alpha=(mean portfolio - beta*mean benchmark)*252; risk-free rate=0."
                ),
            }
    return {
        "underwater_curve": underwater,
        "maximum_drawdown": _num(drawdown.min()) if len(drawdown) else None,
        "longest_underwater_observations": longest,
        "longest_underwater_days": int(longest),
        "maximum_recovery_days": recovery_days,
        "annualized_volatility": _num(returns.std(ddof=0) * math.sqrt(TRADING_DAYS))
        if len(returns) > 1
        else None,
        "downside_deviation": _num(
            math.sqrt(float((downside**2).mean()) * TRADING_DAYS)
        )
        if len(downside)
        else 0.0,
        "tail_loss_95": _num(quantile),
        "cvar_95": _num(tail.mean()) if len(tail) else None,
        "rolling_volatility": [
            {"date": date.strftime("%Y-%m-%d"), "value": _num(value)}
            for date, value in rolling_vol.dropna().items()
        ],
        "benchmark": benchmark,
        "exposure_average": _num(
            np.mean([point["value"] for point in exposure if point.get("value") is not None])
        )
        if exposure
        else None,
        "definitions": {
            "cvar_95": "Mean daily return at or below the 5th percentile.",
            "downside_deviation": "Annualized root-mean-square of negative daily returns.",
        },
    }


def _regime_rows(values, benchmark_points, exposure, retrospective=False):
    if not benchmark_points:
        return {
            "available": False,
            "reason": "No saved benchmark series is available.",
        }
    portfolio_returns = _daily_returns(values)
    bench_values = pd.Series(
        [float(point["value"]) for point in benchmark_points],
        index=pd.to_datetime([point["date"] for point in benchmark_points]),
    ).sort_index()
    benchmark_returns = _daily_returns(bench_values)
    aligned = pd.concat(
        [
            portfolio_returns.rename("portfolio"),
            benchmark_returns.rename("benchmark"),
        ],
        axis=1,
        join="inner",
    ).dropna()
    if len(aligned) < 25:
        return {
            "available": False,
            "reason": "Fewer than 25 common benchmark/portfolio daily returns.",
        }
    trailing_return = bench_values.pct_change(20, fill_method=None)
    trailing_vol = benchmark_returns.rolling(20).std(ddof=0) * math.sqrt(TRADING_DAYS)
    def threshold(series):
        if retrospective:
            return series.median()
        return series.expanding().median().shift(1)

    rows = []
    for family, indicator, cutoff, high, low in (
        ("Market direction", trailing_return, 0, "positive", "negative"),
        ("Market volatility", trailing_vol, threshold(trailing_vol), "high", "low"),
        ("Trend / range", trailing_return.abs(), threshold(trailing_return.abs()), "trending", "ranging"),
    ):
        valid = pd.DataFrame({"return": aligned["portfolio"], "value": indicator,
                              "cutoff": cutoff}, index=aligned.index).dropna()
        buckets = valid["return"].groupby(np.where(valid["value"] >= valid["cutoff"], high, low))
        for regime, returns in buckets:
            series = pd.Series(returns, dtype=float)
            wealth = (1 + series).cumprod()
            rows.append(
                {
                    "family": family,
                    "regime": regime,
                    "observations": len(series),
                    "average_daily_return": _num(series.mean()),
                    "annualized_sharpe": _sharpe(series),
                    "win_day_rate": _num((series > 0).mean()),
                    "max_drawdown": _num(_drawdown(wealth, 1.0).min()),
                }
            )
    return {
        "available": True,
        "definitions": {
            "direction": "Trailing 20-session benchmark return >= 0 vs negative.",
            "volatility": "20-session volatility and absolute return use median thresholds.",
            "leakage_note": (
                "Retrospective only. Full-sample medians include future sessions."
                if retrospective else "Historical only. Medians use prior completed windows."
            ),
            "timing": "Same-day returns grouped after the close. Incomplete windows excluded.",
        },
        "rows": rows,
    }


def _flat_configuration(value, prefix=""):
    output = {}
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            output.update(_flat_configuration(item, path))
    elif isinstance(value, list):
        output[prefix] = json.dumps(value, sort_keys=True, ensure_ascii=False)
    else:
        output[prefix] = value
    return output


def configuration_diff(left, right):
    left_flat = _flat_configuration(
        normalize_strategy_configuration(left or {})
    )
    right_flat = _flat_configuration(
        normalize_strategy_configuration(right or {})
    )
    rows = []
    for key in sorted(set(left_flat) | set(right_flat)):
        status = (
            "added"
            if key not in left_flat
            else "removed"
            if key not in right_flat
            else "changed"
            if left_flat[key] != right_flat[key]
            else "same"
        )
        if status != "same":
            rows.append(
                {
                    "path": key,
                    "status": status,
                    "left": left_flat.get(key),
                    "right": right_flat.get(key),
                }
            )
    return rows


def _parameter_sensitivity(detail):
    run, directory = catalog.resolve_run(
        detail["run"]["source"], detail["run"]["id"]
    )
    path = Path(directory) / "leaderboard.csv"
    if not path.exists():
        return {"available": False, "reason": "No saved leaderboard.csv."}
    frame = pd.read_csv(path)
    if "configuration_json" not in frame or "score" not in frame:
        return {"available": False, "reason": "Leaderboard has no parameter configurations."}
    groups = defaultdict(lambda: defaultdict(list))
    for _, row in frame.head(500).iterrows():
        try:
            score = float(row["score"])
            configuration = normalize_strategy_configuration(
                json.loads(row["configuration_json"])
            )
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not math.isfinite(score):
            continue
        parameter = _flat_configuration(configuration)
        for key, value in parameter.items():
            groups[key][str(value)].append(score)
    rows = []
    for parameter, values in sorted(groups.items()):
        for value, scores in values.items():
            if len(scores) < WARNING_THRESHOLDS["parameter_value_min_samples"]:
                continue
            rows.append(
                {
                    "parameter": parameter,
                    "value": value,
                    "samples": len(scores),
                    "mean_score": _num(np.mean(scores), 4),
                    "best_score": _num(np.max(scores), 4),
                }
            )
    return {
        "available": bool(rows),
        "source": "Saved search leaderboard configurations",
        "minimum_samples_per_value": WARNING_THRESHOLDS["parameter_value_min_samples"],
        "rows": rows,
        "note": (
            "Observed saved-candidate averages, not a controlled causal parameter effect. "
            "Values from different strategy subsets must not be read as isolated sensitivity."
        ),
    }


def _profit_concentration(trades, monthly):
    positive = sorted(
        [float(trade.get("net_pnl") or 0) for trade in trades if (trade.get("net_pnl") or 0) > 0],
        reverse=True,
    )
    total_positive = sum(positive)
    positive_months = sorted(
        [float(row.get("return") or 0) for row in monthly if (row.get("return") or 0) > 0],
        reverse=True,
    )
    return {
        "positive_trade_pnl_total": _num(total_positive, 4),
        "top_1_positive_trade_share": _num(_safe_div(positive[0], total_positive)) if positive else None,
        "top_5_positive_trade_share": _num(_safe_div(sum(positive[:5]), total_positive)) if positive else None,
        "top_positive_month_share": _num(_safe_div(positive_months[0], sum(positive_months))) if positive_months else None,
        "largest_trade_net_pnl": _num(max([trade.get("net_pnl") or 0 for trade in trades], default=None), 4),
    }


def _warnings(derived, yearly, monthly, trades, concentration, dataset_review):
    warnings = []
    t = WARNING_THRESHOLDS
    if len(trades) < t["minimum_closed_trades"]:
        warnings.append(
            {
                "code": "low_trade_count",
                "severity": "medium",
                "message": f"Only {len(trades)} closed trades; sample is below the documented {t['minimum_closed_trades']}-trade caution level.",
            }
        )
    if (derived.get("transaction_costs") or 0) == 0:
        warnings.append(
            {
                "code": "zero_costs",
                "severity": "info",
                "message": "Saved run costs are zero; results may be highly sensitive to realistic commission, stamp duty or slippage.",
            }
        )
    if concentration.get("top_5_positive_trade_share") is not None and concentration["top_5_positive_trade_share"] >= t["top_five_positive_trade_share"]:
        warnings.append(
            {
                "code": "trade_profit_concentration",
                "severity": "high",
                "message": f"Top five profitable trades contribute {concentration['top_5_positive_trade_share']:.1%} of gross positive trade P&L (threshold {t['top_five_positive_trade_share']:.0%}).",
            }
        )
    if concentration.get("top_positive_month_share") is not None and concentration["top_positive_month_share"] >= t["top_month_positive_profit_share"]:
        warnings.append(
            {
                "code": "period_profit_concentration",
                "severity": "medium",
                "message": f"The strongest positive month contributes {concentration['top_positive_month_share']:.1%} of positive monthly returns (threshold {t['top_month_positive_profit_share']:.0%}).",
            }
        )
    yearly_returns = [row["return"] for row in yearly if row.get("return") is not None]
    if len(yearly_returns) >= 2 and max(yearly_returns) - min(yearly_returns) >= t["year_dispersion"]:
        warnings.append(
            {
                "code": "subperiod_dispersion",
                "severity": "medium",
                "message": f"Yearly returns span {max(yearly_returns) - min(yearly_returns):.1%} from best to worst (threshold {t['year_dispersion']:.0%}).",
            }
        )
    if abs(derived.get("max_drawdown") or 0) >= t["drawdown_warning"]:
        warnings.append(
            {
                "code": "large_drawdown",
                "severity": "high",
                "message": f"Maximum drawdown is {derived.get('max_drawdown'):.1%}, beyond the documented {t['drawdown_warning']:.0%} caution level.",
            }
        )
    if len(yearly) < 2:
        warnings.append(
            {
                "code": "annualization",
                "severity": "info",
                "message": "Less than two calendar years are saved; annualized figures can be misleading.",
            }
        )
    warnings.append(
        {
            "code": "out_of_sample",
            "severity": "medium",
            "message": "The saved run does not contain a separate training/testing walk-forward record; treat performance as in-sample unless independently validated.",
        }
    )
    if dataset_review:
        warnings.append(
            {
                "code": "dataset_quality",
                "severity": "medium",
                "message": f"{dataset_review} cached dataset items are marked for quality review.",
            }
        )
    return warnings


def _provider(detail):
    run = detail.get("run_config") or {}
    return (run.get("settings") or run).get("data_provider", "yfinance")


def _dataset_fingerprint(provider="yfinance"):
    path = cache_path(config.DATABASE_PATH, provider)
    if not path.is_file():
        return {"identifier": str(path.resolve()), "sha256": None, "available": False}
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    stat = path.stat()
    return {
        "identifier": str(path.resolve()),
        "sha256": digest.hexdigest(),
        "bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
    }


def reproducibility(detail):
    run_config = detail.get("run_config") or {}
    engine = (
        run_config.get("engine_settings")
        or run_config.get("settings", {}).get("engine_settings")
        or {}
    )
    missing = []
    if not run_config:
        missing.append("run_config snapshot")
    if not detail.get("best_strategy", {}).get("configuration"):
        missing.append("best strategy configuration")
    if not engine:
        missing.append("engine settings")
    snapshot = run_config.get("settings", run_config).get("input_snapshot")
    if not snapshot:
        missing.append("Frozen price history")
    dataset = snapshot or _dataset_fingerprint(_provider(detail))
    return {
        "engine_version": __version__,
        "package": "quant_trading",
        "run_id": detail["run"]["id"],
        "source": detail["run"]["source"],
        "strategy": detail.get("best_strategy", {}).get("record", {}).get("strategy"),
        "configuration_snapshot_available": bool(run_config),
        "configuration": detail.get("best_strategy", {}).get("configuration") or {},
        "run_configuration": run_config,
        "engine_settings": engine,
        "dataset": dataset,
        "timeframe": "1d",
        "random_seed": run_config.get("random_seed"),
        "execution_timestamp": detail["run"].get("completed_at") or detail["run"].get("created_at"),
        "assumptions": {
            "mode": engine.get("mode"),
            "commission": engine.get("commission"),
            "stamp": engine.get("stamp"),
            "slippage": engine.get("slippage"),
        },
        "missing": missing,
        "fully_reproducible_claim": False,
        "limitation": (
            "Frozen market data and implementation hashes saved. Reproduction verifies winner equity and fills."
            if snapshot else "The manifest identifies the saved configuration and current data fingerprint. "
            "It does not prove that intermediate source files or an older database version are unchanged."
        ),
    }


def cost_scenarios(detail):
    engine = (
        detail.get("run_config", {}).get("engine_settings")
        or detail.get("run_config", {}).get("settings", {}).get("engine_settings")
        or config.ENGINE_SETTINGS
    )
    commission = float(engine.get("commission") or 0.0)
    slippage = float(engine.get("slippage") or 0.0)
    stamp = float(engine.get("stamp") or 0.0)
    return {
        "note": (
            "Search winner only. Checks saved equity and fills before changing costs. "
            "Uses frozen inputs when available, otherwise checks local prices against the saved result. "
            "Buy sizing excludes slippage, so adding slippage can cause a cash rejection."
        ),
        "requires_search_source": detail["run"]["source"] == "search",
        "source_run": detail["run"]["id"] if detail["run"]["source"] == "search" else None,
        "variants": [
            {"id": "base", "label": "Reproduce saved baseline", "engine": {"commission": commission, "stamp": stamp, "slippage": slippage}},
            {"id": "commission_2x", "label": "Commission × 2", "engine": {"commission": commission * 2, "stamp": stamp, "slippage": slippage}},
            {"id": "commission_5x", "label": "Commission × 5", "engine": {"commission": commission * 5, "stamp": stamp, "slippage": slippage}},
            {"id": "slippage_10bp", "label": "Slippage 10 bp", "engine": {"commission": commission, "stamp": stamp, "slippage": 0.001}},
            {"id": "slippage_25bp", "label": "Slippage 25 bp", "engine": {"commission": commission, "stamp": stamp, "slippage": 0.0025}},
            {"id": "stamp_10bp", "label": "Stamp duty 10 bp", "engine": {"commission": commission, "stamp": 0.001, "slippage": slippage}},
        ],
    }


def _analyze_uncached(source, run_id, candidate=None, start_date=None, end_date=None):
    inspected = analytics.inspect_run(source, run_id, candidate)
    detail = inspected["detail"]
    equity = inspected["equity"]
    base = inspected["analytics"]
    initial = base["derived_metrics"].get("initial_cash")
    provider = _provider(detail)
    trades = base.get("trades") or []
    values = _equity_series(equity)
    monthly = _subperiod_rows(values, trades, "month", initial)
    quarterly = _subperiod_rows(values, trades, "quarter", initial)
    yearly = _subperiod_rows(values, trades, "year", initial)
    custom = _custom_period(values, trades, start_date, end_date, initial)
    concentration = _profit_concentration(trades, monthly)
    derived_risk = _risk_metrics(
        values,
        base.get("benchmark") or [],
        base.get("exposure") or [],
        initial,
    )
    regimes = _regime_rows(
        values,
        base.get("benchmark") or [],
        base.get("exposure") or [],
    )
    frozen = analytics.saved_prices(detail, 0)
    mae_mfe = _mae_mfe(trades, provider, frozen)
    trade_analysis = _trade_analytics(trades, values)
    parameter_sensitivity = _parameter_sensitivity(detail)
    diagnostics = _warnings(
        base.get("derived_metrics") or {},
        yearly,
        monthly,
        trades,
        concentration,
        sum(
            1
            for item in market.datasets(provider)["items"]
            if item["quality"] == "review"
        ) if frozen is None and cache_path(config.DATABASE_PATH, provider).is_file() else 0,
    )
    return catalog._json_safe(
        {
            "source": source,
            "run_id": run_id,
            "candidate": candidate,
            "base_metrics": base.get("derived_metrics") or {},
            "base_charts": {
                "rolling": base.get("rolling") or [],
                "exposure": base.get("exposure") or [],
                "benchmark": base.get("benchmark") or [],
                "normalized_portfolio": base.get("normalized_portfolio") or [],
                "monthly_returns": base.get("monthly_returns") or [],
                "replay_available": bool(base.get("replay", {}).get("supported")),
            },
            "subperiods": {
                "monthly": monthly,
                "quarterly": quarterly,
                "yearly": yearly,
                "custom": custom,
            },
            "concentration": concentration,
            "trade_analytics": trade_analysis,
            "mae_mfe": mae_mfe,
            "risk": derived_risk,
            "regimes": regimes,
            "regimes_retrospective": _regime_rows(values, base.get("benchmark") or [], [], True),
            "parameter_sensitivity": parameter_sensitivity,
            "warnings": diagnostics,
            "warning_thresholds": WARNING_THRESHOLDS,
            "reproducibility": reproducibility(detail),
            "cost_scenarios": cost_scenarios(detail),
            "unsupported": {
                "walk_forward": (
                    "The existing search evaluates one date window and does not save a train/test split. "
                    "A walk-forward runner with disjoint out-of-sample windows is required."
                ),
                "intraday_mae_mfe": (
                    "Only daily OHLC is cached, so intraday ordering of high/low excursions is unavailable."
                ),
                "long_short": "Saved trades are long-only; short analytics have no data source.",
                "exit_reason": "Operations CSV does not store an exit reason.",
            },
        }
    )


def _cache_key(source, run_id, candidate, start_date, end_date):
    _, directory = catalog.resolve_run(source, run_id)
    directory = Path(directory)
    file_state = []
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        file_state.append((str(path.relative_to(directory)), stat.st_mtime_ns, stat.st_size))
    database_state = []
    for provider in ("yfinance", "tushare"):
        try:
            stat = cache_path(config.DATABASE_PATH, provider).stat()
            database_state.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            database_state.append((0, 0))
    return (
        source,
        run_id,
        candidate,
        start_date,
        end_date,
        tuple(database_state),
        tuple(sorted(file_state)),
    )


def analyze(source, run_id, candidate=None, start_date=None, end_date=None):
    """Analyze a run, caching immutable evidence by file and database state."""
    key = _cache_key(source, run_id, candidate, start_date, end_date)
    with _CACHE_LOCK:
        cached = _RESEARCH_CACHE.get(key)
    if cached is not None:
        return cached
    result = _analyze_uncached(
        source,
        run_id,
        candidate=candidate,
        start_date=start_date,
        end_date=end_date,
    )
    with _CACHE_LOCK:
        if len(_RESEARCH_CACHE) >= _CACHE_LIMIT:
            _RESEARCH_CACHE.pop(next(iter(_RESEARCH_CACHE)))
        _RESEARCH_CACHE[key] = result
    return result
