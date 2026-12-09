# Backtest Refactor Notes

Date: 2026-12-09

## Objective

Refine the backtest infrastructure without redesigning the existing trading
strategy set. The main focus was execution ordering, settlement behavior,
position accounting, indicator write-back, and reporting correctness.

## Files Changed

### `fool/strategy/Strategy.py`

- Added the strategy `phase` attribute used by phased execution.
- Changed `order()` and `close()` to return a boolean indicating whether an
  order was accepted.
- Centralized T+0/T+1 exit validation through the portfolio.
- Execution counters are decremented only when an order is queued.

### `fool/strategy/Sizer.py`

- Added phased execution:
  1. exits
  2. managed strategies
  3. entries
  4. rebalancing
- Exits execute before entries, and rebalancing sees post-trade holdings.
- Positive entry signals for the same stock are aggregated before execution.
- Entry weights are capped by `max_entry_weight`.
- Total simultaneous entry weight is normalized so it cannot exceed available
  portfolio cash.
- New entries for already-held positions are disabled by default through
  `allow_position_add`.
- Stocks sold today cannot be re-entered on the same day under T+1.
- T+0 mode permits same-day re-entry.
- Sizer order helpers now return whether an order was queued.

### `fool/core/Engine.py`

- Added `set_settlement_mode("t+0" | "t+1")`.
- Removed the duplicate `Sizer.operate()` call because phased execution now
  executes each phase internally.
- Reset now clears stored results.
- Stock collections accept lists, tuples, and sets.

### `fool/core/Portfolio.py`

- Added `settlement_mode`, defaulting to `"t+1"`.
- Added `can_close_position()`, the single source of truth for same-day exit
  eligibility.
- Changed trade logging defaults from `show=True` to `show=False`.
- Replaced repeated DataFrame concatenation with row insertion.
- Reset now clears stock-specific strategy attributes.
- Removed duplicated operations assignment.

### `fool/core/Stock.py`

- Typed the generic strategy-attribute dictionary as `dict[str, Any]`.
- Updated `setattribute()` and `getattribute()` to support non-float position
  keys as well as indicator prices.

### `fool/analysis/Indicators.py`

- Removed rounding from daily, weekly, and monthly percentage changes so
  strategy thresholds retain their intended precision.
- Preserved the numeric dtype write-back fix needed for SQLite float and integer
  crossover columns.

### `fool/analysis/Analyzer.py`

- Corrected maximum drawdown to use the equity curve's running peak.
- `maxprofit()` now returns its value and date.
- `maxdrawdown()` now returns percentage drawdown, currency amount, and date.
- `operations()` now returns buy, sell, and total counts.
- Corrected empty benchmark validation.
- Corrected the plot title typo.

### `fool/utils/Helper.py`

- Removed unused imports.

### `instance.py`

- Added explicit strategy phases while retaining the existing formulas.
- Corrected the MA strategy's previous MA20 lookback.
- Added sell precedence and prevented additional buying while already held for
  MACD, MA, and devour.
- Added an insufficient-history guard to the trend strategy.
- Corrected stop-loss execution to use the actual stop fill price and an exact
  full-position volume.
- Profit-taking now uses exact direct volume, handles the final odd lot, and
  advances its target only when the close order is queued.
- Added the T+1 settlement setting explicitly.
- Switched the default backtest to cached data (`refresh=False`) so results do
  not depend on Yahoo availability.
- Removed the duplicate analyzer registration.
- Removed unused local variables.

### `pyproject.toml`

- Removed unused runtime dependencies:
  - `protobuf`
  - `seaborn`
- Moved `pyright` to development dependencies.

### `.gitignore`

- Added ignores for Python bytecode, virtual environments, Ruff cache, and local
  IDE directories.

### `tests/test_core.py`

Added regression coverage for:

- T+1 same-day exit blocking,
- T+0 same-day exit permission,
- aggregation of simultaneous entry signals,
- peak-to-trough maximum drawdown.

## Configurable Parameters

### Settlement

```python
engine.set_settlement_mode("t+1")  # A-share default
engine.set_settlement_mode("t+0")
```

### Entry allocation

```python
engine.sizer.max_entry_weight = 0.6
engine.sizer.allow_position_add = False
```

- `max_entry_weight` caps the combined signal weight for one stock.
- `allow_position_add=False` prevents new signal orders from adding to an
  existing position.

### Data refresh

```python
engine.initialize(refresh=False)  # deterministic cache-only backtest
engine.initialize(refresh=True)   # explicit network refresh
```

## Behavioral Impact

- Strategies now run in explicit phases instead of being evaluated against
  stale pre-trade state.
- Rebalancing runs only after exits and entries have executed.
- Multiple signals for the same stock are combined into one entry order.
- Position adding is disabled by default.
- Odd lots can be completely exited by stop and target orders.
- T+1/T+0 behavior is now a single portfolio-level setting.
- Backtests no longer print every buy and sell by default.
- Maximum drawdown is reported as an actual peak-to-trough percentage.

## Why Results Differ From the Pre-Refactor Version

Running the exact pre-refactor snapshot against the same cache produced:

```text
Final profit:   71,103.09
Maximum profit: 232,545.96
```

The refactored default produces:

```text
Final profit:    9,179.90
Maximum profit: 88,913.38
```

The difference is primarily intentional risk-mechanism changes:

1. Normal entry strategies no longer add to existing positions by default.
2. A single stock's combined entry weight is capped at 0.6.
3. Simultaneous entry weights are normalized rather than consuming cash in
   strategy insertion order.
4. T+1 blocks same-day re-entry after a sale.
5. Strategy phases execute exits before managed/entry decisions instead of
   evaluating every strategy against stale holdings.
6. The MA previous-MA20 lookback was corrected.
7. Stop and target exits now use exact execution prices and odd-lot-aware
   direct volumes.

For comparison, restoring only the old position-add behavior in the new engine:

```python
engine.sizer.allow_position_add = True
engine.sizer.max_entry_weight = 1.0
engine.set_settlement_mode("t+0")
```

produced:

```text
Final profit:   68,288.82
Maximum profit: 208,358.60
```

Therefore, most of the profit difference comes from removing uncontrolled
position stacking, not from the phased execution mechanism itself.

## Restore Point

The exact tracked pre-refactor files are stored in:

```text
backups/pre_refactor_2026-12-09.zip
```

The complete refactor diff is stored in:

```text
backups/refactor_changes_2026-12-09.patch
```

Restore instructions are in `backups/RESTORE.md`.

## Validation

The following checks pass:

```text
Pyrefly: 0 errors
Python syntax: OK
Unit tests: 4 passed
Full instance backtest: completed successfully
```

Latest cached 2-year run:

```text
Final profit: 9,179.90
Maximum profit: 88,913.38
Equity rows: 484
Maximum drawdown: -44.42%
Operations: 279 total (113 buys, 166 sells)
```

## Known Limitations

- The application still uses daily bars, so T+0 means same-day re-entry at the
  next simulated daily action, not intraday sequencing.
- Yahoo Finance refresh may return rate-limit or cache errors. Network-update
  jobs are now separate from deterministic cached backtests.
- Winner allocation in the adjustment strategy still uses estimated sale
  proceeds. A future refinement should place a portfolio-level rebalance order
  after actual sale execution.
- The benchmark comparison uses price returns from related index close prices.
  Total-return indexes would be preferable if available.
