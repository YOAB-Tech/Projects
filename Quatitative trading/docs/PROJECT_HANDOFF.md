# Project Handoff and Account Migration Guide

This document is the complete starting point for an engineer or AI account
receiving this project. Read it before running commands, changing strategy
logic, moving data, or creating a new forward-testing account.

Related documents:

- [`README.md`](README.md) — project overview and quick commands
- [`FORWARD_READING_GUIDE.md`](FORWARD_READING_GUIDE.md) — source-code reading order
- [`FORWARD_TESTING.md`](FORWARD_TESTING.md) — forward-testing behavior and limitations
- [`STRATEGY_NAMING.md`](STRATEGY_NAMING.md) — canonical strategy IDs and aliases
- [`FRONTEND_INTEGRATION.md`](FRONTEND_INTEGRATION.md) — Studio API/UI integration
- [`WORKSTATION_V3_AUDIT.md`](WORKSTATION_V3_AUDIT.md) — workstation architecture audit

## 1. Executive summary

This is a local, Python-based quantitative trading research system for daily
A-share OHLCV data. It contains four main products:

1. **Batch backtesting and strategy search** over cached daily history.
2. **Custom replay** of saved top configurations.
3. **Quant Trading Studio**, a loopback-only local web application.
4. **Persistent daily forward testing / paper trading**, which processes new
   completed sessions day by day and maintains simulated accounts.

The project is **simulation and research only**:

- no broker connection;
- no real-money order endpoint;
- no exchange execution;
- no live account credentials;
- no automatic real trading.

The existing `Portfolio`, `Sizer`, strategies and indicators remain
authoritative. Forward testing wraps them with persistence, chronology,
market-data isolation, reports and recovery.

## 2. Current technology baseline

| Item | Current value |
|---|---|
| Language | Python `>=3.15` |
| Package manager metadata | `pyproject.toml` / `uv.lock` |
| UI server | Python standard-library HTTP server |
| Storage | SQLite + JSON/CSV result files |
| Charting | Vendored Lightweight Charts; no CDN runtime dependency |
| Tests | Python `unittest`; optional Playwright audits |
| Platform used for development | Windows / PowerShell |

Runtime dependencies include:

```text
curl-cffi
matplotlib
numpy
pandas
yfinance
```

Development tools include:

```text
pyrefly
pyright
```

## 3. Immediate rules for the receiving account

Follow these rules before making changes:

1. **Do not assume Git contains every needed asset.** `data/` and `backups/`
   are ignored.
2. **Do not delete or regenerate `data/stocks.db` casually.** It is the
   canonical historical market cache and contains the configured products and
   benchmark tables.
3. **Do not commit `data/forward_trading.db`.** It is local simulated-account
   state and should normally stay ignored.
4. **Do not implement broker or real-money execution.** This product is
   deliberately a simulator.
5. **Do not change existing forward accounts silently.** Strategy and core
   source fingerprints are persisted. Create a new version or clone
   configuration instead.
6. **Do not mix historical backtest equity with genuine forward equity.**
   Comparisons must remain separate.
7. **Do not hide or rewrite data corrections.** Forward account bars are
   immutable; provider revisions are recorded separately.
8. **Run `git status` before migrating.** The handoff archive and working tree
   may contain changes made after this guide was written.

## 4. Recommended first reading order

For a new account, use this order:

1. This handoff document.
2. `README.md`.
3. `FORWARD_READING_GUIDE.md`.
4. `STRATEGY_NAMING.md`.
5. `quant_trading/forward/service.py`, following the reading guide.
6. `quant_trading/forward/execution.py`.
7. `quant_trading/forward/store.py` schema and `commit_session()`.
8. `tests/test_forward_testing.py`.
9. `FORWARD_TESTING.md` for the full operational contract.

Do not start by reading `store.py` from top to bottom. It is mostly SQLite
plumbing. Read the request path first.

## 5. Repository layout

