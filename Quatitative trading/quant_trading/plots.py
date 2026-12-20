"""All visualization and printing for backtest analysis.

Calculations live in the package's ``analyze.py``. This module only formats
or plots those calculated values: console reports, statistics tables,
DataFrame output and chart generation.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

from . import analyze


# ---------------------------------------------------------------------------
# Console printing / visualization of calculated results
# ---------------------------------------------------------------------------
def print_max_profit(result: dict):
    """Print the dict returned by analyze.max_profit."""
    print(f"maxprofit {result['value']} on {result['date']}")


def print_max_drawdown(result: dict):
    """Print the dict returned by analyze.max_drawdown."""
    print(
        f"maxdrawdown {result['value']:.2%} "
        f"({result['amount']:.2f}) on {result['date']}"
    )


def print_operations_gauge(result: dict):
    """Print the dict returned by analyze.operations_gauge."""
    print(f"operations {result}")


def print_monthly_profit(result: pd.DataFrame, final_profit=None):
    """Print the DataFrame returned by analyze.monthly_profit."""
    print(result)
    if final_profit is not None:
        print(f"final profit{final_profit}")


def print_operations_summary(summary: pd.DataFrame):
    """Print the DataFrame returned by analyze.summarize_operations."""
    print(summary)


def print_profit(equity_curve):
    """Print final equity-curve profit."""
    if equity_curve is None or equity_curve.empty:
        raise ValueError("No equity curve")
    print(equity_curve["profit"].iloc[-1])


def print_operations(operations):
    """Print the operations DataFrame."""
    print(operations)


def print_performance_metrics(metrics: dict, keys=None):
    """Print selected fields from analyze.evaluate_engine."""
    if keys is None:
        keys = (
            "total_return",
            "annualized_return",
            "max_drawdown",
            "sharpe",
            "sortino",
            "calmar",
            "benchmark_return",
            "excess_return",
            "information_ratio",
            "win_day_rate",
            "average_exposure",
            "turnover",
            "score",
        )
    print("\nPerformance gauges")
    for key in keys:
        if key in metrics:
            print(f"{key}: {metrics[key]}")


def print_index_comparison(comparison: pd.DataFrame):
    """Print the result of analyze.monthly_performance_comparison_index_related."""
    print("\nAnnual performance comparison vs weighted related indexes")
    print(comparison.to_string())


def print_strategy_statistics(record: dict, best_payload: dict | None = None):
    """Print key risk/return statistics and optional winning configuration."""
    def number(key, default=0.0):
        try:
            value = float(record.get(key, default))
            return value if np.isfinite(value) else default
        except (TypeError, ValueError):
            return default

    print("\nBest strategy statistics")
    print("-" * 56)
    print(f"Strategies:             {record.get('strategy', '')}")
    print(f"Selection score:        {number('score'):.4f}")
    print(f"Initial capital:        {number('initial_cash'):,.2f}")
    print(f"Final value:            {number('final_value'):,.2f}")
    print(f"Net profit:             {number('final_profit'):,.2f}")
    print(f"Total return:           {number('total_return'):.2%}")
    print(f"Annualised return:      {number('annualized_return'):.2%}")
    print(f"Maximum profit:         {number('max_profit'):,.2f}")
    print(f"Maximum drawdown:       {number('max_drawdown'):.2%}")
    print(f"Annualised volatility:  {number('annualized_volatility'):.2%}")
    print(f"Annualised Sharpe:      {number('sharpe'):.3f}")
    print(f"Annualised Sortino:     {number('sortino'):.3f}")
    print(f"Calmar ratio:           {number('calmar'):.3f}")
    print(f"Benchmark return:       {number('benchmark_return'):.2%}")
    print(f"Excess return:          {number('excess_return'):.2%}")
    print(f"Information ratio:      {number('information_ratio'):.3f}")
    print(f"Win-day rate:           {number('win_day_rate'):.2%}")
    print(f"Average exposure:       {number('average_exposure'):.2%}")
    print(f"Turnover:               {number('turnover'):.2f}x")
    print(
        f"Operations:             {int(number('operations'))} "
        f"(buys {int(number('buys'))}, sells {int(number('sells'))})"
    )
    print(f"Backtest runtime:       {number('runtime_seconds'):.3f} s")
    if best_payload is not None:
        print("\nBest configuration")
        print(json.dumps(best_payload.get("configuration", {}), indent=2))


# ---------------------------------------------------------------------------
# Live search progress display
# ---------------------------------------------------------------------------
class SearchProgressPrinter:
    """Flushed, human-readable live progress for long strategy searches.

    Pass an instance to ``run_strategy_search(progress=...)`` or use
    ``main.py``, which does it automatically.
    """

    def __init__(self, stream=None):
        self.stream = stream if stream is not None else sys.stdout
        self.started_at = time.perf_counter()
        self.stage1_started = None
        self.stage2_started = None

    def _emit(self, message):
        print(message, file=self.stream, flush=True)

    def elapsed(self):
        return time.perf_counter() - self.started_at

    def run_started(self, run_id, results_dir):
        self._emit("=" * 78)
        self._emit(f"[START]   run id: {run_id}")
        self._emit(f"[RESULTS] {Path(results_dir).resolve()}")
        self._emit("=" * 78)

    def preparing(self):
        self._emit(
            "[PREPARE] Loading cached prices and calculating indicators once "
            "(about 5-10 s for the full universe)..."
        )

    def prepared(self, stock_count, seconds):
        self._emit(
            f"[PREPARE] Done: {stock_count} stocks ready in {seconds:.2f} s. "
            "Indicator templates will be reused by every candidate."
        )

    def stage1_start(self, total_combinations, trials_per_combination):
        self.stage1_started = time.perf_counter()
        total_runs = total_combinations * trials_per_combination
        self._emit("")
        self._emit("-" * 78)
        self._emit(
            f"[STAGE 1/2] Ranking all {total_combinations} strategy combinations "
            f"with {trials_per_combination} holistic random trials each "
            f"({total_runs} backtests total)."
        )
        self._emit("-" * 78)

    def candidate_started(self, run_number, stage_text, detail):
        self._emit(f"[RUN {run_number:05d}] {stage_text} | {detail}")

    def candidate_finished(self, record, new_global_best=False):
        score = float(record.get("score", float("nan")))
        error = record.get("error", "")
        if error:
            self._emit(
                f"           -> FAILED in {record['runtime_seconds']:.2f} s | {error}"
            )
            return
        ret = float(record.get("total_return", 0.0))
        drawdown = float(record.get("max_drawdown", 0.0))
        profit = float(record.get("final_profit", 0.0))
        marker = " | *** NEW GLOBAL BEST ***" if new_global_best else ""
        self._emit(
            f"           -> done in {record['runtime_seconds']:.2f} s | "
            f"score={score:.3f} | return={ret:.2%} | "
            f"max DD={drawdown:.2%} | profit={profit:,.2f}{marker}"
        )

    def stage1_done(self, subset_summary, top_subsets, top_count):
        seconds = (
            time.perf_counter() - self.stage1_started
            if self.stage1_started is not None
            else 0.0
        )
        self._emit("")
        self._emit(
            f"[STAGE 1/2] Complete in {seconds:.1f} s. "
            f"Top {len(top_subsets)} combinations selected for exhaustive tuning:"
        )
        for rank, (subset, row) in enumerate(
            zip(top_subsets, subset_summary.head(top_count).itertuples()),
            start=1,
        ):
            self._emit(
                f"           {rank}. mean score={row.mean_score:.3f} | "
                f"mean return={row.mean_total_return:.2%} | "
                f"mean max DD={row.mean_max_drawdown:.2%} | "
                f"{row.subset}"
            )

    def stage2_start(self, top_subsets, planned_candidates):
        self.stage2_started = time.perf_counter()
        self._emit("")
        self._emit("-" * 78)
        self._emit(
            f"[STAGE 2/2] Exhaustive Cartesian parameter sweeps for the top "
            f"{len(top_subsets)} combinations ({planned_candidates} backtests planned)."
        )
        self._emit("-" * 78)

    def stage2_strategy_start(
        self,
        subset_rank,
        total_subsets,
        strategy_index,
        total_strategies,
        strategy_name,
        grid_size,
        subset_label,
    ):
        self._emit(
            f"[STAGE 2/2] Subset {subset_rank}/{total_subsets} | "
            f"strategy {strategy_index}/{total_strategies}: {strategy_name} | "
            f"grid {grid_size} variants | {subset_label}"
        )

    def stage2_strategy_done(
        self,
        subset_rank,
        strategy_name,
        best_label,
        best_score,
    ):
        self._emit(
            f"[STAGE 2/2] Subset {subset_rank}: best {strategy_name} -> "
            f"score={best_score:.3f} | {best_label}"
        )

    def saving(self, results_dir):
        self._emit("")
        self._emit(
            f"[SAVE] Writing leaderboard, best files and curves to {results_dir}..."
        )

    def finished(self, best_record, total_candidates):
        self._emit("")
        self._emit("=" * 78)
        self._emit(
            f"[DONE] {total_candidates} backtests finished in {self.elapsed():.1f} s "
            f"({self.elapsed() / 60.0:.1f} min)."
        )
        self._emit(
            f"[BEST] run {int(best_record['run']):05d} | "
            f"score={float(best_record['score']):.3f} | "
            f"return={float(best_record['total_return']):.2%} | "
            f"max DD={float(best_record['max_drawdown']):.2%} | "
            f"{best_record['strategy']}"
        )
        self._emit("=" * 78)

    def failed(self, error):
        self._emit("")
        self._emit(
            f"[FAILED] after {self.elapsed():.1f} s | "
            f"{type(error).__name__}: {error}"
        )


class ReplayProgressPrinter:
    """Flushed console progress for customized top-N replays."""

    def __init__(self, stream=None):
        self.stream = stream if stream is not None else sys.stdout
        self.started_at = time.perf_counter()

    def _emit(self, message):
        print(message, file=self.stream, flush=True)

    def elapsed(self):
        return time.perf_counter() - self.started_at

    def preparing(self, run_settings):
        settings = run_settings.ENGINE_SETTINGS
        self._emit("=" * 78)
        self._emit("[CUSTOM REPLAY] Preparing customized engine and products")
        self._emit(
            f"[SETUP] products={len(run_settings.STOCK_DICTIONARY)} | "
            f"indexes={len(run_settings.INDEX_DICTIONARY)} | "
            f"cash={settings['cash']} | timespan={settings['timespan']} | "
            f"commission={settings['commission']} | stamp={settings['stamp']} | "
            f"slippage={settings['slippage']} | mode={settings['mode']}"
        )
        self._emit("=" * 78)

    def prepared(self, seconds):
        self._emit(
            f"[PREPARE] Customized templates ready in {seconds:.2f} s. "
            "They will be reused for all replayed configurations."
        )

    def replay_started(self, index, total, item):
        self._emit("")
        self._emit(
            f"[REPLAY {index}/{total}] source rank {item.source_rank} | "
            f"saved run {item.source_run} | source score={item.source_score:.4f} | "
            f"saved return={item.source_total_return:.2%} | "
            f"saved max DD={item.source_max_drawdown:.2%}"
        )
        self._emit(f"           strategies: {item.strategy_label}")
        for name, settings in item.configuration.items():
            self._emit(f"           {name}: {json.dumps(settings, sort_keys=True)}")

    def replay_finished(self, record, index, total):
        error = record.get("error", "")
        if error:
            self._emit(f"           -> FAILED | {error}")
            return
        self._emit(
            f"           -> done in {float(record.get('runtime_seconds', 0.0)):.2f} s | "
            f"custom score={float(record.get('score', 0.0)):.4f} | "
            f"return={float(record.get('total_return', 0.0)):.2%} | "
            f"max DD={float(record.get('max_drawdown', 0.0)):.2%} | "
            f"profit={float(record.get('final_profit', 0.0)):,.2f}"
        )

    def finished(self, total, seconds, results_dir=None):
        self._emit("")
        self._emit("=" * 78)
        self._emit(
            f"[DONE] {total} customized replays finished in {seconds:.2f} s."
        )
        if results_dir is not None:
            self._emit(f"[SAVED] {Path(results_dir).resolve()}")
        self._emit("=" * 78)


def print_replay_plan(configurations, source_run_dir, run_settings):
    """Print the selected saved configurations and customized setup."""
    engine = run_settings.ENGINE_SETTINGS
    print("Customized replay plan")
    print("-" * 78)
    print(f"Source run:     {Path(source_run_dir).resolve()}")
    print(f"Configurations: {len(configurations)}")
    print(f"Products:       {len(run_settings.STOCK_DICTIONARY)}")
    print(f"Engine:         {json.dumps(engine, default=str)}")
    print(f"Score:          {getattr(run_settings, 'SCORE_DESCRIPTION', '')}")
    for item in configurations:
        print(
            f"\n[{item.source_rank:02d}] saved run {item.source_run} | "
            f"source score={item.source_score:.4f} | "
            f"return={item.source_total_return:.2%} | "
            f"max DD={item.source_max_drawdown:.2%}"
        )
        print(f"     {item.strategy_label}")
        for name, settings in item.configuration.items():
            print(f"       {name}: {json.dumps(settings, sort_keys=True)}")


def print_replay_summary(leaderboard: pd.DataFrame, results_dir=None):
    """Print the custom replay ranking after reruns finish."""
    columns = [
        column
        for column in (
            "custom_rank",
            "source_rank",
            "source_run",
            "score",
            "source_score",
            "total_return",
            "max_drawdown",
            "final_profit",
            "sharpe",
            "operations",
            "monthly_return",
            "annualized_return",
        )
        if column in leaderboard.columns
    ]
    print("\nCustomized replay ranking")
    print("-" * 78)
    print(leaderboard[columns].to_string(index=False))
    if results_dir is not None:
        print(f"\nReplay results: {Path(results_dir).resolve()}")


# ---------------------------------------------------------------------------
# Chart generation
# ---------------------------------------------------------------------------
def _pyplot(show=False):
    import matplotlib

    if not show:
        # Headless/file-only rendering.
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def plot_best_strategy(
    equity_curve: pd.DataFrame,
    output_path=None,
    title="Best strategy return",
    show=False,
    initial_cash=None,
):
    """Plot cumulative return (%) and drawdown (%) of one strategy."""
    if equity_curve is None or equity_curve.empty:
        raise ValueError("No equity curve")
    curve = equity_curve.copy()
    curve.index = pd.to_datetime(curve.index)
    # Calculation is delegated to analyze; this function only renders it.
    cumulative_return = (
        analyze.cumulative_return_series(curve, initial_cash=initial_cash)
        * 100.0
    )
    values = curve["portfolio_value"].astype(float).dropna()
    drawdown = (values / values.cummax() - 1.0).reindex(curve.index) * 100.0

    plt = _pyplot(show=show)
    figure, (return_axis, drawdown_axis) = plt.subplots(
        2,
        1,
        figsize=(13, 8),
        sharex=True,
        gridspec_kw={"height_ratios": [2, 1]},
    )
    return_axis.plot(
        cumulative_return.index,
        cumulative_return,
        color="#1261A0",
        linewidth=1.8,
        label="Cumulative return",
    )
    return_axis.fill_between(
        cumulative_return.index,
        cumulative_return.to_numpy(dtype=float),
        0.0,
        color="#1261A0",
        alpha=0.12,
    )
    return_axis.axhline(0.0, color="#555555", linewidth=0.8)
    return_axis.set_ylabel("Return (%)")
    return_axis.set_title(title)
    return_axis.grid(alpha=0.25)
    return_axis.legend(loc="best")
    drawdown_axis.fill_between(
        drawdown.index,
        drawdown.to_numpy(dtype=float),
        0.0,
        color="#C0392B",
        alpha=0.3,
    )
    drawdown_axis.plot(
        drawdown.index,
        drawdown,
        color="#C0392B",
        linewidth=1.0,
    )
    drawdown_axis.set_ylabel("Drawdown (%)")
    drawdown_axis.set_xlabel("Date")
    drawdown_axis.grid(alpha=0.25)
    figure.tight_layout()
    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output_path, dpi=150, bbox_inches="tight")
    if show:
        plt.show()
    plt.close(figure)
    return output_path


def plot_result_equity_curves(
    curves,
    column="portfolio_value",
    output_path=None,
    show=False,
    title=None,
):
    """Plot one metric from several saved equity curves."""
    if not curves:
        raise ValueError("No equity curves were loaded")
    plt = _pyplot(show=show)
    figure, axis = plt.subplots(figsize=(14, 7))
    for label, curve in curves.items():
        if column not in curve.columns:
            raise ValueError(f"Column {column!r} is not present in {label}")
        axis.plot(curve.index, curve[column], label=label, linewidth=1.5)
    axis.set_title(title or f"Strategy comparison: {column}")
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


plot_equity_comparison = plot_result_equity_curves


def plot_top_results(
    results_dir,
    top_n=5,
    column="portfolio_value",
    output_path=None,
    show=False,
    rebuild=True,
):
    """Load, optionally replay missing curves, and plot top saved runs."""
    from .execute import (
        load_result_equity_curves,
        rebuild_equity_curves_from_leaderboard,
    )

    results_dir = Path(results_dir)
    leaderboard, curves = load_result_equity_curves(results_dir, top_n=top_n)
    if len(curves) < top_n and rebuild:
        rebuild_equity_curves_from_leaderboard(results_dir, top_n=top_n)
        leaderboard, curves = load_result_equity_curves(
            results_dir, top_n=top_n
        )
    output = output_path or results_dir / f"equity_comparison_{column}.png"
    plot_result_equity_curves(
        curves, column=column, output_path=output, show=show
    )
    return leaderboard, Path(output)


__all__ = [
    "ReplayProgressPrinter",
    "SearchProgressPrinter",
    "plot_best_strategy",
    "plot_equity_comparison",
    "plot_result_equity_curves",
    "plot_top_results",
    "print_max_drawdown",
    "print_max_profit",
    "print_monthly_profit",
    "print_index_comparison",
    "print_operations",
    "print_operations_gauge",
    "print_operations_summary",
    "print_performance_metrics",
    "print_profit",
    "print_replay_plan",
    "print_replay_summary",
    "print_strategy_statistics",
]
