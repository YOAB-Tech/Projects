# V3 Quantitative Workstation Audit

Date: **2026-12-20**

This report extends `FRONTEND_INTEGRATION.md`, `RESEARCH_LAB_BRANCH.md`,
`FILE_ORGANIZATION.md` and `INTERACTION_AUDIT.md` with the V3 audit and the
strategy-attribution extension.

Pre-V3 integration backup:
`backups/workspace_before_research_lab_integration_20261220_192201.zip`.

## 1. Source inventory

| Category | Current implementation |
|---|---|
| Backtesting engine | `fool/core/Engine.py` coordinates initialization and daily simulation |
| Portfolio/accounting | `fool/core/Portfolio.py` owns cash, positions, costs, T+1 lots, operations and equity |
| Market data | `fool/core/Stock.py` and `data/stocks.db` |
| Order simulation | `fool/strategy/Sizer.py`; `fool/strategy/Strategy.py` |
| Indicators | `fool/analysis/Indicators.py`, `IndicatorFunctions.py` |
| Strategy implementations | `quant_trading/strategies.py`, `quant_trading/kline_patterns.py` |
| Strategy/backtest configuration | `quant_trading/config.py`, `quant_trading/custom_replay.py` |
| Search and optimization | `quant_trading/execute.py` two-stage subset/random + exhaustive tuning |
| Metrics and reports | `quant_trading/analyze.py`, `quant_trading/plots.py` |
| Replay | `quant_trading/replay.py`, `quant_trading/test.py` |
| Resume workflow | `quant_trading/resume_stage2.py` |
| CLI dispatcher | `python -m quant_trading <basic|search|replay|resume|studio>` |
| Local API/UI | `studio/server.py`, `studio/static/*` |
| Result store | `backtest_results/` immutable timestamped directories |
| Research store | `backtest_results/studio_research.json` for collections/notebook/lineage |
| Studio metadata | presets, run metadata and preferences stored in separate JSON files |
| Tests | `tests/` backend, search, replay and browser audits |

No duplicate strategy implementation or replacement engine was introduced.

## 2. Execution lifecycle

```mermaid
flowchart TD
    A[Config or UI request] --> B[quant_trading.execute/replay or Engine API]
    B --> C[Stock loads data/stocks.db]
    C --> D[Engine initializes portfolio and indicator columns]
    D --> E[Sizer invokes strategies by phase/priority]
    E --> F[Strategy emits signal and order]
    F --> G[Sizer adds deterministic signal_id and order_id]
    G --> H[Portfolio fills order and adds execution_id]
    H --> I[Attributed fill appended to operation log]
    I --> J[Daily equity and final operations serialized]
    J --> K[Studio catalog/analytics/research read-only adapters]
    K --> L[Charts, trade inspector, replay, reports and research notebook]
```

The engine remains authoritative. Studio calculations consume stored equity,
fills, configurations and cached prices; derived values are labeled.

## 3. Stored and derivable evidence

### Available

- Saved strategy/configuration and engine executions.
- Daily cash, position value, portfolio value, profit and return.
- Fill date, symbol, side, price, quantity and notional.
- Leaderboards, subset rankings and exhaustive summaries.
- Best strategy configuration, operations, curves and file manifest.
- Cached daily OHLCV and benchmark history.
- New runs: entry/exit strategy ID, name, version, signal/order/execution IDs
  and order phase.

### Reliably derivable

- Average-cost closed trades, gross/net P&L, return and holding time.
- Entry contribution allocation across multiple opening strategies.
- Drawdown, rolling return/Sharpe, exposure and distributions.
- Subperiod, benchmark/risk/regime, MAE/MFE and concentration diagnostics.
- Daily saved-state replay without future information.
- Configuration and execution-assumption differences.

### Not stored and not fabricated

