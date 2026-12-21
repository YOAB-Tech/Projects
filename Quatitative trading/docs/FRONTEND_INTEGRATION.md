# Frontend Integration Audit

Date: **2026-12-20**

This document is the implementation map for the local Quant Trading Studio.
The existing Python engine remains authoritative. The frontend adds adapters,
presentation and safe process orchestration; it does not implement a second
backtesting engine.

Pre-extension backup:
`backups/workspace_before_frontend_spec_20261220_181913.zip`.

## 1. Architecture decision

The project uses:

- Python package `quant_trading/` for existing backtesting workflows.
- Python standard-library `ThreadingHTTPServer` as the loopback adapter.
- Vanilla HTML/CSS/JavaScript for the interface.
- Locally vendored TradingView Lightweight Charts for financial charts.
- Fixed background worker modules for quick tests, top-N replays and searches.

React/Vite was not selected because the existing application is a local Python
project already exposing direct functions and JSON/CSV files. A Node build
would add tooling and a second runtime without adding engine capability. The
local browser application can run in a standalone Chromium window through
`python -m quant_trading studio --app`.

## 2. Integration map

```mermaid
flowchart LR
    U[User] --> UI[Studio frontend<br/>studio/static]
    UI -->|loopback JSON API| API[studio.server]

    API --> CAT[studio.catalog<br/>read saved results]
    API --> MKT[studio.market<br/>read SQLite cache]
    API --> ANA[studio.analytics<br/>derive trades and charts]
    API --> CMP[studio.compare<br/>normalize curves]
    API --> PRE[studio.preferences<br/>appearance persistence]
    API --> MET[studio.run_metadata<br/>favorites notes tags]
    API --> JOB[studio.jobs<br/>subprocess monitor]

    CAT --> RES[(backtest_results/)]
    CAT --> QNT[quant_trading search/replay modules]
    MKT --> DB[(data/stocks.db)]
    ANA --> RES
    ANA --> DB
    CMP --> RES

    JOB --> WRK[studio.worker]
    WRK --> EXE[quant_trading.execute]
    WRK --> REP[quant_trading.replay]
    WRK --> CFG[quant_trading/config.py]
    WRK --> CORE[fool core engine]
    EXE --> CORE
    REP --> CORE
    CORE --> DB

    EXE --> RES
    REP --> RES
    WRK --> LOG[studio_jobs logs]
    LOG --> API
    API --> UI
```

All adapters are read-only except:

- `studio.preferences` stores appearance settings.
- `studio.presets` stores reusable configuration presets.
- `studio.run_metadata` stores favorites, tags, notes and archive markers
  without modifying historical run files.
- `studio.worker` writes only new timestamped studio/replay/search results.

## 3. Existing program inventory

