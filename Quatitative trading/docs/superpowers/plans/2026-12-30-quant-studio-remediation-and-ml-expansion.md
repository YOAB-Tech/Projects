# Quant Studio — combined engineering remediation and configurable ML forecast plan

**Date:** 2026-12-30. **Local checkout inspected:** `studio-v6-replay-scope`, HEAD `567161a`, with newer uncommitted changes. References below describe the working tree, not GitHub.

**Goal:** Preserve every original audit repair and extend ML with configurable outputs, arbitrary validated session horizons, opening-time forecasts and a safe read-only prediction interface for research strategies. Correct research/data/model integrity before declaring forecasts usable.

**Revision:** 2026-12-30 23:26+08 request; this combined file supersedes the original plan for execution. Original plan retained unchanged. No source code modified. MLX design and task prompts are inserted after 4A. No separate task or strategy implementation authorized.

**Architecture:** Keep the Python engine, existing REST API, background workers, hybrid React/TypeScript + legacy JavaScript frontend and approved appearance. Repair each correctness seam first; then consolidate responsibility only where tests establish equivalence. Existing model families: PyTorch GRU and LightGBM; existing data: pandas/NumPy, SQLite, immutable model files.

**Spec:** Warren's supplied engineering audit, 850 lines (`Pasted text.md`), checked against actual local code, deterministic in-memory tests and read-only QA artifacts. This plan is the only new file. No source, config, models, results or databases were edited during planning.

> **Execution contract:** Implement only a task Warren explicitly authorizes. Use a test-first inline workflow, not additional Codex tasks or subagents without permission. Stop after each task for audit and approval. Tasks below are independently checkable; do not execute the entire plan at once.

## Global constraints

- **Excluded:** STR-01 and STR-02 from the report. Never change Bullish Selling, OutsideBarReversal, individual strategies, registration, priorities, strategy parameters, signal behavior, position sizing or fill logic. The known excluded `test_strategy_priorities_are_unique` baseline failure is not to be repaired or hidden. Generic date handling, recovery and eventual offline score integration are not strategy changes.
- Preserve all existing code and user changes, approved Studio layout, themes, panel navigation and chart interactions. Only minimal additive UI changes for correctness disclosures. No cosmetic rewrite.
- Before each authorized edit: record branch, HEAD, scoped status and exact intended files. Backup each original under timestamped `backups/`, verify hashes. No reset, checkout, broad formatting, source/result deletion, dependency upgrades, commit, push, live setting changes or separate tasks without approval.
- Fixtures only: temp DBs, isolated dataset/model/worker roots, mocked vendors and small deterministic CPU tests. No live refresh, actual trading, expensive training or writing to production databases/models/results. No bypass of checksum/version/implementation guards.
- Version affected feature/data/target/split contracts and cache fingerprints; never rewrite or silently recertify legacy artifacts. Keep them inspectable with truthful legacy/unverified labels. A cache miss or incompatible artifact must fail clearly, not silently substitute current data.
- Keep actual trading-session horizons, data availability cutoff, label realization date, model-ready cutoff and evaluation date distinct. No future observations in features; no selection on locked test; no fabricated dates, returns or historical vintages.
- Red test, minimal implementation, green targeted + relevant integration tests, scoped diff review, short change log, backup/rollback and approval gate per task. Prefer simple existing patterns, bounded memory and exact evidence. No new Transformers/RL architectures.

### Master prompt (copy once)

```text
Act as my senior Python/quantitative software engineer. Read docs/superpowers/plans/2026-12-30-quant-studio-remediation-and-ml-expansion.md. Follow the integrated dependency order. MLX-1 is the only target abstraction; later optional research targets extend it. The opening clock must never use current-session close/high/low/volume, and the Python/HTTP score API is read-only research, not order execution. Implement ONLY the task I authorize; verify it against current code. Use existing architecture, minimal changes and deterministic red-green tests. Back up each edited original, verify hashes and preserve dirty working tree. Never change strategy implementations or registration, particularly Bullish Selling and OutsideBarReversal; do not fix the excluded strategy priority test. Keep UI colors, layout and functionality. Isolate tests from real databases, saved runs, models, network and jobs. Version incompatible data/model contracts; preserve old evidence. Report exact files, tests/results, backup/rollback and remaining risks. Stop for my audit and approval before next task. No separate agents/tasks, commits, pushes, extra refactors or real training without my authorization.
```

## Evidence register: audit claims matched with working-tree code

R = independently reproduced here; C = current code/actual artifact confirms mechanism, but not full end-to-end reproduction; I = investigate, not established defect. Each line maps to a task.

| ID | Finding | Independent verification | Task |
|---|---|---|---|
| ML-01 | Period overrides erased | R: window 5/17/9999 all normalize to {}, no period error, fingerprint 2563092bd88e… identical | 1A |
| ML-02 | Mutable CPU checkpoint | R: snapshot of CPU weight 1 changed to 9 after live weight update; copy=False | 1B |
| ML-03 | Fundamental revision leakage | R: later EPS revision 9 with same availability rewrites 2024-04-30 EPS 1→9 | 2A |
| ML-04 | Future-trained historical forecasts | C: predict only checks span start; QA GBM trained through 2025-09-05, validation through 2025-10-21, test begins 2025-10-23 | 1C, 2E |
| ML-05 | Fold stride error | R: 40/40 → 80; 10/40 → 50; 25/25 → 50; 700-session case starts 393,473,553 | 1D |
| ML-06 | Mutable inference universe | C: fallback rebuilds with current universe name, transforms before filtering | 2D |
| ML-07 | Beta ddof mismatch | R: identical asset/market returns → 1.0169492 | 1F |
| ML-08 | Warmup underspecification | R: MACD declared 28, first finite 33; volume trend declared 23, first finite 39 | 1F |
| ML-09 | Zero forward fill | R: _align_panel(...,0) raises ValueError; aux same pattern | 1F |
| ML-10 | Quarantine disagreement | R: disabled quarantine preview 16 sessions, prepare 15 | 2B |
| ML-11 | Benchmark changed by future data | R: 10-date index selected, extend to 20 dates → fallback | 2C |
| ML-12 | Aux falsely ready | C: partial with positive rows qualifies, no field/span check | 2F |
| ML-13 | Sync reports successful despite errors | C: worker logs/discards source errors, marks completed | 2F |
| ML-14 | Unverified artifact hashes | C: train computes SHA256 but loader reads files directly | 2E |
| ML-15 | Stale dataset preview | C: service selects latest modified manifest before matching current fingerprint | 1E |
| DQ-01 | Adjusted price discontinuity | R: QA dataset 88e895b5576f… 300308.SZ 2024-04-30 184.3708649 → 2024-05-06 129.5093079, -29.7561%; reason I | 2G |
| BT-01 | Explicit historical end overwritten | R: 1y ending 2023-12-29 with cutoff 2025-06-05 resolves to 2024-06-05–2025-06-05 | 1G |
| SEARCH-01 | Narrowed resume fails | C: engine rebuild set selected from all cached leaders before active subset, winner engine can be None | 3A |
| SEARCH-02 | Partial output blocks resume | C: leaderboard written first; existence alone judged completed | 3B |
| SEARCH-03 | Order-sensitive inputs hash alike | R: A,B vs B,A mapping same config digest; stored ordered groups not enforced consistently | 3C |
| SEARCH-04 | Late cancellation misreports completion | C: worker checkpoints after runner already publishes | 3D |
| STUDIO-01 | Job list sorted lexically by opaque ID | R: 30 old ML IDs hide newer ordinary completed job | 1H |
| EVAL-01 | Calibration uses same selection validation | C: train calls empirical residual quantile on best validation predictions | 4A |
| EVAL-02 | Model utility not established | R: recalculated errors for all four QA test CSVs, saved rank IC checked | 4B–D |

**Nuances:** Vendor update timestamps do not alone prove financial value changed. Controlled revision does prove the risk. Price gap is a flag, not proof of invalid corporate-action handling. Prior audit replayed 3,332 prediction rows with near-identical reload outputs; I did not repeat that expensive replay. CPU alias does not establish that old CUDA-trained artifacts are affected.

QA directory `backups/studio_ml_20261228_230012/qa/ml-root/models`: four artifacts, 833 rows each, 49 sessions × 17 stocks. Recomputed errors in %:

| Model | MAE | RMSE | Rank IC (manifest) |
|---|---:|---:|---:|
| Zero baseline | 1.70909 | 2.34965 | N/A |
| GRU 1 | 1.73478 | 2.37580 | -0.002851 |
| GRU 2 | 1.72773 | 2.35078 | -0.066126 |
| GBM 1 | 1.71396 | 2.34412 | 0.017407 |
| GBM 2 | 1.71396 | 2.34412 | 0.017407 |

No dependable predictive advantage established. Do not tune to these test results.

## Roadmap and audit gates

0 baseline → 1 immediate fixes → 2 PIT/frozen data/artifacts → 4A independent calibration → MLX-1 target contract → MLX-2 direct labels/training → MLX-3 opening-time scoring → MLX-4 research API → MLX-5 Studio controls. Phase 3 search recovery is still required for the original audit, but independent of the MLX feature path. Optional 4B/4C/4D research targets/metrics/experiments follow the shared MLX target contract; 5 targeted architecture and 6 optional offline integration remain separately approved. Do not redo fixed issues; verify current code first. Tasks 1C and 1B are urgent safety/correctness. No serious research using affected artifacts before relevant gates pass.

### Task 0 — Baseline, read-only

- [ ] Read docs/MACHINE_LEARNING.md, studio/ml/__init__.py, source anchors and existing tests. Record local git status, Python/NumPy/pandas/Torch/LightGBM versions, feature/schema versions. Existing test baseline from prior palette work: 153/154 passed, one excluded priority failure; re-establish targeted baseline.
- [ ] Run `.\.venv\Scripts\python.exe -B -m unittest tests.test_studio_ml -v`; note existing testing gaps (13 ML tests cover config/metrics/preprocessing, not integration seams). Use temporary roots and fixture commands only, no writes to live cache.
- [ ] Define scoped backup paths and version impacts before implementation. Return next task proposal; stop.
**Prompt:** Execute Task 0 only; no source changes. Establish baseline, exclusions and backup plan.