```text
Quatitative trading/
├── fool/                         Existing batch-backtest engine
│   ├── core/
│   │   ├── Engine.py
│   │   ├── Portfolio.py
│   │   └── Stock.py
│   ├── strategy/
│   │   ├── Strategy.py
│   │   └── Sizer.py
│   ├── analysis/
│   │   ├── Indicators.py
│   │   ├── IndicatorFunctions.py
│   │   └── Analyzer.py
│   └── utils/Helper.py
├── quant_trading/                Main trading application
│   ├── __main__.py               `python -m quant_trading ...`
│   ├── config.py                 Universe, costs, strategy groups and grids
│   ├── strategies.py             Canonical strategy implementations
│   ├── kline_patterns.py         Candle/pivot/gap pattern functions
│   ├── execute.py                Two-stage search and result persistence
│   ├── analyze.py                Canonical metrics
│   ├── replay.py                 Saved-configuration replay
│   ├── resume_stage2.py          Interrupted search resume
│   ├── instance.py               Basic single backtest
│   └── forward/                  Persistent forward testing
├── studio/                       Local API, UI, jobs and analytics
├── tests/                        Backend and browser-audit tests
├── docs/                         Architecture and operating guides
├── data/                         Local SQLite databases; ignored by Git
├── backtest_results/             Saved runs, replays and Studio jobs
├── backups/                      Local recovery archives; ignored by Git
├── research/                     Research snapshots and visualizations
├── logs/                         Local logs
├── pyproject.toml
└── uv.lock
```

## 6. Environment setup on the receiving account

### Option A: receive the project as a full folder copy

This is the safest option if simulated accounts, saved runs, local databases
and backups all need to move.

Recommended copy method:

```powershell
robocopy `
  "C:\Users\YOABC\Desktop\CS\Projects\Quatitative trading" `
  "D:\Projects\Quatitative trading" `
  /E /COPY:DAT /DCOPY:DAT `
  /XD .venv __pycache__ .ruff_cache .idea .vscode
```

Adjust source and destination paths. `.git`, `data`, `backups`,
`backtest_results`, `research` and `logs` remain included in this mode.

### Option B: receive the project through Git

A Git clone contains source code and tracked documentation/results, but it
does **not** include ignored paths such as:

```text
data/
backups/
.venv/
```

After cloning, transfer at least:

```text
data/stocks.db
```

Transfer these only if they are required:

```text
data/forward_trading.db       persistent paper accounts
backups/                      recovery archives
```

Never commit the local database if it contains private account history or
information that should not be shared.

### Create the Python environment

From the project root:

```powershell
python --version
```

It must report Python 3.15 or newer.

