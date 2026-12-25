# Studio V4 audit and implementation

This pass addressed the replay and comparison failure, the missing forward-testing workspace, the Overview layout, and unbounded fill-table rendering. It used the existing local Studio application and saved research data.

## Architecture and requirements

| Area | Source and behavior | Status and acceptance check |
|---|---|---|
| Shell and Overview | `studio/static/index.html` owns the workspace markup. `app.js` routes workspace changes and the command palette. `styles.css` provides theme variables and shared component styles. Overview uses a compact heading, direct research actions, and shorter navigation shortcuts. | Verified navigation and responsive Overview layout at 390, 1366, 1440, 1600, 1920, and 2560 px widths. |
| Backtest analysis and replay | `app.js` renders KPIs, chart instances, trade details, and fill rows. `studio/catalog.py` resolves saved files by run and rank. Replay equity now defaults to rank 1 and an explicit replay rank resolves its own saved curve. Request ordering guards the inspector during rapid run or candidate changes. | Verified saved runs, trade selection, comparisons, data tabs, replay, CSV export, and real quick-backtest execution. |
| Table performance | Fills are filtered against the complete saved set and rendered 100 at a time. Exports continue to use the underlying records. Number formatting reuses formatter instances. | A saved replay with 614 fills rendered 100 fill rows at once, down from all 614 in the original rendering path. Browser audit checked the row cap and page navigation. No whole-application timing or memory claim. |
| Charts and settings | Studio uses vendored Lightweight Charts and existing persisted preferences. Charts, settings and research interactions share the existing shell. | Existing chart, replay, analytics, and settings checks passed. Dedicated chart redesign, synchronized comparison crosshairs and expanded live preference coverage remain open. |
| Paper accounts | `studio/static/forward.js` is the workspace module. It uses `app.js` request and formatting utilities and the existing `studio/forward_api.py` routes for the registry, lifecycle, cached-session processing, reports, positions, signals, orders and fills. | Verified create, start, process a cached session, inspect ledger endpoints, pause, reload, stop and archive on an isolated database. Account history remained available after archive. |
| Research and operations | Research diagnostics and notebook use Studio's existing Python adapters. Jobs are handled by the existing subprocess worker. | Research browser audit passed all 9 checks. The interaction audit passed all 19 checks with execution enabled in a disposable copy. |

The original browser interaction audit passed 17 of 18 checks. Comparison failed because the replay equity adapter attempted to convert a missing rank to an integer. The final interaction run reported zero browser console errors, page exceptions or failed requests.

## Visual review

Desktop captures are in the local [V4 audit folder](../backups/studio-v4-20261222-232042/). The Overview now displays its saved runs and cached market snapshot earlier on screen. Forward Testing groups the account selector and creation form on the left, with lifecycle actions and session evidence on the right. The forward grid stacks on narrow screens.

- [Overview before](../backups/studio-v4-20261222-232042/before-overview.png) and [Overview after](../backups/studio-v4-20261222-232042/after-overview.png)
- [Backtest analysis](../backups/studio-v4-20261222-232042/after-backtest.png), [Market Lab](../backups/studio-v4-20261222-232042/after-market.png), [Research Lab](../backups/studio-v4-20261222-232042/after-research.png), [Forward Testing](../backups/studio-v4-20261222-232042/after-forward.png), and [Settings](../backups/studio-v4-20261222-232042/after-settings.png)

Compact panels and chart context were informed by [TradingView](https://www.tradingview.com/) and [Quantower](https://www.quantower.com/). The component references included [BoardUI](https://www.boardui.com/), [Arc UI](https://uiarc.dev/), [ARC UI](https://arcui.dev/), and [Evil Charts](https://evilcharts.com/docs). The Bilibili reference could not be opened.

## Run and verify

Launch with `python -m quant_trading studio`. Open **Forward** from the navigation rail, Overview, or command palette. Create a paper account with a start date, simulated capital, strategies, and symbols. Start it and process the next cached session. The account and ledger use the normal forward database when Studio is launched normally.

Run backend tests with `python -m unittest discover -s tests -q`. All 77 passed. Browser audits use Chrome and a test-only Playwright installation. Set `PLAYWRIGHT_CORE_PATH` and `QUANT_STUDIO_URL`, then run the scripts under `tests/frontend/`. For the forward audit, set `STUDIO_ISOLATED_FORWARD_DB=1` only when Studio points at a disposable database. Use a disposable project copy for the full interaction and research audits because they write preferences, metadata and research notes. `RUN_BACKTEST=1` also creates a real quick-backtest result in that copy.

Production files changed under `studio/static/` and `studio/catalog.py`. Tests changed under `tests/frontend/`. No runtime dependency or endpoint was added. The trading engines and saved research data were preserved. Original files are in `before-edit.zip` and `catalog.before.py` in the audit folder.

## Continuation

- Expand the backtest chart and inspector layout, workspace state restoration, keyboard coverage, and chart interaction tests.
- Expose advanced forward configuration, ingestion controls and reference-backtest comparisons where supported by the backend. This Studio workspace processes one cached session per action.
- Profile browser CPU and heap during long sessions, large trade sets, and repeated chart switches. Measure before tackling further rendering changes.
- Walk-forward orchestration and true out-of-sample folds require backend support. Studio can display existing research diagnostics.
