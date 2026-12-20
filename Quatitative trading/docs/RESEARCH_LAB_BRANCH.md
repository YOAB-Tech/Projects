# Research Lab Feature Branch

## Integration into current main

The reviewed feature surface was integrated into the current dirty workspace
without merging or cherry-picking the branch commit. Pre-integration backup:

```text
backups/workspace_before_research_lab_integration_20261220_192201.zip
```

Main integration adds:

- the Research Lab workspace and rail/command-palette entry;
- `research.py` and `research_store.py` behind `/research` and
  `/api/research-*`;
- structured configuration diffs in the current Compare workspace;
- Research Lab as a selectable starting workspace;
- a bounded, file/database-state-validated Research analysis cache;
- preference migration to `style_version: 1`, **Modern** theme and **136%**
  reading scale while preserving other saved custom settings;
- progressive-disclosure updates: five primary inspector KPIs, three recent
  runs, five home modules, expandable advanced settings, and a concise
  four-indicator Research Lab summary;
- Modern theme styling with cool graphite surfaces, teal accent, modest panel
  radii, warmer secondary accent and larger typography.

The main workspace now passes **52 backend tests**, the existing **18-group
interaction audit**, and the **9-workflow Research Lab browser audit**.

## Isolation

- Branch: `codex/research-lab-advanced`
- Worktree: `C:/Users/YOABC/Desktop/CS/Projects/Quatitative-trading-research`
- Application directory: `worktree/Quatitative trading`
- Baseline snapshot commit: `4ec737a`
- Package-layout alignment commit: `05e9532`
- The main workspace was not edited by this branch work.
- The branch is intentionally not merged into `main`.

The branch runs with the main workspace virtual environment from the isolated
worktree and copied result archive. All new write paths resolve inside the
worktree project.

## Existing capabilities discovered

The existing backend already provides:

- deterministic daily backtests and explicit date windows;
- commission, stamp duty and slippage settings;
- two-stage subset/random search and exhaustive per-strategy tuning;
- saved leaderboards, subset rankings, exhaustive summaries and configurations;
- daily equity, cash, position value, return and drawdown data;
- execution rows with date, symbol, side, price and quantity;
- top-N replays under changed engine settings;
- a T+1/T+0 daily portfolio engine.

It does not save intraday bars, historical signal snapshots, intraday position
snapshots, exit reasons, separate training/testing windows, or long/short
trades.

## Implemented feature groups

### Research Lab workspace

A dedicated rail workspace with seven internal views:

1. Robustness
2. Subperiods
3. Trade analytics
4. Risk and market regimes
5. Experiments
6. Notebook
7. Reproducibility

The run selector reuses saved search, replay and quick results. Custom date
inputs slice the saved daily evidence into an additional derived custom period.

### Robustness and research diagnostics

Derived evidence includes:

- monthly, quarterly and yearly returns;
- trade count, win rate, drawdown and Sharpe per subperiod;
- best-to-worst yearly dispersion;
- top-one/top-five positive trade contribution;
- strongest positive month contribution;
- saved transaction costs;
- observed parameter groups from saved leaderboard configurations;
- documented warnings with explicit thresholds.

Warnings are intentionally cautious, not a “robust” verdict. Thresholds are
included in the API response and explained by each warning message.

### Transaction-cost sensitivity

Six real replay variants are exposed:

- saved cost baseline;
- commission ×2;
- commission ×5;
- 10 bp slippage;
- 25 bp slippage;
- 10 bp stamp duty.

Each Launch button starts the existing replay worker with changed engine
settings. The frontend does not estimate costs by re-simulating execution.
The full-search source is required because the worker replays its saved top
configuration.

### Subperiod analysis

- Monthly, quarterly and yearly tables.
- Returns, trade count, win rate, drawdown, Sharpe and observations.
- Custom start/end range, with insufficient-sample warnings.
- The first saved subperiod starts from the first saved equity observation;
  later subperiods start from the previous period-end equity value.

### Advanced trade analytics

Uses the existing derived average-cost trade layer:

- P&L distribution summary (minimum, quartiles, median, maximum);
- mean and standard deviation of return;
- largest winners/losers;
- maximum consecutive winning/losing streaks;
- net P&L by exit weekday and month;
- cumulative capital evolution through closed trades.

Entry hour is marked unavailable because saved rows contain dates, not times.
Long/short comparison is unavailable because the current engine emits
long-only trades.

### MAE and MFE

Convention for current long trades:

- entry price is the derived average-cost entry;
- MAE = lowest saved daily low from entry through exit / entry price − 1;
- MFE = highest saved daily high from entry through exit / entry price − 1;
- MFE giveback = max(0, MFE − realized trade return).

The interface documents that daily OHLC cannot establish intraday ordering of
high and low excursions. No intraday value is invented.

### Risk analytics

Derived metrics:

