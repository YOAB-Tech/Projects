# Speed Review and Acceleration Roadmap

Read-only review; no engine behavior was changed for this report.

## Current Measured Profile

Full 78-stock cached candidate: roughly **2.5–2.9 seconds** in normal execution.
One-off indicator/template preparation is ~6 seconds per search and is already
reused by all candidates.

Lazy scoring overhead is now only ~**0.26 milliseconds** per candidate, about
0.009% of engine runtime. Further optimization should focus on the engine, not
score calculation.

One `cProfile` run (profiling inflates absolute time; use cumulative shares
only) showed:

| Hot path | Profile cumulative time | Where |
|---|---:|---|
| `Sizer.runstrategy` | 8.35 s | Date × strategy × stock evaluation and order execution |
| `Sizer.evaluate` / strategy `applystrategy` calls | 6.39 s | 78 × 482 × multiple strategies stock-day checks |
| `Portfolio.record_equity` | 2.37 s | Daily mark-to-market looping every stock |
| `Stock._scalar` and scalar accessors | 2.33 s | Repeated validation/cache lookup for indicator values |
| `Stock.getiindex` + pandas date index checks | >2.5 s | `date in st.data.index`, `get_loc` repeated every stock-day |
| `Sizer.operate` / `_buying_volume` | 1.96 s / 1.89 s | Order execution and portfolio-value scan on buys |

The main issue is **Python/pandas object overhead inside the stock-day loop**,
not matrix math, scoring, disk I/O or indicator setup.

## Highest-Value Improvements

### 1. Parallelize independent candidates with processes (best near-term)

Stage-1 subsets/trials and Stage-2 parameter variants are independent. A
process pool of 2–4 workers is the simplest large wall-clock win; avoid threads
because the Python loops hold the GIL. Each process needs its own templates;
watch RAM (especially with PyCharm using many GB). Expected ideal reduction:
roughly 2–4× with 2–4 workers before memory-bandwidth/startup overhead.

### 2. Precompute and cache strategy signals

For each `(strategy class, effective parameters, stock)` calculate arrays of
boolean buy/sell signals once instead of checking indicators for all 37,596
stock-days on every candidate. Stage 2 is especially cache-friendly because
most strategies retain defaults while one strategy's grid is swept.

Dynamic actions—holdings, target price, average cost, T+1 and
`LoserToWinnerRebalanceStrategy`—still
need portfolio-state simulation.

### 3. Remove pandas from day-by-day loops

- Replace `date in stock.data.index` and `get_loc` with one cached
  `date -> row` map or contiguous integer day indexes.
- Read NumPy arrays directly in strategy loops instead of calling scalar
  methods/validators hundreds of thousands of times.
- Have `record_equity` mark only currently held stocks and use cached close
  arrays instead of scanning all stocks/DataFrame rows every day.
- `_buying_volume` should use cached total portfolio value for the day rather
  than re-scanning all holdings for every buy order.
- Avoid copying every stock DataFrame into `Engine.databuffer` per candidate
  when templates are already read-only and indicators are precomputed.

These are moderate refactors inside `fool` and should be validated against
fixed baseline results trade-for-trade.

### 4. Tighten portfolio accounting

- Maintain T+1 purchase lots incrementally rather than reconstructing them
  from operation history on every sell.
- Use flat numeric arrays for cash, shares, average price, realized profit and
  last buy day; materialize pandas `transactions/equity_curve/operations` only
  at the end of a candidate.
- Keep order objects lightweight tuples over precomputed day/stock indexes.

### 5. Compiled core for millisecond targets

For a single candidate near 2 ms, pure Python is not realistic. A C++/Rust
extension or Numba/Cython rewrite of signal evaluation + portfolio simulation
over flat arrays/sparse events is the credible path. Target milestones:

- <100 ms: strong Python/NumPy + cached signals
- <20 ms: compiled/Numba core
- ~1–5 ms: optimized compiled implementation; 2 ms ambitious but plausible

Preserve the current Python runner as a reference oracle; require identical
trades, cash, lots and final value on many fixed configurations before trusting
a compiled replacement.

## What Not to Prioritize

- More scoring optimization: already below 0.01%.
- Threads around the current engine: GIL-limited.
- NPU: unsupported for these Python/pandas loops.
- Optimizing indicator calculation first: paid only once per search.

