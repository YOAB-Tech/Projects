# Backtest Refactor Notes

Date: 2026-12-09

> Historical record of earlier engine refactors. For the current 2026-12-17
> project structure, search interface and performance changes, see
> `CHANGES_AND_USAGE.md` and `README.md`.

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
  MACDStrategy, MovingAverageCrossoverStrategy and OutsideBarReversalStrategy.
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

## 2026-12-11: T+1 Lot Settlement Correction

### Files Changed

#### `fool/core/Portfolio.py`

- Added a purchase-lot ledger for each stock.
- Added `get_sellable_volume()` to calculate the quantity that has settled under
  the active T+1 or T+0 mode.
- Updated `can_close_position()` to use the actual settled quantity.
- Updated `sell()` to reject orders larger than the settled quantity and to
  consume only eligible purchase lots.
- Same-day purchases remain unsellable, while older settled shares remain
  sellable even when more shares are bought today.
- Partial exits now recalculate the remaining average cost and realized profit
  from the actual lots consumed.
- Reset and initialization clear the purchase-lot ledger.

#### `fool/strategy/Sizer.py`

- Capped signal exits, direct exits, stop losses, and profit-taking at the
  portfolio-level T+1 sellable quantity.
- An exit can now sell all previously settled shares even if part of the
  position was purchased on the current date.

#### `instance.py`

- Restored the A-share backtest to `t+1` settlement.
- Removed the profit-taking strategy's separate last-purchase-date check because
  portfolio lot settlement is now the single source of truth.

#### `tests/test_core.py`

- Added regression coverage for portfolio-level T+1 sell rejection.
- Added coverage proving that a same-day purchase blocks only the new shares,
  not older settled shares.
- Added coverage proving that sizer exits are capped to the T+1 sellable
  quantity.

#### `README.md`

- Documented that T+1 settlement is tracked by purchase lot and that exits are
  capped to settled shares.

### Validation

```text
Unit tests: 6 passed
Python syntax: OK
git diff --check: OK
```

The test suite includes a case with 100 previously settled shares plus 900
shares bought today. An exit request for 1,000 shares sells only the 100 settled
shares and leaves the 900 same-day shares unsellable.

## 2026-12-12: Operations-Backed T+1 Settlement

### Files Changed

#### `fool/core/Portfolio.py`

- Removed the duplicate `buy_lots` ledger.
- Added `_remaining_lots()` to reconstruct unsold purchase lots from
  `Portfolio.operations`.
- Updated `get_sellable_volume()` and `sell()` to use the reconstructed
  operations history as the single source of truth.
- Preserved FIFO lot consumption for T+1 eligibility and partial-sale cost
  accounting without storing a second position ledger.

#### `tests/test_core.py`

- Updated Sizer calls for the current order-signature contract.
- Replaced the obsolete same-stock aggregation expectation with coverage of
  the current per-signal portfolio-value sizing behavior.
- Preserved T+1 and partial-position exit coverage using the operations-backed
  implementation.

#### `README.md`

- Documented that T+1 sellable quantities are derived from `operations` history.

### Validation

```text
Unit tests: 6 passed
Python syntax: OK
```

## 2026-12-12: Stable Profit-Target State

### Files Changed

#### `instance.py`

- Removed the changing `(boughtdate, averageprice)` position key.
- Kept the existing `target_price` attribute as the only profit-target state.
- Partial FIFO sales no longer reset the profit target.
- The target advances when the existing direct close order is queued.

#### `fool/core/Portfolio.py`

- Clears `target_price` when the position is sold completely, allowing a later
  entry to start a fresh profit target.

#### `fool/utils/Helper.py`

- Preserved each strategy class's `phase` and `juncture` when building an
  instance.

#### `tests/test_core.py`

- Added regression coverage proving that a partial FIFO sale changes the
  remaining average cost without resetting or corrupting the profit target.

### Validation

```text
Unit tests: 7 passed
Python syntax: OK
```

## 2026-12-12: Whole-Position Accounting

This supersedes the temporary lot-ledger and operations-reconstruction designs.

### Files Changed

#### `fool/core/Portfolio.py`

- Removed all purchase-lot reconstruction and FIFO consumption.
- T+1 now treats the position as one aggregate volume.
- The latest purchase date determines whether the whole position is sellable.
- Partial sales retain the aggregate average price; a full sale resets it.
- `Portfolio.operations` remains a trade log and is not replayed for position
  accounting.

