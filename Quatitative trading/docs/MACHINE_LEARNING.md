# Machine Learning workbench

The ML workbench is a top-level **Machine Learning** workspace in Studio. It
prepares a point-in-time daily panel from the existing cache, converts it into
causal feature sequences, trains and evaluates **GRU** (PyTorch) or
**LightGBM** models, stores every experiment as a self-describing artifact, and
generates as-of predictions without retraining.

It is deliberately separate from the backtesting engine: no trading strategy,
engine, API payload or forward-test behaviour is changed. The only shared
services are Studio's navigation, HTTP server, job store/log/cancel/retry
mechanism and Ledger design system.

## Quick start

1. Start Studio normally (the first launch after this update should use a hard
   refresh if the browser has cached assets):

   ```powershell
   .\.venv\Scripts\python.exe -m quant_trading studio
   ```

2. Open **Machine Learning** in the left rail.
3. Review **Dataset** and **Features**. Defaults are a 2024-01-02 to
   2026-12-25 span, all local stocks, a 60-session lookback, one-session
   horizon and 23 causal OHLCV features. The coverage panel explains every
   excluded stock before anything is prepared.
4. Optionally **Refresh data** to download the point-in-time auxiliary cache.
   **Prepare dataset** does this automatically when selected features need it.
5. Choose **GRU** (default) or **LightGBM** in **Model**, tune **Overfitting &
   validation**, then **Start training** in **Training Center**. The job runs in
   a separate worker process and can be cancelled; its progress is recoverable
   after refreshing the page.
6. Inspect test metrics, baselines, charts and feature importance in
   **Evaluation**. Rename, retrain, compare, export or delete experiments in
   **Models**. Select a model and date in **Predict**.

## Ordered daily OHLCV inputs

In **Features**, enable any combination of Open, High, Low, Close and Volume
in the candle category, optionally alongside indicators. **Dataset lookback**
sets the indicator history (5–252 trading sessions). **Features → Candle
lookback** sets the separate latest completed OHLCV window (1–252 sessions),
or 0 to inherit the dataset lookback. The forecast horizon is independent.
For example, 60 indicator sessions and 10 candle sessions give LightGBM
50 ordered OHLCV values with five candle channels, plus six summaries for
each other channel in automatic mode. A GRU right-aligns both histories on
a common timeline and zero-pads older positions outside the shorter input
after fitted preprocessing. This padding is not observed market data.
If only candles are selected at close, the sequence length is the candle
window alone. At opening, the separate opening-gap channel follows the
indicator lookback. Every sample advances one trading session.
For 20 sessions and five candles without
missingness flags, a GRU sees a 20 x 5 sequence. LightGBM Automatic builds
100 ordered candle columns; non-candle features retain their six summary
statistics. Explicit All lags keeps order for all channels; Summary only
discards candle ordering and is for comparison/legacy behavior.

Price encoding defaults to each O/H/L/C divided by the immediately preceding
observed close minus one. Raw level uses the selected research-price basis.
Volume defaults to log(1 + volume), or raw observed volume. A real zero-volume
bar and absent data remain distinct; absent bars are not fabricated from
filled prices. Fitted scaling/missing-value transforms use only fold training
data. At an opening origin, the sequence ends on the previous completed
session; only the separate known opening gap can represent the current
session. No current-day high/low/close/volume enters the opening input.

After preparing a dataset, select a sample in preview to inspect its ordered
dates, encoded candle observations, presence and shape, with the target and
opening gap shown separately. Preview shows inputs before model-specific
fitted transforms. Train a new model to learn the new features; old models
retain their original frozen input contracts. The saved model pins the
resolved design, lookback, channel/lag order, dimensions and candle encoding,
and predictions reuse that contract. Large LightGBM matrices can be refused
with a memory warning rather than silently downsampling.

A limited matched-cohort CPU experiment found combined ordered candles plus
factor summaries had the highest validation rank IC, but indicators alone
had the lowest validation MAE. The default combined design's held-out rank
IC was about 0.014, which does not establish useful predictive power.
See `OHLCV_FORWARD_UPGRADE_PROGRESS.md` for the exact study and limitations.

## Data and point-in-time policy

The canonical price source remains `data/stocks.db` (forward-adjusted Yahoo
legacy tables and Eastmoney forward-adjusted additions). The ML code opens it
read-only, validates the calendar and never adds columns or rows to it.

Two limitations are real and intentionally surfaced rather than faked:

- Only **daily** bars exist; the frequency field is read-only.
- Only **forward-adjusted** prices exist; no adjustment factors or raw prices
  are stored. Prediction prices are in that same adjusted basis.

Auxiliary data is cached separately in `data/ml_aux.db`:

