# Change Log and User Interface Guide

Date: **2026-12-17**

> **Location update (2026-12-20):** the application modules described below
> now live in `quant_trading/`, the database is `data/stocks.db`, and the
> studio launcher is `studio/launcher.py`. Commands use
> `python -m quant_trading <command>`. The historical change narrative retains
> original filenames for context; see `FILE_ORGANIZATION.md` for the current
> map.

## 1. Backup Made Before Any Edit

The complete working source, tests, docs and database were archived first:

```text
backups/snapshot_before_restructure_2026-12-17_205030.zip
```

It contains the original uppercase `Config.py`, `Strategies.py`,
`strategy_search.py`, `plot_strategy_results.py`, both experimental batch /
old-reference files, `instance.py`, the complete `fool/` package, `tests/`,
`stocks.db`, and the project documents. Earlier backups in `backups/` were
left untouched.

## 2. New Project Interface

```text
config.py          User-editable global configuration
strategies.py      Current factor/managed and exit strategies; no random strategy
products.md        Full product universe, selection rules and fundamental evidence
execute.py         Strategy combinations, random trials, exhaustive grids,
                   evaluation, result saving and run registry
analyze.py         Canonical gauges, return/drawdown, monthly/yearly reports,
                   weighted related-index comparison
api_analyzer.md    Formula/schema reference for customizing config score
plots.py           All printing, live progress display and chart plotting
main.py            Full search entry point + visualization
instance.py        One ordinary cached backtest with config defaults
fool/              Original backtest package, kept; only small hot-path
                   performance refinements were applied
tests/             Original core tests + new structure/search integration tests
```

### Deleted legacy working copies

These were superseded by the files above and remain recoverable in the backup
archive:

- `Config.py` → replaced by lowercase `config.py`
- `Strategies.py` → replaced by lowercase `strategies.py`
- `strategy_search.py` → logic grafted into `execute.py`, coordinate passes removed
- `plot_strategy_results.py` → calculations use `analyze.py`; rendering lives
  in `plots.py`
- `instance_batch_search_2026-12-12.py` → old experimental copy
- `old_version_references.py` → old reference dump

`instance.py` and everything under `fool/` were retained.

## 3. Configuration Changes (`config.py`)

Important top-level objects:

| Name | Meaning |
|---|---|
| `PROJECT_ROOT`, `DATABASE_PATH` | Absolute project/cache paths |
| `ENGINE_SETTINGS` | Timespan, dates, cash, commission, stamp, slippage, T+1/T+0, refresh |
| `BASIC_BACKTEST_STRATEGIES` | Strategies run by `instance.py` (original active entry/managed set) |
| `STOCK_DICTIONARY` | 78 tradeable stocks: 12 original + 29 wave-1 + 37 wave-2 additions |
| `INDEX_DICTIONARY` | Shanghai and Shenzhen benchmark indexes |
| `EXIT_STRATEGIES`, `FACTOR_STRATEGIES`, `ALL_STRATEGIES` | Strategy groups used by search |
| `SEARCH_RANGES` | Expanded, customizable parameter grids for all eight strategies |
| `TOP_SUBSET_COUNT` | Number of best combinations kept after stage 1 (`2`) |
| `RANDOM_CONFIGURATIONS_PER_SUBSET` | Holistic random trials per combination (`3`) |
| `STAGE1_USE_DEFAULT_CONFIGURATIONS` | When `True` (or random trials=`0`), rank each factor subset once using strategy class defaults; both exits remain mandatory |
| `RANDOM_SEED` | Makes stage-1 trials deterministic |
| `calculate_score(metrics)`, `SCORE_FUNCTION`, `SCORE_DESCRIPTION` | User-editable score/ranking standard applied to every candidate |
| `SAVED_EQUITY_COUNT` | How many top equity curves are written to CSV (`10`) |
| `RESULTS_ROOT`, `RUNS_SUBDIR`, `RUN_INDEX_FILENAME` | Immutable run directory and registry layout |

`stockdic` and `indexstock` remain as aliases for old code.

### Expanded parameter grids