## Phase 1 — Immediate corrections

### 1A (P0) — Dynamic feature parameter round-trip and effective fingerprint (ML-01)
**Where:** studio/ml/schema.py:219–247 _deep_merge/normalize_config; empty default periods map drops dynamic keys. features.py:160–209 resolved_params/period_validation_errors/warmup, dataset.py:82–113,318–331,388–401; train.py:636–641; service.py:200ff and ml.js plan/config/train.
- [ ] Red: normalize ret_5d.window=17 preserves value; 5 vs 17 effective fingerprints differ; 9999 raises actionable period validation error after normalize. Unknown/malformed keys must be rejected or explicitly ignored per contract, not silently accept invalid known feature params. Equivalent defaults fingerprint same.
- [ ] Extract raw dynamic periods from input before merging allowlisted keys. Validate known selected feature IDs, supported parameters, numeric ranges/cross-param rules. Resolve defaults consistently; ordered feature/channel IDs and effective params drive fingerprint, no phantom overrides for unselected features.
- [ ] Persist effective parameter values + version in dataset/model manifest; bump incompatible feature/cache version. Test config service/preset round-trip, preview/prepare/train ID match; on deterministic closes 17-day feature equals close[t]/close[t-17]-1, differs from 5. Direct validate-only test insufficient.
**Files/tests:** schema, features, dataset, train/service only if required; tests/test_studio_ml.py or tests/test_ml_config_roundtrip.py.
**Prompt:** Implement only 1A. Repair dynamic feature overrides and effective fingerprints through normalized config, service, preparation and training. Add deterministic red-green test, version cache, stop.

### 1B (P0) — Immutable CPU checkpoint and published model identity (ML-02)
**Where:** models.py:95–110 state_dict_to_numpy/load_gru_weights; train.py:237–289 stores in-memory best snapshot then restores.
- [ ] Red CPU Linear/GRU: snapshot weight=1; optimizer/in-place update to 9; snapshot must remain 1. Controlled small training where best epoch precedes final, saved validation predictions/loss vs restored model.
- [ ] Copy arrays independently no matter device (float32, shapes/keys intact). Restore exact best epoch in eval/no-grad. Verify restored validation predictions using same rows, preprocessor, target standardization and monitoring rule before publication, tolerance e.g. CPU atol/rtol 1e-6. Fail on mismatch; metrics, calibration, importance derived from restored model. Preserve best checkpoint on early stop/cancel, don't publish cancelled staging.
- [ ] NPZ round-trip allow_pickle=False, strict tensor shapes; CPU mandatory, CUDA optional. Old CUDA models not presumed defective.
**Files/tests:** models.py, train.py; tests/test_ml_checkpoints.py.
**Prompt:** Implement 1B only: independent best CPU snapshot and verified restored validation predictions before publication. Deterministic cheap training test, no expensive GPU run.

### 1C (P0) — Prediction eligibility and explicit diagnostics (ML-04)
**Where:** inference.py:89–115,199–225; train.py:904–916 saves split dates, service.py:365, api.py, static/ml.js:3395,3458.
- [ ] Red using QA-like split: 2025-01-02 training date blocked as normal forecast; selection validation date diagnostic; purge/gap date unavailable; locked test only eligible when all prior training/model-selection label outcomes observable. Future dates and non-sessions rejected, not snapped.
- [ ] Define pure classification helper with enum in_sample_diagnostic, selection_diagnostic, purged_or_unavailable, historical_oos, forward, unverified_legacy; include eligible_for_research, reason. Use latest training and selection **label-end** session, not merely last feature row, plus calibration cutoff when added. Legacy incomplete metadata fail closed for ordinary research; diagnostics explicit opt-in and clearly labelled. Distinguish simulated historical model availability from actual wall-clock artifact creation.
- [ ] Persist classification/cutoff/eligibility in API, registry, CSV, UI and model manifest. Test horizon 1/5, exact boundary, legacy, gap, true OOS and forward date. Do not claim selected session close alone guarantees valid historical prediction. Rolling model snapshots later phase 6.
**Files/tests:** inference, train, service/api and UI minimally; tests/test_ml_prediction_eligibility.py.
**Prompt:** Implement 1C safety gate first. Block future-informed normal forecasts; distinguish diagnostic from OOS and forward in API/UI/export using actual label/model-ready cutoff.

### 1D (P0) — Exact walk-forward step (ML-05)
**Where:** dataset.py:547–621, especially 605 val_end_fold=val_start_fold-step-1; train.py:668–707,765–770 concatenates fold outcomes.
- [ ] Red 700-session synthetic manifest, horizon1, 3 folds: 40/40 actual starts difference 40, 10/40 difference 40, 25/25 difference 25, 40/10 overlapping. Assert locked test unchanged, train labels end before validation, prior labels purged horizon+embargo.
- [ ] Build from final valid pretest end using previous_val_end=current_val_end-step. Explicitly report requested/realized folds and why partial count or reject insufficient history. Maintain chronological order, final published fold, no empty blocks.
- [ ] Define overlapping evaluation aggregation: per-fold metrics plus date-symbol deduplicated aggregate selecting most recent eligible prior-trained fold. Do not treat repeated same rows as independent. Test no leakage, step 1, nonzero embargo, shortened span and preview/training exact split equality.
**Files/tests:** dataset.py/train.py/service/UI/docs as needed; tests/test_ml_splits.py. Version split/evaluation contract.
**Prompt:** Implement 1D. Fix fold start spacing and purging, surface requested vs actual count, define overlap handling, test exact session dates and locked test.

### 1E (P1) — Exact cached dataset selection (ML-15)
**Where:** service.py:145–170,200–223 calls latest_manifest then compares; dataset.py:510–544 exact load; ml.js:1199,1234,1289–1313 fallback ID.
- [ ] Red cache A and newer B; select A → A matches and its split, uncached C → no current preview/split. Latest history separately labeled, not used as current.
- [ ] Normalize/fingerprint once, load exact manifest, verify identity/schema, explicit missing/corrupt state. Frontend preview only when prepared current config hash matches; reject stale async responses. Recalculate split for validation-only changes without rebuilding features.
- [ ] Service bootstrap/plan/prepare completion/train ID integration and browser mock A/B/C test.
**Files/tests:** service/dataset/static/ml.js; tests/test_ml_dataset_preview.py and frontend audit.
**Prompt:** Implement 1E only. Exact fingerprint cache lookup and stale-response-safe UI, no latest fallback masquerading as selected dataset.

### 1F (P1) — Feature math and zero-fill (ML-07/08/09)
**Where:** features.py:198–208 max param+extra; 312–315 MACD, 359–363 beta covariance ddof=1 vs variance ddof=0, 376 volume trend. dataset.py:156–199,238–245 ffill(limit=0).
- [ ] Red beta identical nonconstant returns gives 1 (tol1e-6); 2× returns gives 2; missing pairs/constant variance → NaN. Use consistent covariance/variance ddof on same valid pairs.
- [ ] Red warmup MACD slow26/signal9 first finite index33; volume trend20+20 index39. required_warmup >= actual first finite index; test registry default/boundary parameters and composed rolling, shift/diff, EMA; don't interpret dimensionless coefficients as periods.
- [ ] Red zero ffill means skip forward-filling OHLC and numeric aux (positive limit retained, leading gaps NaN). Board category policy separately documented. Filled data never becomes observed/tradable or valid target. Propagate required history to coverage, prep/UI. Bump feature version.
**Files/tests:** features, dataset, data if needed; tests/test_ml_feature_math.py.
**Prompt:** Implement 1F math/warmup/zero-fill only; exact numeric fixtures, preserve masks, version changed features; no new indicators.

### 1G (P0) — Historical end date precedence (BT-01; NOT strategy)
**Where:** quant_trading/execute.py:44–52 _engine_setup_kwargs overwrites end with research_cutoff; fool/core/Engine.py:57–97, Helper.period_start; execute.py:180–224 records realized dates.
- [ ] Red 1y, no start, explicit end 2023-12-29, cutoff 2025-06-05 → end 2023-12-29 and start per Helper.period_start at that end. Future end beyond cutoff clamp with surfaced warning or reject per documented contract. Missing end uses cutoff, explicit pair retained, invalid reversed dates rejected; no cutoff follows existing semantics.
- [ ] Resolve period without overwriting explicit history; test synthetic engine initialized data, actual simulation sessions/snapshot match requested period, warmup bars not executed. Check applicable quick/search/replay paths. No strategy file touched.
**Files/tests:** execute.py and date resolver only if needed, tests/test_audit_repairs.py.
**Prompt:** Implement 1G only. Fix historical range precedence and prove actual engine sessions and snapshot. No strategy edits.

### 1H (P1) — Mixed job time ordering (STUDIO-01)
**Where:** studio/jobs.py:191–211 list_jobs sorts active then job_id; studio/ml/jobs.py:98–128 IDs prefixed ml- but have timestamps.
- [ ] Red 30 old completed ML jobs + latest ordinary job; list_jobs(30) contains newer ordinary. Active prioritized, parse real creation/update timestamps robustly (timezones/legacy), deterministic tie fallback. Reconcile current status before selection, handle missing record without displacing valid jobs.
- [ ] Test interleaving, queued/running/completed/failed/cancelled, malformed timestamp and limits, Activity dock integration. Do not alter worker execution/capacity/cancel behavior.
**Files/tests:** studio/jobs.py, optional shared helper; tests/test_studio_job_settings.py.
**Prompt:** Implement 1H only. Sort resolved job status and actual timestamps, opaque ID tie only. Prove mixed chronology.

