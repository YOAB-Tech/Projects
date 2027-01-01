# Persistent Daily Forward Testing

This document describes the persistent paper-trading subsystem added around the
existing backtest engine. It is simulation only: there are no broker
connections, real-money orders or exchange execution paths.

For reviewed engine upgrades and preserving an existing account, see
[Forward engine upgrades](FORWARD_ENGINE_UPGRADES.md).

## 1. Existing-system audit and reuse

The implementation does not introduce a second strategy calculation engine.

| Existing capability | Reused by forward testing |
|---|---|
| SQLite OHLCV cache | `data/stocks.db` remains the canonical provider cache. |
| `fool.core.Stock.Stock` | Loads pinned bars, exposes OHLC and attaches indicators. |
| `fool.analysis.Indicators` | Recalculates the existing indicator set on the visible prefix. |
| `fool.strategy.Strategy` | Emits the same attributed order tuples. |
| `fool.strategy.Sizer.Sizer` | Sizes weights, enforces T+1 and executes priced orders. |
| `fool.core.Portfolio.Portfolio` | Owns average cost, cash, commission, stamp duty, slippage and realized P&L. |
| `quant_trading.strategies` and `config.py` | Strategy registration, defaults and parameter grids. |
| `studio.analytics.derive_trades` | Reconstructs closed trades and entry/exit attribution. |
| `fool.core.Engine.Engine` | Runs the on-demand reference backtest used only for separate comparison. |
| Studio local HTTP server | Exposes forward-testing controls under `/api/forward-tests`. |

The thin new code is under `quant_trading/forward/`:

| Module | Responsibility |
|---|---|
| `store.py` | Transactional SQLite account, event, position, snapshot and ingestion store. |
| `market.py` | OHLCV validation, market profiles, completed-session checks, freshness, cached/yfinance providers. |
| `execution.py` | Strategy compatibility, visible-prefix account reconstruction, order capture, risk checks and original-Sizer fills. |
| `service.py` | Instance lifecycle, ingestion, idempotent session orchestration, catch-up, reports, export and clone. |
| `analytics.py` | Benchmark, trade/performance metrics, daily reports and export files. |
| `comparison.py` | Separate forward-versus-reference-backtest and saved-search comparison. |
| `scheduler.py` | Explicit foreground polling cycle. |
| `cli.py` | `python -m quant_trading forward-test ...` commands. |

`studio/forward_api.py` is a thin HTTP adapter over the same service; it does
not contain separate trading logic.

## 2. Strategy compatibility

Every strategy in `config.ALL_STRATEGIES` is compatible with incremental daily
processing through deterministic reconstruction of the visible history.

The current strategies fall into three groups:

1. **Stateless prefix evaluators** — MACD, MA, trending, engulfing,
   half-engulfing, rebalance, buy-low and gap strategies. They inspect only
   completed historical bars, the current open, or the current position.
2. **Resting intraday exit rules** — `StopLossStrategy` and
   `TakeProfitStrategy`. They inspect the session low/high after the
   session bar is final and queue a sale. Profit-target ladder state is held in
   the existing stock attribute `target_price` and is persisted separately for
   each account.
3. **Derived-cache strategies** — `SwingLevelBreakoutStrategy` and
   `DownGapBreakoutStrategy` reconstruct
   pivot/gap caches from the immutable visible prefix on each session. Their
   caches contain no future input and need no separate serialization.

This is deliberately a deterministic recalculation adapter rather than a new
indicator engine. A restart, skipped processing attempt or delayed provider
publication cannot leave a half-updated rolling indicator. The calculation
prefix is always the account's pinned data through the session being
processed.

Each account freezes:

- strategy class path, ID, display name and version;
- complete function and sizer parameter snapshot;
- SHA-256 fingerprint of each strategy class source;
- SHA-256 fingerprint of the core execution components;
- engine version, market profile, symbols, benchmark and dataset fingerprint;
- initial capital, commission, stamp duty, slippage, settlement mode and risk limits.

If selected strategy source or a core execution component changes, processing
that account fails safely with `StrategyCompatibilityError`. The existing
instance is never silently upgraded. Create a new account with
`clone --config-only`, or explicitly create a new version and compare it.

Run `python -m quant_trading forward-test strategies --json` for the complete
machine-readable compatibility report.

The canonical strategy IDs and display names are listed in
[`STRATEGY_NAMING.md`](STRATEGY_NAMING.md).
Legacy identifiers are accepted only through the compatibility alias record;
new accounts and events always use canonical IDs.

## 3. Simulated account and state model

Two instances never share mutable account state. Each instance stores:

