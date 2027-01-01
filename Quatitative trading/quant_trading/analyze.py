"""Canonical analysis and gauge calculations.

This module lives in the ``quant_trading`` package (outside ``fool``). Search
evaluation, main and instance use these functions so every score component
and report is calculated in one place. Printing and charting deliberately
belong to ``plots.py``.

See ``docs/api_analyzer.md`` for formulas, return schemas and customization
examples for ``config.calculate_score``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


TRADING_DAYS = 252
YEAR_DAYS = 365.0


class LazyMetrics(dict):
    """Dict that calculates optional gauges only when a key is requested.

    ``calculate_score`` accesses metrics such as ``metrics["sharpe"]``.
    Normal dict lookup invokes ``__missing__`` here, so only those optional
    calculations run for each candidate. Core search fields are always
    present; ``materialize_all()`` fills the complete reporting schema once
    for the final winning candidate.
    """

    def __init__(self, loaders=None):
        super().__init__()
        self._loaders = dict(loaders or {})

    def __missing__(self, key):
        loader = self._loaders.get(key)
        if loader is None:
            raise KeyError(key)
        value = loader()
        self[key] = value
        return value

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def materialize_all(self):
        for key in self._loaders:
            if key not in self:
                self[key] = self._loaders[key]()
        return self


# ---------------------------------------------------------------------------
# Validation and basic series
# ---------------------------------------------------------------------------
def _require_equity(equity_curve) -> pd.DataFrame:
    if equity_curve is None or equity_curve.empty:
        raise ValueError("No equity curve")
    if "portfolio_value" not in equity_curve.columns:
        raise ValueError("Equity curve has no portfolio_value column")
    return equity_curve.copy()


def _require_datetime_equity(equity_curve) -> pd.DataFrame:
    equity = _require_equity(equity_curve)
    if not isinstance(equity.index, pd.DatetimeIndex):
        raise ValueError("must use datetime index")
    return equity.sort_index()


def opening_cash(equity):
    first = equity.iloc[0]
    return float(first["portfolio_value"] - first["profit"]) if pd.notna(first.get("profit")) else None


def period_returns(values, initial=None):
    """Include the first close when the starting balance is known."""
    returns = values.pct_change(fill_method=None)
    if initial and not values.empty:
        returns.iloc[0] = values.iloc[0] / initial - 1
    return returns


def daily_return_series(equity_curve) -> pd.Series:
    equity = _require_datetime_equity(equity_curve)
    return period_returns(equity["portfolio_value"].astype(float), opening_cash(equity)).rename("daily_return")


def drawdown_series(equity_curve, initial=None) -> pd.Series:
    """Peak-to-current drawdown as a decimal (for example -0.12 = -12%)."""
    equity = _require_equity(equity_curve)
    values = equity["portfolio_value"].astype(float).dropna()
    if values.empty:
        raise ValueError("No valid portfolio values")
    if initial is None:
        initial = opening_cash(equity)
    return (values / values.cummax().clip(lower=initial) - 1.0).rename("drawdown")


def cumulative_return_series(equity_curve, initial_cash=None) -> pd.Series:
    """Cumulative simple return as a decimal relative to starting capital."""
    equity = _require_equity(equity_curve)
    if "returnrate" in equity.columns:
        return equity["returnrate"].astype(float).rename("cumulative_return")
    values = equity["portfolio_value"].astype(float)
    if initial_cash is None:
        if "profit" in equity.columns:
            initial_cash = float(values.iloc[0] - equity["profit"].iloc[0])
        else:
            initial_cash = float(values.iloc[0])
    if not initial_cash:
        return pd.Series(0.0, index=values.index, name="cumulative_return")
    return (values / float(initial_cash) - 1.0).rename("cumulative_return")


# ---------------------------------------------------------------------------
# Core gauges
# ---------------------------------------------------------------------------
def max_profit(equity_curve, show=False) -> dict:
    """Maximum portfolio profit (equity minus initial cash) and its date."""
    equity = _require_equity(equity_curve)
    value = float(equity["profit"].max())
    peak_date = equity["profit"].idxmax()
    result = {"value": value, "date": peak_date}
    if show:
        from .plots import print_max_profit as display

        display(result)
    return result


def max_drawdown(equity_curve, show=False) -> dict:
    """Maximum peak-to-trough drawdown.

    ``value`` is a decimal percentage (negative), ``amount`` is the currency
    loss from running peak, ``date`` is the trough (legacy key).
    """
    equity = _require_equity(equity_curve)
    values = equity["portfolio_value"].astype(float).dropna().sort_index()
    if values.empty:
        raise ValueError("No valid portfolio values")
    running_peak = values.cummax().clip(lower=opening_cash(equity))
    drawdown = values / running_peak - 1.0
    trough_date = drawdown.idxmin()
    peak_value = float(running_peak.loc[trough_date])
    trough_value = float(values.loc[trough_date])
    peak_date = values.index[0] if peak_value > values.loc[:trough_date].max() else values.loc[:trough_date].idxmax()
    result = {
        "value": float(drawdown.min()),
        "amount": trough_value - peak_value,
        "date": trough_date,
        "peak_date": peak_date,
        "trough_date": trough_date,
    }
    if show:
        from .plots import print_max_drawdown as display

        display(result)
    return result


def operations_gauge(operations, show=False) -> dict:
    """Total, buy and sell operation counts."""
    if operations is None:
        operations = pd.DataFrame(columns=["buy"])
    result = {
        "total": int(len(operations)),
        "buys": int(operations["buy"].sum()) if len(operations) else 0,
        "sells": int((~operations["buy"].astype(bool)).sum())
        if len(operations)
        else 0,
    }
    if show:
        from .plots import print_operations_gauge as display

        display(result)
    return result


def _longest_true_run(mask: pd.Series) -> int:
    longest = current = 0
    for flag in mask.fillna(False).astype(bool):
        current = current + 1 if flag else 0
        longest = max(longest, current)
    return int(longest)


def _benchmark_weights(index_stocks, parameter=None) -> dict[str, float]:
    names = [stock.name for stock in index_stocks]
    if parameter is None:
        raw = {name: 1.0 for name in names}
    else:
        raw = {
            name: float(parameter[name])
            for name in names
            if name in parameter
        }
    total = sum(raw.values())
    if not raw or total == 0 or any(not np.isfinite(value) for value in raw.values()):
        raise ValueError("No weights")
    return {name: value / total for name, value in raw.items()}


def benchmark_levels(dates, closes, weights):
    """Base 1 at the first close, fixed weights reset each calendar year."""
    dates = pd.DatetimeIndex(dates)
    active = {k: float(w) for k, w in weights.items() if w}
    if not active or any(w < 0 or not np.isfinite(w) for w in active.values()):
        raise ValueError("Invalid benchmark weights")
    series = {}
    for name in active:
        if name not in closes:
            raise ValueError(f"Missing benchmark {name}")
        close = closes[name].sort_index().loc[dates[0]:dates[-1]].astype(float)
        if (close.empty or not close.index.is_unique or close.index[0] != dates[0]
                or close.index[-1] != dates[-1] or not dates.isin(close.index).all()
                or (close <= 0).any() or not np.isfinite(close).all()):
            raise ValueError(f"Incomplete benchmark coverage for {name}")
        series[name] = close
    combined = pd.DataFrame(series).ffill()
    relatives = combined.pct_change(fill_method=None).fillna(0).add(1)
    cumulative = relatives.groupby(relatives.index.year).cumprod()
    levels = cumulative.mul(pd.Series(active) / sum(active.values())).sum(axis=1)
    bases = levels.groupby(levels.index.year).last().cumprod().shift(1, fill_value=1)
    return (levels * levels.index.year.map(bases)).reindex(dates, method="ffill")


def _index_levels(dates, index_stocks, parameter):
    return benchmark_levels(dates, {s.name: s.data["Close"] for s in index_stocks},
                            _benchmark_weights(index_stocks, parameter))


def evaluate_engine(
    engine,
    score_function=None,
    benchmark_weights=None,
    fallback_min_drawdown: float = 0.01,
    include_all: bool = False,
) -> dict:
    """Compute core gauges eagerly and optional gauges only when requested.

    The returned dict is a ``LazyMetrics`` mapping. Core search/report fields
    (capital, return, drawdown, profit, operation counts, score) are always
    computed. Optional risk/benchmark/activity gauges are calculated the first
    time ``calculate_score(metrics)`` reads their key.

    Pass ``include_all=True`` to fill the complete reporting schema, used once
    after the search for the winning record.
    """
    portfolio = engine.portfolio
    equity = _require_equity(portfolio.equity_curve)
    values = equity["portfolio_value"].astype(float).dropna()
    if values.empty:
        raise ValueError("Backtest produced no valid portfolio values")
    if not isinstance(values.index, pd.DatetimeIndex):
        raise ValueError("must use datetime index")

    initial_cash = float(portfolio.initialcash)
    final_value = float(values.iloc[-1])
    final_profit = final_value - initial_cash
    total_return = final_profit / initial_cash if initial_cash else 0.0
    running_peak = values.cummax().clip(lower=initial_cash)
    drawdown = values / running_peak - 1.0
    max_drawdown_value = float(drawdown.min())
    operations = portfolio.operations
    operation_counts = operations_gauge(operations)

    # Always computed: needed by search ranking, progress, sorting or sorting
    # tie-breaks regardless of the selected score function.
    metrics = LazyMetrics()
    metrics.update(
        {
            "initial_cash": initial_cash,
            "final_value": final_value,
            "final_profit": final_profit,
            "total_return": float(total_return),
            "max_profit": float(equity["profit"].max()),
            "max_drawdown": max_drawdown_value,
            "operations": operation_counts["total"],
            "buys": operation_counts["buys"],
            "sells": operation_counts["sells"],
        }
    )

    # Shared lazy intermediates (each computed at most once per candidate).
    cache = {}

    def daily_returns():
        if "daily_returns" not in cache:
            cache["daily_returns"] = period_returns(values, initial_cash).dropna()
        return cache["daily_returns"]

    def drawdown_details():
        if "drawdown_details" not in cache:
            trough_date = drawdown.idxmin()
            prior = values.loc[:trough_date]
            peak_date = values.index[0] if initial_cash > prior.max() else prior.idxmax()
            cache["drawdown_details"] = {
                "amount": float(
                    values.loc[trough_date] - running_peak.loc[trough_date]
                ),
                "peak_date": peak_date,
                "trough_date": trough_date,
                "duration_days": int(
                    (pd.Timestamp(trough_date) - pd.Timestamp(peak_date)).days
                ),
            }
        return cache["drawdown_details"]

    def elapsed_days():
        if "elapsed_days" not in cache:
            cache["elapsed_days"] = float(
                (values.index[-1] - values.index[0]).days
            )
        return cache["elapsed_days"]

    def annualized_return():
        days = elapsed_days()
        if days > 0 and initial_cash > 0 and final_value > 0:
            return float(
                (final_value / initial_cash) ** (YEAR_DAYS / days) - 1.0
            )
        return float(total_return)

    def average_monthly_return():
        """Mean month-end-to-month-end portfolio return."""
        if "monthly_return" not in cache:
            monthly_values = values.resample("ME").last().dropna()
            monthly_returns = period_returns(monthly_values, initial_cash).dropna()
            cache["monthly_return"] = (
                float(monthly_returns.mean())
                if len(monthly_returns)
                else 0.0
            )
        return cache["monthly_return"]

    def average_daily_return():
        returns = daily_returns()
        return float(returns.mean()) if len(returns) else 0.0

    def daily_volatility():
        returns = daily_returns()
        return float(returns.std(ddof=0)) if len(returns) else 0.0

    def downside_std():
        downside = daily_returns()[daily_returns() < 0]
        return float(downside.std(ddof=0)) if len(downside) else 0.0

    def benchmark_stats():
        if "benchmark_stats" in cache:
            return cache["benchmark_stats"]
        stocks = list(getattr(portfolio, "indexstock", None) or [])
        result = dict(benchmark_return=None, excess_return=None, information_ratio=None, tracking_error=None)
        if stocks:
            try:
                levels = _index_levels(values.index, stocks, benchmark_weights)
            except ValueError as exc:
                metrics["benchmark_warning"] = str(exc)
            else:
                benchmark_return = float(levels.iloc[-1] - 1)
                result.update(benchmark_return=benchmark_return, excess_return=total_return - benchmark_return)
                active = daily_returns().subtract(levels.pct_change(fill_method=None)).dropna()
                if len(active) > 1:
                    std = float(active.std(ddof=0))
                    result["tracking_error"] = std * np.sqrt(TRADING_DAYS)
                    if std:
                        result["information_ratio"] = float(active.mean()) / std * np.sqrt(TRADING_DAYS)
        else:
            metrics["benchmark_warning"] = "No benchmark configured"
        cache["benchmark_stats"] = result
        return result

    def profit_factor():
        returns = daily_returns()
        gains = float(returns[returns > 0].sum())
        losses = float(-returns[returns < 0].sum())
        return gains / losses if losses > 0 else 0.0

    def average_exposure():
        position_value = equity["position_value"].astype(float).reindex(
            values.index
        )
        exposure = (
            position_value / values.replace(0.0, np.nan)
        ).fillna(0.0)
        return float(exposure.mean())

    def turnover():
        if not len(operations):
            return 0.0
        gross = float(operations["totalprice"].abs().sum())
        return gross / initial_cash if initial_cash else 0.0

    loaders = {
        "annualized_return": annualized_return,
        "cagr": annualized_return,
        "monthly_return": average_monthly_return,
        "average_monthly_return": average_monthly_return,
        "max_drawdown_amount": lambda: drawdown_details()["amount"],
        "max_drawdown_peak_date": lambda: str(
            pd.Timestamp(drawdown_details()["peak_date"]).date()
        ),
        "max_drawdown_trough_date": lambda: str(
            pd.Timestamp(drawdown_details()["trough_date"]).date()
        ),
        "max_drawdown_duration_days": lambda: drawdown_details()[
            "duration_days"
        ],
        "longest_underwater_bars": lambda: _longest_true_run(drawdown < 0),
        "average_daily_return": average_daily_return,
        "daily_volatility": daily_volatility,
        "annualized_volatility": lambda: daily_volatility()
        * np.sqrt(TRADING_DAYS),
        "sharpe": lambda: (
            average_daily_return()
            / daily_volatility()
            * np.sqrt(TRADING_DAYS)
            if daily_volatility() > 0
            else 0.0
        ),
        "sortino": lambda: (
            average_daily_return()
            / downside_std()
            * np.sqrt(TRADING_DAYS)
            if downside_std() > 0
            else 0.0
        ),
        "calmar": lambda: (
            annualized_return() / abs(max_drawdown_value)
            if max_drawdown_value < 0
            else 0.0
        ),
        "return_to_drawdown": lambda: (
            total_return / abs(max_drawdown_value)
            if max_drawdown_value < 0
            else 0.0
        ),
        "positive_days": lambda: int((daily_returns() > 0).sum()),
        "negative_days": lambda: int((daily_returns() < 0).sum()),
        "flat_days": lambda: int((daily_returns() == 0).sum()),
        "win_day_rate": lambda: (
            int((daily_returns() > 0).sum())
            / (
                int((daily_returns() > 0).sum())
                + int((daily_returns() < 0).sum())
            )
            if int((daily_returns() > 0).sum())
            + int((daily_returns() < 0).sum())
            else 0.0
        ),
        "best_day_return": lambda: (
            float(daily_returns().max()) if len(daily_returns()) else 0.0
        ),
        "worst_day_return": lambda: (
            float(daily_returns().min()) if len(daily_returns()) else 0.0
        ),
        "profit_factor": profit_factor,
        "average_exposure": average_exposure,
        "turnover": turnover,
        "transaction_cost": lambda: float(
            getattr(portfolio, "commissioncost", 0.0)
        ),
        "trading_days": lambda: int(len(values)),
        "elapsed_days": elapsed_days,
        "benchmark_return": lambda: benchmark_stats()["benchmark_return"],
        "excess_return": lambda: benchmark_stats()["excess_return"],
        "information_ratio": lambda: benchmark_stats()["information_ratio"],
        "tracking_error": lambda: benchmark_stats()["tracking_error"],
    }
    metrics._loaders.update(loaders)

    if score_function is not None:
        if not callable(score_function):
            raise TypeError("score_function must be callable")
        try:
            metrics["score"] = float(score_function(metrics))
        except TypeError as exc:
            if "benchmark_warning" in metrics:
                raise ValueError("Score requires a valid benchmark. " + metrics["benchmark_warning"]) from exc
            raise
    else:
        metrics["score"] = float(total_return) / max(
            abs(max_drawdown_value), float(fallback_min_drawdown)
        )
    if include_all:
        metrics.materialize_all()
    return metrics


def apply_score(
    metrics: dict,
    score_function=None,
    fallback_min_drawdown: float = 0.01,
) -> float:
    """Apply a score callable or the legacy return/drawdown fallback."""
    if score_function is not None:
        if not callable(score_function):
            raise TypeError("score_function must be callable")
        return float(score_function(metrics))
    return float(metrics["total_return"]) / max(
        abs(float(metrics["max_drawdown"])), float(fallback_min_drawdown)
    )


# ---------------------------------------------------------------------------
# Monthly / yearly reports and weighted related-index comparison
# ---------------------------------------------------------------------------
def monthly_profit(
    equity_curve,
    operations=None,
    initial_cash=None,
    show=False,
):
    """Month-end profit changes plus optional monthly operation counts."""
    equity = _require_datetime_equity(equity_curve)
    if initial_cash is None and "profit" in equity.columns:
        initial_cash = float(
            equity["portfolio_value"].iloc[-1] - equity["profit"].iloc[-1]
        )
    monthly_value = (
        equity["portfolio_value"].astype(float).resample("ME").last().dropna()
    )
    monthly_profit_series = monthly_value.diff().rename("monthly_profit")
    if not monthly_profit_series.empty:
        first_value = float(monthly_value.iloc[0])
        base = float(initial_cash) if initial_cash is not None else first_value
        monthly_profit_series.iloc[0] = first_value - base
    result = monthly_profit_series.to_frame()
    if operations is not None:
        ops = operations.copy()
        if ops.empty:
            result["operations"] = 0
        else:
            ops["date"] = pd.to_datetime(ops["date"])
            monthly_operations = (
                ops.groupby(pd.Grouper(key="date", freq="ME"))
                .size()
                .astype("int64")
                .rename("operations")
            )
            result = result.join(monthly_operations, how="left").fillna(
                {"operations": 0}
            )
            result["operations"] = result["operations"].astype("int64")
    if show:
        from .plots import print_monthly_profit as display

        display(result, equity.iloc[-1]["profit"])
    return result


def summarize_operations(operations, transactions=None, show=False):
    """Per-stock buy/sell counts, optionally merged with realized/unrealized P&L."""
    operations = operations.copy()
    if operations.empty:
        summary = pd.DataFrame(columns=["stocks", "operations_count_buy", "operations_count_sell"])
    else:
        operations["size"] = operations["buy"].map({True: "buy", False: "sell"})
        summary = (
            operations.groupby(["name", "size"])
            .agg(operations_count=("volume", "size"))
            .unstack(fill_value=0)
            .reset_index()
            .rename(columns={"name": "stocks"})
        )
        summary.columns = [
            "_".join(str(part) for part in column if part)
            if isinstance(column, tuple)
            else str(column)
            for column in summary.columns
        ]
    if transactions is not None:
        profits = transactions[["realizedprofit", "unrealizedprofit"]].copy()
        profits.index = pd.Index(
            [stock.name for stock in profits.index], name="stocks"
        )
        profits = profits.reset_index()
        summary = summary.merge(profits, on="stocks", how="left")
    if show:
        from .plots import print_operations_summary as display

        display(summary)
    return summary


def yearly_returnrate(equity_curve) -> pd.Series:
    """Year-over-year change between year-end portfolio values."""
    equity = _require_datetime_equity(equity_curve)
    portfolio_value = equity["portfolio_value"].astype(float).copy().sort_index()
    return (
        period_returns(portfolio_value.resample("YE").last(), opening_cash(equity))
        .rename("yearly_return")
    )


def monthly_returnrate(equity_curve) -> pd.Series:
    """Month-over-month change between month-end portfolio values."""
    equity = _require_datetime_equity(equity_curve)
    portfolio_value = equity["portfolio_value"].astype(float).copy().sort_index()
    return (
        period_returns(portfolio_value.resample("ME").last(), opening_cash(equity))
        .rename("monthly_returnrate")
    )


def monthly_performance_comparison_index_related(
    equity_curve,
    index_stocks,
    parameter=None,
    frequency="YE",
):
    """Weighted related-index return versus portfolio return.

    Legacy name is preserved. With default ``frequency="YE"`` it produces
    annual period returns and excess return, exactly like the original
    Analyzer method. Pass ``"ME"`` for calendar-month periods.
    """
    equity = _require_datetime_equity(equity_curve)
    if not index_stocks:
        raise ValueError("No indexstock")
    daily_return = daily_return_series(equity)
    portfolio_period_return = ((1.0 + daily_return).resample(frequency).prod() - 1).rename("port_return")
    levels = _index_levels(equity.index, index_stocks, parameter)
    weighted_index_return = period_returns(levels.resample(frequency).last().dropna(), 1).rename("index_return")
    comparison = pd.concat([weighted_index_return, portfolio_period_return], axis=1)
    comparison["excess_return"] = (
        comparison["port_return"] - comparison["index_return"]
    )
    return comparison


def compare_index(equity_curve, index_stocks, parameter=None, frequency="YE"):
    """Completed implementation of the legacy unfinished compare_index API."""
    return monthly_performance_comparison_index_related(
        equity_curve, index_stocks, parameter, frequency=frequency
    )


# ---------------------------------------------------------------------------
# Legacy-compatible Analyzer facade backed by functions above
# ---------------------------------------------------------------------------
class Analyzer:
    """Stateful wrapper preserving the old ``Analyzer.Analyzer`` interface."""

    def __init__(self):
        self.portfolio = None
        self.Engine = None
        self.equity_curve = None
        self.indexstock = None
        self.result = {}

    def initialize(self, engine):
        self.Engine = engine
        self.portfolio = engine.portfolio
        self.indexstock = self.portfolio.indexstock
        self.equity_curve = self.portfolio.equity_curve.copy()
        return self

    def performance_metrics(self):
        if self.Engine is None:
            raise ValueError("Analyzer is not initialized")
        metrics = evaluate_engine(self.Engine)
        self.result["performance_metrics"] = metrics
        return metrics

    def monthly_profit(self, show=False):
        result = monthly_profit(
            self.equity_curve,
            self.portfolio.operations,
            getattr(self.portfolio, "initialcash", None),
            show=show,
        )
        self.result["monthly_profit"] = result["monthly_profit"]
        if "operations" in result:
            self.result["monthly_operations"] = result["operations"]
        return result

    def summarizeoperations(self):
        summary = summarize_operations(
            self.portfolio.operations,
            self.portfolio.transactions,
            show=True,
        )
        self.result["operations_summary"] = summary
        return summary

    def printoperations(self):
        from .plots import print_operations

        print_operations(self.portfolio.operations)

    def printprofit(self):
        from .plots import print_profit

        print_profit(self.equity_curve)

    def maxprofit(self):
        result = max_profit(self.equity_curve, show=True)
        self.result["maxprofit"] = result
        return result

    def maxdrawdown(self):
        result = max_drawdown(self.equity_curve, show=True)
        self.result["maxdrawdown"] = result
        return result

    def operations(self):
        result = operations_gauge(self.portfolio.operations, show=True)
        self.result["operations"] = result
        return result

    def monthly_performance_comparison_index_related(self, parameter):
        comparison = monthly_performance_comparison_index_related(
            self.equity_curve,
            self.indexstock,
            parameter,
        )
        self.result["monthly_return_comparison"] = comparison
        self.result["weighted_indexstock_return"] = comparison["index_return"]
        return comparison

    def yearly_returnrate(self):
        return yearly_returnrate(self.equity_curve)

    def monthly_returnrate(self):
        return monthly_returnrate(self.equity_curve)

    def compare_index(self, parameter=None, frequency="YE"):
        return compare_index(
            self.equity_curve, self.indexstock, parameter, frequency=frequency
        )

    def plot(self, show=True):
        if self.equity_curve is None or self.equity_curve.empty:
            return None
        from .plots import plot_best_strategy

        return plot_best_strategy(self.equity_curve, show=show)


__all__ = [
    "Analyzer",
    "TRADING_DAYS",
    "YEAR_DAYS",
    "apply_score",
    "compare_index",
    "cumulative_return_series",
    "daily_return_series",
    "drawdown_series",
    "evaluate_engine",
    "max_drawdown",
    "max_profit",
    "monthly_performance_comparison_index_related",
    "monthly_profit",
    "monthly_returnrate",
    "operations_gauge",
    "summarize_operations",
    "yearly_returnrate",
]
