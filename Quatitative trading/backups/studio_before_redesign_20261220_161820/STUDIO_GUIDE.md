# Quant Trading Studio

Quant Trading Studio is a local, dark trading-terminal interface for the
existing backtest project. It inspects saved results, re-tests saved
configurations, runs one custom backtest, and launches a new two-stage strategy
search.

The studio is additive:

- `studio/` contains the viewer, API, job manager and workers.
- `launch_studio.py` is the only new root-level entry point.
- The engine, strategies, scoring code, existing configuration and historical
  results are not edited, moved or overwritten.
- New runs use separate timestamped directories.

## Setup

No Visual Studio, C#, Node.js, PyQt or extra Python package is required. The
interface uses Python's standard HTTP server and the project's existing
`.venv`. TradingView Lightweight Charts is vendored locally, so the interface
does not load a CDN at runtime.

From the project root:

```powershell
.\.venv\Scripts\python.exe launch_studio.py
```

The default address is:

```text
http://127.0.0.1:8765
```

Useful launcher options:

```powershell
.\.venv\Scripts\python.exe launch_studio.py --port 8770
.\.venv\Scripts\python.exe launch_studio.py --no-browser
.\.venv\Scripts\python.exe launch_studio.py --verbose
```

Only loopback addresses are accepted. Press `Ctrl+C` in the launcher terminal
to stop the web interface. Backtest workers run as separate Python processes,
so they continue when the web server is stopped.

If `config.py` is edited, restart the studio to load the new defaults into the
new-backtest forms. Saved results remain available without a restart.

## What the interface does

### Run inspector

The left archive lists:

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
  "macdstrategy": {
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
| Market data and saved output | `stocks.db`, `backtest_results/`, `backups/` |
| Studio UI and workers | `studio/`, `launch_studio.py` |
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
GET  /api/products
GET  /api/strategies
GET  /api/defaults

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
