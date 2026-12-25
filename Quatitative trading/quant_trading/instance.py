"""Basic single backtest with the default configuration.

This file intentionally performs no parameter search. Edit ``config.py`` to
change the universe, costs, capital, dates or strategies.

Command:
    python -m quant_trading basic
"""

from __future__ import annotations

from . import config
from . import analyze
from .plots import (
    print_index_comparison,
    print_monthly_profit,
    print_performance_metrics,
)
from .execute import _engine_setup_kwargs, _make_stock_universe
from fool.core import Engine
from fool.utils import Helper
from .strategies import (
    LoserToWinnerRebalanceStrategy,
    MACDStrategy,
    MonthlyDipBuyStrategy,
    MovingAverageCrossoverStrategy,
    OutsideBarReversalStrategy,
    StopLossStrategy,
    TakeProfitStrategy,
    VolumeSurgeMomentumStrategy,
)

# Backwards-compatible names for code importing from this module.
stockdic = config.STOCK_DICTIONARY
indexstock = config.INDEX_DICTIONARY
ACTIVE_STRATEGIES = config.BASIC_BACKTEST_STRATEGIES
EXIT_STRATEGIES = config.EXIT_STRATEGIES


def __getattr__(name: str):
    """Resolve legacy strategy re-exports from this module."""
    from .strategies import LEGACY_STRATEGY_ALIASES

    canonical = LEGACY_STRATEGY_ALIASES.get(name)
    if canonical and canonical in globals():
        return globals()[canonical]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def run_basic_backtest(run_settings=config):
    """Run one deterministic cached backtest using config defaults."""
    stocklist, _ = _make_stock_universe(run_settings=run_settings)
    engine = Engine.Engine()
    engine.setup(
        products=stocklist,
        **_engine_setup_kwargs(run_settings),
    )
    strategy_classes = (
        *run_settings.BASIC_BACKTEST_STRATEGIES,
        *run_settings.EXIT_STRATEGIES,
    )
    from .universe import strategy_scope

    for cls in strategy_classes:
        strategy = Helper.build_strategy(cls)
        strategy.scope = strategy_scope(run_settings, cls)
        engine.addstrategy(strategy)
    engine.initialize(
        refresh=bool(run_settings.ENGINE_SETTINGS.get("refresh")),
        calculate_indicators=True,
    )
    engine.run()
    return engine


def main():
    engine = run_basic_backtest()
    report = analyze.Analyzer().initialize(engine)
    report.printprofit()
    report.maxprofit()
    report.maxdrawdown()
    report.operations()
    gauges = report.performance_metrics()
    print_performance_metrics(gauges)
    print_monthly_profit(report.monthly_profit())
    comparison = report.monthly_performance_comparison_index_related(
        config.BENCHMARK_INDEX_WEIGHTS
    )
    print_index_comparison(comparison)
    report.summarizeoperations()
    return engine.portfolio.equity_curve.copy()


if __name__ == "__main__":
    main()