- daily amount, turnover rate, PE(TTM), PB(MRQ), PS(TTM), total/float market
  value, free shares and board/industry (Eastmoney valuation and K-line
  endpoints);
- reported revenue, net profit, YoY growth, ROE, gross/net margin, debt ratio,
  operating cash flow per share, EPS, BPS, total shares (Eastmoney F10 main
  financial indicators).

**PIT fundamentals:** a report becomes usable only on the next `szzs` trading
session after its public `NOTICE_DATE` (falling back to `UPDATE_DATE` and then
`REPORT_DATE` only when notice is missing). Both notice and vendor-update dates
are stored for provenance. The vendor row can reflect later restatements, and
the cache stores values ingested at sync time rather than a complete vintage
history; this residual limitation is documented in the UI and should be
considered when interpreting fundamental features. Ingested rows are cached so
later restatements do not rewrite already-stored history.

The project's `data/tushare.key` token is currently rejected by Tushare. The
auxiliary cache therefore uses Eastmoney's public endpoints (the same vendor
already used for the added price history). A valid Tushare Pro token can be
added later behind the same auxiliary-cache interface.

### Universe, calendar and exclusions

- **All local stocks** is the default universe. Saved Studio universes are
  available but were curated from a 2026 screen and therefore add selection
  and survivorship bias; the UI warns when one is selected.
- The canonical calendar is the union of selected stock sessions, stripped of
  sessions where more than half of the stocks present have zero-volume flat
  bars (e.g. 2024-07-05). This rule is configurable.
- A stock is excluded when it lacks enough pre-span history for
  `(lookback - 1) + feature warm-up`, when its coverage of the Effective Span
  is below the minimum, or when it has no observations in the span. Every
  exclusion carries a reason code and message.
- Missing bars inside the span are flagged. Prices may be carried forward for
  at most the configured limit for feature continuity; **targets require
  actual tradable observations at both ends**. Zero-volume/flat bars are not
  treated as trades.
- Invalid OHLC bounds are clamped; extreme daily moves are flagged and
  training labels are clipped at `±target_clip` (default 20%); validation and
  test labels stay raw. Metrics are reported in simple-return units.

The local database contains only currently curated, listed names; some
survivorship bias is unavoidable without a delisted/full-market history. The
workbench uses all 108 local stocks by default and never applies future-return
screening.

## Features

Feature registry (v1): 52 causal features in seven categories — returns and
momentum; trend/technical; volatility and risk; volume and liquidity;
fundamentals; valuation and size; market, sector and cross-section. The default
23-feature preset uses only OHLCV-derived features so the first training works
without any external data. Turnover, fundamentals, valuation and
sector-relative features become available after the auxiliary cache is synced.

The Dataset/Features areas show source status badges (`ready`, `partial`,
`needs_sync`, `failed`) and the selected feature count plus actual input width.
`missing_flags` optionally adds one 0/1 channel per selected feature. Periods
are editable per feature; normalization, winsorisation and missing-value
policy are global settings.

Feature definitions are reference-period based and vectorised on wide
`date × stock` panels. Window summaries for LightGBM are `last`, `mean`,
`std`, `min`, `max`, `slope = (last-first)/(L-1)`; GRU consumes the ordered
`L × channels` window.

## Training, validation and leakage controls

- Targets are next-`h`-session returns in the stored adjusted price basis;
  simple return is the default, log return is also supported. Sample dates
  satisfy `t + h <= Effective Span end`, so the final `h` sessions are
  prediction-only.
- **Chronological holdout** (70/15/15 default) fits on train, early-stops on
  validation and evaluates once on the locked test block. **Walk-forward**
  trains sequential expanding folds inside train+validation; the last fold's
  best checkpoint is published and aggregate out-of-sample fold metrics are
  stored. The final test block is never touched before evaluation.
- `purge = horizon + embargo_sessions` removes the tail of each earlier split
  so its labels cannot resolve inside the next block.
- Preprocessing is fitted only on raw panel rows ending at the last training
  position (including causal warm-up) for that fold. Imputation medians,
  scaling, winsor bounds and target mean/std are saved in the artifact.
  Validation/test are transformed with those training statistics.
- Early stopping, checkpoint choice, conformal calibration and permutation
  importance use validation only. Test is scored once. There is no automatic
  hyperparameter search.
- Seeds drive Python/NumPy/PyTorch/LightGBM shuffles. CUDA/cuDNN determinism
  flags are set; exact bitwise reproducibility is not guaranteed by PyTorch.
- The test set is explicitly labelled; metrics are computed on test rows only.
  Baselines are zero return, previous-horizon return, training-mean return and
  closed-form ridge on latest features (fitted on training labels only).