**Phase 1 gate:** eight tasks separately approved, targeted regressions + relevant integration green; ML remains experimental pending phase 2.

## Phase 2 — Research data integrity, frozen inference and artifacts

### 2A (P0) — Immutable fundamental revisions and strict as-of availability (ML-03)
**Where:** studio/ml/auxiliary.py:168–186,235–262 upserts same key; 835–895 _fetch_fundamentals anchors availability on original notice (falls back to update/report date); 1244–1261 explicitly acknowledges revision risk. dataset.py:251–298 sorts and keeps latest same available_date then backward merge.

**Requirements and acceptance:**
- [ ] Red temp SQLite fixture: original notice 2024-04-29, EPS=1 usable 2024-04-30; revised 2025-05-01 EPS=9. Appending revised observation must leave every 2024 historical feature and eligibility unchanged; revision first usable on next eligible session after verified revision. Test same-key changed values, duplicates idempotent, out-of-order fetch, missing publication date, weekend/holiday and revision of older fiscal period arriving after newer report.
- [ ] Define immutable observations with symbol/provider/report period/type, original publication date, actual vendor revision date/ID, first-observed timestamp, effective availability session, source and content hash. Never overwrite earlier versions on sync; append distinct revision, deduplicate identical observation. Vendor maintenance timestamp only indicates provenance, not proof of genuine revision. Do not use fiscal period as publication date.
- [ ] Conservative strict mode: historical feature available only when a historically authentic vintage or dated observation can be justified. If source only returns present-day restated values, first observation date is lower bound for availability or exclude revision-sensitive fields; do not invent original values. Label legacy reports and existing artifact results revision-sensitive rather than recertifying. Use additive schema/migration in test-local DB; require owner approval to migrate real DB or refresh actual vendor.
- [ ] Build as-of panel by filtering observations available at session then selecting correct latest eligible reporting period and its appropriate revision; keep missingness and warnings. Prevent later revision of older report displacing a newer available period. Use calendar policy from 2B for availability; no future fill. Feature/data version and provenance included in fingerprint/manifest.
- [ ] Regression: price/volume-only remains executable; strict fundamentals future-append invariance, stale/unknown vintage, historical vs forward behavior. Test real prepare with temporary DB before claiming PIT corrected.
**Files/tests:** auxiliary.py, dataset.py/data.py as needed, docs; tests/test_ml_point_in_time.py.
**Prompt:** Implement Task 2A only: immutable, provenance-aware fundamental revisions with strict as-of lookup. Add isolated SQLite migration and future-revision invariance tests. Existing databases/artifacts untouched; request permission before real migration/sync.

### 2B (P0) — Single calendar and eligibility source (ML-10)
**Where:** data.py:214–268 plan_coverage respects quarantine; dataset.py:116–153,336–369 _root_ohlcv removes widespread zero-volume days regardless, then uses another quarantine filter.
- [ ] Red two-stock 20-session fixture with one majority zero-volume date, effective span 16: quarantine=false preview/prep both 16, true both 15; nontradable masks remain. Test calendar sequence, target horizon and prehistory, weekend/holiday, isolated suspension vs widespread zero-volume, duplicate/malformed/missing bars.
- [ ] Introduce one pure calendar builder (e.g. build_session_calendar(frames, cutoff, quarantine_bad_sessions) returning ordered sessions, excluded dates/reasons, counts). Data coverage preview, dataset preparation and frozen inference use same universe, raw frames, cutoff and result; compute once where possible. Separate actual exchange session calendar (official when available, otherwise clearly observed-only), per-symbol presence, tradability and bad data quarantine. Session never fabricated by forward fill.
- [ ] Ensure min coverage, prehistory/lookback, horizon and eligibility operate on same ordered dates; expose exact calendar and provenance in manifest with contract version. Tests preview/prep parity, future append invariance, no missing/fill treated as target. Integrate PIT availability from 2A without duplicating calendar rules.
**Files/tests:** data.py, dataset.py, focused calendar.py if useful; tests/test_ml_calendar.py.
**Prompt:** Implement 2B. One calendar policy for preview, prep and inference; respect quarantine flag, session vs tradability distinction, actual horizon and prehistory. No broad rewrite.

### 2C (P0) — Frozen benchmark and causal missing data (ML-11)
**Where:** dataset.py:301–315,385,476 picks index if ≥85% of whole panel, else equal-weight fallback; features.py:225–247,275–280 fills missing return with zero and uses cumulative benchmark series.
- [ ] Red indexed 10 sessions, then extend to 20 with missing benchmark rows: benchmark identity and all prior valid benchmark features unchanged. Missing benchmark observations are not zero by default. Test explicit equal weight, missing members/suspensions, zero variance and coverage threshold.
- [ ] Select explicit benchmark identity/provider/basis once from configuration or a documented training-window-only selection rule; record chosen identity, selection cutoff, coverage, fixed membership if fallback. Causally align returns; missing observations produce missing features/warnings and eligibility policy, not retroactive replacement. Explicit equal-weight alternative must create a distinct dataset/model contract; don't silently switch when later history is sparse.
- [ ] Exact benchmark specification in fingerprint/manifest; inference must reuse and require compatibility. Test beta/excess return stability after extension, no inappropriate zero fill, same past inputs same features.
**Files/tests:** dataset.py/features.py/data.py, tests/test_ml_benchmark.py.
**Prompt:** Implement 2C only. Freeze benchmark definition and causal missing-data policy, prove prior features unchanged when future coverage drops. No fictitious returns.

### 2D (P0) — Freeze model universe and feature contract (ML-06)
**Where:** inference.py:60–86 _load_prediction_panel fallback uses saved mutable universe name; 115–139 preprocesses before filtering, dataset.py:351–356,430–445 stores symbol/channel lists. dataset_summary at 710–719 has symbols/versions but not full provenance. preprocess.py CS transforms depend on population.
- [ ] Red frozen A/B rank fixture, add C to live universe/reorder/rename: A/B features and scores unchanged, C absent; output filter to A occurs after original A/B transforms. Missing frozen member explicitly represented/reported, not swapped or silently excluded for historical ranking.
- [ ] Define versioned frozen contract stored with model: ordered symbol key+canonical code/provider identity, logical feature IDs/resolved parameters, exact ordered channels/missing flags, version, price basis, benchmark/calendar/missing policy, dataset fingerprint and source provenance. Display names may change, identity cannot. Old unknown contracts only permit verifiably compatible original cache or fail closed.
- [ ] Add frozen-spec dataset/inference panel path accepting exact entries; avoid live registry/coverage reevaluation for membership while preserving causal per-date tradability/missingness. Extend to forecast date causally; no future-data re-scan of old universe. Query requested output universe only after original features constructed. Validate arrays, date order, channel/feature ordering, symbol maps/preprocessor dimensions. Record provenance, excluded counts and classification.
- [ ] Tests cache hit vs compatible rebuild, reordered universe, 1 missing symbol, renamed metadata, mismatched channel, new stock, date extension, subset filter same predicted scores. Use frozen fixtures; do not rewrite saved models.
**Files/tests:** inference.py/dataset.py/data.py/train.py, preprocess only as needed; tests/test_ml_frozen_inference.py.
**Prompt:** Implement 2D only. Freeze model member identities and feature/benchmark/calendar contracts; build inference from original ordered universe, filter output afterward. Prove A/B scores invariant when C added.

### 2E (P0) — Model and dataset integrity checks before inference/publication (ML-14, ML-04)
**Where:** train.py:835–851,852–921 saves checksums_sha256 for model, preprocessing and evidence; inference.py:32–57 loads directly; registry.py:207–248 get/publish. Existing split manifest dates omit true label-ready bounds; integrate 1C.
- [ ] Red copy fixture to temp; flip one byte in weights.npz/model.txt/preprocessing.json separately → fail before deserialization. Missing checksum/file, invalid architecture/feature version, path outside model dir, bad dimensions/dtypes, shuffled channels, invalid target scale, truncated data and unknown legacy contract fail actionable.
- [ ] One verify helper on model manifest + directory: safe expected relative filenames, stream SHA256, compare required digests; validate preprocessing/model contract, target type, version, lookback/horizon/ordered symbols and shape compatibility before artifact read/instantiation. No pickle. Manifest rename support preserved; hashes detect damage, not cryptographic authenticity against manipulated manifest. Verify staging before atomic publication. Include dataset array/file integrity/provenance or immutable verified dataset ID. Never blindly rebuild historical evidence.
- [ ] New model records true train/selection/calibration label readiness plus compatible dataset/feature version. Legacy missing proof remains inspectable/unverified; cannot be labelled certified historical OOS. After 1B confirm selected-epoch validation reproduction; after 2D frozen panel contract checked. Test both GRU and GBM temp artifact reload and golden fixture predictions (explicit tolerance).
- [ ] UI/API/exports reflect corruption/unverified reasons, no fallback predictions. No rewriting prior artifacts or regenerating checksums merely to pass.
**Files/tests:** inference.py, registry.py, train.py, dataset.py, optional artifacts.py; tests/test_ml_artifact_integrity.py.
**Prompt:** Implement 2E. Verify artifact digests, safe paths, schema, channel and symbol identity, exact cutoff; fail closed, preserve old evidence. Tests mutate temp files and verify golden reload, no real runs.