- initial/current/available cash and reserved cash (currently always zero);
- open quantities and average entry prices;
- realized and unrealized P&L;
- cumulative commission/stamp cost and cumulative slippage;
- current equity and persisted position summary;
- persisted strategy attributes;
- monotonic signal, order and execution sequences;
- last successfully processed session and processing status;
- immutable daily portfolio and position snapshots.

Executions are the accounting ledger. Before processing a session, the service
rebuilds a fresh `Portfolio` by replaying all prior fills at their stored
quoted prices through the existing `Portfolio.buy`/`sell` methods. It then
compares cash, quantities, average costs, realized P&L, fees and slippage with
the stored checkpoint. A mismatch fails the session before any new record is
committed.

The database defaults to `data/forward_trading.db`. Override it with
`--database`. The canonical market cache remains `data/stocks.db`; override it
with `--market-database`.

## 4. No-look-ahead and execution assumptions

Only pinned rows dated on or before the session being processed are loaded into
`Stock` objects. Tomorrow's bars are never present in the frame passed to an
indicator or strategy. Tests modify future bars and confirm earlier orders,
fills and equity are identical.

### Existing strategy timing

The current strategies were written for the original intra-session lifecycle:

- most inspect the previous completed bars and today's opening price, then
  submit at today's open;
- the stop and profit strategies model resting intraday exits using today's
  low/high and the current holding.

They do not submit an order derived from today's close at today's close. The
forward adapter therefore preserves the original `Sizer.operate` prices and
priority instead of shifting these strategies by a day and changing their
meaning. The stored assumption is
`existing_strategy_same_session`.

For a newly added strategy that emits close-derived orders, do not register it
with this timing. It needs a next-session-open adapter and explicit tests
before use; arbitrary unregistered classes are currently rejected.

### Stop/target ambiguity on daily OHLC

Daily OHLC cannot establish whether a low or high was touched first. The
forward engine preserves the existing sorted order:

1. exit strategies run before entry/managed strategies;
2. stop-loss has priority over profit-taking;
3. both signals are recorded;
4. the stop-loss fills first;
5. the profit order is then recorded as rejected if no sellable position remains.

This is the conservative convention already implemented by the original
backtest. It does not claim knowledge of an intraday path.

Gaps follow the existing rules: a sale is quoted at `min(open, stop)` for a
stop gap-down and `max(open, target)` for a profit gap-up. Slip is then applied
by `Portfolio.sell`.

### Supported order behavior

Current built-ins emit weight/direct orders and the two strategy-embedded
intraday exits. The backend has:

- market-like strategy-price entries/exits;
- strategy stop-loss and take-profit triggers;
- full fills only, no partial-fill model;
- long-only, cash-only positions;
- no leverage, margin, financing, short selling or borrow fees;
- no exchange-volume participation cap;
- no generic resting limit-order book.

The service deliberately rejects leverage rather than silently approximating
it. See section 13 for related limitations.

### Costs and settlement

Commission, stamp duty, slippage and `t+1`/`t+0` are applied by the original
`Portfolio`. Buy commission is capitalized into average cost; sell commission
and stamp duty reduce cash and realized P&L. Realized and unrealized gains are
separate. Equity is cash plus the close market value of open positions.

## 5. Data ingestion, validation, calendars and freshness

### Canonical cache reuse

`cached` is the offline/default provider. It validates the existing
`data/stocks.db` and performs no network request.

`yfinance` uses the existing `Stock` wrapper to fetch missing rows and validates
new rows strictly before committing the canonical table. Pre-existing
historical defects are reported as warnings, and no value is repaired. It
requires network access. A failed provider call is logged and never invented
or forward-filled.

Example refresh:

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test ingest `
  --market cn_a --provider yfinance --symbols 工业富联 巨化股份 szzs
```

For the current real cache, the Shanghai index `szzs` contains one row
(`2026-12-11`) with missing OHLC values. Product bars remain strict and block
execution if invalid. A benchmark has no execution role: its invalid price row
is excluded from benchmark valuation, the instance config records a warning,
and the shared session calendar also includes valid traded-product dates.
Benchmark ingestion still reports the invalid provider row rather than hiding
it. Ingestion status becomes `completed_with_warnings` when usable rows exist
and a historical provider defect is present. Invalid *new* rows still fail
strictly and are never committed.

### Validation

Each product's history is checked for:

- required OHLCV columns;
- parseable, unique dates;
- finite values;
- positive prices;
- non-negative volume;
- `High >= Open/Close/Low` and `Low <= Open/Close`.

The system does not repair or fabricate bad values.

### Market sessions

