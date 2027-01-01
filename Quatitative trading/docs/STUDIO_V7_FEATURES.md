# Studio V7 — gated feature-by-feature changes

## Feature 1: Workspace shell and navigation — implemented, awaiting owner audit

Date: 2026-12-30. Explicit constraints: keep all existing UI colors and palette settings, preserve functionality, no separate Codex/Work tasks. Do not proceed to the next feature without Warren's approval.

Changes:
- Desktop icon rail now defaults to 52px, can expand/collapse and remembers the choice in a new local browser storage key (`studio.rail.v7`). The original `studio.rail` key is left intact for rollback. Smaller desktop viewports retain the responsive compact rail.
- Persistent top workspace tabs (Home, Chart, Backtests, Research, Forward, ML, Library) with active-route state. Chart is also directly accessible from the left rail. Existing routes, search, jobs, command palette, settings and current layout controls are retained.
- React + TypeScript component `studio/frontend/src/workspace-shell.tsx` is built into the existing Vite bundle. `studio/static/workspace-shell.css` controls layout only, using existing color tokens. No existing theme, appearance settings, seven CSS files, backtesting/forward/ML engine logic, or saved results were edited.

Edited originals backed up before changes: `studio/static/index.html`, `studio/static/app.js`, `studio/static/panels.js`, `studio/frontend/src/index.tsx`, `studio/static/react/studio-react.js`, `tests/frontend/react_entry_audit.mjs`. Backup folder: `backups/studio-v7-workspace-20261230-174840/`. New files: `studio/frontend/src/workspace-shell.tsx`, `studio/static/workspace-shell.css`, this log. The backup contains review screenshots of rendered current Market Lab at 1440 and 1024 widths; screenshots were captured before the small final adjustment restoring the icon-only brand at 1024.

Validation: regression first failed on old 212px rail; passed with implementation. TypeScript/Vite build, 13 React checks and real Studio entry audit pass. Entry audit verifies compact rail, expansion/collapse persistence, unchanged computed color tokens, active workspace links and no page overflow at 1024px; existing library/favorite, mock cancellation, forward ledger and lazy ML checks remain passing. Read-only visual review with existing saved theme (`midnight`) displayed a 52px rail and 1038px chart at 1440x900, no overflow at 1024. No Python edits, commits or pushes. No actual job writes in browser audit.

Audit: refresh Studio, try top tabs and rail toggle, verify current custom colors. Feature 2 is not started. Once approved, implement compact chart-first Market Lab header/toolbar and dock secondary heatmap/breadth content, using current colors.
## Feature 2: Chart-first Market Lab — implemented, awaiting owner audit

Date: 2026-12-30. Feature 1 was approved before starting. No palette/theme/market data or execution changes.

Changes:
- Compact Market Lab header retains cached-data disclosure, current snapshot and history refresh. The chart and universe list occupy the available desktop height; chart canvas observes width and height, preserving interaction when the dock opens.
- Symbol shortcut focuses the existing universe search (and expands it if collapsed); timeframe switching remains unchanged. SMA20, SMA50 and Volume now have independent view-only toggle controls; global settings and saved preferences remain unchanged, and footer reports active overlays.
- Benchmarks, 20-day sector heatmap and industry leaders are retained in the collapsible bottom breadth dock, closed by default. Opening it resizes the chart above, and benchmark/sector selection is still functional. Responsive stacked layout remains available at narrow widths.
- Existing theme, CSS palette tokens, chart series colors, providers and API endpoints unchanged. No Python, React bundle, engine, or database edits in this feature.

Originals backed up before editing: `studio/static/index.html`, `studio/static/app.js`, `tests/frontend/react_entry_audit.mjs`, and this log in `backups/studio-v7-market-20261230-175334/`. New scoped stylesheet: `studio/static/market-workspace.css`. Review screenshots `chart-first.png`, `breadth-dock.png`, `market-1024.png` are in that folder (before final duplicate chevron removal and live overlay-footer refinement).

