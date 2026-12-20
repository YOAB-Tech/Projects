# Interaction Debug Audit

Date: **2026-12-20**

Pre-fix backup:
`backups/workspace_before_interaction_debug_20261220_183639.zip`

## Result

- Static interactive definitions inspected: **133**
  - 89 buttons
  - 30 inputs
  - 13 selects
  - 1 textarea
- Dynamic interaction families inspected: navigation, runs, favorites, trade
  rows, market rows, sectors, datasets, strategy cards, configuration forms,
  presets, exports, charts, replay, analytics, optimization, comparison,
  settings, layouts and job activity.
- Browser scenarios run against the real local server: **19**
- Passing after fixes: **19 / 19**
- JavaScript page errors: **0**
- Console errors: **0**
- Failed network requests: **0**
- Defect groups fixed: **5**
- Interactive controls advertised in the UI that remain non-responsive: **0**

## Root causes fixed

### 1. Workspace selector swallowed delegated clicks

`showWorkspace()` stores the active page in `<body data-workspace="home">`.
The global click handler previously used:

```javascript
target.closest("[data-workspace]")
```

Every click without an earlier handler matched the body and returned. That
blocked command-palette actions, tabs, dataset filters, replay, exports,
presets and other controls sharing the delegated click handler.

Fix: navigation now matches only real controls:

```javascript
target.closest("button[data-workspace], a[data-workspace]")
```

### 2. Content Security Policy blocked inline chart and preference styles

The server's CSP used `style-src 'self'`, which blocked protected inline styles
used by the chart library and runtime preference variables. The CSP now keeps
`script-src 'self'` strict while allowing inline styles:

```text
style-src 'self' 'unsafe-inline'
```

### 3. Settings called a nonexistent compare renderer

When comparison data existed, settings preview/save called
`renderCompareChart()`, which did not exist. This threw inside the settings
save path and left the modal open.

Fix: it now calls the existing `renderCompareResults()` renderer.

### 4. Product preset actions did not refresh the preflight summary

Select All/Clear updated checkboxes but left the summary showing the old
product count.

Fix: `handleProductToolbar()` now calls `renderQuickSummary()` after updating
the selection.

### 5. Default capital failed native numeric step validation

The cash input used `min=1 step=1000`. The default `100000` was therefore not
on the allowed step sequence. Native form validation stopped submission before
the shared JavaScript submit handler could run.

Fix: cash uses `min=1 step="any"` and the validated worker remains responsible
for positive-capital checks. Native invalid events now also produce a visible
toast instead of failing silently.

## Interaction inventory

| Element family | Expected behavior | Verified result |
|---|---|---|
| Rail workspace buttons | Open Overview, Market, Backtests, Compare, Strategies, Datasets | Working |
| Top Guide and Settings | Open correct modal; close buttons/Escape work | Working |
| Command palette | Open, filter commands/symbols/runs and execute | Working |
| Run explorer | Search, sort, source filter, favorite, open | Working |
| Run notes/tags/archive | Persist as separate metadata; no result mutation | Working |
| Market controls | Range, symbol, benchmark, search, sort, sector selection | Working |
| Dataset controls | Search, type/quality filter, launch symbol chart | Working |
| Strategy library | Search, type filter, defaults/ranges, use in quick test | Working |
| Quick form | Modes, products, strategies, engine fields, score, live summary | Working |
| Quick presets | Save, load, export JSON, import JSON, delete | Working |
| Run inspector tabs | Trades, fills, analytics, optimization, leaderboard, configuration, files | Working |
| Trade inspector | Search/filter, select, previous/next, cached-price markers | Working |
| Analytics charts | Benchmark, rolling return, exposure, heatmap, distributions | Working |
| Replay controls | Play, pause, step, jump, speed, slider and fill history | Working |
| Export actions | Run JSON, trade CSV, comparison CSV download real files | Working |
| Compare | Select runs, normalized equity, drawdowns, metrics, configs | Working |
| Settings | Theme, fonts, colors, spacing, chart defaults and runtime facts | Working |
| Saved layouts | Browser-persistent named layouts, restore and delete | Working |
| Activity drawer | Open/close, list jobs, log tail, retry failed request | Working |
| Real Quick Backtest | Submit validated form, start worker, show job, open result | Working |
| Panel/sidebar controls | Collapse/expand panels, resize and persist sidebar | Working |

## Automated browser test

The reusable audit is:

```text
tests/frontend/interaction_audit.mjs
```

It uses a temporary `playwright-core` installation and the existing Chrome; it
does not add a runtime dependency. Run:

```powershell
$env:PLAYWRIGHT_CORE_PATH="$env:TEMP\quant-studio-playwright\node_modules\playwright-core"
$env:QUANT_STUDIO_URL="http://127.0.0.1:8765"
node tests/frontend/interaction_audit.mjs
```

Set `RUN_BACKTEST=1` to include the real one-stock worker workflow.

The real-backtest test launched `/api/jobs/quick`, executed the existing
engine, observed the completed worker state and loaded its result into the run
inspector. Its test-created job and result files were removed after
verification.

## Unavailable capabilities

These are not shown as dead buttons. They are documented as unavailable because
the current saved backend data cannot support them truthfully:

- Exact bar-by-bar signal replay (no historical signal snapshots or intraday
  bars are stored). Daily saved-portfolio playback is implemented instead.
- Per-trade exit reason (not present in `operations.csv`).
- Short-side analytics (current strategies produce long trades only).
- Native Excel/Parquet/PDF report generation (JSON and CSV exports are
  implemented).
- Historical-result deletion (archive metadata is reversible and preserves
  every original file).
- Unsafe forced worker termination (job cancellation cannot be guaranteed to
  leave the immutable run registry consistent).

## Files changed

- `studio/static/app.js`
  - scoped navigation selector
  - corrected compare renderer reference
  - preflight refresh for product toolbar
  - valid capital input constraints
  - visible native-validation feedback
- `studio/server.py`
  - CSP permits protected inline styles while keeping scripts self-only
- `tests/frontend/interaction_audit.mjs`
  - reusable end-to-end browser interaction coverage

No visual redesign, engine rule, strategy logic, configuration default,
database content or historical result was changed by this debugging pass.
