# Quantitative Trading Backtester

A daily OHLCV backtesting and strategy-search framework for A-shares. Market
data and technical indicators are cached in SQLite; strategies generate
orders; a portfolio layer enforces cash, positions, commission, stamp duty,
slippage and T+1 settlement.

## Project Layout

```text
Quatitative trading/
├── pyproject.toml / uv.lock   # Python environment definition
├── quant_trading/             # Trading application package
│   ├── __main__.py            # `python -m quant_trading` dispatcher
│   ├── forward/               # Persistent daily forward testing/paper trading
│   ├── config.py              # Universe, engine, grids, score and save paths
│   ├── strategies.py          # Managed/factor strategies and mandatory exits
│   ├── execute.py             # Two-stage search, evaluation and persistence
│   ├── analyze.py             # Canonical metrics, reports and index comparison
│   ├── kline_patterns.py      # Candlestick, pivot and gap pattern detectors
│   ├── plots.py               # Progress printing and matplotlib plots
│   ├── main.py                # Full strategy-search command
│   ├── instance.py            # One default cached backtest
│   ├── test.py                # Saved top-N replay command
│   ├── custom_replay.py       # Editable replay settings
│   ├── replay.py              # Replay loader, executor and saver
│   └── resume_stage2.py       # Stage-2 resume workflow
├── data/
│   └── stocks.db              # Runtime SQLite OHLCV cache
├── fool/                      # Core backtest package
│   ├── core/                  # Engine, Portfolio, Stock
│   ├── strategy/              # Strategy base and Sizer
│   ├── analysis/              # Indicator calculations and legacy Analyzer
│   └── utils/                 # Shared helpers
├── studio/                    # Additive local web application
│   ├── launcher.py            # Local research-terminal launcher
│   ├── server.py              # Loopback HTTP/API server
│   ├── catalog.py             # Read-only saved-run adapter
│   ├── market.py              # Cached market snapshot and candlestick data
│   ├── compare.py             # Normalized run comparison
│   ├── preferences.py         # Validated personalization persistence
│   ├── jobs.py / worker.py    # Detached backtest workers and logs
│   └── static/                # HTML, CSS, JavaScript and vendored charts
├── tests/                     # Core, strategy, search, replay and studio tests
├── docs/                      # All Markdown documentation
├── research/
│   ├── raw/                   # Historical quotes, performance and K-line snapshots
│   └── visualizations/        # Research-only visualization scripts and images
├── logs/                      # Editor and research hook logs
├── backtest_results/
│   ├── runs/                  # Immutable full-search result directories
│   ├── custom_replays/        # Top-N replay results (created on first saved replay)
│   ├── studio_runs/           # Quick-backtest results (created on first quick run)
│   ├── studio_jobs/           # Background job records/logs (created on first job)
│   └── run_index.json         # Search-run registry
└── backups/                   # Timestamped pre-change source and data archives
```

The project root contains no application Python files. Run workflows through
the `quant_trading` package. See [`FILE_ORGANIZATION.md`](FILE_ORGANIZATION.md)
for placement rules and backup details.

For the frontend program inventory, adapter map, actual supported parameters,
result schemas and current data limitations, see
[`FRONTEND_INTEGRATION.md`](FRONTEND_INTEGRATION.md).
The V3 workstation audit, execution lifecycle and strategy-attribution design
are documented in [`WORKSTATION_V3_AUDIT.md`](WORKSTATION_V3_AUDIT.md).
Canonical strategy IDs, display names and legacy aliases are listed in
[`STRATEGY_NAMING.md`](STRATEGY_NAMING.md).

## Quick Start

```powershell
# One deterministic backtest with config defaults
.\.venv\Scripts\python.exe -m quant_trading basic

# Full strategy search; saves unique run directory, prints statistics, saves plot
.\.venv\Scripts\python.exe -m quant_trading search

# Preview top 10 saved settings under customized setup (no backtests)
.\.venv\Scripts\python.exe -m quant_trading replay --dry-run

# Replay top 10 using edits from quant_trading/custom_replay.py
.\.venv\Scripts\python.exe -m quant_trading replay

# Local research terminal
.\.venv\Scripts\python.exe -m quant_trading studio --app

# Tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Persistent daily forward test / paper trading
.\.venv\Scripts\python.exe -m quant_trading forward-test strategies
.\.venv\Scripts\python.exe -m quant_trading forward-test --help
```

`uv run python ...` also works if you prefer `uv`.

Persistent simulated accounts, immutable market snapshots, daily catch-up,
corporate/data-correction audit policy, reports, export, scheduling and the
existing-engine compatibility notes are documented in
[`FORWARD_TESTING.md`](FORWARD_TESTING.md).
For a guided source-code walkthrough, start with
[`FORWARD_READING_GUIDE.md`](FORWARD_READING_GUIDE.md).
For the complete new-account handoff and migration checklist, see
[`PROJECT_HANDOFF.md`](PROJECT_HANDOFF.md).

## Configuration

Edit `quant_trading/config.py`; no CLI flags are needed for normal
customization.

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

`data/stocks.db` contains 78 stocks: the original 12-stock watchlist plus 66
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