Create and install the environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .
```

If `uv` is available:

```powershell
uv sync
```

The historical `.venv` folder should normally not be copied between accounts
because executable paths and local packages may be tied to the original
machine.

## 7. Git and ignored-file considerations

The project `.gitignore` currently ignores:

```gitignore
__pycache__/
*.py[cod]
.venv/
.ruff_cache/
.idea/
.vscode/
data/
backups/
```

Therefore:

- `git add .` does not add `data/stocks.db`.
- `git add .` does not add `data/forward_trading.db`.
- `git add .` does not add recovery archives under `backups/`.
- Those files must be moved separately or intentionally force-added when
  appropriate.

Before handoff or commit:

```powershell
git status --short --ignored
git diff --check
```

Review staged files before committing:

```powershell
git diff --cached --name-status
```

Create a portable Git bundle if the new account cannot clone directly from the
original Git host:

```powershell
git bundle create ..\quatitative-trading.bundle --all
```

The receiving account can clone it:

```powershell
git clone .\quatitative-trading.bundle "Quatitative trading"
```

Then copy the ignored data files separately.

## 8. Absolute-path portability warning

Most Python code resolves paths relative to `Path(__file__)`, so source code
itself is portable.

However, saved metadata can contain the original absolute project root:

```text
C:\Users\YOABC\Desktop\CS\Projects\Quatitative trading
```

This is commonly found in:

- `backtest_results/run_index.json`
- `backtest_results/studio_runs/run_index.json`
- `backtest_results/custom_replays/run_index.json`
- `backtest_results/studio_jobs/*/request.json`
- `backtest_results/custom_replays/*/replay_config.json`
- historical logs

These paths are audit metadata. They do not affect newly created runs, but
Studio may fail to locate old results if registry directories still point to
the old account.

On the receiving account, audit first:

```powershell
rg -n "YOABC|Desktop\\CS\\Projects" backtest_results docs studio quant_trading
```

If old saved results must remain navigable, update only path fields in result
registries/configs to the new project root. Preserve every numeric result and
historical strategy record. Make a backup before rewriting metadata.

Do not rewrite source code paths blindly. Package imports should continue to
be relative/package-based.

## 9. Market data and database responsibilities

### `data/stocks.db`

This is the shared canonical OHLCV cache used by:

- the batch `Engine`;
- strategy search and replay;
- Studio Market Lab and Dataset Explorer;
- forward-testing market ingestion/synchronization.

Each configured product or index has its own table named by the product key,
for example:

```text
工业富联
巨化股份
szzs
szcz
```

Expected columns:

```text
Date, Open, High, Low, Close, Volume
```

Current configuration defines 78 A-share products plus two benchmark indexes.
The live coverage depends on the transferred file; inspect it rather than
assuming a date:

```powershell
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('data/stocks.db'); print(c.execute('select min(Date), max(Date), count(*) from 工业富联').fetchone())"
```

Known real-cache issue at handoff: the `szzs` table contains a row dated
`2026-12-11` with missing OHLC values and non-zero volume. Forward testing
treats this as a benchmark warning and does not use the invalid benchmark price
row for valuation. Tradable product bars remain strict.

### `data/forward_trading.db`

Created on first forward-testing use. It contains:

- independent simulated accounts;
- immutable per-account market bars;
- session checkpoints;
- signals, orders, order events and executions;
- portfolio/position snapshots;
- reports;
- ingestion state;
- correction records.

This database is runtime state, not source code. Decide explicitly whether it
should migrate with the project:

- migrate it if the new account must continue existing paper accounts;
- do not migrate it if the new owner should start clean.

## 10. Existing batch-backtesting architecture

### Core execution path

```text
config.ALL_STRATEGIES
        ↓
Helper.build_strategy()
        ↓
Engine.setup()
        ↓
Stock loads data/stocks.db
        ↓
Indicators calculate columns
        ↓
Engine.run()
        ↓
Sizer invokes Strategy.applystrategy()
        ↓
Strategy emits order through Sizer
        ↓
Portfolio.buy()/sell()
        ↓
equity curve + operations
        ↓
