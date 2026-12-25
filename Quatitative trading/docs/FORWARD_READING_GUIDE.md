# Forward Testing: Code Reading Guide

This guide tells you where to start reading the persistent daily forward-testing
system, what each file owns, and which path one trading session follows from
the command line to SQLite.

Read this guide first, then [`FORWARD_TESTING.md`](FORWARD_TESTING.md) for the
full operational contract.

## 1. The short mental model

The subsystem is a wrapper around the existing backtest engine:

```text
CLI / Studio HTTP API
        |
        v
ForwardTradingService              orchestration and lifecycle
        |
        +--> market.py             validate/import market data
        +--> execution.py          rebuild Portfolio + run existing strategies
        +--> analytics.py          reports, benchmark, metrics, export
        +--> comparison.py         forward vs. historical batch backtest
        +--> scheduler.py          explicit foreground polling cycle
        |
        v
ForwardStore / store.py            one atomic SQLite commit per session
```

The existing engine remains authoritative for strategies, order sizing,
commission, stamp duty, slippage, settlement and P&L:

- `quant_trading/strategies.py`
- `fool/strategy/Strategy.py`
- `fool/strategy/Sizer.py`
- `fool/core/Portfolio.py`
- `fool/core/Stock.py`
- `fool/analysis/Indicators.py`

The forward-testing package does **not** replace those components. It supplies
persistence, market-data isolation, chronological orchestration, reporting and
safe restart/recovery behavior around them.

## 2. Recommended reading order

Do not start with `store.py`; it is the longest file and mostly persistence
plumbing. Read the request flow first.

### Step 1: Product behavior

Read:

1. [`FORWARD_TESTING.md`](FORWARD_TESTING.md) — sections 3–9
2. [`STRATEGY_NAMING.md`](STRATEGY_NAMING.md) — canonical strategy IDs

You should understand these four terms before reading code:

| Term | Meaning |
|---|---|
| Instance | One independent simulated account, such as `momentum-paper`. |
| Pinned bars | An immutable copy of the market history used by one account. Later provider corrections do not rewrite it. |
| Session | One instance and one market trading date. Its identity is `(instance_id, trading_date)`. |
| Snapshot | The end-of-session persisted account valuation and position state. |

### Step 2: The public entry point

Read [`quant_trading/forward/cli.py`](../quant_trading/forward/cli.py) first.

Useful anchors:

- `build_parser()` at line 46: every supported command.
- `main()` at line 193: maps CLI commands to service methods.

Follow these examples from the CLI into the service:

| Command | First service method |
|---|---|
| `forward-test create` | `ForwardTradingService.create_instance()` |
| `forward-test run` | `catch_up()` or `process_next_session()` |
| `forward-test pause` | `pause_instance()` |
| `forward-test report` | `report()` |
| `forward-test export` | `export_instance()` |
| `forward-test compare` | `compare_instances()`, `compare_backtest()` |
| `forward-test watch` | `scheduler.watch()` |

### Step 3: The orchestrator

Read [`quant_trading/forward/service.py`](../quant_trading/forward/service.py).
This is the main file to understand. Its class is
`ForwardTradingService`.

Read methods in this order:

1. `create_instance()` — freezes config, strategy source fingerprints,
   assumptions, universe and initial market history.
2. `start/pause/resume/stop/archive_instance()` — account lifecycle.
3. `sync_instance_data()` — imports new canonical rows and audits revisions.
4. `ingest_market()` — validates or refreshes the shared market cache.
5. `process_next_session()` — chooses the next chronological session.
6. `_process_session()` — the complete daily lifecycle.
7. `catch_up()` — repeats next-session processing until blocked.
8. `run_due()` — ingestion plus all active accounts, used by the scheduler.
9. `analytics()`, `report()` and `export_instance()` — read-side output.
10. `clone_instance()` and `compare_instances()` — versioning and comparison.

The most important method is `_process_session()`. The rest of this guide
traces that method.

### Step 4: Strategy and portfolio integration

Read [`quant_trading/forward/execution.py`](../quant_trading/forward/execution.py)
next. This is where forward testing connects to the existing engine.

Read in this order:

1. `build_strategy_specs()` — freezes strategy ID, version, parameters,
   source fingerprint and class path.
2. `configured_strategy()` and `resolve_strategy_class()` — verifies that
   source code still matches the account snapshot.
3. `CaptureSizer` — subclasses the existing `Sizer` and captures orders
   instead of executing them immediately.
4. `rebuild_account()` — replays prior fills through a fresh original
   `Portfolio`, recalculates indicators on the visible prefix and restores
   strategy attributes.
5. `_validate_checkpoint()` — reconciles the replayed portfolio against the
   stored account checkpoint.
6. `RiskPolicy` and `_risk_decision()` — applies position/exposure limits.
7. `evaluate_and_execute()` — runs the original strategy interface, records
   signals, converts them to simulated orders, executes through the original
   `Sizer.operate()` and records fills.