### 2F (P1) — Actual auxiliary availability and truthful sync (ML-12/13)
**Where:** auxiliary.py:947–1105 sync_symbols returns errors; 1108–1166 sync_status counts partial with rows as ready; service.py:45–78 aggregates; worker.py:89–126,132–151 ensure_aux logs/discards source errors then sync completed and train relies on cache.
- [ ] Red partial row missing required valuation field or history span not ready; test all-success, mixed partial, all failed, cached usable prior data with new sync error, no aux-required features, cancellation. Fake vendor data only.
- [ ] Derive required fields from resolved features incl prehistory/lookback/selected symbols; return per-field/per-symbol usable count, coverage/date bounds, missing thresholds and freshness separately. Require source provenance (PIT strict from 2A). ready means enough required data under explicit policy, not any row. Price-volume only doesn't sync fundamentals.
- [ ] Propagate sync summary/errors to API/job result and UI. completed only required work verified; partial outcome visible and allowed only by explicit config/coverage policy; failed when unusable. Keep compatible terminal lifecycle (partial can be result outcome rather than changing shared status unnecessarily). Dataset/training blocked if mandatory sources unavailable; partial permitted evidence recorded in manifest. Cancellation remains distinct.
- [ ] Worker integration temp registry, fake sync/prepare; assert results and actual status/error/retry path, no fake completed or model published after required failure. No network.
**Files/tests:** auxiliary.py, service.py, worker.py, dataset.py, small status UI/docs; tests/test_ml_aux_readiness.py.
**Prompt:** Implement 2F only. Require field/symbol/span-level readiness and propagate complete/partial/failed/cancelled truthfully. Mock vendor responses; no live sync.

### 2G (P1 investigative) — Adjusted-price quality audit (DQ-01)
**Where:** QA prepared dataset 88e895b5576f… for 300308.SZ April 30→May 6 2024; confirmed -29.7561% adjusted change. Underlying action/vendor reason not confirmed.
- [ ] Trace symbol, provider, adjusted/raw basis, dates, volume and existing action metadata. Compare actual cached raw/adjusted values read-only and identify corroborated source/provenance; distinguish split/dividend, suspension/gap, valid market move, invalid bar. Do not infer corruption or fix based on size alone; no external data request or live cache rewrite without approval.
- [ ] Add optional read-only quality report/fixture for discontinuities with explicit market-aware threshold, reason, provenance and separate warning/quarantine controls. Keep raw observation; don't remove legitimate adverse returns. Report missing evidence.
- [ ] Tests coherent corporate action, legitimate large move, bad bar, missing dates, zero/negative price; include anomaly summary in dataset manifest/UI if approved.
**Files/tests:** data.py/dataset.py or focused quality helper, docs; tests/test_ml_data_quality.py.
**Prompt:** Execute 2G investigation and fixture-driven read-only quality reporting. Do not modify live prices or invent corporate action explanation.

**Phase 2 gate:** future append/revision invariance; validated point-in-time contract; exact calendar/benchmark; frozen universe; trustworthy artifact and cutoff; truthful aux state. Existing models not recertified. Only explicitly qualifying data may be used for historical research. No real DB migration/retraining unless separately authorized.

## Phase 3 — Generic backtest/search recovery (no strategy changes)

### 3A (P1) — Narrowed resume and winner reconstruction (SEARCH-01)
**Where:** quant_trading/execute.py:732–770 cached leaders choose rebuild IDs before active narrowed selection, register can set best_engine=None; 810–855 stage1 reuse; 1185–1192 guard. resume_stage2.py:135–165 changes TOP_SUBSET_COUNT after recovering. Previous audit reproduced failure; I verified code mechanism, not full recovery run.
- [ ] Red tiny deterministic synthetic search: interrupt with checkpointed overall winner in now-excluded Stage 2 subset, resume narrowed top_n. Compare identical frozen inputs/seed/optimizer/narrowed settings to uninterrupted reference: candidate identity, valid scores, winner, equity/operations equal. recover_top_stage1 true/false, exhaustive/coordinate/TPE applicable. No strategy modifications.
- [ ] Determine current active candidate identities before reusing cached metrics or rebuilding engines. Match run number + phase + exact canonical config + active subset/seed/optimizer identity; changed candidate numbering must not alias unrelated checkpoint. Reuse validated cached metrics only; reconstruct winning engine and retained curve on demand for active candidate, validate rebuilt score and actual curve/ops. Keep bounded memory (winner and bounded curve-store). Preserve Stage1 ranking and scoring semantics.
- [ ] Record source snapshot/checkpoint hashes, reused/rebuilt/discarded counts and narrowed settings in resume provenance. Never bypass existing incompatible implementation checks; use verified frozen data in separately approved new run when code version differs.
**Files/tests:** execute.py, resume_stage2.py, snapshots.py only if needed; tests/test_audit_repairs.py/tests/test_optimizers.py.
**Prompt:** Implement 3A only. Fix generic narrowed resume and winning engine reconstruction with deterministic frozen inputs; compare resumed versus uninterrupted same settings. Preserve strategy behavior and bounded memory.

### 3B (P1) — Atomic result publication and partial leaderboard recovery (SEARCH-02)
**Where:** execute.py:622–678 writes leaderboard.csv first then best/curves/operations; resume_stage2.py:24–48,141–149 treats leaderboard/best existence as complete; snapshots.py:91–111 verified JSONL checkpoint ignores torn last line.
- [ ] Red simulate crash after partial leaderboard but before all required files. Interrupted verified source resumable to new run directory, source unchanged; completed sealed run never overwritten. Torn final checkpoint line ignored, middle corrupted checksum rejected.
- [ ] Stage/publish output transactionally with per-file atomic writes/staging and verified completion marker listing required files/checksums. Index status completed only after all outputs/marker committed. Resolve latest interrupted run based on verified terminal state not existence. Legacy partial/ambiguous artifacts preserved/quarantined, not deleted or arbitrarily certified; old valid completed artifacts still visible.
- [ ] Test failure between several outputs, idempotent retry, source preservation, completed-run protection and equivalence to uninterrupted output.
**Files/tests:** execute.py/resume_stage2.py/snapshots.py, catalog/index read path if necessary; tests/test_search_recovery_publication.py.
**Prompt:** Implement 3B only. Distinguish partial exports from committed result using atomic verified publication. Keep checkpoints and source intact; no overwrite.

### 3C (P1) — Order-sensitive snapshot verification (SEARCH-03)
**Where:** snapshots.py:37–62 _hash_config uses sort_keys=True; stores ordered NPZ groups; 65–89 load restores data; execute.py:587–621 stores mapping; resume_stage2.py:89–94 uses saved dictionary order.
- [ ] Red A,B vs B,A execution-relevant stock order must produce different config identity in new snapshots; order-insensitive metadata unaffected. Cash-constrained deterministic fixture: same ordered data + config resume identical, reordered input rejected or authoritative frozen order restored. Test indexes/weights where order matters.
- [ ] Version canonical snapshot representation with explicit ordered arrays for products (key/code/provider, applicable weights). Sort only genuinely unordered mapping keys. Validate mapping vs stored group order and identities then use verified frozen order; keep existing NPZ data/implementation/checkpoint hashes. Legacy v1 hash/compatibility still checked; if legacy order unknown/mismatch, reject with reason. No rewriting old digests to force resume.
- [ ] Tests tampered payload, reordering, altered data, backward compatibility, same seed/score behavior. No strategy file edits.
**Files/tests:** snapshots.py, execute.py, resume_stage2.py; tests/test_audit_repairs.py.
**Prompt:** Implement 3C only. Version order-sensitive input identity and validate frozen restore order, preserve old integrity checks and strategy behavior.

### 3D (P1) — Cancellation vs terminal publication (SEARCH-04)
**Where:** studio/worker.py:722–768 runs final checkpoint after runner returned; execute.py:1203–1239 already finalized/index completed. ML worker:192–209 check before publish. Existing tests/test_studio_execution.py:60 cancellation during serialization.
- [ ] Red late cancel after result commit → completed with too-late cancellation noted; precommit cancel → cancelled/no completed output. Test queued cancel, partial failure and races deterministically with temp fixtures, no real process kills.
- [ ] Define single final publication boundary: cancellation honored before verified commit, after commit success status authoritative; idempotent terminal transitions. Do not globally suppress cancellation/failures. Keep job/run index/artifact list aligned and record provenance.
- [ ] Verify quick/replay/search status paths and ML analogous commit lifecycle where relevant. No trade or strategy change.
**Files/tests:** worker.py/jobs.py/execute.py as needed; tests/test_studio_execution.py.
**Prompt:** Implement 3D only. Prevent late cancellation from relabeling completed committed result, preserve early safe cancellation and failure. Test exact boundary.

**Phase 3 gate:** narrowed resume equivalence, partial crash safety, snapshot identity and terminal transitions all tested; no strategy edits. Existing excluded failure reported.

## Phase 4 — Honest evaluation and research usefulness

### 4A (P1) — Independent chronological calibration (EVAL-01)
**Where:** train.py:710–737 computes calibration from best selection validation residuals; evaluate.py:100–107 ordinary higher empirical quantile; dataset.py:547–624 no distinct calibration block.
- [ ] Red exact ordered date/label fixture with horizon+embargo: train, selection validation, calibration and locked test disjoint; earlier label ends strictly before next information boundary. Calibration never participates in preprocessor fit, training, epoch/hyperparameter/model selection or choosing best fold. Too short span → unavailable interval or clear validation error; never reuse selection/test.
- [ ] Add versioned chronological calibration block and explicit split rules; all walk-forward folds before calibration; final locked test evaluated once. Store training/selection/calibration label-ready cutoffs with manifest and prediction eligibility. Old manifests lacking distinct calibration label as legacy/unsupported for certified intervals.
- [ ] For n finite absolute calibration residuals and intended level, exact finite-sample rank k=ceil((n+1)*level); select kth sorted residual (1-indexed); if k>n, no supported finite bound. Validate level, min samples, ties, nonfinite residuals. Test n=31 level=.90 k=29 (the present empirical higher quantile picks rank 28 on strictly increasing residuals), n=40 level=.95 k=39, and boundary cases. No test labels used in calibration. Evaluate realized interval coverage and width on locked test separately by horizon/date/regime with sample counts; report time/stock dependence and no guarantee of distribution-free market coverage.
- [ ] Full fixture train (small CPU GRU/GBM) and reload: same preprocessor, model selected before calibration; manifest/UI/CSV exact block dates, residual count, cutoff, empirical coverage, unavailable reason. Preserve old evidence.
**Files/tests:** schema.py/dataset.py/train.py/evaluate.py/inference.py, evaluation UI/docs; tests/test_ml_calibration.py.
**Prompt:** Implement 4A only. Separate selection and calibration chronologically, use exact finite-sample order statistic with explicit invalid cases and locked test coverage. Update readiness cutoff and manifests, no test tuning.

