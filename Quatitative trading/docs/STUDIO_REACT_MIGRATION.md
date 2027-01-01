# Studio React migration — 2026-12-30

## Scope
Incremental migration, not a visual redesign or execution-engine rewrite. The existing HTML shell, CSS tokens, layouts, chart library, Python routes, paper-trading controls and saved-result formats remain in place. React owns the main dynamic result surfaces while existing controllers still own navigation, forms, charts and backend interactions. Further route-level migration can replace those controllers without changing the interface. This deliberately avoids a risky 12,000-line all-at-once rewrite.

## Architecture
- `studio/frontend/`: React + TypeScript + Vite; pinned dependencies and lockfile. `src/components.tsx` owns runs, jobs, leaderboard and fills. `src/workspaces.tsx` owns forward-testing registry, metrics, ledger, and ML prediction table.
- `src/index.tsx`: small mount/unmount boundary for the existing controllers, with TanStack Query Core deduplicating in-flight inspection requests and allowing cancellation of superseded requests. No persistent cache of large run responses.
- `studio/static/react/studio-react.js`: built production browser bundle (included locally, no Node runtime needed to launch Studio). Vite outputs into this dedicated directory and never clears the existing static directory.
- Existing UI classes, controls, event data attributes, CSS and Lightweight Charts remain unchanged. ML JavaScript loads only when its workspace first opens. No new backend framework or database.

## Existing files edited (originals backed up)
- `.gitignore`: ignore only `studio/frontend/node_modules/`.
- `studio/static/index.html`: replace eager ML script tag with the built React bundle.
- `studio/static/app.js`: render runs/jobs/leaderboard/fills via typed React components; cancel/deduplicate run inspection requests; lazy-load ML.
- `studio/static/forward.js`: React metrics, registry and ledger (same controls, requests and rendering states).
- `studio/static/ml.js`: React sortable prediction grid, unmount before its legacy parent is replaced.
- `studio/catalog.py`, `studio/analytics.py`: reuse one resolved run per inspection rather than scanning the catalog three times. Keep all result computations/API response shapes unchanged.
- `tests/test_studio_v6.py`: verify one resolution per selected candidate while retaining artifact assertions.
- `tests/test_trade_inspector.py`: supply a resolved-run mock for the existing unsaved-fill test; assertions unchanged.

## New files
- `studio/frontend/package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `src/index.tsx`, `src/components.tsx`, `src/workspaces.tsx`
- `studio/static/react/studio-react.js`
- `tests/frontend/react_migration_audit.mjs` and `react_entry_audit.mjs`
- This migration log.

## Backup / rollback
Originals of all edited existing files are in `backups/studio-react-20261230-172633/`: `studio/` snapshot, `.gitignore`, `test_studio_v6.py`, `test_trade_inspector.py`. Backup matches for modified Studio files verified before editing; full directory copying skipped unrelated Windows-reserved `studio/ml/auxiliary.py`, which was not edited. Restore only files edited in this migration from those copies, not the entire repo or backup folder. New frontend and test files can be retained separately or removed by the user after restoration. No git commits, resets, or pushes were performed; existing uncommitted work was preserved.

## Development and checks
From project root: `npm --prefix studio/frontend run build` and `npm --prefix studio/frontend test`. Existing launch command unchanged: `python -m studio.server`. The browser audit starts an isolated loopback server and mocks write operations; no real jobs, saved account changes, or real trades are submitted by the audit.

- TypeScript + Vite production build passed. Browser component audit: 13 checks passed.
- Real Studio entry audit passed for library selection, favorite, mocked job cancellation, forward ledger, and lazy ML script. This validates behavior; not a pixel-by-pixel visual comparison or exhaustive validation of every legacy workspace.
- Python: 151 of 152 tests passed. Existing unrelated `test_strategy_priorities_are_unique` fails (priority 10 shared by `OpeningGapStrategy` and `BullishSellingStrategy`). Execution/strategy code was not changed.
- Warm-cache lookup-only measurement on local catalog of 21 runs: one catalog resolution median 60.6 ms vs three resolutions 184.6 ms (three samples each). This measures the lookup portion only, not total inspection/UI latency. No claim of a measured overall app speedup.

## Next migration boundaries
Continue with inspector charts and route-local state, run editor/settings, remaining research/market/dataset views and ML configuration/other panels. Retain the existing UI and API behavior; profile browser render time and API response size before enabling table virtualization or more aggressive caching. Avoid rewriting frontend and backend at the same time.


## 2026-12-31 production entry cutover

The former separate classic controller scripts are no longer included by `studio/static/index.html`. The live frontend starts from the Vite ESM entry `studio/frontend/src/main.ts` and is served by the existing Python HTTP server. No Node process or CDN is needed after building.

- `src/app/StudioShell.tsx` and `layouts/`: single React shell and workspace page markup.
- `src/app/WorkspaceController.ts`: route transitions, current workspace and opening route controllers.
- `src/app/StudioRuntime.js`: remaining scoped native control adapters for the shell, workbench forms and existing imperative browser APIs. It is bundled, not a separately loaded classic script. This remains JavaScript; a fully declarative rewrite of these adapters is not claimed.
- `src/features/`: typed workspace controllers and React presentation, including Forward, Research, Inspector, Market, Library, settings, jobs and ML. The ML workspace implementation and views are lazy-loaded in a separate hashed ESM chunk.
- `src/api/`: same-origin HTTP, decoded run identity, cancellation and query coalescing. Python owns market, trading, and model computations.
- `src/ui.tsx`: single-root presentation adapters; the component-only IIFE generated by `vite.test.config.ts` is under ignored `frontend/dist-test` and only used by independent tests.

Build locally: `npm --prefix studio/frontend run build`. Test entry: `npm --prefix studio/frontend test`; isolated component tests: `npm --prefix studio/frontend run test:components`. Actual integration and Python tests should be run through `tests/frontend/fixtures/isolated_studio.py`, not against production accounts or outputs.

The old static source files and checkpoints are retained for rollback. Do not load them beside the ESM entry. Detailed progress, test outcomes and limitations remain in `docs/STUDIO_REACT_COMPLETE_PROGRESS.md`.