analyze / plots / saved results
```

### Important files

| File | Responsibility |
|---|---|
| `fool/core/Engine.py` | Coordinates initialization and the daily simulation loop. |
| `fool/core/Stock.py` | Loads OHLCV, indicator access, stock attributes and cached rows. |
| `fool/core/Portfolio.py` | Cash, positions, average cost, T+1 lots, fees, realized/unrealized P&L and operations. |
| `fool/strategy/Strategy.py` | Base strategy API and attribution metadata. |
| `fool/strategy/Sizer.py` | Converts strategy requests to direct/weighted quantities and fills orders. |
| `fool/analysis/Indicators.py` | Prepares indicator columns over stock history. |
| `quant_trading/execute.py` | Search stages, evaluation, result persistence and registries. |
| `quant_trading/config.py` | The main user-editable configuration. |

### Search behavior

The full search uses two stages:

1. Stage 1 tests strategy subsets with holistic random parameter trials.
2. Stage 2 keeps leading subsets, exhaustively tunes each strategy on its
   configured Cartesian grid and combines the winners.

`SEARCH_RANGES` controls tuning breadth. `calculate_score()` controls ranking.
Do not treat a full-history optimized score as genuine out-of-sample evidence.

## 11. Strategy system

Canonical names are listed in `STRATEGY_NAMING.md`.

The current canonical classes are:

```text
MACDStrategy
MovingAverageCrossoverStrategy
VolumeSurgeMomentumStrategy
OutsideBarReversalStrategy
TwoBarContinuationStrategy
LoserToWinnerRebalanceStrategy
MonthlyDipBuyStrategy
SwingLevelBreakoutStrategy
OpeningGapStrategy
DownGapBreakoutStrategy
StopLossStrategy
TakeProfitStrategy
```

### Alias policy

`quant_trading/strategies.py` intentionally keeps:

```text
LEGACY_STRATEGY_ALIASES
LEGACY_PARAMETER_ALIASES
```

These allow old external scripts and pre-migration configuration input to
resolve to canonical names. They are input-only compatibility. New records
must serialize canonical IDs.

The saved files under `backtest_results` were migrated to canonical names.
Do not reintroduce old IDs into new results.

### Modifying a strategy

Before changing formula logic:

1. Add or update a focused unit test.
2. Verify the strategy grid count if its parameters changed.
3. Understand that changing class source changes its forward-test
   fingerprint.
4. Existing forward accounts will fail safely rather than adopt the change.
5. Create a new account/version for new logic; do not mutate historical
   accounts.

## 12. Persistent forward-testing architecture

### Account lifecycle

```text
create → created
start  → active
pause  → paused
resume → active
stop   → stopped
archive → archived (read-only; already inactive)
```

Pause/stop retains positions and history. No lifecycle action automatically
liquidates the portfolio.

### Product behavior

The engine processes one completed market session at a time:

```text
market refresh (optional)
→ account data synchronization
→ choose earliest unprocessed completed session
→ claim session
→ validate visible data
→ rebuild Portfolio from prior executions
→ verify checkpoint
→ run existing strategies
→ capture signals
→ risk-check orders
→ execute through original Sizer/Portfolio
→ mark to close
→ create snapshot/positions/report
→ one atomic SQLite commit
```

Key safety properties:

- No future bar is passed to a strategy for the current session.
- Signals, orders and fills are separate records.
- Completed sessions are idempotent.
- Missing data creates `waiting_data`, not fabricated prices.
- Failed sessions do not partially update the account.
- Interrupted catch-up resumes in chronological order.
- Strategy state is persisted separately per account.
- Commission, stamp duty, slippage and T+1 come from the existing portfolio.

### Daily data request behavior

The system is pull-based:

| Command | Network request |
|---|---|
| `forward-test create` | None; snapshots local canonical data |
| `forward-test run` | None by default |
| `forward-test run --refresh-provider yfinance` | One refresh pass |
| `forward-test run-due --provider yfinance` | One cycle |
| `forward-test watch --provider yfinance` | Repeats every interval |
| Read/report/export commands | None |

`yfinance` is not a tick stream. It requests daily history. During market
hours Yahoo may return an incomplete current-day candle.

Known forward-testing operational limitation at handoff: the current provider
does not have a separate “provisional intraday candle” state. If a partial
current-day bar is fetched and pinned before close, a later final close will
not replace that immutable pinned bar. Therefore, until that behavior is
improved:

- prefer one refresh after market close;
- do not use five-minute Yahoo polling during trading hours;
- use `--provider cached` for manual replay over validated local data.

### Forward source map

| File | Responsibility |
|---|---|
| `quant_trading/forward/cli.py` | Commands and service dispatch. |
| `quant_trading/forward/service.py` | Main orchestration and lifecycle. |
| `quant_trading/forward/execution.py` | Existing engine/portfolio adapter, risk and fills. |
| `quant_trading/forward/store.py` | Schema, transactions, queries and cloning. |
| `quant_trading/forward/market.py` | Validation, calendars, providers and freshness. |
| `quant_trading/forward/analytics.py` | Daily report, benchmark, metrics and export. |
| `quant_trading/forward/comparison.py` | Reference backtest/saved-run comparison. |
| `quant_trading/forward/scheduler.py` | Foreground polling loop. |
| `studio/forward_api.py` | Thin HTTP adapter. |
| `tests/test_forward_testing.py` | Financial correctness and recovery tests. |

### Forward-testing CLI

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test --help
.\.venv\Scripts\python.exe -m quant_trading forward-test strategies
.\.venv\Scripts\python.exe -m quant_trading forward-test list
.\.venv\Scripts\python.exe -m quant_trading forward-test inspect <id>
.\.venv\Scripts\python.exe -m quant_trading forward-test run <id>
.\.venv\Scripts\python.exe -m quant_trading forward-test run <id> --next
.\.venv\Scripts\python.exe -m quant_trading forward-test report <id> --format markdown
.\.venv\Scripts\python.exe -m quant_trading forward-test export <id>
```