| Category | Program | Purpose | Actual entry point | Inputs | Outputs | Integration |
|---|---|---|---|---|---|---|
| Configuration | `quant_trading/config.py` | Universe, engine defaults, strategy groups, search grids and score | Imported by Python modules | User-edited settings | Runtime settings and project/data/results paths | Defaults and strategy metadata exposed by `/api/defaults` and `/api/strategies` |
| Strategy configuration | `quant_trading/custom_replay.py` | Editable replay source, products, engine overrides, score, save/plot flags | Imported by replay | Python settings | Replay `SimpleNamespace` settings | Replay desk creates validated equivalents without editing this file |
| Strategy logic | `quant_trading/strategies.py` | Entry, managed and mandatory-exit strategies | Imported by config and search | Strategy params, stock data, date | Queued orders through `Strategy.order/close` | Strategy library and configuration forms |
| Pattern logic | `quant_trading/kline_patterns.py` | Candle, pivot, breakout and gap pattern detection | Imported by strategies | Daily OHLCV | Signals and pattern measurements | Used by SwingLevelBreakoutStrategy, DownGapBreakoutStrategy and OpeningGapStrategy |
| Core engine | `fool/core/Engine.py` | Coordinates setup, initialization, dates and simulation | Python API | Products, engine configuration, strategies | Portfolio and equity curve | Worker calls `execute._run_candidate` or replay helpers |
| Portfolio | `fool/core/Portfolio.py` | Cash, positions, T+1 lots, costs, fills and accounting | Python API | Orders, fills, prices, dates | Equity curve, operations and transactions | Results visualized by analysis/trades |
| Market data | `fool/core/Stock.py` | SQLite OHLCV cache loading, updates and cached scalar access | Python API | Symbol, database path, dates | OHLCV/indicator DataFrame | Dataset Explorer reads same SQLite cache |
| Position sizing/orders | `fool/strategy/Sizer.py` | Priority ordering, sizing and order execution | Engine API | Strategy orders, cash, holdings, prices | Portfolio fills | No frontend replacement |
| Indicators | `fool/analysis/Indicators.py`, `IndicatorFunctions.py` | Calculate technical indicators once | `Engine.initialize()` | OHLCV | Indicator columns | Market Lab computes only its displayed SMA overlays |
| Basic backtest CLI | `quant_trading/instance.py` | One default cached backtest | `python -m quant_trading basic` | `config.py` | Console report; engine instance from API | Not needed for Studio quick runs; equivalent worker uses smaller explicit settings |
| Full search CLI | `quant_trading/main.py` | Two-stage factor search | `python -m quant_trading search` | `config.py`, ranges | Timestamped result directory and plot | Full Search desk submits equivalent validated settings to existing search |
| Search/optimizer | `quant_trading/execute.py` | Stage-1 subset ranking and Stage-2 exhaustive grids | `run_strategy_search()` | Settings namespace, strategy ranges | Leaderboard, subset/exhaustive summaries, best config, curves | Worker invokes existing function; inspector exposes saved optimization tables |
| Metrics | `quant_trading/analyze.py` | Canonical gauges, returns, drawdown and benchmark comparison | Python API | Engine portfolio/results | Lazy metric mapping | Stored metrics displayed; additional derived metrics explicitly labeled |
| Plot/progress | `quant_trading/plots.py` | Console progress and matplotlib reports | CLI/internal | Search/replay objects | Progress text and PNG charts | Search worker streams text to Activity; frontend uses interactive charts |
| Replay loader/runner | `quant_trading/replay.py` | Load saved configs, rebuild settings, execute and save replay | Python API | Source run, settings, top N | Replay leaderboard, curves, operations | Replay desk calls these functions directly |
| Replay CLI | `quant_trading/test.py` | Saved top-N replay command | `python -m quant_trading replay` | Flags/`custom_replay.py` | Replay output | Equivalent options are submitted through UI |
| Resume | `quant_trading/resume_stage2.py` | Resume Stage 2 from saved subset ranking | `python -m quant_trading resume` | Run ID/top N | Completed search files | CLI available; no one-click resume button because cancellation/interruption state needs explicit operator confirmation |
| Studio launcher | `studio/launcher.py` | Start loopback server and browser/app window | `python -m quant_trading studio` | Host/port/UI flags | Running local server | Desktop-style launch via `--app` |

## 4. Actual configuration parameters

### Engine settings

| Key | Meaning | Current default |
|---|---|---|
| `timespan` | Rolling history period such as `2y` | `"2y"` |
| `start_date`, `end_date` | Explicit date window | `None` |
| `cash` | Initial capital | `100000` |
| `commission` | Fraction of traded notional | `0.0002` |
| `stamp` | Sell-side stamp duty fraction | `0.0` |
| `slippage` | Price impact fraction | `0.0` |
| `mode` | Settlement assumption: `t+1` or `t+0` | `"t+1"` |
| `refresh` | Refresh cache from downloader | `False` |

### Data settings

- Products come from `config.STOCK_DICTIONARY`; indexes come from
  `config.INDEX_DICTIONARY`.
- Each key must have a matching table in `data/stocks.db`.
- Cached timeframe is daily.
- Details are validated against actual SQLite tables before a worker starts.

### Strategy parameters

The following keys actually exist on the strategy classes or their configured
search ranges:

| Strategy | Sizer parameters | Function parameters |
|---|---|---|
| `MACDStrategy` | `buy_parameter`, `sell_parameter` | `macd`, `macdbefore` |
| `OutsideBarReversalStrategy` | `buy_parameter`, `sell_parameter` | none |
| `VolumeSurgeMomentumStrategy` | `buy_parameter` | `pct_change`, `volume_proportion` |
| `LoserToWinnerRebalanceStrategy` | `adjust_lossing` | `run_profit`, `loss_limit` |
| `MonthlyDipBuyStrategy` | `buy` | `buy_low` |
| `MovingAverageCrossoverStrategy` | `buy_parameter`, `sell_parameter` | none |
| `TwoBarContinuationStrategy` | `buy_parameter`, `sell_parameter` | none |
| `SwingLevelBreakoutStrategy` | `buy`, `sell` | `breakout_gauge`, `effective_span`, `pivot_width` |
| `DownGapBreakoutStrategy` | `buy`, `sell` | `gauge`, `effective_span` |
| `OpeningGapStrategy` | `buy`, `sell` | `gauge` |
| `StopLossStrategy` | `selllimit` | `selllimit`, `stop_price` |
| `TakeProfitStrategy` | `selllimit` | `run_profit` |

