# Quant Studio engineering handoff

Last completed on 2026-12-30 — Task 1G — Historical end-date precedence.

Use the [combined plan](superpowers/plans/2026-12-30-quant-studio-remediation-and-ml-expansion.md).
The local copy matched the supplied Downloads file by SHA-256. Work one feature
at a time, update this log after verification, then pause for review. Preserve
existing user edits. Use isolated fixtures, verified backups, and no real training,
live data writes, strategy changes, commits, pushes or delegated tasks.

## Baseline

- Branch `studio-v6-replay-scope`, HEAD `567161a`. The project already had
  47 tracked changes and numerous untracked files, including all of `studio/ml/`
  and `tests/test_studio_ml.py`. Transfer the working files along with this log.
  Git diff alone omits these files.
- Python 3.15.2, NumPy 2.5.4, pandas 3.1.0, torch 2.16.0+cu134,
  LightGBM 4.7.0. Schema v1, initial feature version 1.
- Original ML tests passed 13/13. The existing period test bypassed normalization.
  The plan's known strategy-priority failure is excluded. Full suite not rerun.

## 1A — Feature period overrides and dataset identity

- Edited `studio/ml/schema.py`, `features.py`, `dataset.py`, and `__init__.py`.
  Added `tests/test_ml_config_roundtrip.py` and this handoff.
- Normalization preserves dynamic period keys for validation. Unknown parameters,
  malformed values, invalid ranges, fractional session counts and inconsistent
  skip/lookback, short/long or fast/slow pairs produce validation errors.
- Feature version 2 hashes ordered selections and resolved parameters. Explicit
  defaults and omitted defaults match. Inactive valid overrides do not change
  dataset identity. Dataset manifests expose `effective_periods`, included in
  new model manifests under `dataset.effective_periods` through dataset_summary.
  Prior datasets and models were left intact. Previously discarded settings
  must be entered again. Task 1F supersedes this cache version with v3.
- Before the repair the new tests reproduced lost settings, identical 5/17
  fingerprints and ignored invalid periods. After repair 16/16 tests passed.
  Run from project root in PowerShell:

  ```powershell
  .\.venv\Scripts\python.exe -B -m unittest tests.test_ml_config_roundtrip tests.test_studio_ml
  ```

- Verified service settings and preset round-trip, synthetic price panel and
  preview, exact 17-session calculation versus 5, split preview dataset match,
  and training input acceptance/rejection. The test interrupts before fitting.
  No browser run or model publication. Existing pandas warning for astype(copy=False)
  in features.py. Reviewed file diffs against verified originals.
- Rollback: compare each of the four source files with the same basename in
  `backups/ml_1A_20261230_233542/` (hashes verified before editing). Restore
  only 1A changes from those copies, preserving any later edits. The regression
  test and this log are new files.

## 1B — Independent GRU checkpoints

Independent CPU snapshots and a second validation pass before publishing in studio/ml/models.py and train.py. Worker moves cancelled best checkpoints into the job directory. tests/test_ml_checkpoints.py reproduced 3 failures, now 4/4 pass including NPZ, corrupted restore, cancellation and early stop. CPU fixture only. Backup backups/ml_1B_20261230_233831.

## 1C — Prediction eligibility and diagnostics

Prediction dates now require observable training and selection outcomes. Diagnostic opt-in, classification and cutoff flow through studio/ml/{inference,train,service,api,registry}.py and studio/static/{index.html,ml.js}. Legacy models with incomplete metadata require diagnostics. Historical eligibility simulates availability and does not prove the model existed then. tests/test_ml_prediction_eligibility.py reproduced 2 failures and passed after repair. Backup backups/ml_1C_20261230_233959.

## 1D — Walk-forward spacing and overlap

studio/ml/dataset.py, train.py and studio/static/ml.js now use split version 2. Fold starts advance by exactly the configured step. Partial plans are rejected with counts. Overlapping validation rows use the latest eligible fold per stock/date, while individual fold metrics remain available. tests/test_ml_splits.py failed before the fix, then passed 3/3 including 10 spacing and purge combinations. Node syntax passed. Backup backups/ml_1D_20261230_234256.

## 1E — Exact dataset selection

studio/ml/{dataset,service,train}.py and studio/static/ml.js select the exact current fingerprint, check manifest identity, versions and array presence, and invalidate stale previews. A damaged manifest blocks training until Prepare dataset rebuilds it. No full array checksum scan. Validation-only changes reuse features. tests/test_ml_dataset_preview.py and tests/frontend/ml_dataset_preview.mjs reproduced wrong selections. Five Python cache/config tests and the headless Chrome controller mock passed, including a late B response after selecting A and an uncached C. Backup backups/ml_1E_20261230_234349.

## 1F — Feature math and missing data