- Intraday bars or ordering of daily MAE/MFE excursions.
- Exact historical signal snapshots.
- Exit reasons beyond the strategy identity and order phase.
- Short trades; current strategies are long-only.
- Separate walk-forward train/test folds.
- Per-fill commission column; fees are derived from saved run rates.

## 4. Strategy attribution extension

Attribution now travels through the real execution lifecycle:

1. `Strategy` exposes stable class-based `strategy_id` and default version `1`.
2. `Strategy.order/close` passes identity, instance name, version and phase.
3. `Sizer` assigns deterministic `signal_id` and `order_id` values and keeps
   them attached to the queued order.
4. `Portfolio.buy/sell` assigns a deterministic `execution_id` and records
   provenance in the operation log.
5. `operations.csv` includes the new fields.
6. `studio.analytics` allocates opening contributions across multiple entry
   strategies and preserves separate exit attribution.
7. The Trade Inspector and cached-price marker chart display entry/exit
   strategy, version, event labels and execution IDs.

Legacy `operations.csv` files without these columns remain readable. Their
derived trades explicitly show **Attribution unavailable**.

The original average-cost accounting and full 78-stock baseline are unchanged:
final value remains `144697.61656045375`, operations `286`, buys `159`, sells
`127`.

## 5. Workstation surface

Implemented:

- Overview, Market Lab, Backtests, Research Lab, Compare, Strategies and
  Datasets workspaces.
- Backtest Explorer with search, source filters, sort, favorites, tags, notes,
  reversible archive, presets and exports.
- Quick/Replay/Full Search configuration desks with Basic/Advanced/Expert
  views, presets, validation, preflight and real worker execution.
- Backtest analysis with five primary KPIs, equity/drawdown, trade inspector,
  fills, analytics, optimization, leaderboard, configuration and files.
- Candlestick Market Lab with volume, SMA overlays, crosshair, ranges and
  benchmark cards.
- Historical daily-snapshot replay.
- Experiment comparison, configuration diff, Research Lab and advanced
  diagnostics.
- Strategy library, Dataset Explorer, activity monitor, retries, global search
  and shortcuts.
- Live Modern/Ember/Midnight/Graphite themes and persistent appearance,
  chart/table/typography/layout settings.
- Named browser layouts, resizable sidebar, collapsible panels and responsive
  desktop/mobile layouts.

## 6. V3 architecture decisions

- Kept the lightweight local Python adapter and browser frontend because the
  current package already exposes deterministic Python functions and saved
  files directly; adding React/Node/FastAPI would be a new runtime rather than
  a necessary integration.
- Kept presentation/data separation: engine writes results; adapters derive or
  format evidence; frontend never simulates trade success.
- Added a bounded Research cache keyed by run files and database state.
- Existing catalog/CSV/market caches remain read-only and invalidate by file
  state.
- Subprocess workers remain the execution boundary; UI requests cannot submit
  shell commands.

## 7. Known limitations and future work

- Exact bar-by-bar chronological replay needs historical signal/order state
  snapshots or a deterministic re-execution harness. Current replay is
  explicitly a recorded daily-portfolio replay.
- Walk-forward needs a dedicated orchestrator that invokes the existing search
  on disjoint folds and stores out-of-sample stitching.
- Workspace tabs currently follow a single active workspace plus URL context;
  independent multi-tab state restoration is a future shell enhancement.
- Excel/Parquet/PDF generators are not existing backend outputs. JSON/CSV
  exports are real and tested.
- Forced cancellation of a full-search process can leave its registry
  interrupted; the UI intentionally avoids unsafe termination.

## 8. Verification

- Full backend suite including attribution and Research Lab tests.
- Research Lab Playwright audit.
- Existing whole-application Playwright interaction audit.
- Controlled Strategy A→A, A→B, mixed-entry and legacy-attribution scenarios.
- Controlled average-cost P&L/cost assertions.
- Full 78-stock baseline equality check.
- Modern theme screenshots at desktop and mobile widths.