Validation: audit initially failed because the breadth dock did not exist; after implementation, `npm --prefix studio/frontend test` passes all 13 component checks and the actual entry-point audit (mocked writes), including chart size, dock resizing, benchmark selection, symbol search, range changes, overlays, exact unchanged theme variables and other workspace regression tests. JavaScript syntax check passed. A real read-only visual check using saved midnight theme measured chart height 678px at 1440×900 vs 470px before, and 470px with breadth dock expanded; at 1024×768, chart height 546px and no horizontal overflow. No Codex/Work tasks, commits or pushes.

Awaiting Warren's audit. Feature 3 (compact Run Inspector) has not started.
## Feature 3: Compact chart-first Run Inspector — implemented, awaiting owner audit

Date: 2026-12-30. Feature 2 was explicitly approved. No UI color, theme settings, result semantics or trading engine changes.

- Run header now shows a compact strategy identity (first two strategies plus remaining count), full original strategy string in the tooltip and every strategy in Run details. The run ID, source/status, candidate information, creation date, artifact count and quick-run origin remain available. Export report and Trades CSV are grouped in the Export menu; existing actions and IDs retained.
- Densified existing KPI and chart toolbars without changing numbers, units, colors or settings. In the default Focus layout, a full-width, auto-sized chart grows to fill the available viewport when the blotter is collapsed, and reduces when the blotter opens. Explicitly resized, floating, split and other saved layout presets retain existing sizes. Zen controls and chart synchronization remain intact.
- The collapsed trade dock remains visible without scrolling at tested desktop widths. User can expand it to inspect trades/fills/analytics; no tab or action was removed.

Originals backed up before changes in `backups/studio-v7-inspector-20261230-175926/`: `studio/static/index.html`, `studio/static/app.js`, `studio/static/panels.js`, `tests/frontend/react_entry_audit.mjs`, this log. New scoped stylesheet `studio/static/run-inspector.css`. Review screenshots `focus-final.png`, `blotter-final.png`, `inspector-1024-final.png` (1024 capture is from before final 25px responsive chart reduction) saved in the backup folder.

Verification: failing regression first proved long strategy labels not abbreviated; an additional regression caught the collapsed dock below the fold, then passed after adjusting default chart height. All 13 component checks and real entry-point audit pass, including full strategy stack, export options, candidate selection, collapsed dock visibility at 1440/1024, opening/closing blotter and unchanged computed color tokens. Read-only render with real saved data and midnight theme: at 1440×900, header is 60px and equity chart 477px tall with collapsed dock visible; expanded blotter reduces chart to 302px. No Python or React bundle changes, commits, pushes or separate tasks.

Awaiting Warren's audit. Feature 4 (panel interaction refinements) remains untouched.
## Feature 4: Panel interactions, resize and maximize — implemented, awaiting owner audit

Date: 2026-12-30. Feature 3 was explicitly approved. No palette, data, or engine changes.

- Existing Equity, Candles, Comparison and Blotter headers have a Maximize/Restore button; double-clicking a non-interactive part of the panel header also toggles it. Escape restores. Maximize is temporary, does not change stored panel dimensions, visibility, collapsed state or preset, and resets when opening another run, switching layout or leaving the inspector. A maximized collapsed blotter can be read without saving it expanded.
- Existing panel corner resize grips are available in ordinary view for height changes. Edit layout retains width + height resizing. Drag changes only the selected panel, double-click grip or keyboard Home returns its height to automatic sizing, Up/Down adjust it in steps. Width remains unchanged outside Edit layout. Focus and floating/custom presets are preserved.
- Temporary maximize uses existing chart canvases and resize observers; no page reload or second API run is required. Places, existing chart/marker colors, CSS tokens, data and trading behavior remain unchanged.

Originals backed up before edits in `backups/studio-v7-panels-20261230-180641/`: `studio/static/panels.js`, `studio/static/run-inspector.css`, `tests/frontend/react_entry_audit.mjs`, this log. Read-only real-data screenshots `terminal-split.png`, `maximized-equity.png` and `restored-split.png` saved in that backup folder.