#### `tests/test_core.py`

- Updated T+1 tests to reflect whole-position settlement.
- Added coverage that a same-day position increase blocks the entire position
  until the following trading date.
- Preserved coverage that a partial sale does not reset the profit target.

#### `README.md`

- Documented whole-position T+1 behavior and aggregate average-cost accounting.

### Validation

```text
Unit tests: 7 passed
Python syntax: OK
git diff --check: OK
```

## 2026-12-12: Restore Operations-Backed Settlement

This restores the implementation that existed before whole-position accounting.

### Files Changed

#### `fool/core/Portfolio.py`

- Restored `_remaining_lots()` to reconstruct purchase dates and remaining
  volumes from `Portfolio.operations`.
- T+1 again blocks only same-day purchases while allowing older purchases to be
  sold.
- Partial sales again consume reconstructed purchases FIFO and recalculate the
  remaining average cost.
- Removed the unused whole-position operations lookup.

#### `tests/test_core.py`

- Restored coverage that only same-day purchases are blocked after a position
  increase.
- Restored Sizer coverage that only the settled quantity is sold.
- Restored aggregate-average checks after a partial sale.

#### `README.md`

- Restored documentation for operations-backed T+1 settlement.

### Validation

```text
Unit tests: 7 passed
Python syntax: OK
git diff --check: OK
```

## 2026-12-12: Preserve Average Cost on Partial Sales

### Files Changed

#### `fool/core/Portfolio.py`

- Partial sales continue using operations-derived dates and quantities for T+1.
- Partial sales no longer recalculate `transactions.averageprice`.
- Realized profit uses the existing aggregate average price.
- A full sale still resets the aggregate average price and clears
  `target_price`.

#### `fool/utils/Helper.py`

- Strategy construction now falls back to the base `phase` and `juncture` when a
  strategy class omits either attribute. This fixes `instance.main()` failing
  while constructing `randomstrategy`.

#### `tests/test_core.py`

- Added an assertion that the aggregate average price remains unchanged after a
  partial sale.

#### `README.md`

- Documented that partial sales preserve the aggregate average cost.

### Validation

```text
Unit tests: 7 passed
Python syntax: OK
Pyrefly: 0 errors
Full cached two-year backtest: completed successfully
git diff --check: OK
```

## 2026-12-12: Execution and Strategy Corrections

### Files Changed

#### `instance.py`

- Kept adjustment orders aligned with the strategy's `"open"` juncture.
- Capped adjustment sales at the T+1 sellable volume and counted proceeds only
  after a sale order was accepted.
- Included stamp duty and slippage in adjustment proceeds and allocation
  estimates.
- Made the profit target advance through an order-fill callback rather than at
  queue time.
- Enabled stamp duty and slippage in the default backtest.

#### `fool/strategy/Sizer.py`

- Removed unused entry-weight, position-add, and execution-counter state.
- Added optional fill callbacks to queued orders.
- Preserved priority ordering while allowing multiple exit orders for the same
  stock to execute on one date.

#### `fool/strategy/Strategy.py`

- Removed unused imports and execution counters.
- Allowed `order()` and `close()` to attach an optional fill callback.

#### `fool/core/Portfolio.py`

- Added configurable sell stamp duty and slippage.
- Applied slippage to actual buy and sell prices.
- Included sell stamp duty in cash, realized profit, and transaction-cost
  accounting.

#### `fool/core/Engine.py`

- Added `setstampduty()` and `setslippage()` forwarding methods.

#### `fool/utils/Helper.py`

- Updated order comparison for the expanded order record.

#### `tests/test_core.py`

- Added coverage for multiple same-day exits per stock.
- Added coverage for stamp duty and slippage.
- Updated profit-target coverage so the target advances only after execution.

### Validation

```text
Unit tests: 9 passed
Python syntax: OK
Pyrefly: 0 errors
Full cached two-year backtest: completed successfully
git diff --check: OK
```

## 2026-12-12: Allow Multiple Same-Day Sells

### Files Changed

#### `fool/strategy/Sizer.py`

- Removed the one-exit-per-stock-per-date restriction.
- Multiple successful sell orders for the same stock can execute in sorted
  order on the same date.

#### `tests/test_core.py`

- Changed exit coverage to verify that two same-day sell orders both execute.

### Validation

