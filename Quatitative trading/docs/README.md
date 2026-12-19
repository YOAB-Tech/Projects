# Quantitative Trading Backtester

A daily OHLCV backtesting and strategy-search framework for A-shares. Market
data and technical indicators are cached in SQLite; strategies generate
orders; a portfolio layer enforces cash, positions, commission, stamp duty,
slippage and T+1 settlement.

## Project Layout

```text
Quatitative trading/
├── config.py                 # User-editable universe, engine settings, grids, save paths
├── strategies.py             # Current managed/factor/exit strategies (no random strategy)
├── execute.py                # Two-stage search, gauging, saving, run registry, replay
├── analyze.py                # Canonical gauge calculations, reports and index comparison
├── kline_patterns.py         # Reusable candlestick/pivot pattern detectors
├── plots.py                  # All printing, progress display and chart plotting
├── main.py                   # Full search + visualization entry point
├── instance.py               # One default cached backtest
├── test.py                   # Customized top-N saved-settings replay CLI
├── custom_replay.py          # Editable replay source/products/engine/scoring
├── replay.py                 # Saved-config loading, replay execution and saving
├── docs/                     # All project Markdown documentation
│   ├── README.md             # This guide
│   ├── products.md           # 78 stocks + 2 indexes, screening rules and fundamentals
│   ├── api_analyzer.md       # Gauge formulas/schema and score customization
│   ├── REPLAY_GUIDE.md       # How to run/customize test.py
│   ├── RUN_OUTPUT_GUIDE.md   # Meaning of every file in a run folder
│   ├── SPEED_REVIEW.md       # Profile findings and acceleration roadmap
│   ├── CHANGES_AND_USAGE.md  # Detailed change log and function reference
│   ├── REFACTOR_NOTES.md     # Earlier engine refactor history
│   ├── Strategy.md           # Strategy notes
│   ├── Todo.md               # Original task notes
│   └── prompt.md             # Original assignment
├── fool/                     # Original core package with conservative hot-path tuning
│   ├── core/                 # Engine, Portfolio, Stock
│   ├── strategy/             # Strategy base, Sizer
│   ├── analysis/             # Indicators, IndicatorFunctions, Analyzer
│   └── utils/                # Helper
├── tests/                    # Core regression + new search integration tests
├── stocks.db                 # SQLite price/indicator source cache
├── backtest_results/
│   ├── runs/<timestamp>/     # One immutable directory per search
│   └── run_index.json        # Registry of all run directories and statuses
└── backups/                  # Pre-change archives (including 2026-12-17 snapshot)
```

## Quick Start