Validation: audit first failed on missing maximize control, then all 13 component checks and real Studio entry regression passed. Tests cover explicit button, double-click heading, Escape, stored layout equality, drag height outside Edit layout preserving width, reset Home, restoring a custom height, temporary collapsed blotter expansion and previous feature checks. Actual saved run in Terminal preset: Equity panel 694×424 px before, 1388×652 maximized, 694×424 restored; saved layout JSON equal and adjacent Candles panel restored. JS syntax passed. No Python/React bundle changes, commits, pushes, or separate Codex tasks.

Awaiting Warren's audit. Feature 5 (optional synchronized chart navigation) is not started.

## Feature 5: Optional linked equity and candle charts — implemented, awaiting owner audit

Date: 2026-12-30. Feature 4 explicitly approved. This completes the agreed five-feature sequence, pending final audit.

- Link charts in the Run Inspector toolbar is off by default and remembers its independent browser preference. In Terminal layout, equity and candle ranges synchronize in either direction by actual dates, not bar indexes; non-overlapping dates are ignored and a missing trading date does not fabricate a crosshair or price. Drawdown remains synchronized with portfolio equity.
- Wheel/pan navigation and linked hover readouts use each chart's own series value. Recipient updates cannot echo back into the initiating chart. Turning linking off restores independent navigation, and loading a new symbol or run cleans up previous chart subscriptions.
- No CSS changes, theme or palette edits, stock data changes, Python, trading engine, React build, commits or pushes. No separate Codex/Work tasks.

Originals verified and backed up before changes in `backups/studio-v7-chart-link-20261230-181246/`: `studio/static/panels.js`, `studio/static/app.js`, `studio/static/index.html`, `tests/frontend/react_entry_audit.mjs`, this log. Real midnight-theme screenshot: `linked-terminal.png`.

Verification: first regression failed on missing link button, then all 13 component checks and actual entry audit passed. Browser tests cover default off, two-way dates with different bar counts, missing-date crosshair clearing, bidirectional crosshair readouts, real wheel zoom, symbol rebuild, turning linking off and all prior features. JS syntax checks passed. Read-only real saved run: both charts initially 2024-12-30 to 2026-12-29, both zoomed to 2025-02-12 to 2026-12-04; stationary crosshair matched on 2026-02-25 and moved crosshair matched on 2026-04-01. Computed palette unchanged.

Awaiting Warren's final feature audit.

## Approved palette refresh — implemented

Date: 2026-12-30. Warren explicitly requested replacing all seven former built-in themes with these three new presets after the five-feature redesign.

- Graphite Ember (default): background #101114, panels #191B20, accent #E8A35D.
- Deep Navy: background #0D111B, panels #161E2C, accent #739DF5.
- Carbon Teal: background #101516, panels #192123, accent #49B8AD.
- All three include consistent #E4E6EB text, #35B98A gain and #E06370 loss, matching chart surfaces, grids, candles, wicks, and distinct trade-marker colors. Existing China/international convention and individual color fields remain. Accent glow defaults off.
- Palette-only migration updated the actual active preferences from midnight to Graphite Ember. Verified only color/theme/version keys changed; layout, jobs, formatting and engine settings retained. Previously saved custom theme names remain, and legacy color values migrate on selection. No engine, chart interaction, or React bundle changes.

Backups of every edited original, including actual preferences, under `backups/studio-palettes-20261230-183422/`. Changed `studio/preferences.py`, `studio/static/app.js`, `index.html`, `ledger-tokens.css`, `ledger-shell.css`, `manifest.webmanifest`, `tests/test_studio_features.py`, `tests/frontend/react_entry_audit.mjs`, active `backtest_results/studio_preferences.json`, and this log. Screenshots: `graphite-ember.png`, `deep-navy.png`, `carbon-teal.png`, `theme-settings.png`.

Verification: red-green tests for defaults, exactly three presets, migrating earlier preference versions, preview tokens, and theme persistence. All five preferences tests, all 13 frontend component checks and entry browser audit passed. Real saved-run Terminal visual check verified all three palettes and unchanged chart bounding box. Full Python suite: 153 of 154 passed; the unrelated pre-existing `test_strategy_priorities_are_unique` fails (13 priorities, 12 unique). No separate Codex/Work tasks, commits or pushes. Restart the Studio server to load updated Python preference validation before saving new themes.
