# Quant Trading Studio

Quant Trading Studio is a local, dark research-terminal interface for the
existing backtest project. It inspects saved results, studies the cached
market, re-tests saved configurations, runs custom backtests and launches new
two-stage strategy searches.

The studio is additive:

- `studio/` contains the launcher, viewer, API, job manager and workers.
- `python -m quant_trading studio` is the studio entry point.
- New runs use separate timestamped directories.
- Existing results, scoring code and strategy/portfolio behaviour are not
  overwritten. A conservative hot-path refinement indexes T+1 lots per stock;
  its verification is documented in `CORE_REVIEW.md`.

## Setup

No Visual Studio, C#, Node.js, PyQt or extra Python package is required. The
interface uses Python's standard HTTP server and the project's existing
`.venv`. TradingView Lightweight Charts is vendored locally, so the interface
does not load a CDN at runtime.

From the project root:

```powershell
.\.venv\Scripts\python.exe -m quant_trading studio
```

The default address is:

```text
http://127.0.0.1:8765
```

Useful launcher options:

```powershell
.\.venv\Scripts\python.exe -m quant_trading studio --port 8770
.\.venv\Scripts\python.exe -m quant_trading studio --no-browser
.\.venv\Scripts\python.exe -m quant_trading studio --verbose
.\.venv\Scripts\python.exe -m quant_trading studio --app
```

`--app` opens a standalone Chromium app window when Chrome or Edge is
installed. It uses the same local server and needs no Electron or Node
runtime. The included web manifest also lets a Chromium browser present the
interface as an installable app.

Only loopback addresses are accepted. Press `Ctrl+C` in the launcher terminal
to stop the web interface. Backtest workers run as separate Python processes,
so they continue when the web server is stopped.

If `config.py` is edited, restart the studio to load the new defaults into the
new-backtest forms. Saved results remain available without a restart.

## What the interface does

### Overview / command center

The landing workspace summarizes the local research stack:

- saved-run count, configured universe, market-cache date and active jobs;
- a four-step research workflow;
- direct module cards for Market Lab, Backtests, Compare and Strategy
  Reference;
- recent completed runs;
- cached market breadth and strongest/weakest industries;
- launch buttons for quick tests, replays and full searches.

Press `Ctrl+K` anywhere to open the command palette. It searches workspaces,
actions, saved runs and configured market symbols.

### Market lab

Market Lab reads `data/stocks.db` without fetching external prices:

- Shanghai and Shenzhen benchmark summary cards;
- candlestick charts with locally calculated SMA 20 and SMA 50 overlays;
- 1M, 3M, 6M, 1Y, 2Y and all-history ranges;
- a searchable and sortable 78-stock watchlist with daily, 20-day, 60-day,
  volume-ratio and sparkline context;
- an equal-weight 20-day industry heatmap;
- industry breadth, 1D/20D/60D averages and each industry's strongest member.

The snapshot date is always displayed. This workspace is a historical
research view over the cache, not a real-time quote service.

### Compare saved runs

Select two to six completed runs to:

- overlay their best equity curves normalized to 100 at each curve's first
  row;
- inspect selection score, return, annualized return, drawdown, Sharpe,
  Sortino, win-day rate, profit and execution count side by side.

Normalization makes account capital comparable, but starting dates can
differ. Read the chart and absolute evidence together.

### Strategy library

The strategy reference lists all configured entry factors and mandatory exits
with:

- class name, phase, juncture and order priority;
- the strategy docstring;
- class-level sizer and function defaults;
- the search ranges exposed in `config.py`.

An entry strategy can be sent directly into the Quick Backtest form.

### Run inspector

The Saved Runs sidebar appears in the Backtest workspace. It lists:

- full strategy searches from `backtest_results/runs/`,
- top-N customized replays from `backtest_results/custom_replays/`,
- quick backtests from `backtest_results/studio_runs/`,
- the older root-level result as `legacy`.

Select a run to inspect:

- selection score, return, final equity, max drawdown, Sharpe, win-day rate
  and execution count,