| Strategy | Tunable parameters | Cartesian grid size |
|---|---|---:|
| `MACDStrategy` | buy weight (6) | 6 |
| `OutsideBarReversalStrategy` | buy weight (8) | 8 |
| `VolumeSurgeMomentumStrategy` | buy weight (5) × `pct_change` (6) × `volume_proportion` (6) | 180 |
| `LoserToWinnerRebalanceStrategy` | `adjust_lossing` (6) × `run_profit` (5) × `loss_limit` (6) | 180 |
| `MonthlyDipBuyStrategy` | buy weight (6) × `buy_low` (8) | 48 |
| `MovingAverageCrossoverStrategy` | buy weight (6) | 6 |
| `TwoBarContinuationStrategy` | buy weight (4) × sale fraction (3) | 12 |
| `SwingLevelBreakoutStrategy` | buy weight (3) × sale fraction (3) × gauge (3) × span (2) × pivot width (3) | 162 |
| `DownGapBreakoutStrategy` | buy weight (3) × gauge (3) × span (2) | 18 |
| `OpeningGapStrategy` | buy weight (4) × sale fraction (3) × gauge (3) | 36 |
| `StopLossStrategy` | stop-loss ratio (8) | 8 |
| `TakeProfitStrategy` | sale fraction (3) × `run_profit` (7) | 21 |

Edit `SEARCH_RANGES` directly to trade breadth for runtime. Strategies not
listed in `ALL_STRATEGIES` are not searched; missing individual values keep
each strategy's class defaults.

### Second stock wave (added after the initial restructure)

Following the user's follow-up request, 37 more leaders/specialists were
screened and added under the same PE TTM `< 40`, FY2024/FY2025 annual profit
non-decreasing and at-most-two-negative-reported-quarters rules:

- cars / auto chain (7): `中国重汽`, `德赛西威`, `星宇股份`, `伯特利`,
  `双环传动`, `中国汽研`, `华阳集团`;
- oil services / refining chain (3): `中海油服`, `海油发展`, `桐昆股份`;
- photovoltaic / storage (1): `德业股份`;
- metals / gold / tin (10): `洛阳钼业`, `江西铜业`, `云铝股份`, `天山铝业`,
  `金诚信`, `西部矿业`, `山东黄金`, `赤峰黄金`, `中金黄金`, `锡业股份`;
- rare earth / tungsten / magnetic materials (3): `厦门钨业`, `北矿科技`,
  `英洛华`;
- cameras / optics (3): `思特威-W`, `蓝特光学`, `宇瞳光学`;
- networks / IoT modules (1): `移远通信`;
- cloud servers and cloud/online software (3): `浪潮信息`, `金山办公`,
  `泛微网络`;
- banks with strong regional growth (4): `杭州银行`, `江苏银行`, `成都银行`,
  `常熟银行`;
- low-risk defensive leaders (2): `美的集团`, `海天味业`.

Optical communication and AI computing hardware were already represented by
wave-1 names (`中际旭创`, `新易盛`, `沪电股份`, `生益科技`, `工业富联`,
`华勤技术`). Headline names that failed the hard financial rules were not
forced in; `products.md` lists examples and full fundamentals. `stocks.db`
was backed up again before this wave as
`backups/stocks_before_wave2_2026-12-17.db`; the original whole-project
snapshot remains unchanged.

## 4. Strategy Naming and Migration (`strategies.py`)

Strategy IDs use semantic PascalCase names:

- `MACDStrategy` — managed open-phase MACD golden-cross entry / dead-cross exit
- `MovingAverageCrossoverStrategy` — managed open-phase MA5/MA20 crossover
- `VolumeSurgeMomentumStrategy` — previous daily gain plus volume surge
- `OutsideBarReversalStrategy` — outside-bar reversal entry/exit
- `TwoBarContinuationStrategy` — two-bar continuation entry / partial exit
- `MonthlyDipBuyStrategy` — contrarian monthly-drawdown entry
- `LoserToWinnerRebalanceStrategy` — global loser-to-winner rebalancer
- `SwingLevelBreakoutStrategy` — opening break through confirmed swing levels
- `OpeningGapStrategy` — percentage opening-gap entry and exit
- `DownGapBreakoutStrategy` — opening break upward through a prior down gap
- `StopLossStrategy` — intraday stop loss
- `TakeProfitStrategy` — laddered partial profit target

All saved configurations and result files were migrated to the same canonical
IDs. Legacy identifiers remain available as input-only compatibility aliases.
See [`STRATEGY_NAMING.md`](STRATEGY_NAMING.md) for the naming convention.

`randomstrategy` and the unfinished `camelstrategy` stub are omitted.

Small robustness/performance details in the new strategy file:

- Removed strategies now guard missing/suspended trading dates before lookup.
  This is required for the newly added `htkj` and `yjkj` tables, which have a
  few suspension dates.