- Updated `studio/ml/features.py`, `dataset.py`, `__init__.py` and `inference.py`.
  Feature version 3 fixes beta using complete paired observations and consistent
  population covariance and variance. The default MACD histogram and volume
  trend need 33 and 39 prior sessions. Coverage and preparation share these
  requirements. The existing UI reads them from the coverage plan.
- Zero disables price and numeric daily auxiliary forward-fill. A positive
  limit keeps its previous meaning. Board labels persist until replaced.
  Filled prices cannot make a missing session tradable or create labels.
- `tests/test_ml_feature_math.py` reproduced bad beta, undercounted history,
  a zero-fill crash and silent attempts to rebuild incompatible panels. All
  five tests now pass, including registry defaults, minima and maxima.
  Backup `backups/ml_1F_20261230_234625/`.

## Handoff after 1B through 1F

- Restart Studio and reload the page to use the changes. Prepare v3 datasets
  and retrain for new forecasts. Older saved artifacts remain on disk.
  A historical prediction needs the model's original cached panel. A model
  from a different feature version cannot extend that panel with the current
  formulas. Existing prediction records without eligibility proof are
  labelled unverified on read and export.
- 33/33 focused Python tests passed. A temporary two-epoch GRU ran three
  overlapping folds and reloaded the saved model. Preview and saved dates
  matched, 36 fold rows became 20 distinct rows, and the first test date
  produced an eligible prediction. A separate two-round LightGBM smoke
  check also passed on the fixture. These checks measure correctness only.
- Headless Chrome passed with mocked requests to the ML controller.
  Node syntax and scoped whitespace checks passed. No full Studio or GPU
  run, production training, live writes or model publication. The unrelated
  baseline strategy-priority test was outside this focused suite. The
  existing pandas warning about `astype(copy=False)` remains.
- Reproduce from the project root in PowerShell.

  ```powershell
  .\.venv\Scripts\python.exe -B -m unittest tests.test_studio_ml tests.test_ml_config_roundtrip tests.test_ml_checkpoints tests.test_ml_prediction_eligibility tests.test_ml_splits tests.test_ml_dataset_preview tests.test_ml_feature_math
  node --check studio/static/ml.js
  node tests/frontend/ml_dataset_preview.mjs
  ```

- Reviewed scoped file changes against verified timestamped backups.
  To roll back, compare matching basenames in each backup in reverse task
  order, from 1F to 1B. Preserve other edits. New files for this batch are
  the five Python test modules in 1B–1F and the browser mock.
  Copy untracked source, tests, plan and this log when transferring work.

## 1G — Historical end-date precedence

- Completed on branch `studio-v6-replay-scope`, HEAD `567161a`. The only
  production edit was `quant_trading/execute.py` in `_engine_setup_kwargs`.
  It already had local edits. `tests/test_audit_repairs.py` and this log were
  already untracked. All three were backed up and hash-verified before editing
  in `backups/ml_1G_20261230_235125/`. For rollback compare matching basenames
  and undo only 1G changes. Preserve prior work.
- Reproduced a one-year request ending 2023-12-29 incorrectly starting
  2024-06-05 and ending 2025-06-05. The shared setup function had replaced
  the requested end with the research cutoff. It now derives 2022-12-29
  through 2023-12-29, preserves explicit dates, and defaults a missing end
  to the cutoff. Chose to reject ends beyond the cutoff and reversed ranges
  with clear errors. Without a cutoff, the existing engine rules still apply.
- Three new tests initially failed. All four focused date tests passed after
  repair. Quick run preserved a Sunday request and recorded Friday as the
  last actual session. Search and frozen replay matched the expected session
  list. Earlier bars remained available for indicators and were excluded
  from simulation. The original standalone reproducer passed.
- 30/30 tests passed in an isolated temporary SQLite fixture using synthetic
  bars and a fixed cutoff. Included audit repairs, analysis, optimizers, replay,
  search memory and SearchIntegrationTests. No full suite or live Studio run.
  No strategy edits, production data changes, commits or pushes.
- Repeat the four focused tests from the project root in PowerShell.

  ```powershell
  .\.venv\Scripts\python.exe -B -m unittest tests.test_audit_repairs.AuditRepairs.test_research_cutoff_and_warmup tests.test_audit_repairs.AuditRepairs.test_research_end_date_precedence tests.test_audit_repairs.AuditRepairs.test_research_rejects_future_and_reversed_windows tests.test_audit_repairs.AuditRepairs.test_historical_sessions_in_quick_search_and_frozen_replay
  ```

- Existing snapshots were left intact. The implementation fingerprint includes
  `execute.py`, so strict resume or cost replay of older snapshots may be
  rejected after this change. Keep the verification guards in place.
- Stopped at the user's request after the passing regression run. No work
  started on 1H.

## Next task

1H — Mixed job time ordering. Wait for explicit authorization before starting.