- portfolio-value and drawdown charts,
- the saved transaction blotter,
- the candidate leaderboard,
- the best candidate configuration and the immutable run snapshot,
- the saved file manifest and execution settings.

Historical results are read-only in the interface. The inspector never writes
to an existing run.

### Personalization

The Settings workspace persists validated choices in
`backtest_results/studio_preferences.json`:

- Ember (warm black/orange), Midnight (black/cyan) or Graphite theme;
- Standard, Large (124%, default) or Extra-large (140%) type scale;
- comfortable or compact layout density;
- international gain/loss colours or China A-share red-up/green-down colours;
- starting workspace;
- chart grid, contextual instructions and reduced-motion switches.

Theme changes preview immediately. Cancel restores the previous appearance;
Save persists the choices.

### Quick backtest

The quick desk runs one configuration:

1. choose any subset of the configured stocks;
2. select entry strategies;
3. both mandatory exit strategies are automatically attached;
4. adjust capital, commission, stamp duty, slippage, mode, dates or timespan;
5. keep the `config.py` score or choose a safe metric preset;
6. optionally enter parameter overrides as JSON.

The optional parameter object uses strategy class names and must contain
existing keys, for example:

```json
{
  "MACDStrategy": {
    "sizerparameter": {
      "buy_parameter": 0.3
    }
  }
}
```

Arbitrary Python is not evaluated. The worker validates products, strategy
names, engine keys and parameter keys.

Output:

```text
backtest_results/studio_runs/
  run_index.json
  runs/<timestamp>/
    result.json
    run_config.json
    equity_curve.csv
    operations.csv
```

### Top-N replay

The replay desk loads high-scoring configurations from a completed search and
re-runs them against a new product subset, dates, capital/cost model or score.
The original search is not changed.

Replay output continues to use the existing replay format below
`backtest_results/custom_replays/`. The studio disables the comparison PNG to
avoid adding plotting overhead to routine replays; all curves and operations
are still saved.

### Full strategy search

The search desk launches the existing two-stage search with the selected
products, entry strategies, mandatory exits, scoring preset and search
controls:

- Stage 1 subset ranking,
- Stage 2 exhaustive per-strategy tuning,
- top-subset count,
- random trials per subset,
- random seed,
- saved equity curve count,
- optional default-configuration mode.

The Start button remains disabled until the confirmation checkbox is selected.
The server also requires `confirmed: true`, so an accidental request cannot
start the long workflow.

Only one studio execution job can run at a time. A full search is also blocked
when an existing registered search still has the `running` status. A new
search writes to a new `backtest_results/runs/<timestamp>/` directory.

## Analysis, datasets and customization

The analysis workspace also exposes:

- a trade-level inspector derived from saved average-cost executions;
- benchmark growth-of-100 comparison;
- rolling 20/60-day returns, exposure, monthly heatmap, yearly returns and
  return/P&L distributions;
- daily-snapshot historical playback with play, pause, step and speed controls;
- Stage-1 subset and Stage-2 exhaustive optimization tables;
- JSON run-report and CSV trade/comparison exports;
- separate favorites, tags, notes and reversible studio archive metadata.

The Dataset Explorer audits `data/stocks.db` for row counts, date coverage,
missing sessions, missing OHLCV, duplicate dates and invalid prices. It reads
the same cache as the engine and never edits it.

Quick Backtest includes Basic, Advanced and Expert visibility modes, a live
configuration preflight, named persistent presets and preset JSON
import/export. The settings workspace now includes chart/table/number font
sizes, custom colors, chart background, line width, panel spacing, resizable
sidebar width, date/number/timezone formats, chart defaults, browser-saved
named layouts and read-only runtime paths.

See [`FRONTEND_INTEGRATION.md`](FRONTEND_INTEGRATION.md) for the categorized
program inventory, Mermaid integration map, actual supported parameters,
result schemas and known capabilities that cannot be derived from existing
saved files.