```text
Unit tests: 9 passed
Python syntax: OK
Pyrefly: 0 errors
Full cached two-year backtest: completed successfully
git diff --check: OK
```

## 2026-12-12: Disable Default Slippage

### Files Changed

#### `instance.py`

- Set default backtest slippage to `0.0`.
- Sell-side stamp duty remains enabled at `0.0005`.

#### `README.md`

- Updated the documented default cost configuration.

### Validation

```text
Unit tests: 9 passed
Python syntax: OK
Full cached two-year backtest: completed successfully
git diff --check: OK
```

## 2026-12-12: Reduce Execution and DataFrame Overhead

### Files Changed

#### `fool/core/Portfolio.py`

- Added an internal `operation_records` list for trade execution.
- Buy and sell operations now append one dictionary instead of inserting a row
  into a pandas DataFrame.
- `_remaining_lots()` reads the lightweight operation records directly.
- Added `finalize_operations()` to construct `Portfolio.operations` once after
  the backtest.
- Added an optional `sellable_volume` argument to `sell()` so callers can reuse
  an already calculated T+1 quantity.

#### `fool/strategy/Sizer.py`

- Calculate sellable volume once per exit order and pass it into
  `Portfolio.sell()`.
- Avoid a duplicate operation-history reconstruction during each sale.

#### `fool/strategy/Strategy.py`

- Removed the pre-queue sellable-volume check. The Sizer remains responsible for
  the authoritative T+1 execution check.

#### `fool/core/Engine.py`

- Materialize the operations DataFrame once after all dates are processed.

#### `README.md`

- Documented batch operation materialization.

### Validation

```text
Unit tests: 9 passed
Python syntax: OK
git diff --check: OK
```

## 2026-12-12: Step Oversized Sells Down to Sellable Volume

### Files Changed

#### `fool/core/Portfolio.py`

- Applied the oversized-sell reduction inside `sell()`.
- When requested volume exceeds the T+1 sellable volume, the portfolio
  repeatedly subtracts `setbackvolume` until the quantity fits.
- Orders that become non-positive after adjustment are rejected.
- Added a guard requiring `setbackvolume > 0`.

#### `fool/strategy/Sizer.py`

- Passes the configured `setbackvolume` into every sell operation.
- Removed the duplicate Sizer-side quantity adjustment.

#### `tests/test_core.py`

- Added coverage for an oversized sell being reduced in 100-share steps.

### Validation

```text
Unit tests: 10 passed
Python syntax: OK
Pyrefly: 0 errors
git diff --check: OK
```

## 2026-12-12: Complete Strategy Search and Result Recording

### Files Changed

#### `strategy_search.py`

- Moved the completed strategy-range loop into an independent search file.
- Kept `instance.py` as the compact single-backtest entry point.
- Added exhaustive strategy-subset search using default parameters.
- Added coordinate search for strategy and exit parameters on the best subsets.
- Added a risk-adjusted ranking score based on total return divided by absolute
  maximum drawdown.
- Added cached data-template reuse so indicator calculations occur once.
- Added structured result recording for every candidate.
- Added output of the leaderboard, best configuration, best equity curve, and
  best operations.

#### `fool/core/Engine.py`

- Added an optional `calculate_indicators` flag so search candidates can reuse
  prepared market and indicator data.

#### `README.md`

- Documented strategy-subset search, parameter tuning, selection metric, and
  generated result files.

### Generated Result Files

```text
backtest_results/leaderboard.csv
backtest_results/best_strategy.json
backtest_results/best_equity_curve.csv
backtest_results/best_operations.csv
```

### Validation

```text
Unit tests: 10 passed
Python syntax: OK
Pyrefly: 0 errors
Reduced search integration: completed
Result files generated: verified
```

The complete configured search also completed and selected:

```text
Strategies:    MACD + trending + buy_low + exits
Final profit:  250,889.63
Max drawdown:  -11.87%
Sharpe:        2.46
Score:         21.13
Operations:    161
```

The winning parameter set is recorded in
`backtest_results/best_strategy.json`.

### Multi-Result Equity Plotting

- Search now retains equity curves for the top configured number of results.
- Saved curves are written under `backtest_results/equity_curves/`.
- `plot_strategy_results.py` loads multiple saved results and plots any equity
  column.
- Missing curves can be rebuilt from `leaderboard.csv` without rerunning the
  entire search.