Quick Backtest accepts only active strategy names and existing parameter keys.
The worker rejects unknown keys.

### Search controls exposed in UI

| Parameter | Purpose |
|---|---|
| Random trials per subset | Stage-1 holistic samples; `0` uses defaults once |
| Top subsets | Number of Stage-1 subsets promoted to exhaustive tuning |
| Saved equity curves | Number of top curves retained |
| Random seed | Deterministic Stage-1 sampling |
| Stage-1 defaults | Use class defaults once per subset |
| Score preset | `config.py` formula or documented server-side metric preset |

## 5. Saved result formats

### Full search

```text
backtest_results/runs/<run_id>/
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

### Custom top-N replay

```text
backtest_results/custom_replays/runs/<run_id>/
  replay_config.json
  replayed_leaderboard.csv
  equity_curves/
  operations/
  optional comparison PNG
```

### Studio quick run

```text
backtest_results/studio_runs/runs/<run_id>/
  result.json
  run_config.json
  equity_curve.csv
  operations.csv
```

### Studio job

```text
backtest_results/studio_jobs/<job_id>/
  job.json
  request.json
  output.log
```

Studio-owned preferences, presets and notes are stored separately and never
overwrite historical result files.

## 6. Integration capabilities

### Operational

- Start quick backtests through the existing `execute._run_candidate` and
  engine.
- Start replays through existing `replay.replay_top_configurations`.
- Start full searches through `execute.run_strategy_search`.
- Retry failed workers from their stored request JSON.
- Stream worker stdout/stderr into a persistent log.
- Prevent overlapping studio execution jobs and overlapping registered full
  searches.

### Inspection and research

- Discover search, replay, quick and legacy runs automatically.
- Search, filter, sort, favorite, tag, annotate and studio-archive runs.
- Inspect saved metrics, configurations, equity, drawdown, operations,
  leaderboards, subsets and exhaustive summaries.
- Derive average-cost closed trades using saved fills and run cost settings.
- Compare normalized run curves and saved configurations.
- Inspect SQLite coverage and quality.
- Export a run report JSON, derived trades CSV and comparison CSV.
- Play back saved daily portfolio snapshots without exposing future dates.

## 7. Known limitations

These limitations come from the existing saved data and are intentionally
shown rather than fabricated:

- Stored operations contain timestamp, symbol, side, price and quantity, but
  no exit reason, commission column or intraday position snapshot.
- The engine stores daily portfolio equity, not bar-by-bar historical signals.
  The replay screen therefore replays **saved daily portfolio state**; it does
  not claim deterministic intraday re-execution.
- Benchmark curves in derived analytics are reconstructed from cached index
  closes and saved benchmark weights. They are clearly labeled as derived.
- The engine currently trades the configured long-only product universe.
  No long/short filter is shown because no short trades exist.
- Excel, Parquet and PDF generation are not existing output capabilities.
  Working JSON and CSV exports are provided; unavailable formats are not
  faked.
- CPU-bound pure-Python candidates do not benefit from threads. The studio
  runs one isolated candidate job at a time to avoid RAM pressure and registry
  conflicts.
- Cancelling a search process can leave its immutable directory and registry
  status in an interrupted state. The studio therefore does not expose an
  unsafe one-click kill; restarting Stage 2 remains an explicit CLI action.
- Historical results are never deleted by the frontend. Archive is a
  reversible studio metadata flag.

## 8. Delivered workspace map

| Workspace | Primary integration |
|---|---|
| Overview | Registry summary, market pulse, recent runs and launch actions |
| Market Lab | `data/stocks.db`, candlesticks, benchmarks, watchlist and industries |
| Backtests | Result inspector, trade inspector, analytics, playback, optimization, quick test, replay and full search |
| Compare | Normalized saved equity and side-by-side metrics/configuration |
| Strategies | Actual class defaults, ranges, phase, priority and provenance |
| Datasets | SQLite coverage and quality audit |
| Activity | Detached worker state, logs and retry |
| Settings | Persistent appearance, chart/workspace defaults, saved layouts and runtime paths |

## 9. Launch

```powershell
.\.venv\Scripts\python.exe -m quant_trading studio --app
```

Or open in the default browser:

```powershell
.\.venv\Scripts\python.exe -m quant_trading studio
```

Local URL: `http://127.0.0.1:8765`