- MACD reads scalar indicators through `Stock` accessors instead of building
  two pandas row Series per stock per day. Signal conditions are unchanged.
- Strategies read their configured instance parameters; `Helper.build_strategy`
  and the search update those dictionaries per candidate as before.

## 5. Conservative Engine Refinements (`fool/`)

No portfolio architecture, settlement rule, order phase, fee formula or
reporting schema was redesigned. Changes are local hot-path refinements:

### `fool/core/Stock.py`

- Added lazily cached column Series/NumPy arrays for scalar indicator/price
  reads. They are invalidated whenever data is downloaded, loaded, updated,
  replaced or extended.
- Scalar getters now read cached values instead of constructing a full row
  `Series` through `DataFrame.iloc[row]`.
- Added `latest_price(column, date)` using `searchsorted` on a cached Series,
  replacing repeated `data.loc[:date, column].iloc[-1]` slices.
- Existing validation errors for bad row indexes are preserved.

### `fool/core/Portfolio.py`

- Replaced hot scalar `transactions.loc[stock, column]` reads/writes with
  `.at[stock, column]`.
- Equity valuation and order sizing use `Stock.latest_price` instead of
  creating date slices for every stock on every day.

### `fool/strategy/Sizer.py`

- Position sizing uses cached latest open prices and `.at` transaction reads.
- Orders are sorted with stable C-level `list.sort` on the same
  `(juncture priority, phase priority, strategy priority)` key; the previous
  insertion sort had identical ordering semantics.
- `open`, `high` and `low` are fetched only for proportion order types that
  actually use them; signal/direct orders already carry their execution price.

### Measured effect

Measured on this machine from prepared indicator templates (so timing covers
engine execution, not one-off data/indicator preparation):

| Check | Before | After |
|---|---:|---:|
| Old 12-stock baseline candidate | 2.26 s | ~0.56 s |
| New 41-stock wave-1 default candidate | 6.39 s | ~1.31 s |

**Behavior check:** the old 12-stock configuration still produces
`final_value = 269865.1816093131`, `131` operations (`78` buys, `53` sells),
and `max_drawdown = -0.17925670169304408`, identical to the pre-optimization
run. The new 41-stock default candidate also repeated identically before and
after the final cache refinement (`final_value = 202578.38592362538`,
`231` operations).

After the user-requested second wave, the universe is 78 stocks. The default
candidate completes without missing-date errors in about 2.85 s per run;
one-off data/indicator template preparation is about 6.2 s per search.

## 6. New Search Algorithm (`execute.py`)

### Stage 1 — all strategy combinations, three holistic random trials

- The configured factor/managed strategies are optional. Every subset is tested
  including the exits-only case. The two exit strategies
  (`StopLossStrategy` and `TakeProfitStrategy`) are
  **mandatory** and appended to every combination, including exits-only.
- For each combination, three full configurations are drawn. Every tunable
  parameter of every included strategy, including both exits, is sampled together from
  `SEARCH_RANGES`; this is holistic randomization, not single-coordinate
  variation.
- Trials are deterministic for a fixed seed and combination and are made
  distinct whenever the grid has enough possibilities.
- Each candidate is scored by:

  ```text
  score = total_return / max(abs(max_drawdown), 0.01)
  ```

  This default is implemented by `calculate_score(metrics)` in `config.py`.
  Edit that function to change the standard; useful metrics available in
  `metrics` include `total_return`, `max_drawdown`, `sharpe`, `sortino`,
  `final_profit`, `max_profit`, `operations`, `buys` and `sells`. Update
  `SCORE_DESCRIPTION` alongside it for readable run metadata.

- Combinations are ranked by the arithmetic mean score of their three trials
  (mean final profit breaks exact score ties). The best two are retained by
  default.

### Stage 2 — exhaustive holistic grids for the best two combinations

- The old `_single_parameter_variants`/coordinate passes are gone.
- For each selected combination, each included strategy is swept over the
  complete Cartesian product of **all of that strategy's tunable parameters**
  using `itertools.product`.
- Other strategies stay at their class defaults during one strategy's sweep;
  the best holistic setting per strategy is stored.
- The per-strategy winners are assembled into one combined configuration and
  that full combination is backtested once more.
- Every candidate from both stages is eligible for the overall best record,
  so a strong stage-1 random trial is never discarded.