- underwater curve;
- annualized volatility;
- downside deviation;
- VaR-style 95th-percentile daily tail loss;
- CVaR 95;
- longest underwater observation count;
- maximum recovery time;
- average exposure;
- rolling 20-session volatility;
- beta, correlation, tracking error and alpha against the weighted cached
  benchmark.

Benchmark methodology uses daily simple returns, zero risk-free rate and
documented formulas in the response.

### Market regimes

Trailing benchmark information classifies sessions by:

- positive versus negative trailing 20-session benchmark return;
- high versus low trailing 20-session volatility relative to the historical
  median;
- trending versus ranging absolute trailing return relative to its median.

Each regime reports observations, mean daily return, annualized Sharpe,
positive-day rate and compounded drawdown. Only trailing data is used.

### Experiment management

- Named collections with descriptions, tags and linked run keys.
- Persistent research notebook with question, hypothesis, objective,
  observations, conclusion and run link.
- Markdown preview for headings, bold text, inline code and bullet lists.
- Directed lineage links: parent, child, relationship, rationale and changed
  parameter notes.
- Structured configuration diff against the first comparison run, covering
  strategy parameters, engine costs, dates, random seed, benchmark weights and
  saved product keys.

All new records live in `backtest_results/studio_research.json`; original run
directories are not modified.

### Reproducibility and transparency

Each analyzed run exposes:

- package/engine version;
- run and strategy identifiers;
- saved configuration and execution assumptions;
- engine settings;
- timeframe;
- random seed when present;
- completion timestamp;
- SHA-256 fingerprint, size and modification time of `data/stocks.db`;
- missing snapshot fields;
- an explicit warning that a manifest does not prove older source/data
  identity.

The manifest can be exported as JSON.

### Productivity

- Research Lab command in the global `Ctrl+K` palette.
- Notebook and collection content participates in search.
- Recent runs/workspaces/trades are stored locally.
- Shortcuts:
  - `Ctrl+K`: global search;
  - `Ctrl+N`: new quick backtest;
  - `Ctrl+1`: Overview;
  - `Ctrl+2`: Backtests;
  - `Ctrl+3`: Research Lab;
  - `Ctrl+S`: save notebook while editing, otherwise save workspace settings;
  - `Esc`: close modal/drawer.

## Backend adaptations

New isolated modules:

- `studio/research.py`: calculations, conventions, diagnostics, sensitivity
  tables and reproducibility.
- `studio/research_store.py`: collections, notebook and lineage persistence.

Small integration changes:

- `studio/server.py`: research and research-store endpoints.
- `studio/compare.py`: adds structured configuration diffs.
- `studio/preferences.py`: permits Research Lab as a starting workspace.
- CSP permits inline style attributes used by dynamic panel widths; scripts
  remain restricted to same-origin files.

No backtesting engine or strategy file was changed.

## Unsupported or deferred

- **Walk-forward:** current search evaluates a single window and does not save
  separate train/test folds. Required extension: a dedicated walk-forward
  orchestrator that runs the existing search/replay APIs on disjoint windows
  and persists fold membership and out-of-sample stitching.
- **Intraday MAE/MFE and entry hour:** only daily bars and date-level fills are
  saved.
- **Exact bar replay/signals:** no historical signal snapshots are persisted.
- **Exit reason:** not present in the operations schema.
- **Long/short analysis:** no short trades exist.
- **Parameter causal sensitivity:** only observed saved-candidate grouping is
  shown; it is not a controlled parameter experiment.
- **Batch queue:** cost variants launch through the existing single-job worker
  and require waiting for each completion; no second execution engine or
  hidden concurrent run was introduced.

## Verification

Automated backend tests:

```text
51 tests passed
```

Research branch Playwright audit:

```text
9 workflows passed, 0 browser errors
```

Covered interactions:

- navigation and robustness;
- period switching and custom period;
- trade analytics and MAE/MFE;
- risk charts and regimes;
- collection create/delete;
- notebook preview/save/edit/delete;
- lineage link/remove;
- reproducibility export;
- keyboard navigation/global search.

Real worker integration:

- A cost-baseline replay launched from Research Lab completed through the
  existing detached replay worker and opened the generated replay result.

## Merge handoff

The main chat should review:

```powershell
git -C "C:\Users\YOABC\Desktop\CS\Projects"
git diff --stat codex/research-lab-advanced
```

Recommended merge surface:

```text
studio/research.py
studio/research_store.py
studio/server.py
studio/compare.py
studio/preferences.py
studio/static/index.html
studio/static/styles.css
studio/static/app.js
tests/test_research_tools.py
tests/frontend/research_branch_audit.mjs
docs/RESEARCH_LAB_BRANCH.md
```

The branch also fixes a shared navigation event-root bug: workspace navigation
now matches `button[data-workspace]` instead of any descendant of `<body>`
(`body` itself carries `data-workspace` layout state). Without this fix,
clicks inside workspaces could be swallowed by navigation handling.