## Metrics and uncertainty

Metrics: MAE, RMSE, R², directional accuracy, IC (mean daily cross-sectional
Pearson; pooled IC is stored too), Rank IC (mean daily Spearman), Rank ICIR and
positive-IC share. The Evaluation view also shows train/validation loss curves,
predicted vs actual closes, per-stock price paths, prediction-error histogram,
feature importance and the baseline table.

Uncertainty is a **90% split-conformal interval** using absolute residuals from
the published fold's validation set (at least 30 residuals required). It is
reported as a half-width in return units and as predicted-close bounds. It is
omitted when statistically unsupported. It is not a guarantee of coverage.

Feature importance is permutation MSE increase on validation for GRU, and
LightGBM gain aggregated by base feature for LightGBM. Only positive
contributions are aggregated for the main chart.

## Predictions and artifact safety

**Predict** loads a saved model's architecture, weights, channels, preprocessing
statistics and target transform. It rebuilds features using the model's saved
feature specification as of the selected session. It never uses the current
unsaved form state and never retrains. The model's trained panel is used when
available; for a later date a fresh causal panel is built. Predictions are
restricted to stocks supported by the model panel; selecting a saved universe
intersects it with that panel. Non-tradable stocks and incomplete windows are
counted as excluded.

Artifacts live under `backtest_results/ml/` by default:

```text
models/<model_id>/
  manifest.json         model config, dataset snapshot, metrics, provenance
  preprocessing.json    channels, scaler/median/winsor state, target stats
  weights.npz           GRU float32 state dict (allow_pickle=False)
  model.txt             LightGBM text model (no pickle)
  history.json          published fold epochs and all fold histories
  metrics.json          test/validation/baseline/fold metrics, calibration
  importance.json       feature importance
  test_predictions.csv  every test prediction with closes, errors and bounds
predictions/<id>/
  prediction.json       as-of date, model snapshot, rows, exclusions
  predictions.csv       export copy
datasets/<fingerprint>/  feature/target/close/tradability arrays + manifest
```

Model ids and filenames are server-generated; exports are confined to the
model directory. Weights are loaded from NPZ with `allow_pickle=False` or from
LightGBM text, never from user-supplied pickles. The manifest records package
versions, seed, dataset fingerprint, split ranges and SHA-256 checksums for
the non-manifest artifacts.

`ML data sync`, `ML dataset preparation` and `ML training` use the existing
Studio job store (`backtest_results/studio_jobs`) and appear in Activity/Home.
They run through `studio.ml.worker`, count against the existing worker
capacity, and stop cooperatively via the standard cancel marker. A failed or
cancelled training job never publishes a model. Training checkpoints are
written to staging (`best_checkpoint.npz` for GRU) and the best state is saved
as the final artifact.

## Dependencies and reproducibility

Added pins (also in `pyproject.toml`/`uv.lock`):

- `torch==2.16.0+cu134` from `https://download.pytorch.org/whl/cu134` (CUDA
  13.4; CPU-only fallback is selectable in the UI);
- `lightgbm==4.7.0`;
- `scipy==1.18.1` (LightGBM dependency).

The installed environment is Python 3.15.2 with CUDA available on the RTX 5060
8 GB Laptop GPU. `Auto` selects CUDA for GRU; LightGBM uses CPU in the current
wheel. To reinstall:

```powershell
uv sync
```

## Known limitations

- Daily, forward-adjusted bars only; no intraday, raw prices or adjustment
  factors.
- Eastmoney is a public, unofficial endpoint; an outage can block aux features
  until retry. Cache status is displayed, and OHLCV-only models are unaffected.
- Historical Eastmoney rows may reflect later vendor restatements; PIT logic
  prevents use before publication but is not a complete revision-vintage
  archive.
- Local survivorship bias (current names only), no historical index
  constituents, no delisted names.
- Walk-forward publishes the last fold's best model rather than refitting on
  all pre-test data; the test block is untouched. This is stated in the UI.
- No hyperparameter search, ensembling, cross-sectional ranking objectives or
  transaction-cost-aware model selection. Research predictions are not
  investment advice; predictive performance is not guaranteed.

## Verification scope

Verification for this delivery was intentionally lightweight:

- 13 new ML unit tests plus 8 existing job/execution tests passed; JS syntax and
  encoding checks passed.
- The default 107-stock dataset was prepared (76,996 valid target samples,
  722 sessions); both model families were trained for 2 epochs / small round
  budgets on a 17-stock universe, saved, reloaded and used for independent
  prediction. A 2-fold walk-forward LightGBM run and a 14-feature PIT
  auxiliary-data run also passed.