Why per-strategy exhaustive rather than one joint grid? A joint grid over
several strategies multiplies their grid sizes (for example, four large
strategies can exceed hundreds of millions of combinations). Per-strategy
Cartesian sweeps remove coordinate passes and stay feasible. The largest
possible stage-2 work is about 728 candidates per selected combination if all
eight strategies are in that combination; typical top combinations are
smaller. Full default search is intentionally long; `main.py` was NOT run in
full during this restructuring, as requested. Integration tests exercise the
same code on a reduced grid/universe.

### Evaluation metrics

`_evaluate_engine(engine)` returns:

- `initial_cash`, `final_value`, `final_profit`, `total_return`
- `max_profit`, `max_drawdown`
- annualized `sharpe` and `sortino` from daily portfolio returns
- `operations`, `buys`, `sells`
- risk-adjusted `score`

Failed candidates are recorded with their exception text and `score = -inf`
instead of aborting the whole search.

## 7. Saving Without Overlap

Every call to `run_strategy_search()` allocates:

```text
backtest_results/
  runs/
    20261217_211530_123456/     # unique local timestamp including microseconds
      run_config.json
      subset_ranking.csv         # stage-1 ranking
      exhaustive_summary.csv     # stage-2 per-strategy winners
      leaderboard.csv            # every candidate from both stages
      best_strategy.json         # best record + full configuration
      best_equity_curve.csv
      best_operations.csv
      equity_curves/
        run_00001.csv ...       # top SAVED_EQUITY_COUNT curves
      plots/
        best_strategy_return.png
  run_index.json                 # durable registry of all known runs
```

`backtest_results/run_index.json` is the special registry file:

- `latest_run_id` always identifies the newest allocated run directory.
- `runs` lists each `run_id`, directory, creation/update times and status:
  `running`, `completed`, or `failed`.
- Completed entries add candidate count, best run number, best strategy label,
  score, return and drawdown. Failed entries add the error.
- Registry writes use a temporary file + `os.replace` for atomic updates.
- Run directories are created with `exist_ok=False`, so even two searches
  started close together cannot overwrite each other's output.

The pre-existing files directly under `backtest_results/` (old leaderboard,
best files and PNG) were left untouched as historical output; new runs go
under `backtest_results/runs/`.

## 8. Function Reference

### `config.py`

`calculate_score(metrics)` is the editable ranking formula. Other settings are
constants; relative result paths derive from `PROJECT_ROOT`, so scripts work
regardless of the shell's current directory.

### `strategies.py`

Each class implements:

```python
applystrategy(self, parameter, product, date)
```

`product` is the single-stock list or global stock list according to `param`.
`order()`/`close()` queue signals through the unchanged `Strategy` base.

### `execute.py`

| Function | Purpose |
|---|---|
| `run_strategy_search(run_settings=config, prepared_templates=None, progress_callback=None, progress=None)` | Run both stages, save outputs, update registry, return `SearchResult`; `progress=SearchProgressPrinter()` enables live console reporting |
| `allocate_results_directory(run_settings=config)` | Create unique timestamped run folder and register `running` |
| `_prepare_data_templates(run_settings=config)` | Load SQLite data and calculate indicators once for reuse by all candidates |
| `_make_stock_universe(...)` | Build fresh `Stock` objects linked to the two related indexes |
| `_default_configuration(classes)` | Copy class default sizer/function parameters |
| `_build_configured_strategy(cls, configuration)` | Apply one candidate's settings to a strategy instance |
| `_random_configurations(classes, count, seed, run_settings)` | Deterministic distinct holistic random configurations |
| `_strategy_grid(cls, run_settings)` | Yield complete Cartesian settings for one strategy |
| `_strategy_grid_size(cls, run_settings)` | Count that grid without running it |
| `_run_candidate(...)` | Execute one configured backtest, catching errors into record |
| `_evaluate_engine(engine, run_settings=config)` | Compute return, drawdown, Sharpe, Sortino, operations, then apply config's `SCORE_FUNCTION` |
| `_is_better(record, current_best)` | Compare by score, tie-break final profit |
| `_save_search_results(...)` | Write all CSV/JSON result files and top curves |
| `load_result_equity_curves(results_dir, top_n=5)` | Load saved top curves for plotting |
| `rebuild_equity_curves_from_leaderboard(...)` | Replay saved configurations if curve CSV files are missing |

`SearchResult` fields: `leaderboard`, `best_record`, `best_engine`,
`results_dir`, `run_id`, `subset_summary`, `exhaustive_summary`.

