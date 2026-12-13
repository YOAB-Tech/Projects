# Quantitative Trading Backtester

A daily OHLCV backtesting prototype for A-share stocks. Market data and
technical indicators are cached in SQLite, strategies generate orders, and a
portfolio layer enforces cash, positions, commission, settlement, and reporting.

## Package Layout

```text
Quatitative trading/
├── instance.py                 # Local strategy definitions and backtest runner
├── fool/
│   ├── core/
│   │   ├── Engine.py           # Backtest orchestration
│   │   ├── Portfolio.py        # Cash, positions, trades, equity
│   │   └── Stock.py            # Market data and indicator accessors
│   ├── strategy/
│   │   ├── Strategy.py         # Strategy base and order API
│   │   └── Sizer.py            # Phased execution and position sizing
│   ├── analysis/
│   │   ├── Indicators.py       # Indicator orchestration
│   │   ├── IndicatorFunctions.py
│   │   └── Analyzer.py         # Performance reporting
│   └── utils/
│       └── Helper.py
├── tests/test_core.py
├── stocks.db
├── Strategy.md
└── REFACTOR_NOTES.md
```

## Environment

```powershell
uv sync
uv run python instance.py
```

The project currently targets Python 3.15 and pins its dependencies in
`pyproject.toml` and `uv.lock`.

## Data

`stocks.db` is the local market-data cache.

- `refresh=False` runs deterministically from cached data.
- `refresh=True` updates stale Yahoo Finance ranges before backtesting.

Network refresh is intentionally separate from cached runs because Yahoo can
rate-limit or fail independently of the backtest engine.

## Settlement

The portfolio controls T+0/T+1 behavior globally:

```python
engine.set_settlement_mode("t+1")  # Default for A-shares
engine.set_settlement_mode("t+0")
```

Daily-bar backtests simulate at most one portfolio action per date. T+0 permits
same-day portfolio re-entry; it does not model intraday order sequencing.
Under T+1, shares bought on the current date remain unsellable while older
purchases can still be sold. Remaining purchase lots are reconstructed from the
portfolio operations history, and exit orders are capped to that sellable
volume. Partial sales use and preserve the aggregate average cost; it is reset
only when the position is fully closed.

Executions apply configurable A-share stamp duty and slippage. The default
backtest enables sell-side stamp duty and sets slippage to zero.

Trade records are appended to an internal list during execution and converted
to `Portfolio.operations` once at the end of the backtest.

## Strategy Search

`strategy_search.py` runs a two-stage strategy search:

1. Test every combination of factor strategies with default parameters.
2. Tune parameters for the best strategy subsets using coordinate search.

The search uses cached data, selects by return divided by absolute drawdown,
and writes results to `backtest_results/`:

- `leaderboard.csv`
- `best_strategy.json`
- `best_equity_curve.csv`
- `best_operations.csv`

Set `TOP_SUBSET_COUNT` and `COORDINATE_PASSES` in `strategy_search.py` to
control the search depth. Run the ordinary single-strategy backtest with:

```powershell
uv run python instance.py
```

Run the strategy search with:

```powershell
uv run python strategy_search.py
```

Load and plot the top saved strategies:

```powershell
uv run python plot_strategy_results.py --top 5
uv run python plot_strategy_results.py --column profit --show
```

The plotting command reconstructs any missing equity curves from the saved
leaderboard and writes a comparison PNG.

## Execution Phases

The sizer executes strategies in this order:

1. Exits: stops and profit targets
2. Managed strategies: MACD and moving-average crossovers
3. Entries: engulfing and trend/volume signals
4. Rebalancing: loser-to-winner capital allocation

Later phases see positions and cash changes produced by earlier phases.

## Entry Allocation

```python
engine.sizer.max_entry_weight = 0.6
engine.sizer.allow_position_add = False
```

- Simultaneous positive signals for one stock are combined before execution.
- Total simultaneous entry weights are normalized to available cash.
- Position adding through normal entry strategies is disabled by default.
- Rebalancing uses direct share orders and is processed separately.

## Commission and Lots

- Buying commission is included in average position cost.
- Selling commission is included in realized profit.
- Signal-based buys and partial sells round to 100-share lots.
- Full stop and target exits can liquidate remaining odd lots.

The default commission in `instance.py` is `0.0002`.

## Strategy Configuration

Strategies live in `instance.py` for local backtest experiments. Their class
configuration is instantiated with `Helper.build_strategy()`.

Productive strategy logic should eventually move into the `fool.strategy`
package, leaving `instance.py` as a configuration and execution file.

## Analysis

`fool.analysis.Analyzer` reports:

- monthly profit and operation counts,
- maximum profit and peak date,
- peak-to-trough maximum drawdown,
- buy/sell/total operation counts,
- monthly portfolio returns versus weighted related indexes.

## Tests

```powershell
uv run python -m unittest discover -s tests -v
uv run pyrefly check fool
uv run pyrefly check instance.py
```

See `REFACTOR_NOTES.md` for the changes made to the execution and accounting
infrastructure.