## Phase MLX — Configurable prediction outputs, opening-time models and strategy-facing research API (new requested scope)

**Design decision:** use one immutable prediction contract and one scalar model per selected output/time/horizon. A close-price and return forecast at the same anchor/horizon can be derived from the same scalar (no second training). If several targets are selected, queue independent existing GRU/LightGBM training jobs serially; group them with IDs if needed, share eligible feature calculations only when their source/clock/version is identical. Do not build a multitask GRU, recursive forecasting chain, new ML architecture or universal model that claims to switch horizon at inference. Independent scalar models fit current training shape, preserve legacy artifacts, and allow each target its own valid labels, split, loss, quality and calibration. A future multi-output head is a separately benchmarked option, not required. Use direct h-step regression rather than accumulating daily forecasts.

### Actual working-tree anchors (rechecked 2026-12-30 23:26 local)

| Area | Current behavior and implementation seam |
|---|---|
| Config | studio/ml/schema.py:24-49,139-153,298-304: horizon 1..20, target only simple_return/log_return; client duplicates limits in studio/static/ml.js:190-221. |
| Coverage/cache | data.py:214ff calculates history and requires full OHLCV; dataset.py:82-110 fingerprints target/horizon/feature settings. No forecast information-time field. |
| Feature/target | dataset.py:318-507 builds full same-day OHLCV, computes indicators and target close[t+h]/close[t]-1, stores [T,N,F] and one [T,N] label. dataset.py:156-199 considers a row present only with all OHLCV fields and tradable if full volume >0. features.py:225-280 uses same-day close and volume, returns/moving averages. These APIs cannot safely be used unchanged at open. |
| Splits | dataset.py:547-621 candidate dates and purge assume scalar positive horizon; sample_pairs:653-670 samples finite scalar labels; preview_rows:673-707 assumes reference_close and target_return. |
| Models/training | models.py:65-92 GRU head output width 1; :113-136 batched windows; train.py:47-88 scalar conversion/clip/stats, :122-185 and :309-374 independently fit preprocessor/labels, :508-548 converts test targets to simple returns, :621-924 saves scalar model/test CSV and calibration; LightGBM scalar regression. Reuse these. |
| Evaluation | evaluate.py:50-95 return-oriented sign/IC; :110-175 prior close returns and baselines. train.py:771-802 always computes predicted and actual close and return. |
| Inference | inference.py:32-57 loads one saved scalar; :60-86 rebuild may invoke prepare_dataset even for predictions; :89-151 requires full bar and reference close at chosen date; :168-226 converts scalar to close/return, sorts by return. This cannot score before close. |
| Interface | service.py:365-370 calls inference then always saves prediction/history; api.py:137-139 POST /api/ml/predict; registry.py:292-340 fixed CSV fields. service.py:321-358 fixed numeric conversion. UI ml.js:1225,1323,1427,1636,1666,1702,2408,3049-3125,3322-3458 plus frontend/src/workspaces.tsx:17-37 fixed return/close display. Both TS table and legacy controller need updates. |
| Engine boundary | quant_trading/forward/market.py completed_session_dates:204; forward/service.py _process_session:741ff validates completed market bars. A current open is not a completed daily bar. Do not inject partial data into that existing engine or change strategies/fill logic. |

### MLX-1 — Canonical target and decision-time contract (foundation; integrate with 4A and 4B)

**Goal:** explicit choice of target in config and a stable definition through dataset, fit, evaluation, artifact and prediction. Implement one validated target object, not conditionals scattered across the UI/train/inference. New suggested file studio/ml/targets.py; keep existing schema/config fields as compatibility adapters only, not competing authoritative values.

Canonical proposed schema (exact names are a design contract; if existing completed changes introduced equivalent fields, migrate once and document):

    dataset.prediction = {
      "decision_phase": "close",        # close | open
      "output": "close",                # open | high | low | close | return
      "horizon_sessions": 1,           # offset on canonical exchange sessions
      "encoding": "log_ratio"          # simple_return | log_ratio
    }

- Session origin t is the date on which input information is available. close mode uses information through close(t); base price P0=actual close(t). open mode uses known open(t) and historical data through close(t-1); base P0=actual open(t). Target session u=t+h over the shared exchange calendar, not calendar days or each stock's next observed bar. h=1 is next exchange session, h=5 the fifth following session; in open mode h=0 is same-day close or open-to-close return. Support custom integer horizons (suggest 1..252 for close; 0..252 for open, bounded by adequate span and actual split counts). Never silently truncate or allow boolean/fractional horizons. h=0 close mode rejected; h=0 open output rejected (already known). High/low h=0 can be supported if not treating the observed open as the label. Open(t) forecasting is close(t-1), h=1, not an open(t) forecast.
- For price output q=O/H/L/C(u), train on dimensionless log(q/P0) by default. Alternative simple encoding q/P0-1. Actual/forecast quoted price = P0*exp(y) or P0*(1+y). Use positive finite prices and reject invalid inverse predictions (do not silently fix nonpositive values). This scales across stocks and retains a scalar regression head. For return output q=C(u), simple return=q/P0-1; log encoding log(q/P0). Output return in decimal simple units plus encoded value if useful. Same anchor and horizon make price-close and return two views of the same prediction, not separate training targets. Price forecasts to open/high/low can expose relative move to the selected field, but NOT call it close return. High/low means field on target session, NOT max/min across the whole horizon. Next-day OHLC selects four trained targets, not four arbitrary values inferred from one close model. Optional OHLC bundle uses independent outputs with consistency diagnostics; do not silently repair inconsistent high/low forecasts or claim joint interval coverage.
- Preserve legacy schema 1 config: dataset.target simple_return/log_return + dataset.horizon translates exactly to close-phase return, matching original label and decoder. Migrate old configs/presets on read with documented adapter; old saved model artifacts remain readable/diagnostic until original 1C/2D/2E/4A gates certify them. New model/dataset target contract version, effective normalized target, phase, horizon, reference/target field, units, encoding, source/time policy in fingerprint AND manifest. New fields must survive schema._deep_merge; remove contradictory stale legacy fields from canonical fingerprint; detect conflicting supplied v1/v2 forms rather than choose silently. Update docs/MACHINE_LEARNING.md.
- Training target clipping is in encoded dimensionless units, train only and recorded (long horizons may need larger clip or disable; show clipping rate, keep actual held-out labels raw). Train/validation loss operates in standardized encoded space, target statistics from train only, decoded metrics in true requested units. Never optimize/test-tune target or clipping automatically. Keep MSE/Huber and scalar regression defaults; user can choose architecture, parameters/features and target. Target selection automatically changes label, validity, split, decoder and metrics, not the architecture unless explicitly chosen.
- Provide TargetSpec.from_config / validate, label_end_position(t), reference_field, target_field, label(), decode(), metric_units, label_available_at using shared session clock. One conversion used by train, evaluation, inference and API. Exact pure tests: base 100 target open 102/high 110/low 97/close 105 => decoded prices 102/110/97/105, respective relative moves .02/.10/-.03/.05. open-phase base 102 close 105 => .0294117647, not .05; log roundtrip; h=0 and 5/20/60; Friday plus next actual session (including holiday), missing stock date never shifts u; invalid horizon, unsupported phase/output, nonpositive input, legacy config roundtrip. Test feature order/target and phase distinct IDs.
- Files: targets.py (new), schema.py, dataset.py:_cache_payload, data.py:plan_coverage, __init__.py version(s), registry.py presets/settings and tests/test_ml_target_contract.py. UI user choice later MLX-5; do not break current close-return default in this task.

**Prompt:** Implement MLX-1 only. Add a single versioned TargetSpec, explicit phase/output/horizon/encoding, legacy normalization, safe price-relative decoder and exact unit/calendar/validation tests. No training rewrite, no strategy or actual model changes. Stop after audit.

### MLX-2 — Direct target-specific labels, shared scalar training and honest metrics (close-time first)

Dependencies: MLX-1; 1A/1B/1C/1D/1F, 2A-2E and 4A must pass relevant tests before certifying models. The 4B excess/percentile work later extends this exact TargetSpec; do not duplicate target abstraction. Keep existing code shape as far as possible.