A market profile stores timezone, close time, weekdays, optional holiday dates
and an optional benchmark key. `cn_a` uses `Asia/Shanghai`, 15:00 and
Monday-Friday. `us_equity` uses `America/New_York`, 16:00 and handles DST via
`zoneinfo`.

Provider session dates are authoritative. A date is completed only after the
session's local close. A bar for an in-session day is not processed early.
The shared session date set uses the benchmark when available and traded
symbols as a fallback, so one bad benchmark row cannot erase a real session.

Freshness reports status, local market time, close time, latest available
market timestamp, last successful ingestion and expected weekday/holiday date.
No new bar means `waiting_for_market_data`, not a synthetic bar.

### Immutable per-account data and corrections

On creation, all current canonical history for the account's products,
benchmark and indicator warm-up is copied into `instance_market_bars`. It is
fingerprinted and immutable.

On synchronization:

- newly available canonical rows are inserted;
- previously missing historical holes may be filled;
- existing pinned rows are never overwritten;
- recent overlapping rows are compared with canonical values;
- any revision creates a `market_corrections` audit row.

The default correction policy is `preserve_original_processed_data`. Original
decisions and portfolio history remain reproducible. A new account created
later snapshots the then-current canonical data. If a correction should become
the basis of a new run, create a new instance and compare it with the original.

## 6. Session lifecycle and idempotency

For each due session in chronological order:

1. claim a unique `(instance_id, trading_date)` session row;
2. validate complete pinned product bars through that date;
3. rebuild the prior portfolio from fills and verify its checkpoint;
4. restore strategy attributes and calculate indicators on the visible prefix;
5. run existing strategies through a non-filling `CaptureSizer`;
6. persist distinct signal and order records;
7. apply risk gates and execute through the original `Sizer.operate`;
8. update the original `Portfolio`;
9. mark to close and create one immutable snapshot and position snapshot;
10. build and store the daily report;
11. atomically commit records and advance `last_processed_session`.

Financial writes, sequences, session completion and the account checkpoint are
one SQLite transaction.

Statuses are explicit: `validating_data`, `evaluating_strategy`,
`generating_orders`, `simulating_executions`, `updating_portfolio`,
`writing_records`, `completed`, `waiting_for_market_data` and `failed`.
Session rows independently retain `processing`, `waiting_data`, `failed` or
`completed`.

Signal, order and execution IDs are monotonic and account-specific. A
completed session claim is a no-op; repeating it cannot add signals, orders,
fills, P&L or snapshots. A failed session leaves no partial financial rows and
can be retried. A process crash while `processing` is reclaimable after the
stale-owner timeout; normal exceptions immediately mark it failed.

### Catch-up and missing data

Catch-up never jumps to the latest bar. It processes the earliest unprocessed
completed session. If one configured symbol lacks that date, the session goes
to `waiting_data`; it does not skip. Once the provider/canonical cache supplies
the hole and synchronization runs, the same session is retried before later
sessions.

## 7. Creating and operating an account

List reusable strategy IDs:

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test strategies
```

Create and start an account:

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test create `
  --instance-id momentum-paper `
  --strategies MACDStrategy VolumeSurgeMomentumStrategy MonthlyDipBuyStrategy `
               StopLossStrategy TakeProfitStrategy `
  --symbols 工业富联 巨化股份 `
  --start-date 2026-12-18 `
  --cash 100000 `
  --commission 0.0002 `
  --stamp-duty 0.0005 `
  --slippage 0.001 `
  --mode t+1 `
  --activate
```

If `--strategies` is omitted, the basic strategies plus both configured exits
are used. If `--symbols` is omitted, the configured 78-stock universe is used.
The market profile supplies `szzs` as the default A-share benchmark; use
`--no-benchmark` to disable it.

Risk limits can be frozen with JSON:

```powershell
--risk-json '{"max_position_fraction":0.25,"max_gross_exposure":0.9,"max_open_positions":8,"lot_size":100}'
```

Parameter overrides use the existing parameter names:

```powershell
--params-json '{"VolumeSurgeMomentumStrategy":{"functionparameter":{"pct_change":0.05},"sizerparameter":{"buy_parameter":0.2}}}'
```

Inspect and process:

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test list
.\.venv\Scripts\python.exe -m quant_trading forward-test inspect momentum-paper
.\.venv\Scripts\python.exe -m quant_trading forward-test run momentum-paper
.\.venv\Scripts\python.exe -m quant_trading forward-test run momentum-paper --next
```

`run` catches up every currently completed available session in order.
`run --next` performs one session. Add
`--refresh-provider yfinance` to request a network refresh before processing.
Without it, the command synchronizes the already validated canonical cache.

### Lifecycle semantics