### Forward-testing Studio API

The existing local server exposes:

```text
GET  /api/forward-tests
POST /api/forward-tests
GET  /api/forward-tests/<id>
GET  /api/forward-tests/<id>/positions|orders|executions|signals|sessions
GET  /api/forward-tests/<id>/trades|report|analytics|export|corrections
POST /api/forward-tests/<id>/start|pause|resume|stop|archive|run|clone
POST /api/forward-tests/ingest
POST /api/forward-tests/run-due
```

The API is loopback-only and uses the same service as the CLI.

## 13. Quant Trading Studio

Start locally:

```powershell
.\.venv\Scripts\python.exe -m quant_trading studio
```

Default address:

```text
http://127.0.0.1:8765
```

Useful flags:

```powershell
python -m quant_trading studio --app
python -m quant_trading studio --no-browser
python -m quant_trading studio --port 8770
python -m quant_trading studio --verbose
```

Studio features:

- saved-run explorer and result comparison;
- Market Lab over `data/stocks.db`;
- Dataset Explorer;
- Strategy Library;
- Quick Backtest;
- Top-N replay;
- full two-stage search;
- Research Lab and export;
- persistent jobs/activity console;
- forward-testing JSON endpoints;
- appearance and workspace preferences.

Workers are detached Python subprocesses. Stopping the HTTP server does not
stop an already-running backtest worker.

## 14. Saved results and archives

`backtest_results/` is the historical evidence store:

```text
backtest_results/
  runs/<timestamp>/
  custom_replays/runs/<timestamp>/
  studio_runs/runs/<timestamp>/
  studio_jobs/<job_id>/
  run_index.json
```

Result directories are timestamped and must not be overwritten.

The forward strategy-name migration changed 19 JSON, 15 CSV and 2 log files
inside `backtest_results`. Numeric metrics and non-strategy fields were checked
against this recovery archive:

```text
backups/backtest_results_before_strategy_name_migration_20261221_220324.zip
```

The archive is ignored by Git but should be retained in the full-folder
migration if old-name recovery is needed.

## 15. Verification checklist

Run from the receiving project root.

### 15.1 Python and compilation

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m compileall -q fool quant_trading studio tests
```

### 15.2 Complete backend suite

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Expected at handoff: **77 passing tests**.

### 15.3 Strategy catalog

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test strategies
```

Expected strategy IDs are the twelve canonical classes in
`STRATEGY_NAMING.md`.

### 15.4 Basic cached backtest

```powershell
.\.venv\Scripts\python.exe -m quant_trading basic
```

This uses local data because default `refresh` is false.

### 15.5 Forward-testing smoke test using a temporary database

Do not use the production forward DB for a smoke test:

```powershell
$db = Join-Path $env:TEMP "forward_handoff_smoke.db"
Remove-Item $db -ErrorAction SilentlyContinue

.\.venv\Scripts\python.exe -m quant_trading forward-test create `
  --database $db `
  --instance-id handoff-smoke `
  --strategies VolumeSurgeMomentumStrategy StopLossStrategy `
  --symbols 工业富联 `
  --benchmark szzs `
  --start-date 2026-12-16 `
  --activate

.\.venv\Scripts\python.exe -m quant_trading forward-test run `
  --database $db `
  handoff-smoke `
  --as-of 2026-12-18

.\.venv\Scripts\python.exe -m quant_trading forward-test inspect `
  --database $db `
  handoff-smoke
```