- dataset.py:prepare_dataset label block 409-429: align factual raw target field to u for each origin t; numeric valid observation and actual tradability under historical label policy, not imputed/forward-filled targets. Keep distinct actual open/high/low/close arrays/observed masks as needed, memory-map read-only NumPy arrays; use raw verified endpoints before cleaning/repair. Handle missing/suspended/quarantined u -> NaN, never redefine horizon; no targets beyond effective label end. Store per-origin label dates or offset along manifest dates, reference_prices and target field/encoded labels; candidate_positions derived from sufficient historical context and available label end. Preview coverage/split counts for selected target exactly. Preserve [T,N] target so sample_pairs/_filtered_pairs and existing GRU/GBM still work.
- dataset.py:split_plan/split_preview + 4A: use actual label ready times as well as horizon/embargo. Each earlier block's last label available strictly before next block decision cutoff (conservative session-based purge h+embargo valid for old close models). For h=0, label close(t) occurs after open(t) but before next session; do not remove intraday label from current date in training after it has realized. Separate training, selection, independent calibration, locked test. Final cutoff includes latest realized label seen during fit/selection/calibration, not merely last feature date. Add end-of-span and insufficient-split clear errors. Current model readiness rules from 1C still apply. No random splitting.
- train.py:_fit_gru/_fit_lgbm use same existing scalar target/std+mean, target-aware decoder/metrics for validation monitor; _test_predictions and train_and_save use a shared decoded row builder (extend 5B as needed, avoid broad refactor). Report price MAE/RMSE in stored price basis for price target, normalized relative error and sample coverage; return MAE/RMSE/R2 and direction/IC/rank IC on comparable relative units (price direction is relative to base, cannot use sign of positive quoted prices); no misleading raw-price rank or return metric on high/low. Baselines: reference price persistence/zero relative move, train mean relative move, phase/horizon appropriate prior move; ridge on identical causal cohort, no fallback zero masquerading as available prior observation. Existing model comparison only same phase/field/horizon/encoding and compatible cohorts/units. Calibration residuals on explicit relative units from separate block; price bounds converted with same origin and documented meaning, no cross-target guaranteed intervals. Report unavailable metrics explicitly. Clamp probabilities ONLY if a future approved classification contract actually exists; no classification needed here.
- train.py:artifact persistence/preprocessing/model manifest, registry.py and service.py add target_spec, reference_field, price_basis, target units, label-ready times, feature contract, compatibility version, checksums and evaluation fields. Suggested normalized row schema: origin_date, decision_phase, target_date, symbol, reference_field, reference_value, target_field, actual_value, predicted_value, encoded_actual, encoded_prediction, predicted_relative_move, actual_relative_move, unit, interval_low/high, classification. Existing close-return response aliases maintained when truthful. Specify what interval units mean. Distinguish prediction target price vs effective close, return vs OHLC relative move. No actual target value in forecast API unless explicitly diagnostic/evaluation. JSON null for unavailable, not NaN/Infinity. Preserve legacy exports/tests.
- Performance: compute selected features once per clock and frozen context; separate large feature cache key from lightweight target-label key if needed only after parity tests, never reuse arrays across incompatible lookbacks/phase/normalization/missingness/source. Avoid writing same large array per every output when grouping; start with existing single job on demand, use mmap and bounded batches; no 252-model training sweep. Compare elapsed seconds and peak RAM on representative fixture. Budget per actual training run only with separate approval.
- Tests: deterministic small panel where O/H/L/C differ, h=1/5/20/60 (sufficient span); each q exactly, target absence at last h dates, h=0 handled under open phase only when MLX-3 available. Change future labels and assert prefix features unchanged. Train tiny fixture for next-day high and 5-session close/return under each architecture; reload predicted encoded scalar and decoded value match within tolerance, same selected checkpoint and independent test/calibration. Baselines same cohort; malformed encoding/artifact/price; old close return parity; model cannot claim different h by changing predict request. Use tests/test_ml_target_labels.py and tests/test_ml_target_training.py. No live data or real training.

**Prompt:** Implement MLX-2 only, close phase first. Route all labels, scalar training, evaluation/baselines and artifact decoding through MLX-1 TargetSpec, add tests for price fields and custom horizons and preserve legacy close-return behavior. Do not change model architecture or strategy files. Stop for review.

### MLX-3 — Opening-time feature panels and same-day/custom-horizon forecasts

Dependency: MLX-2 close-mode tests, frozen calendar/universe/benchmark and availability rules (2A-D). Essential design: origin-day open has its OWN information clock. Do not just change horizon to zero in the current close-time pipeline.

- Define causal OpeningSnapshot (session, exchange timezone, timestamp actually observed at or after open, frozen ordered member IDs, per-symbol open in declared price basis, availability/status, source/observed_at, historical-vintage or diagnostic status, snapshot ID/hash). Historical training obtains actual daily open values from data.py:load_ohlcv but ONLY treats Open as available at that opening; never uses eventual full row for same-day features, volume/close-derived eligibility or today's ex-post quality quarantine. Use exchange session calendar, prior completed history and opening eligibility, not today's eventual full OHLCV/tradable mask. Label construction may later use full bar and historical quality filters; distinguish origin-known flags from ex-post label-quality exclusions. Never forward-fill a missing opening price or call suspended/missing open a successful score.
- Existing daily indicators computed only for completed sessions. Each opening-origin row t uses selected feature values F_close(t-1) plus opening-specific features from observed O(t) and known previous close, e.g. mandatory open_gap=O(t)/C(t-1)-1 (optionally ratio to prior rolling average). Today O(t) must contribute to inputs, not only denominator. Reuse features.py compute_features on completed historical panel, shift by ONE canonical session; do not shift the target. Preprocessing fit on opening-mode training inputs only; cache opening/close separately. Sequence for lookback L contains L opening-origin rows, each its own prior completed features and observed opening gap, including t's. Same tensor shape and GRU/GBM routines. Display effective warm-up one extra completed session (L-1 + indicator warm-up +1, plus anchor requirement). Endpoints h=0 C(t)/O(t)-1 or C(t) normalized; h=5 C(t+5)/O(t)-1 or price; future h=1 O/H/L/C possible, not h=0 open. UI: five following sessions, if a 5-session holding period includes opening day select h=4. Explicit convention.
- Tag each feature and aux feed with availability clock; v1 use t-1 completed technical/volume/index/daily aux values; use fundamentals only if actual availability at opening is established under 2A. No current return from close(t), current high/low, VWAP, final volume, market close, daily aux, future universe or same-day full-bar tradability. Cross-sectional transforms (preprocess.py:57-95) use frozen peer cohort observed by cutoff, not caller symbol filter; require frozen opening batch and explicit missing/cohort policy. If only single opening quote available, reject model requiring synchronized cross-sectional opening input unless valid full cohort snapshot. Prior completed features never renormalized using future sessions.
- Inference must work with zero rows for t in historical OHLCV DB. Add feature-only as-of panel builder/read path shared with dataset preparation (5A); accept historical cutoff and validated OpeningSnapshot, extend by actual exchange date, read <=t-1 completed data, compute needed causal indicators, overlay only open-known columns. Do not call prepare_dataset requiring future targets or full t bar; no writes/sync from score. Include sufficient prefix for recursive indicators (EMA): reuse causally equivalent state or frozen history, not arbitrary last-L slice changing EMA initialization. Predict full trained cohort then subset. Current cache daily forward-adjusted prices and no guaranteed opening timestamp/vendor/as-of adjustment factor (schema.py:147-148, data.py:138-175). Historical replay from today's adjusted cache is a research diagnostic, not proof of historical vintage or actual availability. Real opening snapshot adapter must supply consistently adjusted, point-in-time open and prior anchor (or verified pre-known adjustment conversion); missing basis/vintage/timestamp -> unavailable for certified opening forecasts. Do not fetch end-of-day bar and label live open. No new broker/vendor credentials, trading or network refresh in this task. Use existing source only where verified; injectable read-only source and fixture/manual snapshot interface instead of pretending one exists.
- Origin availability separate from future label validity. Opening snapshot and prior history enough to return predictions; no dependency on t high/low/close/volume or future labels. At training require actual observed target and strict finite positive price; final volume can establish retrospective target validity, NEVER opening eligibility/feature masking. Never use model trained on same-day close label to score t open. Readiness cutoff max(training, selection, calibration label-ready timestamps and actual declared model-ready time); for simulated historical rolling fit separately mark simulated ready time, actual creation time and reproducible historical proof, not today's model as really published in past. Compare timestamps including holidays/timezone.
- Test invariance: two exact opening snapshots and prior panels identical but vary t high/low/close/volume, t aux values, t+1 data and later registry membership; opening features and predictions identical, labels may differ. Remove full t row entirely and score with snapshot; same output. Gap example prior close 100, open 102 -> known gap 2% and reference 102. Close later 105: target 2.941176% (not 5%); preview t origin/close(t) target. Test no open, malformed/future timestamp, wrong session or basis, suspension, partial peer cohort, missing prior close, h=0 purge, insufficient history, cross-sectional subset invariance and future-trained model rejection. Train/reload tiny open-phase GRU and LightGBM fixture; identical training/inference windows and no label-dependent scoring. Test today's close and h=5/20 forecasts. Opening and close model cannot interchange.
- Files: studio/ml/targets.py, new studio/ml/opening.py for snapshot/adapter, features.py (opening metadata), dataset.py/data.py (shared panel/masks), preprocess.py if necessary, inference.py, train.py metadata, tests/test_ml_opening.py. Temp roots; no forward/service.py or strategy edits.

**Prompt:** Implement MLX-3 only. Add distinct OPEN clock and reusable opening-input builder: completed yesterday features plus observed today open/gap. Same-day close and any validated horizon from today's open. Build label-free inference and adversarial leakage tests; do not treat daily cache as verified real-time source. No execution integration. Stop for audit.

### MLX-4 — Prediction API usable from Python research strategies, without training or writes

Dependencies: MLX-1/2/3 and original 1C, 2D-E, 4A readiness/provenance. Existing service.predict() always writes prediction history and scans prediction store, unsuitable for repeated lookups. Split score from persist once. Proposed public Python module studio/ml/predictor.py, inference stays internal.

    predictor.score(
        model_id: str, *, origin_date: str, decision_phase: str,
        symbols: list[str] | None = None,
        opening_snapshot: OpeningSnapshot | None = None
    ) -> PredictionRecord

