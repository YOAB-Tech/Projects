# Core Audit and Conservative Augmentation

Date: **2026-12-20**

This review covers the hot path used by normal backtests:

```text
fool/core/Engine.py
fool/core/Portfolio.py
fool/core/Stock.py
fool/strategy/Sizer.py
fool/strategy/Strategy.py
fool/analysis/Indicators.py
fool/analysis/IndicatorFunctions.py
```

The goal was to improve implementation details without changing portfolio
accounting, T+1 rules, order priority, fills, fees, slippage, strategy
signals or recorded results.

## Backup

The two augmented source files were archived before editing:

```text
backups/core_before_lot_cache_20261220_162425/
  Portfolio.py
  Strategy.py
```

## Changes Applied

### 1. Per-stock operation index and memoized remaining lots

File: `fool/core/Portfolio.py`

Previously, every `_remaining_lots(stock, date)` call:

1. scanned the complete operation log for all products;
2. filtered operations belonging to one stock;
3. replayed all its buys and sells to reconstruct remaining lots.

The exit strategies can request sellable volume repeatedly for the same stock
and day. Rebuilding the same lot state each time is unnecessary.

The portfolio now maintains:

- `_operation_records_by_stock`, an index updated by the single
  `_record_operation()` path used for both buys and sells;
- `_remaining_lots_cache`, keyed by stock name, normalized cutoff date and
  per-stock operation count.

Every new operation clears the lot cache, so a same-day sale immediately
changes later sellable-volume checks. The public cutoff-date behaviour is
preserved: asking for lots on an earlier date still ignores later buys/sells.
The cache is bounded at 2048 entries and is cleared by initialize/reset.

This does not change FIFO lot consumption, T+1 eligibility, average cost or
profit accounting.

### 2. Use the existing cached date-position map

File: `fool/strategy/Strategy.py`

`Strategy.getiindex()` now delegates to `Stock.getiindex()`. The stock method
already caches a unique-date lookup and last-date fast path; the strategy
helper previously called `stock.data.index.get_loc(date)` directly and skipped
that cache.

The missing-data behaviour is unchanged: a stock without a data frame still
returns `None`.

## Behaviour Verification

The complete 78-stock default basic backtest was run immediately before and
after the augmentation. Both produced the same result:

| Field | Before | After |
|---|---:|---:|
| Final portfolio value | `144697.61656045375` | `144697.61656045375` |
| Final profit | `44697.61656045375` | `44697.61656045375` |
| Operations | `286` | `286` |
| Buys / sells | `159 / 127` | `159 / 127` |
| Last operation | `dsxw`, 300 @ 79.0, 2026-12-15 | identical |

The full test suite also passes, including T+1, partial-sale, fee/slippage,
job-priority, strategy and replay tests.

This augmentation is a data-structure improvement. It should not be described
as a measured whole-backtest speedup without a repeated matched benchmark;
data loading and one-time indicator preparation dominate a single invocation.

## Findings Left Unchanged

These are higher-value follow-ups, but each is more invasive and should be
done only with a trade-for-trade comparator.

### 1. Incremental T+1 lot ledger

The new cache avoids repeated reconstruction for the same stock/day. The first
sellable-volume query on each new day can still replay that stock's history.

The next safe step is an incrementally maintained FIFO lot queue with
immutable dated snapshots when historical as-of queries must remain supported.
Before changing it:

- compare final cash, shares, average price, realized profit and every
  operation on fixed configurations;
- include same-day add/sell, partial sales, T+0, suspensions and reset/replay.

### 2. Day-level portfolio valuation cache for sizing

`Sizer._buying_volume()` scans all currently held stocks to calculate portfolio
value every time an entry order is sized. Several buy orders on one day repeat
that scan.

A cache keyed by `(date, operation_count)` would preserve the fact that cash
and holdings change after each fill while avoiding the full scan between
unrelated checks.

### 3. Track held symbols rather than scanning the entire universe

`Portfolio.record_equity()` loops through all configured stocks each day and
skips zero positions. With 78 products this is modest; with hundreds or
thousands it becomes linear in universe size.

A maintained set of held stocks would reduce the loop to current holdings.
Keep the existing missing/suspended-close handling and compare every equity
row before adopting it.

### 4. Indicator setup micro-optimization

Indicator setup is paid once per search and reused across candidates, so it is
not the main search bottleneck. Still, a few functions use Python callbacks:

- OBV direction uses a row-wise `Series.apply(lambda ...)`; `np.sign(diff)`
  expresses the same direction vector in compiled NumPy operations.
- CCI and Aroon use rolling `apply` callbacks.
- Linear regression computes the same window regression three separate times
  to obtain current value, slope and forecast.

These are good next targets if template preparation becomes noticeable, but
their floating-point equality should be checked carefully.

### 5. Input validation at the portfolio boundary

Stamp duty and slippage are clamped to non-negative values, while commission
currently accepts a negative input and cash accepts arbitrary types. Adding
strict validation would be safer, but it changes accepted configurations and
therefore should be treated as an API decision rather than a silent cleanup.

## Architecture Assessment

The current core has a clear and appropriate separation:

- `Stock` owns data and cached scalar/date access;
- `Portfolio` owns cash, lots, positions and recorded accounting;
- `Sizer` prioritizes and executes orders;
- strategies emit orders without directly changing cash;
- `Engine` coordinates initialization and dates;
- `quant_trading/analyze.py` is the canonical metric layer used by searches.

The most important invariant to retain during future optimization is that
strategies emit intents while `Sizer` and `Portfolio` decide whether and how
those intents fill. Moving execution logic into strategies would make
look-ahead and priority bugs much harder to audit.