The exact sessions depend on the transferred `stocks.db` coverage.

### 15.6 Studio smoke test

```powershell
.\.venv\Scripts\python.exe -m quant_trading studio --no-browser
```

Open `http://127.0.0.1:8765/api/health`; it should return `ok: true`.

## 16. Known limitations and cautions

Carry these into all future work:

- Daily OHLC cannot establish exact intraday event order.
- The existing conservative convention processes stop-loss priority before
  take-profit when both appear in one daily bar.
- No partial fills, order book or broker queue model.
- No leverage, short selling, financing or borrow costs.
- No volume-participation execution cap.
- Corporate actions are not automatically applied to an existing account.
  Corrections are audited and pinned bars remain immutable.
- Annualized metrics are withheld until minimum observation thresholds are
  reached.
- `cached` performs no network request.
- `yfinance` can be rate-limited, delayed or return a partial current-day
  candle.
- The scheduler is a foreground process unless an external runner keeps it
  alive.
- The Studio forward-test endpoints are synchronous; long jobs belong in CLI
  or an external process.
- Strategy source changes invalidate the exact-run fingerprint for existing
  forward accounts.
- Historical backtest results are in-sample evidence, not genuine forward
  performance.

## 17. New-account first-day checklist

### Transfer phase

- [ ] Commit or bundle all source/docs changes.
- [ ] Decide whether to migrate `data/forward_trading.db`.
- [ ] Transfer `data/stocks.db`.
- [ ] Transfer `backups/` only if recovery archives are required.
- [ ] Transfer `backtest_results/` if saved research history is required.
- [ ] Audit absolute old-account paths in result registries.
- [ ] Exclude `.venv`, `__pycache__`, `.ruff_cache`, IDE metadata and old logs
      unless specifically required.

### Receiving-account setup

- [ ] Install/select Python 3.15.
- [ ] Create a new `.venv`.
- [ ] Install dependencies from `pyproject.toml` or `uv sync`.
- [ ] Confirm `data/stocks.db` exists and can be opened.
- [ ] Run compile check.
- [ ] Run all 77 tests.
- [ ] Run basic backtest.
- [ ] Run the temporary forward smoke test.
- [ ] Start Studio and call `/api/health`.
- [ ] Read `FORWARD_READING_GUIDE.md` before changing `forward/`.

### Before first real forward account

- [ ] Confirm market-data date coverage.
- [ ] Confirm configured products and benchmarks exist in SQLite.
- [ ] Choose canonical strategy IDs.
- [ ] Freeze capital and cost assumptions.
- [ ] Decide refresh schedule.
- [ ] Use one post-close daily refresh rather than intraday five-minute Yahoo
      polling until provisional-candle handling is improved.
- [ ] Keep historical backtest comparison separate from forward performance.

## 18. Safe commands summary

```powershell
# Working tree
git status --short --ignored
git diff --check

# Environment
.\.venv\Scripts\python.exe --version

# Compile
.\.venv\Scripts\python.exe -m compileall -q fool quant_trading studio tests

# Tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Forward-only tests
.\.venv\Scripts\python.exe -m unittest tests.test_forward_testing -v

# Strategy registry
.\.venv\Scripts\python.exe -m quant_trading forward-test strategies

# Backtest
.\.venv\Scripts\python.exe -m quant_trading basic

# Studio
.\.venv\Scripts\python.exe -m quant_trading studio

# Forward commands
.\.venv\Scripts\python.exe -m quant_trading forward-test --help
```

## 19. Definition of a successful migration

The migration is successful when the receiving account can:

1. Open the project and understand the architecture from this guide.
2. Run the full test suite successfully.
3. Run the default cached backtest successfully.
4. Load the strategy catalog with canonical IDs.
5. Create and process an isolated forward-testing account.
6. Inspect orders, executions, positions and reports.
7. Open Studio locally.
8. Locate transferred historical results.
9. Explain which datasets are in Git and which were transferred separately.
10. Continue development without touching or silently changing historical
    evidence.