| Action | Effect |
|---|---|
| `start` | Moves a created/stopped account to active. |
| `pause` | Blocks strategy evaluation and new orders. Cash, positions and history remain unchanged; positions are not liquidated. |
| `resume` | Re-enables processing from the last checkpoint. |
| `stop` | Stops automated/manual processing and retains all state. |
| `archive` | Read-only terminal state; active accounts must first be paused or stopped. |

No lifecycle action silently liquidates open positions.

### Clone

```powershell
forward-test clone momentum-paper --config-only --start-date 2026-12-21
forward-test clone momentum-paper
```

`--config-only` creates a fresh independent account with the same configuration
and current code fingerprint. A history clone deep-copies records, pinned data,
corrections and account state under a new ID and starts paused. It does not
share SQLite rows, IDs, cash, positions or strategy state with the source.

## 8. Automatic scheduling

There is no hidden daemon and no Windows task is installed. Run the provided
foreground scheduler in a terminal that remains open:

```powershell
.\.venv\Scripts\python.exe -m quant_trading forward-test watch `
  --interval 300 --provider yfinance
```

Each cycle:

1. refreshes the union of products/benchmarks used by active accounts;
2. records per-product ingestion success, rows and errors;
3. syncs newly validated bars into each account's immutable store;
4. catches up every active account chronologically.

The session close check uses each account's market timezone, so a fixed UTC
time is not assumed. A provider outage or unpublished bar records an error or
waiting state; it does not mark the session fresh. Failed sessions are retried
on later cycles. `--iterations 1` runs one cycle and exits, which is useful for
an external task runner:

```powershell
forward-test run-due --provider yfinance
```

## 9. Reports, analytics, exports and comparison

Inspect records:

```powershell
forward-test positions momentum-paper
forward-test orders momentum-paper --status rejected
forward-test executions momentum-paper
forward-test trades momentum-paper
forward-test sessions momentum-paper
forward-test report momentum-paper --date 2026-12-18 --format markdown
```

Every completed session stores a report generated from its committed records:
session/data metadata, portfolio status, daily activity, individual positions
with attribution, signals/orders/fills and warnings. Reports are immutable.

Export:

```powershell
forward-test export momentum-paper --output-dir backtest_results/forward_exports/momentum-paper
```

The export contains JSON and CSV for the instance, sessions, signals, orders,
executions, daily snapshots, position snapshots and derived trades, plus daily
Markdown/JSON reports, analytics, corrections and a summary.

Analytics include total return, daily return, max drawdown, ending equity,
win rate, profit factor, closed trades, average trade return, average exposure,
turnover, commission/stamp, slippage, benchmark and excess return. CAGR needs
at least 60 sessions and 365 calendar days. Annualized Sharpe/Sortino need at
least 60 daily returns. Below those thresholds they are `null` with a warning.

Benchmark comparison is buy-and-hold from the first processed session open to
the latest close on identical dates, normalized to 100. Multi-instance
comparison reports cumulative returns from each account's own initial capital
and exposes differing start dates.

Compare with the original batch engine:

```powershell
forward-test compare momentum-paper --reference-backtest
forward-test compare momentum-paper --saved-run 20261220_125432_058106
forward-test compare account-a account-b
```

The reference-backtest comparison runs the original `Engine` on the same
frozen symbols, configuration and date range. It is returned in a separate
`reference_backtest` block. A saved-search comparison is also separate. Neither
is inserted into or mixed with the genuine forward equity history.

## 10. Studio HTTP API

The existing loopback Studio server exposes:

```text
GET  /api/forward-tests
POST /api/forward-tests
GET  /api/forward-tests/<id>
GET  /api/forward-tests/<id>/positions
GET  /api/forward-tests/<id>/orders
GET  /api/forward-tests/<id>/executions
GET  /api/forward-tests/<id>/signals
GET  /api/forward-tests/<id>/sessions
GET  /api/forward-tests/<id>/trades
GET  /api/forward-tests/<id>/report
GET  /api/forward-tests/<id>/analytics
GET  /api/forward-tests/<id>/export
GET  /api/forward-tests/<id>/corrections
GET  /api/forward-tests/ingestion

POST /api/forward-tests/<id>/start
POST /api/forward-tests/<id>/pause
POST /api/forward-tests/<id>/resume
POST /api/forward-tests/<id>/stop
POST /api/forward-tests/<id>/archive
POST /api/forward-tests/<id>/run
POST /api/forward-tests/<id>/clone
POST /api/forward-tests/ingest
POST /api/forward-tests/run-due
```

POST bodies use `Content-Type: application/json`; lifecycle actions accept
`{}`. Existing loopback-host and same-origin checks remain in force. Calls are
synchronous in the local threaded server, so long catch-up/network work is
better driven from the CLI or an external process. The frontend was not
redesigned for this backend feature.

## 11. Programmatic use

```python
from quant_trading.forward import ForwardTradingService