- Model ID pins target contract AND artifact (not "latest" or mutable name). No target/horizon overrides: select appropriate trained model ID; optional expected target_spec asserts compatibility. Readiness, calendar, source/version/checksum checks before scoring. Close phase requires actually completed session, open phase requires verified observed snapshot. Strict OOS/forward or separately labelled historical simulation for reusable strategy scores; diagnostic/in-sample never exported as eligible. Today's adjusted/vintage-unknown historical data stays diagnostic/uncertified, inaccessible from strict consumer. Pure score returns immutable batch, no dataset prep to disk, registry write, DB mutation, HTTP inside engine or retraining. Beyond available calendar return unresolved target date with h and reason rather than invent dates; for past observed sessions exact date. Never roll invalid origin date silently.
- Add stable local HTTP POST /api/ml/score for optional external research callers: JSON model_id, origin_date, decision_phase, symbols, snapshot_id (resolve verified immutable local snapshot; no arbitrary path; fixture/manual adapter if actual source unavailable). Existing POST /api/ml/predict remains UI wrapper using same scorer and explicit registry.save_prediction, legacy close contract compatible. Read-only GET /api/ml/predictions/{id} saved history; optional query pinned offline scores. No bind expansion or public exposure/new dependency. Validate symbols via canonical_code/catalog, bounded batch, deterministic unique order; model IDs via registry safe resolver. Structured error codes (invalid_request, incompatible_model, unavailable_data, not_ready, unknown_symbol, corrupt_artifact) and per-symbol unavailable reason; no 200 pretending missing row is zero. Extend existing HTTP error convention compatibly.
- Example request for open h=0 output close (model fixes horizon):
      {"model_id":"<verified_open_close_model_id>","origin_date":"2026-12-30","decision_phase":"open","symbols":["000001.SZ"],"snapshot_id":"<verified-local-open-snapshot>"}
  Illustrative response (fictional values, not model evidence):
      {"model_id":"...","origin_date":"2026-12-30","decision_phase":"open","horizon_sessions":0,"target_date":"2026-12-30","output":"close","reference_field":"open","unit":"adjusted_price","classification":"forward","rows":[{"code":"000001.SZ","reference_value":100.0,"predicted_value":101.2,"predicted_relative_move":0.012,"status":"available"}]}
  Include model/feature/target contract hashes, basis, origin cutoff, latest model-ready cutoff, snapshot/data ID, actual creation timestamp, verification status and interval units/support. Nonfinite null or unavailable, no actual future values. Return unit simple_return and value decimal. Example only, not a signal.
- For strategies provide research-only PredictionSnapshotReader.get(model_id, origin_date, decision_phase, symbol, expected_target) -> optional immutable row/reason, .get_many for batch. Build offline timestamped score snapshots ahead of simulated execution per original Phase 6, using valid historical rolling models/frozen data. Read-only O(1) average dictionary keyed by model, phase, origin, target, symbol; no per-bar training, HTTP, SQLite reload or entire registry scan. Existing strategy implementations untouched. Separate approval required for ANY engine integration. Opening score created after observed opening price cannot assume a fill at that same open; existing daily engine cannot faithfully infer intraday post-open price from OHLC. Keep daily replay research only; future simulated post-open fill policy needs explicit validation and separate approval. No live order routing.
- Performance: bounded loader/preprocessor cache verified model directory/manifest/checksum identity, no stale mutable config; opening panel keyed by contract/source snapshot/session/phase and entire peer cohort; bounded cache safe concurrent requests, invalidate source/model change; serial GPU scoring or lock, no large duplicate arrays. Reuse complete batch for subsets; compare batch vs single-symbol output invariance. No registry save on pure score. Measure repeated-call fixture cold/warm and peak RAM; count one load/window computation after warm, claim no latency until measured. Evict rather than accumulate models.
- Test Python score and HTTP parity same model/date/snapshot; pure API never persists/calls training; repeated values; unknown/missing/phase mismatch; corrupted artifact, wrong snapshot, invalid symbol, cutoff and diagnostic exclusion; h=0 vs h=5 IDs; batch/subset, cache invalidation. Persisted wrapper schema/CSV stable, never overwrite old history. tests/test_ml_prediction_api.py and test_ml_score_snapshot.py; isolated actual Studio entry server. Docs copy-paste Python/HTTP examples labeled research.

**Prompt:** Implement MLX-4 only. Extract pure validated score(), expose local read-only HTTP route and Python snapshot lookup, preserve saved Prediction UI wrapper. Test time/target/artifact guards, parity, batch reuse, no writes or retraining. No strategy files, engine fills or live trading. Stop for audit.

### MLX-5 — Studio controls, training/prediction display and end-to-end UX

Dependencies: MLX-1 through 4; preserve existing layout/theme, use schema-generated form. Initially one target per config; optional serial batch jobs sharing compatible feature cache only if separately approved.

- Dataset/config area: Decision time [After close | At opening (open known)], Output [Open | High | Low | Close | Return], Horizon [custom integer exchange sessions] with examples next session=1, same session=0 (opening only), 5/20, anchor field/formula; return encoding selector simple/log, price log-relative default. Selected target/phase/horizon in preview/fingerprint validation, model name/manifest and preset. Disable invalid combos and insufficient span with server-authoritative errors, client mirrors bounds. Opening gap mandatory input shown and prior-day feature clock explained; selected feature list still configurable. For same-session opening C and return show both equivalent views of one trained model. Architecture remains user-selectable. No colors/panel positioning changes.
- Actual touchpoints: schema.py FIELDS/validate_config; static/ml.js validateClient, fieldHtml/derived form, renderPrepared/renderPreview, renderModelSummary, metrics/model comparison, predict date context/validation/metadata, generatePrediction/renderPredictionTable/result/history. studio/static/index.html only if mount requires; React studio/frontend/src/workspaces.tsx PredictionTable currently hardcodes cells: make metadata-driven known columns, typed PredictionRow; existing JS controller owns request state, no duplicate store. Chart axes/units: price vs price for price field; return vs return for return model, target-date x; direction/rank/uncertainty truthful. Don't imply high/low is close return. Include origin vs target date and phase, fixed model scope, opening snapshot readiness/timestamp/basis and unavailable reasons. No fake real-time feed. Registry export/service evaluation parser versioned fields.
- E2E fixture: next-day high and custom 20-session close/return config normalize/save/reload preset; invalid h0 after close refused; opening same-day close preview O(t) reference and no same-day close features; train tiny isolated fixture, model card, pure score and saved UI prediction same model; history/export metadata, chart/units, selection; opening model without snapshot unavailable. Test v1 model detail/legacy response, actual entry at 1440/1024, Node tests and real browser smoke. Backend restart on schema edit only when approved idle, verify UI/backend schema. No live settings/real jobs.
- Files: schema.py/service.py/registry.py/api.py thin adapters, studio/static/ml.js, studio/frontend/src/workspaces.tsx, existing frontend audit modules; generated studio/static/react/studio-react.js via npm --prefix studio/frontend run build only if TS changed; docs/MACHINE_LEARNING.md. tests/frontend/ml_target_audit.mjs or existing entry extended, tests/test_ml_prediction_api.py.

**Prompt:** Implement MLX-5 only. Add target/decision phase/custom horizon controls and target-aware preview, training summaries, model cards, evaluation and prediction history/table/export. Preserve colors/navigation; demonstrate actual Studio end-to-end using temporary fixture models. No real jobs or strategy changes. Stop for review.

### MLX acceptance gate and handoff

- Three fixture workflows: (1) after close next-session Open/High/Low/Close independent outputs and relative decoding; (2) after close direct 5/20/60-session returns, actual horizon and no inference-time override; (3) at observed open today's predicted close and return plus selected future horizon, only prior completed features and today's open. No future bar, refresh, retraining or price imputation for inference.
- All outputs match labels and units, actual exchange calendar; model-ready/label-ready separation, same input clock train/infer, frozen hashed target identity, unsupported/legacy fail closed for strict score reads; honest evaluation/calibration.
- Agent docs Python example: score verified pinned model and snapshot once per session then individual lookups in offline research consumer; snapshots never retrain/mutate config, real data or execution. Individual strategy changes excluded.
- Sequence: 0 -> existing phase 1 -> relevant phase 2 -> 4A -> MLX-1 -> MLX-2 -> MLX-3 -> MLX-4 -> MLX-5; other audit phases valid and independently approved. 4B extends MLX-1 for optional excess/rank; no duplicate target abstraction. Phase 5 only unresolved duplication; Phase 6 optional historical simulation separately gated and does not authorize strategy/execution changes. If UI prioritized, controls demo may use fixtures but certified scoring cannot bypass integrity tasks.
- Run original scoped tests plus tests.test_ml_target_contract, tests.test_ml_target_labels, tests.test_ml_target_training, tests.test_ml_opening, tests.test_ml_prediction_api, tests.test_ml_score_snapshot as each authored. Use .venv CPU fixtures; no real-model training until owner sets data/device/time/memory budget. No implementation authorized by this plan.

### 4B (P2) — Research targets: excess return then cross-sectional ranking
**Integration rule:** This is optional after MLX-1/2. Extend the same TargetSpec and decoder; do not develop a second target system or force all targets into price/return units. New OHLC/return/open-phase requirements are handled by MLX, not by 4B.
**Where:** schema.py:303–304 only simple/log return; dataset.py:409ff target; train.py:47–58,771–801 converts targets to prices/returns; inference.py:168–195 always assumes price forecast.
- [ ] First define target contract (unit, direction, allowed label support, benchmark required, price conversion possible). Existing simple/log returns backward compatible. Add future excess return stock horizon simple return minus actual benchmark horizon return under frozen benchmark and identical session endpoints. Missing/suspended/unavailable label → NaN. Future benchmark values used only in target, never features.
- [ ] Red asset returns .1,.2,.3 benchmark .05 → .05,.15,.25; label dates actual sessions, no labels beyond end. Check 1,5,10,20 horizons and corresponding purges, feature no future use; version target/cache/manifest. No false conversion to cash/price unless independent benchmark forecast defined.
- [ ] After separate approval add cross-sectional percentile on eligible same-origin cohort using defined average ties and minimum group size. Test monotonic scores, ties, missing rows, frozen universe. Rank is dimensionless; score/percentile cannot masquerade as price, return or probability. All API/CSV/evaluation/model preprocessing/label UI use explicit units.
- [ ] Do not add more architectures. Future top-20%/outperformance probabilities and volatility-adjusted return targets optional only after prior experiment, with explicit label definition and classification calibration/Brier/log loss.
**Files/tests:** schema.py/dataset.py/train.py/evaluate.py/inference.py/service.py and ML UI/docs; tests/test_ml_targets.py.
**Prompt:** Implement 4B excess return first after MLX-1/2; seek approval for percentile ranking. Extend existing TargetSpec with exact label fixtures. Do not fabricate predicted prices for excess or rank targets.

