# Studio V5

## V4 baseline and V5 changes

V4 already had saved-run inspection, attribution, replay, research diagnostics, a browser workstation and persistent paper accounts. Its backtest library was embedded beside the analysis surface. Home duplicated information available in other workspaces. Workers supported launch and retry, with fixed output paths and no cooperative stop request.

| Workflow | V5 implementation |
|---|---|
| Home and navigation | Home focuses on recent experiments and active work. The primary navigation contains Home, Backtests, Forward Testing, Research and Library. Library leads to the existing strategy, dataset and market tools. |
| Backtest library | A full-width run list supports search, sorting, source and archive filters, favorites and comparison of up to six selected runs. Opening a run switches to the chart workspace and creates a direct link. |
| Analysis | The portfolio equity chart uses the workspace width. Run details and selected-trade facts open contextually. A selected trade exposes its cached candlestick chart with attributed entry and exit markers. Fills remain paginated. |
| New run | The quick form opens with strategy choices and a review summary. Market, capital, and scoring sections expand as needed. Advanced and expert modes retain the existing controls. Review shows the effective output base and accepts a per-run path. |
| Research and paper trading | Research tools retain their existing routes, with comparison and custom periods available on demand. The paper account view adds a registry and daily P&L from the latest stored report. |
| Jobs | The global drawer shows stage, elapsed time, Stop for eligible workers, output location, collapsible logs, and completed results. |
| Settings | Existing appearance and workspace preferences are searchable. Storage has its own form with a default and expandable job-specific overrides. |

The navigation and feature layout use the existing HTML and vanilla JavaScript runtime, with shell overrides in `studio/static/workstation.css`. `studio/static/execution.js` coordinates storage settings and run-folder review. `studio/static/forward.js` remains the paper-account adapter. Existing charts continue to use the vendored Lightweight Charts bundle. Visual references included [Linear](https://linear.app/), [TradingView](https://www.tradingview.com/) and [Quantower](https://www.quantower.com/).

## Execution and storage

Studio keeps job records in `backtest_results/studio_jobs`. Each new job reserves a unique `studio-output/<job-id>` folder under its output base and records the location of its execution log. Run details show the saved result folder. Studio discovers completed jobs through the durable job records and reads native run indexes from the historical and configured result roots.

Open **Settings → Storage & Directories** to set locations for backtests, replay, optimization, forward accounts, exports, and execution logs. Use absolute local paths on the Studio host. On Windows, **Browse** opens the native Python folder picker when Tk is available, and **Open folder** opens Explorer. Studio asks before creating a missing folder and checks that it can read and write there.

Backtest, replay, and optimization output resolves in this order: per-run override, job-type folder, shared default, then `backtest_results`. Execution logs have an independent folder. Each job captures its output and log paths at submission. Reports and exports use the configured export folder, with a fresh subfolder for every export.

The forward folder determines where Studio creates new accounts. An account-specific folder override takes precedence. Each account continues to use its original SQLite database and Studio searches all registered databases. A clone is created in the source account's database. For CLI work on a custom account database, use the forward command's `--database` option with the path shown in the account details.

Stop writes an idempotent request scoped to the selected job. Workers check it at safe boundaries while preparing data, evaluating candidates and writing outputs. A worker owns its final status. Cancelled output can remain in the per-job folder for inspection and is excluded from the completed run catalog. Studio can run two cached workers or one cache-refresh worker. The queued state covers startup and requests beyond worker capacity are rejected. The quick worker may finish its current simulation phase before it stops. Forward processing is synchronous and remains governed by the forward instance controls. The workspace has no force-kill action.

## Operating Studio

Run `python -m quant_trading studio` from the project folder. Use the top toolbar **Jobs** button to monitor workers. Select **Output directory** in a new run to override the resolved folder.

Tests that launch jobs or change storage must use a disposable project copy. The browser scripts use `PLAYWRIGHT_CORE_PATH` and `QUANT_STUDIO_URL`. The execution audit also needs an existing writable test root in `STUDIO_TEST_OUTPUT`. Set `RUN_BACKTEST=1` for the full interaction audit. Set `STUDIO_ISOLATED_FORWARD_DB=1` for the paper-account audit when the server points to a disposable account database.

## Verification and evidence

- `python -m unittest discover -s tests -q` passed 80 tests, including queued cancellation, exclusion of output cancelled during serialization, and storage precedence and collision checks.
- The interaction audit passed 19 checks, including real quick-backtest execution, chart and trade inspection, replay, comparison, exports and live settings. Research passed 9 checks. The forward audit verified account creation, cached session processing, ledger views and lifecycle persistence in a disposable account database.
- The execution audit passed a live search stop, repeated requests, an independent worker, default and per-run output routing, job-specific replay output, and discovery of both old and newly saved runs. A second server process read the persisted cancellation, and the cancelled worker PID had exited. A separate completed search saved its leaderboard in the configured location and appeared in the Studio catalog.
- Initial Home loaded 9 API requests in the V5 capture versus 10 in V4. Market overview and dataset scans moved to their workspaces. A lightweight forward account request supplies active-account status. Single local timing samples varied, so no general speedup is claimed.
- Desktop captures and a responsive Home sweep cover the requested viewport sizes. Browser device scale factors of 1.25 and 1.5 were exercised, along with a 390 px viewport. This verifies browser responsiveness and does not measure native Windows scaling.

Before and after images are in [the audit folder](../backups/studio-v5/). Start with [V4 Home](../backups/studio-v5/before-home.png), [V5 Home](../backups/studio-v5/after-home.png), [Backtest library](../backups/studio-v5/after-explorer.png), [Analysis](../backups/studio-v5/after-analysis.png), [Jobs](../backups/studio-v5/after-jobs.png) and [Storage](../backups/studio-v5/after-storage.png). The pre-edit source is in [before.zip](../backups/studio-v5/before.zip).

## Remaining work

The existing analytics and charting routines remain in `app.js`. Separate chart and table feature modules, retained workspace tabs, saved table views, and additional long-session profiling remain open. Advanced forward processing cancellation would require a dedicated worker contract with session-boundary cancellation. Existing statistical validation capabilities are unchanged.