service = ForwardTradingService()
service.create_instance(
    instance_id="paper-1",
    strategy_ids=["VolumeSurgeMomentumStrategy", "StopLossStrategy"],
    symbols=["工业富联", "巨化股份"],
    start_date="2026-12-18",
    initial_capital=100_000,
    commission=0.0002,
    stamp_duty=0.0005,
    slippage=0.001,
)
service.start_instance("paper-1")
service.catch_up("paper-1")
print(service.analytics("paper-1"))
```

Pass `database_path`, `market_database_path` and `catalog` to isolate tests or
use custom products. The catalog maps a table/product key to symbol and table.

## 12. Failure handling and recovery

- **Provider outage/invalid rows:** logged per ingestion run and product;
  invalid tradable data is not added to a decision. A pre-existing invalid
  provider row is reported as a warning when the remaining rows are usable.
- **Missing symbol session:** session waits; later catch-up retries it first.
- **Strategy or execution exception:** transaction is not committed; session
  becomes `failed` with the exception and no paper fills/P&L change.
- **Application restart:** replay from the SQLite fill ledger restores the
  account and strategy attributes.
- **Corrupt checkpoint/state:** replay reconciliation fails safely.
- **Crash during processing:** no financial writes were committed; stale claim
  can be retried.
- **Storage failure:** SQLite transaction rollback protects the prior checkpoint.
- **Strategy/core code update:** fingerprint check refuses silent behavior change.
- **Data revision:** immutable account bars stay unchanged; correction is audited.

After correcting the cause, run the same instance again. The earliest
unfinished session is retried; later sessions cannot overtake it.

## 13. Known limitations and explicit boundaries

- This is a daily-bar simulator. It cannot infer intraday event order. The
  conservative existing stop-before-target convention is documented above.
- Existing partial-share fills and broker queue priority are not modeled.
  Orders fill in one transaction or are rejected/expired.
- There is no volume-participation cap because the original backend does not
  have one.
- The existing portfolio is long-only/cash-only. Shorts, margin, financing,
  borrow costs and leverage are unsupported and leverage configuration is rejected.
- Corporate action events (splits, reverse splits, cash dividends, symbol
  changes and delistings) are not auto-applied to an existing account.
  The account uses one immutable provider price snapshot. A later provider
  revision is audited, never silently applied, and no quantity or cash is
  silently changed. A split/dividend event feed would need an explicit
  adjustment model before using such data operationally; otherwise create a
  new instance on a consistently adjusted canonical snapshot.
- The yfinance adapter reuses the project's existing incremental `Stock`
  update path. It can retrieve new rows, but provider-wide retroactive
  adjustment history is not reconstructed automatically. Corrections are
  detected when canonical overlapping rows differ.
- `cached` does not fetch live data. `yfinance` needs network access and may
  be rate-limited or delayed by the provider.
- The automatic scheduler is a foreground polling command, not a hidden
  service. Something must keep it or an external task runner alive.
- Studio API forward operations are synchronous and have no new frontend page.
- The original strategies are the supported strategy registry. Arbitrary
  custom modules are not accepted, because each needs an explicit no-lookahead
  timing review.
- Annualized metrics over short histories are withheld rather than presented
  as reliable estimates.

## 14. Verification performed

Automated coverage in `tests/test_forward_testing.py` verifies:

- OHLCV duplicate/range validation;
- exchange close, timezone/DST and configured holidays;
- full cash, quantity, average-cost, commission, slippage, stamp and equity math;
- T+1 and partial profit-target state across restart;
- stop-before-target conservative same-bar handling and rejection audit;
- risk position cap;
- no duplicate processing;
- future-bar isolation;
- missing-bar waiting and chronological recovery;
- provider-revision audit without pinned-history rewrite;
- strategy fingerprint refusal;
- corrupted checkpoint rollback;
- corrupted strategy-state JSON refusal;
- independent history/config clones;
- reports, CSV/JSON export, benchmark and small-sample warnings;
- equality with the original batch `Engine` under identical assumptions;
- one foreground scheduler cycle.

The complete repository suite passes: 77 tests at implementation time.

A temporary real-cache verification processed `工业富联` and `巨化股份` session by
session from 2026-12-10 through 2026-12-18. It produced a persistent position,
18 export files, a benchmark comparison, and a reference-backtest return
difference of about `7.1e-10`, attributable to reported numeric rounding.