### 4C (P2) — Ranking metrics and economic-evaluation disclosure
**Where:** evaluate.py:50–95 daily IC/rank IC, 123–175 zero/persistence/train mean/ridge baselines; train.py:735–748,815–838 metrics; service.py:334ff, ml.js:2442ff evaluation.
- [ ] Top decile return, top-minus-bottom spread, precision@5/@10 (predeclare realized best-K or top bucket definition), monthly Rank IC, cohort counts. Deterministic ties, small-cohort policy, cap K, missing values/constant ranks → unavailable not fabricated zero. Red synthetic ranked fixture with independent expected values.
- [ ] Compare model/baseline on identical date-symbol cohort and target units, show counts, MAE/RMSE and daily/rank IC retained; coverage by date/horizon/regime after 4A. No pooling duplicate timestamps as independent.
- [ ] Turnover, net cost-adjusted returns, max drawdown and regimes require explicitly lagged, tradable, portfolio-level simulation with holdings/liquidity/fees/overlapping horizons. Top decile labels are not executable returns. Keep statistical dashboard separate from simulated economic outcome; defer portfolio claims until appropriate simulation in 4D/6. No double-counting costs, no in-sample economic claims.
- [ ] UI minimal additive metrics/disclosures; preserve layout/theme. Tests exact metrics, same baseline cohorts, no empty-cohort misleading results.
**Files/tests:** evaluate.py, train.py, service.py, static/ml.js; tests/test_ml_rank_metrics.py.
**Prompt:** Implement 4C ranking metrics first. Same cohorts, explicit units/ties/missingness. Economic metrics only under separately defined execution simulation; do not imply investable edge.

### 4D (P2, separately approve compute) — Preregister controlled experiments
- [ ] Immutable protocol before seeing final results: frozen assets/data/versions, aligned calendars, date splits for each horizon, information cutoffs, target units, features, seeds 11/23/37 or agreed, budgets and primary ranking metric. Price/volume baseline first; verified fundamental features only after 2A/2F.
- [ ] Compare existing GRU and GBM with zero, persistence, train-mean, ridge on same date-symbol evaluation cohort. Horizons 1/5/10/20, repeated seeds, expanding and fixed chronological evaluation. Use validation for selection, reserve final test for one final assessment. Additional tuning requires new unobserved holdout.
- [ ] Feature ablation: price/volume vs technical vs benchmark vs verified aux. Statistical mean rank IC, monthly stability, spreads, precision and uncertainty date-block estimates (stock observations on same date correlated); report regime and coverage caveats. Today's saved screen is not historical index membership: disclose selection/survivorship bias unless verified historical membership available.
- [ ] Report model/config/data IDs, exact date cohorts, run times/memory, baseline differences, uncertainty and negative findings honestly. Initially tiny dry-run fixtures only; ask owner to approve actual data and CPU/GPU budget before any sweep. No additional architecture.
**Prompt:** Prepare 4D protocol and dry run only. Preregister exact cohorts, dates, seeds, horizons, ablation and metrics. Do not train real models until I approve data and budget. Do not optimize against saved QA/test results.

**Phase 4 gate:** correct split/calibration, target and ranking metric units; reproducible predeclared tests/experiments; no claims of predictive edge based on smoke runs. A model must demonstrate additional evidence before integration.

## Phase 5 — Architecture consolidation only after corrections

The audit's architecture candidates are justified by replicated decisions rather than file length. Extract only real duplicated responsibilities. Keep existing public entry points and UI intact with small compatible wrappers; run equivalence tests with fixed fixture before/after, check runtime and RAM. If a previous fix already removed duplication, skip extraction.

| Task | Current responsibility seam | Proposed contract and gate |
|---|---|---|
| 5A Dataset/PIT | data.py preview, dataset.py prep, auxiliary.py, inference.py rebuild | Shared frozen as-of dataset specification and one calendar/availability/eligibility policy. Real OHLC/aux adapters. Tests preview/prep/rebuild parity, prior-history invariance, identity, no future registry decisions. After 2A-D. |
| 5B Training/eval | train.py _fit_gru/_fit_lgbm repeat preprocessing, selection, target, validation | Shared fold preparation, train-only preprocessing, target conversion, calibration/evaluation, verified publication; GRU/GBM adapters own fit/predict/serialize. Compare same seeds/fixture results, no extra large array copies, no test leakage. After 4A and MLX-1/2 (4B only if approved). |
| 5C Artifact/inference | registry/train/inference/dataset | One model loader/validator and frozen compatibility contract, verified staging commit and safe prediction classification. Tests checksum corruption, legacy, reload and score identity. After 2D-E. |
| 5D Shared Studio jobs | studio/jobs.py + worker.py; studio/ml/jobs.py + worker.py | Common record/status, timestamp ordering, capacity/lock, subprocess/reaping, retry/cancel/commit; backtest and ML adapters own work/progress. Already share _CREATE_LOCK and _PROCESSES; consolidate actual duplication only. Mixed lifecycle, capacity and crash tests. |
| 5E Frontend state | static/ml.js 4260 lines plus existing React/TS src | Separate experiment configuration/validation, dataset plan/preview, training polling, evaluation, model registry and prediction state into focused controllers/components with one normalized config and request sequencing. Preserve DOM IDs/routes/layout/theme, responsive charts/panels/keyboard and lazy loading. Incremental migration, not full rewrite. Actual browser regression at 1440/1024. |

**Prompt for each, separately approved:** Implement only Task 5A (or 5B, 5C, 5D, 5E as I specify). Re-check actual duplication after completed fixes. Add equivalence tests first, extract smallest deep interface, preserve existing API and behavior. Demonstrate reduced duplication and no regressions. If extraction no longer adds value, report and skip. Stop after my audit.

## Phase 6 — Optional historical ML score integration (owner approval REQUIRED)

Not a request to repair strategies or trade. Reuse MLX-4 research score/snapshot API, never create a second integration path. Opening-phase forecasts require independently verified opening inputs and cannot assume same-open fills. The research question is whether independently verified, historically valid offline ML ranking improves selection when several candidates compete for fixed capital. Do not start until all integrity gates and controlled research evidence justify it.

- [ ] Design rolling score snapshots for historical simulated dates using only models where all training/selection/calibration label ends and proven model-ready cutoff precede the score session; record model ID, true creation timestamp separately, frozen data+feature contract, score date/session, horizon, classification, eligible member ID, scores, checksums and provenance. Never compute historical scores with a future-trained model or overwrite published scores. Use a model per legitimate historical cutoff/rolling window, not today's model reused retrospectively.
- [ ] Design a read-only offline candidate ranking adapter. Missing/invalid/corrupted/diagnostic score unavailable, defined baseline behavior; exact frozen order, deterministic ties. Existing strategies, position sizing and fill logic unchanged. Run in separate research-only comparison, not a live agent/trading workflow. Any engine interface extension needs separate scope approval and proof ML disabled = existing output exactly.
- [ ] Compare unchanged strategy-only control and score-ranked offline cohort with same dates, universe, data, lag (earliest next eligible session after close), costs, slippage, holding rules, liquidity, lots/cash constraints. Explicit overlap policy for horizons; actual net return, turnover, drawdown, regime robustness and uncertainty. Test time boundary, tampering, missing and tied scores, cash constraint, disabled path; no real orders. Report empirical evidence, not recommendation to trade.

**Prompt:** Prepare Phase 6 historical score-snapshot and offline comparison design only; no implementation or strategy edits until I approve. Enforce fully as-of model availability and fixed data. Keep existing execution unchanged.

## Final acceptance and operational handoff

Use project .venv and existing scripts; run actual new test module names created by approved phases. Keep tests isolated. Suggested commands from repo root:

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_studio_ml -v
.\.venv\Scripts\python.exe -B -m unittest tests.test_audit_repairs tests.test_optimizers tests.test_studio_execution tests.test_studio_job_settings -v
# Run new scoped test modules for each authorized task.
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
npm --prefix studio/frontend test
# Only when TS/build inputs change:
npm --prefix studio/frontend run build
node --check studio/static/ml.js
git diff --check
```

- [ ] Feature normalization/config → dataset → fitting; CPU checkpoint identity; append-future invariance; fold/calibration windows and test lock; eligibility and frozen universe; malformed/corrupt artifact; missing/partial auxiliary; exact preview; mixed job cancellation/chronology; historical period and recover-equivalence. All use fixtures, not external vendors. Full suite reports exact failure counts; only existing documented excluded priority failure acceptable pending separate strategy work.
- [ ] Actual Studio entry UI audit with isolated local server and temp preferences/data: normalized effective feature window shown, exact dataset preview and split, small temporary train/reload, in-sample normal forecast blocked, frozen universe/eligible prediction, job state truth, prior layout/themes/panels intact. If server schema changed, advise/restart only approved idle server; verify live backend/frontend versions match before saving actual settings.
- [ ] Review working-tree diff against backed-up original and scope; unchanged individual strategies verified, no database/model overwrite, no dependency upgrade. Update docs/MACHINE_LEARNING.md with actual contracts only after respective authorized task, never claim guarantees not tested.
- [ ] Per-task response: precise reproduction, files changed, tests run/results, remaining baseline errors, migration/old evidence impact, backup+rollback, audit request. No further work until Warren approves.

**Five highest-risk review classes:** unknown vintage/revision (2A); label realization and calibration after requested forecast date (1C/1D/4A); mutable registry/benchmark/date alignment (2B–D); corrupt artifacts and false auxiliary completeness (2E–F); torn outputs, reordered inputs and late cancel (3A–D). Every class gets deterministic regression evidence before release.

**Recommended next instruction:** Give your agent the master prompt and this combined file, then say "Execute Task 0 only, then stop for audit. Recommend the next unmet dependency; after approval execute one task at a time." Prioritize the correctness gates and MLX path above, not more architectures. No source code changes were made by David in producing this document.