8. `snapshot_positions()` and `export_strategy_state()` — creates the
   end-of-session position/account data.

The key design is:

```text
existing Strategy
      -> CaptureSizer captures order tuples
      -> risk checks
      -> original Sizer.operate()
      -> original Portfolio.buy()/sell()
```

No second portfolio calculator exists in the forward package.

### Step 5: Market data and calendars

Read [`quant_trading/forward/market.py`](../quant_trading/forward/market.py).

Focus on:

1. `MarketProfile` — timezone, close time, weekdays and holidays.
2. `validate_ohlcv()` — rejects missing, duplicate, non-finite, negative or
   internally inconsistent OHLCV bars.
3. `load_canonical_frame()` — reads the existing `data/stocks.db`.
4. `completed_session_dates()` — decides which dates are closed sessions.
5. `market_freshness()` — explains stale/waiting state.
6. `CachedProvider` — offline validation of the existing cache.
7. `YFinanceProvider` — refresh through the project's existing `Stock` API.

If you are debugging “why did my account not process today?”, read
`completed_session_dates()`, `market_freshness()` and then
`service._remaining_session_dates()`.

### Step 6: Persistence

Read [`quant_trading/forward/store.py`](../quant_trading/forward/store.py) in
two passes.

First pass: read only `SCHEMA` near the top of the file. Understand these
tables:

| Table | Purpose |
|---|---|
| `instances` | Account identity, frozen config/assumptions, current checkpoint and sequence counters. |
| `instance_symbols` | Traded products and benchmark for one account. |
| `instance_market_bars` | Immutable per-account OHLCV snapshot. |
| `sessions` | Claim, processing status, attempt count, error and completed report. |
| `signals` | Strategy decisions before risk/execution. |
| `orders` | Risk-approved or rejected simulated orders and final state. |
| `order_events` | Audit trail of created/submitted/filled/rejected/expired transitions. |
| `executions` | Filled quantities, quoted/fill prices, commissions, stamp duty, slippage and cash flow. |
| `snapshots` | Daily account valuation and performance values. |
| `position_snapshots` | Daily open positions and strategy attribution. |
| `market_corrections` | Provider revisions detected after the account snapshot was pinned. |
| `ingestion_runs` / `ingestion_products` | Provider health, row counts, freshness and errors. |

Second pass: read the `ForwardStore` methods in this order:

1. `insert_instance()` / `get_instance()`
2. `sync_from_canonical()`
3. `claim_session()`
4. `commit_session()` — the most important transaction
5. `list_*()` query methods
6. `clone_instance()`

`commit_session()` is the atomic boundary. Signals, orders, events, executions,
snapshots, positions, the account checkpoint and the completed session status
commit together. If any write fails, the whole transaction rolls back.

### Step 7: Reports and analytics

Read [`quant_trading/forward/analytics.py`](../quant_trading/forward/analytics.py).

Start with:

1. `operations_from_executions()` and `derive_forward_trades()` — converts
   stored fills into the shared trade-attribution model.
2. `benchmark_comparison()` — equal-date buy-and-hold comparison.
3. `performance_metrics()` — return, drawdown, Sharpe/Sortino thresholds,
   exposure, turnover and costs.
4. `build_daily_report()` — immutable end-of-session report.
5. `render_report_markdown()` and `write_export()` — human/export formats.

### Step 8: Comparisons and scheduling

Read:

- [`comparison.py`](../quant_trading/forward/comparison.py):
  `compare_with_reference_backtest()` runs the original batch `Engine` on the
  same frozen data/config. It never appends historical backtest results to the
  forward equity curve.
- [`scheduler.py`](../quant_trading/forward/scheduler.py): a small foreground
  polling loop. `watch()` calls `run_cycle()` repeatedly.

### Step 9: Studio API adapter

Read [`studio/forward_api.py`](../studio/forward_api.py). It is intentionally
thin: HTTP payloads are mapped to `ForwardTradingService` methods. There is no
second implementation of trading logic here.

The HTTP routes themselves are in [`studio/server.py`](../studio/server.py).

### Step 10: Tests as executable documentation

Read [`tests/test_forward_testing.py`](../tests/test_forward_testing.py) last,
then use it as your debugging checklist.

It covers:

- cash, position, average-cost, commission, stamp and slippage math;
- T+1 and partial profit-target persistence across restart;
- no duplicate processing;
- future-bar isolation;
- missing-market-data waiting and backfill;
- provider revision auditing;
- strategy fingerprint refusal;
- corrupted checkpoint rollback;
- independent clones;
- reports, export, benchmark and sample-size warnings;
- equality with the original batch engine under identical assumptions.

## 3. Trace one daily session

Start with `ForwardTradingService._process_session()` in `service.py`.
The call chain is:

```text
CLI run
  -> ForwardTradingService.catch_up()
  -> process_next_session()
  -> _remaining_session_dates()
  -> _process_session()

_process_session()
  1. store.claim_session()
  2. store.load_market_bars() + market.validate_ohlcv()
  3. execution.rebuild_account()
       -> original Portfolio replay
       -> original Indicators
       -> original configured strategies
       -> _validate_checkpoint()
  4. execution.evaluate_and_execute()
       -> CaptureSizer captures Strategy.order()/close()
       -> _risk_decision()
       -> original Sizer.operate() executes approved order
       -> execution record created
  5. Portfolio.record_equity()
  6. snapshot_positions() + analytics.derive_forward_trades()
  7. analytics.build_daily_report()
  8. store.commit_session()
```

When debugging a result, follow the evidence in this order:

1. `sessions.status` and `sessions.error`
2. `signals.payload_json`
3. `orders.status`, `orders.reason`, `orders.risk_json`
4. `order_events`
5. `executions`
6. `snapshots`
7. `position_snapshots`
8. `instance_market_bars` for the exact processed bars

That sequence answers: what did the strategy see, what did it decide, what did
risk do, what filled, and how did the portfolio end?

## 4. Common change tasks

### Add or modify a strategy

1. Implement or update the class in `quant_trading/strategies.py`.
2. Register it in `quant_trading/config.py`.
3. Add parameter search ranges if it is searchable.
4. Add focused strategy tests.
5. Run `python -m quant_trading forward-test strategies` and verify its
   fingerprint/SDK report.
6. Existing forward accounts with old fingerprints will refuse to run; create
   a new version or `forward-test clone <id> --config-only`.

### Change risk limits

Read `_risk_decision()` in `execution.py`. Account assumptions are frozen in
`instances.assumptions_json`, so changing code does not modify an existing
account’s configured limits.

### Add a market provider

Implement a `MarketProvider` in `market.py`, register it in `get_provider()`,
and test validation/freshness plus `service.ingest_market()`. Do not write
network logic inside `service._process_session()`.

### Change report or metric calculations

Change `analytics.py`; do not change stored execution rows. Reports are built
from persisted signals, orders, executions, positions and snapshots.

### Change database schema

Start with `SCHEMA` in `store.py`. Then update:

- `ForwardStore._row_to_dict()` if adding JSON columns;
- `commit_session()` if adding session-scoped rows;
- `clone_instance()` if rows need copying;
- export/reader methods;
- `tests/test_forward_testing.py`.

## 5. Running the subsystem while reading

From the project root:

```powershell
# Strategy catalog and frozen defaults
.\.venv\Scripts\python.exe -m quant_trading forward-test strategies

# Help for every command
.\.venv\Scripts\python.exe -m quant_trading forward-test --help

# Only forward-testing tests
.\.venv\Scripts\python.exe -m unittest tests.test_forward_testing -v

# Complete project suite
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

To inspect an existing account without running new work:

```powershell
forward-test list
forward-test inspect <instance-id>
forward-test positions <instance-id>
forward-test orders <instance-id>
forward-test executions <instance-id>
forward-test report <instance-id> --format markdown
```

The default runtime database is `data/forward_trading.db`. It is created on
first use and is intentionally ignored by Git.

## 6. One-page file map

| File | Read it for |
|---|---|
| `quant_trading/forward/__init__.py` | Public exports. |
| `quant_trading/forward/cli.py` | Commands and service dispatch. |
| `quant_trading/forward/service.py` | Main orchestration and lifecycle. |
| `quant_trading/forward/execution.py` | Existing strategy/portfolio adapter, risk and fills. |
| `quant_trading/forward/store.py` | SQLite schema, transactions, replayable ledger. |
| `quant_trading/forward/market.py` | Validation, calendars, providers and freshness. |
| `quant_trading/forward/analytics.py` | Reports, trades, benchmarks and exports. |
| `quant_trading/forward/comparison.py` | Reference backtest/saved-run comparison. |
| `quant_trading/forward/scheduler.py` | Foreground polling cycle. |
| `studio/forward_api.py` | Thin HTTP-to-service adapter. |
| `tests/test_forward_testing.py` | Executable financial/recovery examples. |
| `docs/FORWARD_TESTING.md` | Full operator and architecture contract. |

## 7. Suggested first thirty minutes

1. Read this guide and the first four sections of `FORWARD_TESTING.md`.
2. Open `cli.py` and follow `create` and `run` into `service.py`.
3. Read `service._process_session()` from top to bottom without opening
   `store.py`.
4. Read `execution.rebuild_account()` and `evaluate_and_execute()`.
5. Run `tests.test_forward_testing` and keep the test names beside you.
6. Read the `ForwardStore` schema and `commit_session()`.
7. Read one failing-path test, such as
   `test_missing_symbol_bar_waits_then_backfills_without_skipping`, and follow
   every call it makes.

After that route, you will have read the complete decision-to-execution path
and the durability boundary that makes the forward test survive restarts.