### `analyze.py` / `api_analyzer.md`

`analyze.py` is now the single canonical calculation layer outside `fool/`.
It contains all performance gauges, return/drawdown series, monthly/yearly
reports, operation summaries and the legacy-compatible weighted related-index
comparison from `monthly_performance_comparison_index_related`.
`execute.py` calls `analyze.evaluate_engine` for every candidate, and
`instance.py` uses `analyze.Analyzer` for calculated reports.

`plots.py` owns all visualization/printing: live `SearchProgressPrinter`,
statistics/report printing, DataFrame display and chart generation. `main.py`
and `instance.py` import all printing/plotting from `plots.py`; `analyze.py`
performs no console output or chart rendering. Legacy `Analyzer` print/plot
methods delegate lazily to `plots.py`.

`api_analyzer.md` documents every metric formula, return schema, edge case and
score examples. `evaluate_engine` now also integrates benchmark gauges
`benchmark_return`, `excess_return`, `information_ratio`, `tracking_error`
using `BENCHMARK_INDEX_WEIGHTS`, plus CAGR, Calmar, volatility, win-day rate,
profit factor, exposure, turnover, trading cost and drawdown duration gauges.
Only core ranking fields are eager; optional gauges use lazy `LazyMetrics`
lookups triggered by `calculate_score`, and the complete schema is
materialized once for the final winning report.

| Function (import from `plots`) | Purpose |
|---|---|
| `plot_best_strategy(equity_curve, output_path=None, title=..., show=False)` | Two-panel cumulative-return (%) and drawdown (%) chart |
| `print_strategy_statistics(record, best_payload=None)` | Print return, annualized return, drawdown, volatility, Sharpe, Sortino, Calmar, benchmark/excess, information ratio, win rate, exposure, turnover, operations, runtime and best parameters |
| `plot_result_equity_curves(curves, column="portfolio_value", ...)` | Compare multiple saved curves on one metric |
| `plot_top_results(results_dir, top_n=5, ...)` | Load/replay and plot top saved runs |
| `plot_equity_comparison` | Backwards-compatible alias of `plot_result_equity_curves` |

### `main.py`

`parse_args(argv=None)` and `main(argv=None)`. `main` runs the search with
`SearchProgressPrinter` attached, so it prints the current stage, strategy,
combination/trial (stage 1) or parameter variant (stage 2), run number and
result immediately before/after every backtest. It then prints the top
leaderboards, best statistics, saves the best return plot and returns the
`SearchResult` object.

### `instance.py`

`run_basic_backtest(run_settings=config)` runs one cached backtest with
`BASIC_BACKTEST_STRATEGIES + EXIT_STRATEGIES` and returns the engine.
`main()` prints the original-style analyzer report and returns the equity copy.
It re-exports all strategy classes for backward-compatible imports.

## 9. How to Use

From the project root:

```powershell
# Deterministic single backtest (no parameter search)
.\.venv\Scripts\python.exe -m quant_trading basic

# Full two-stage search, statistics and best return/drawdown plot
.\.venv\Scripts\python.exe -m quant_trading search

# Skip plot creation while searching
.\.venv\Scripts\python.exe -m quant_trading search --no-plot

# All unit and reduced-search integration tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Typical edit workflow:

1. Change universe, dates, cash/fees, strategy lists, or grids in `config.py`.
2. Optionally change signal logic in `strategies.py`; update `products.md`
   whenever the universe changes.
3. Run `instance.py` for a quick deterministic sanity check.
4. Run `main.py`. Note the printed run id or inspect
   `backtest_results/run_index.json`; previous run folders remain intact.
5. Open `best_strategy.json` for exact winning parameters,
   `best_equity_curve.csv` / `best_operations.csv` for trades, and
   `plots/best_strategy_return.png` for the curve.

## 10. Validation Performed

- Original 10 unit tests: pass.
- New tests: product/cache integrity, full holistic random settings, full
  Cartesian grid, reduced end-to-end search + progress + plot, repeated-run
  non-overlap, registry update, configurable score, drawdown/profit gauges,
  full evaluate_engine metrics, weighted related-index comparison, monthly and
  operation reports, and printing/plotting ownership separation (21 tests total).
- Old 12-stock baseline reproduced exactly after core refinements.
- New 78-stock data loads and default evaluation runs without missing-date
  errors.
- Full production search was deliberately not executed because it is long.