The integrated **Research Lab** adds robustness warnings, monthly/quarterly/
yearly/custom subperiods, advanced trade and MAE/MFE analytics, risk and
market-regime analysis, cost-sensitivity replay launches, experiment
collections, lineage, Markdown notebook and reproducibility/dataset
fingerprint manifests. See [`RESEARCH_LAB_BRANCH.md`](RESEARCH_LAB_BRANCH.md).

The default visual direction is now **Modern** with a cool graphite surface,
teal accent, 136% reading scale, larger hierarchy and progressive disclosure.
Ember, Midnight and Graphite remain selectable. Older preference files are
migrated once to `style_version: 1` without discarding other custom settings.

## Activity console

Quick tests, replays and searches run in detached worker processes. The
Activity drawer shows:

- queued/running/completed/failed state,
- elapsed time,
- the latest preparation, stage or candidate line,
- the live log tail,
- the resulting run ID.

Job metadata and full output are stored below:

```text
backtest_results/studio_jobs/<job_id>/
  job.json
  request.json
  output.log
```

The browser closes or refreshes safely because work is not performed inside
an HTTP request or in the browser.

## Project file categories

| Category | Files / directories |
|---|---|
| Trading engine | `fool/` |
| Configuration and orchestration | `config.py`, `execute.py`, `main.py`, `instance.py` |
| Strategy and pattern logic | `strategies.py`, `kline_patterns.py` |
| Analysis | `analyze.py`, `plots.py` |
| Replay and resume tools | `test.py`, `custom_replay.py`, `replay.py`, `resume_stage2.py` |
| Market data and saved output | `data/stocks.db`, `backtest_results/`, `backups/` |
| Studio UI and workers | `studio/` |
| Trading application | `quant_trading/` |
| Documentation and tests | `docs/`, `tests/` |

The categorization describes responsibilities only; no source file was moved.

## Local API

All endpoints are served on `127.0.0.1` and return JSON except static files.

```text
GET  /api/health
GET  /api/runs
GET  /api/runs/<source>/<run_id>
GET  /api/runs/<source>/<run_id>/equity?candidate=<run-or-rank>
GET  /api/runs/<source>/<run_id>/operations?candidate=<run-or-rank>
GET  /api/runs/<source>/<run_id>/analytics?candidate=<run-or-rank>
GET  /api/products
GET  /api/strategies
GET  /api/defaults
GET  /api/preferences
GET  /api/market/overview
GET  /api/market/series?key=<stock-key>&range=6m
GET  /api/datasets
GET  /api/presets

POST /api/preferences
POST /api/compare
POST /api/presets
POST /api/presets/delete
POST /api/run-meta
POST /api/jobs/<job_id>/retry

POST /api/jobs/quick
POST /api/jobs/replay
POST /api/jobs/search

GET  /api/jobs
GET  /api/jobs/<job_id>
GET  /api/jobs/<job_id>/log
```

`<source>` is `search`, `replay`, `studio` or `legacy`. POST requests require
`Content-Type: application/json`. Cross-origin browser requests and arbitrary
shell commands are not accepted.

## Scoring presets

The `config.py` scoring function is always the default. The form presets are
implemented server-side and do not modify `config.py`:

| Preset | Ranking expression |
|---|---|
| Total return | `total_return` |
| Sharpe | `sharpe` |
| Sortino | `sortino` |
| Calmar | `calmar` |
| Return / drawdown | `total_return - 0.5 * abs(max_drawdown)` |
| Profit / drawdown | `final_profit / initial_cash - 3 * abs(max_drawdown)` |

The complete metric schema remains documented in
[`api_analyzer.md`](api_analyzer.md).

## Troubleshooting

- **“Job already running”**: wait for the active studio job in Activity.
- **Search button stays disabled**: select the confirmation checkbox; a
  registered external search may also still be marked `running`.
- **A run says Interrupted**: its registry entry was `running`, but its
  timestamped directory no longer existed.
- **A newer `config.py` value is not in the form**: restart the studio.
- **Port already in use**: pass another port, for example `--port 8770`.
- **No browser opened**: use `--no-browser`, then open the printed local URL
  manually.

An optional native desktop client could be built later with PyQt6, but that
would require an extra package and is not needed for the current interface.