```powershell
# One deterministic backtest with config defaults
.\.venv\Scripts\python.exe instance.py

# Full strategy search; saves unique run directory, prints statistics, saves plot
.\.venv\Scripts\python.exe main.py

# Preview top 10 saved settings under customized setup (no backtests)
.\.venv\Scripts\python.exe test.py --dry-run

# Replay top 10 using edits from custom_replay.py
.\.venv\Scripts\python.exe test.py

# Tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`uv run python ...` also works if you prefer `uv`.

## Configuration

Edit `config.py`; no CLI flags are needed for normal customization.

- `ENGINE_SETTINGS`: cash, commission, stamp duty, slippage, T+1/T+0,
  timespan and optional start/end dates.
- `STOCK_DICTIONARY`, `INDEX_DICTIONARY`: product universe. Keep
  `docs/products.md` in sync; each stock key must have a matching SQLite table.
- `ALL_STRATEGIES` / `FACTOR_STRATEGIES` / `EXIT_STRATEGIES`: search groups.
- `SEARCH_RANGES`: all tunable sizer/function parameter values.
- `TOP_SUBSET_COUNT`: combinations promoted to stage 2 (default `2`).
- `RANDOM_CONFIGURATIONS_PER_SUBSET`: holistic random trials per combination
  (default `3`).
- `STAGE1_USE_DEFAULT_CONFIGURATIONS`: when `True`, Stage 1 tests each factor
  subset once with strategy class defaults. Setting
  `RANDOM_CONFIGURATIONS_PER_SUBSET=0` enables the same mode.
- `RANDOM_SEED`, `SAVED_EQUITY_COUNT`, `RESULTS_ROOT`.
- `calculate_score(metrics)` / `SCORE_FUNCTION`: editable ranking formula.
  The default is return divided by absolute drawdown with a 1% drawdown floor;
  change the function body to rank by Sharpe, Sortino, raw return or any
  combination of available metrics. The complete formula schema is in
  `docs/api_analyzer.md`.
- Optional gauges are lazy: only keys read by `calculate_score` are calculated
  per candidate; all gauges are materialized once for the final winner report.
- `BENCHMARK_INDEX_WEIGHTS`: weights for the integrated related-index
  comparison (`szzs` / `szcz`), normalized automatically.

## Universe

`stocks.db` contains 78 stocks: the original 12-stock watchlist plus 66
A-share additions. Wave 1 (29) covers infrastructure/grid/rail, electricity,
consumer electronics, AI infrastructure, chemicals, semiconductors and
business services. Wave 2 (37) adds strong passing names from cars and the
auto chain, oil services/refining, photovoltaic/storage, metals and gold,
rare earth/tungsten/magnets, cameras/optics, networks/IoT, optical
communication, cloud servers and cloud software, banks and low-risk
defensive industries. `docs/products.md` records every ticker, theme, PE (TTM and dynamic),
FY2023–FY2025 attributable net profit, annual growth rates and the count of
negative reported quarters among the latest eight periods.

Screen for additions (snapshot 2026-12-17):

- A-share in one of the requested themes,
- `0 < PE(TTM) < 40`,
- FY2024 and FY2025 annual attributable net profit growth both `>= 0`,
- at most 2 of the latest 8 published report periods with negative cumulative
  year-on-year attributable net profit growth.

The original 12 names are retained even if they would not pass this screen.
Added price history is forward-adjusted Eastmoney daily OHLCV through
2026-12-11, matching the legacy cache's final date.

## Two-Stage Search

`execute.run_strategy_search()` implements the requested process:

1. **Stage 1 — all factor subsets, mandatory exits, 3 holistic random trials.**
   Every subset of the six optional factor/managed strategies is tested
   (including exits-only, `2^6 = 64` subsets). Both exit strategies — stop-loss
   and profit-taking — are always attached to every subset. For each subset,
   three complete random parameter configurations are drawn across all
   included strategies; their tunable parameters change together. Subsets are
   ranked by the average score.
2. **Stage 2 — exhaustive holistic grids for the top two.** For each of the
   two best subsets, every strategy's complete parameter Cartesian product is
   exhaustively tested, then per-strategy winners are combined into one final
   configuration and backtested. Coordinate passes and single-parameter
   variant search are removed.

Default score (editable in `config.py`):

```text
total_return / max(abs(max_drawdown), 0.01)
```

Metrics also include final value/profit, return, max profit, max drawdown,
annualized Sharpe, annualized Sortino, operation counts and runtime.

The default grids are deliberately broad. The full search can take a long
time; reduce lists in `SEARCH_RANGES`, `ALL_STRATEGIES`, or the universe for a
fast experiment. The full production search was not run during the
restructure; reduced integration tests cover the complete code path.

`main.py` attaches `plots.SearchProgressPrinter`, which flushes a line
before and after every candidate showing stage, combination/trial or parameter
variant, run number, score, return, drawdown and elapsed time. A terminal with
changing `[RUN ...]` lines is therefore actively working.

## Results and Non-Overlap

Each search creates:

```text
backtest_results/runs/<YYYYMMDD_HHMMSS_microseconds>/
  run_config.json
  subset_ranking.csv
  exhaustive_summary.csv
  leaderboard.csv
  best_strategy.json
  best_equity_curve.csv
  best_operations.csv
  equity_curves/run_XXXXX.csv
  plots/best_strategy_return.png
```

The run directory is allocated with `exist_ok=False`; timestamps include
microseconds, so runs cannot overwrite each other.
`backtest_results/run_index.json` is updated atomically and records
`latest_run_id`, every run path, status (`running` / `completed` / `failed`),
candidate count and best metrics. Old legacy result files directly under
`backtest_results/` are preserved.

## Engine Behavior

The existing engine mechanics remain: phased execution
(exit → managed → entry → rebalance), T+1 sellable lots reconstructed from
the operation log, aggregate average cost preserved on partial sales,
configurable commission/stamp/slippage, and one final operations DataFrame.

Conservative performance refinements live in `Stock` (cached scalar column
reads and `latest_price`), `Portfolio` (`.at` scalar access and latest-close
valuation) and `Sizer` (stable built-in order sort, lazy OHLC lookup for
proportion orders). The old 12-stock baseline output is unchanged and the
default candidate runs roughly five times faster. After the second stock wave
the universe has 78 names and the default candidate runs in about 2.9 s
(first-time data/indicator template preparation takes about 6 s once per
search). Details and exact
before/after checks are in `docs/CHANGES_AND_USAGE.md`.

## Backup

Before editing, all source, docs, tests and `stocks.db` were archived to:

```text
backups/snapshot_before_restructure_2026-12-17_205030.zip
```

See `docs/CHANGES_AND_USAGE.md` for the complete function reference and interface
instructions.