- One real Chrome workflow exercised **configure -> prepare -> train -> evaluate
  -> predict -> reload** in Studio; a follow-up pass verified charts, persistence,
  mobile 390 px layout and that Home still opens, with no page errors or failed
  requests.
- A small auxiliary sync for 17 saved-universe names completed; one additional
  symbol was checked in isolation for announcement-date availability.

Not benchmarked: a full 108-stock × 80-epoch GRU training run, long walk-forward
runs, live LightGBM through the UI, all CRUD/compare actions in the browser, and
auxiliary sync across all 108 instruments. See
`backups/studio_ml_20261228_230012/QA_REPORT.md` for detailed evidence and
limitations.

## Engineering update (2026-12-31)
- Feature version 8; rebuild prepared datasets and retrain new models, preserve older files. New models and dataset arrays are checksummed; legacy unverified artifacts cannot be silently promoted.
- Select TuShare causal adjusted data for ML research. Model price forecasts use the stored research scale. Execution uses raw quotes and valuation uses raw closes. Engine signal prices and tax policy are separate options. Defaults are `signal_basis="provider"` and `dividend_tax="gross"`. For TuShare equities, `causal` scales signal history using the first input factor. The `cn_individual` simulation debits withholding at transfer-session close. It stops on a held stock distribution outside the reviewed cases in [the handoff](CORPORATE_ACTIONS_HANDOFF.md). Never add cash or stock credits again to adjusted-price P&L.
- Decide close/open and direct target open/high/low/close/return or close excess return. Horizon is exchange session offset 0..252; h=0 requires opening and unknown target. Labels use actual endpoints, not next available stock bar. Price outputs are relative scalar encodings; excess is standalone benchmark-relative and never price convertible.
- Opening input: earlier completed indicators + today observed open gap; no current high/low/close/final volume. Manual immutable opening snapshots can be evaluated with diagnostics only. There is no verified live opening quote/vintage source; no same-auction fill can be inferred.
- Independent calibration reserve and purge; exact finite-sample residual rank. Coverage is empirical, time/stock dependence precludes a promised nominal market coverage.
- Strict fundamental observations usable only after publication and recorded first observation, never backdate current vendor restatements. Legacy fundamental DB remains untouched. Required field coverage checked before training.
- Read-only simulated research score example (pinned ID; replace placeholder with real trained ID; no trading):
  ```python
  from studio.ml import predictor
  result = predictor.score("m-your-trained-id", origin_date="2026-12-25",
                           decision_phase="close", symbols=["600000.SH"],
                           allow_simulated=True)
  ```
  POST /api/ml/score accepts the same JSON fields. Simulated data is not strict historical-vintage proof; without explicit opt-in the request fails closed. UI /api/ml/predict records history. Optional score snapshot reader is research-only; no strategy integration or live order path added.
- See docs/CORPORATE_ACTIONS_HANDOFF.md and docs/ML_EXPERIMENT_PROTOCOL_DRAFT.json for tested milestones, limitations, and preregistration. No actual GPU sweep or live orders.

### Reusing a frozen research score

The model fixes the decision phase, target and session offset. Use a pinned model ID, an actual held-out session and a code from its frozen universe. For the example above, the equivalent JSON body for local `POST /api/ml/score` is

```json
{"model_id":"m-your-trained-id","origin_date":"2026-12-25","decision_phase":"close","symbols":["600000.SH"],"allow_simulated":true}
```

Use JSON booleans. For historical simulation, collect full batches once per session by omitting `symbols`. For example, to look up one symbol from the Python result above, use

```python
reader = predictor.PredictionSnapshotReader([result], allow_simulated=True)
row = reader.get(result["model_id"], result["origin_date"], "close",
                 "600000.SH", expected_target=result["target_spec"])
```

The reader excludes diagnostics and returns `None` for missing keys. The scorer rechecks frozen data and model checksums on each request and reuses at most one complete frozen batch. New dates or manual opening quotes trigger fresh calculations. There is no verified live adapter. Set `diagnostic=true` for a manual opening snapshot or archived opening replay. A missing target date beyond the known calendar is returned as `null` with a reason. The UI saves history through `/api/ml/predict`. Inspect the origin, target date, basis and verification status before comparing a stored prediction to later observations.

### Independent-review safeguards (2026-12-31)

Drop-row preprocessing preserves nonfinite inputs as missing before winsorization/cross-sectional transforms. Detached prediction readers accept only an explicitly opted-in, known simulated-historical score (`strict_eligible=False`, `verification_status="simulated_historical_source"`); a caller-provided `strict_eligible=True` cannot promote this release to verified data. The offline source still does not authenticate historical vintages or live openings.
