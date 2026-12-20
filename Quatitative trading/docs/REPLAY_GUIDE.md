# Custom Top-N Replay Guide

These files let you reload saved top strategy settings and test them under a
customized engine setup and product set without modifying the original search
results.

| File | Role |
|---|---|
| `quant_trading/test.py` | Interactive runner/CLI for customized top-N replay |
| `quant_trading/custom_replay.py` | User-editable source run, engine overrides, products, scoring and output options |
| `replay.py` | Reusable loading, settings-building, replay and saving functions |
| `plots.py` | Replay progress, dry-run plan, summary printing and comparison chart |

## 1. Default Usage

```powershell
.\.venv\Scripts\python.exe -m quant_trading replay
```

With the supplied defaults this:

1. Finds the latest `completed` run in `backtest_results/run_index.json`.
2. Loads the top 10 valid, distinct configurations from its `leaderboard.csv`.
3. Rebuilds indicator templates once with the customized products/engine.
4. Replays each saved configuration and materializes all analysis gauges.
5. Prints source-vs-custom statistics and writes results in a new folder under
   `backtest_results/custom_replays/runs/`.

`python -m quant_trading replay` is the replay entry point, not the
unit-test suite. Unit tests remain:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Preview without running backtests:

```powershell
.\.venv\Scripts\python.exe -m quant_trading replay --dry-run --top 10
```

## 2. Customize `quant_trading/custom_replay.py`

### Source settings

```python
SOURCE_RUN_ID = None          # latest completed run
# SOURCE_RUN_ID = "20261217_215359_989700"
TOP_N = 10
UNIQUE_CONFIGURATIONS = True
```

### Product set

All configured products:

```python
PRODUCT_KEYS = None
```

Only a chosen subset:

```python
PRODUCT_KEYS = ["gyfl", "lxjm", "zghx", "sddq", "cjdl", "zsyh"]
```

Every key needs a matching SQLite table in `data/stocks.db`. `CUSTOM_PRODUCTS` can
replace the mapping, subject to the same table-name requirement.

### Engine settings

Any key not overridden keeps the value from `config.ENGINE_SETTINGS`:

```python
ENGINE_OVERRIDES = {
    "cash": 200_000,
    "commission": 0.0003,
    "stamp": 0.0005,
    "slippage": 0.001,
    "mode": "t+1",
    "timespan": "2y",
}
```

Other supported keys: `start_date`, `end_date`, `refresh`.

### Scoring

`SCORE_FUNCTION=None` uses current `config.calculate_score`. To override only
for replay:

```python
SCORE_FUNCTION = lambda metrics: metrics["sharpe"]
SCORE_DESCRIPTION = "custom replay sharpe"
```

Both original saved score and newly calculated custom score are saved, so a
changed engine/cost assumption can be compared honestly.

## 3. CLI Overrides

CLI flags override `quant_trading/custom_replay.py` for that invocation only:

```powershell
# Choose a specific saved run
.\.venv\Scripts\python.exe -m quant_trading replay --run-id 20261217_215359_989700

# Replay top 5 on a product subset without saving
.\.venv\Scripts\python.exe -m quant_trading replay --top 5 --products gyfl,lxjm,zghx,cjdl,zsyh --no-save --no-plot

# Override costs/capital/dates
.\.venv\Scripts\python.exe -m quant_trading replay --cash 200000 --commission 0.0003 --stamp 0.0005 --slippage 0.001

# Use a custom date range and T+1
.\.venv\Scripts\python.exe -m quant_trading replay --start-date 2025-01-01 --end-date 2026-12-11 --mode t+1
```

`--refresh` asks existing data-loading code to refresh through yfinance; cached
mode (`refresh=False`) is deterministic and recommended.

## 4. Replay Output

Each saved replay allocates a collision-proof timestamp directory:

```text
backtest_results/custom_replays/
  run_index.json
  runs/<timestamp>/
    replay_config.json
    replayed_leaderboard.csv
    replayed_top10_comparison.png
    equity_curves/
      rank_01_source_run_888.csv
      ...
    operations/
      rank_01_source_run_888.csv
      ...
```

- `replay_config.json`: source run, actual engine settings, selected products,
  scoring description and all loaded configurations.
- `replayed_leaderboard.csv`: original source rank/run/score/return/drawdown
  beside newly calculated metrics and custom `score`.
- `equity_curves/`: every replayed candidate's equity curve.
- `operations/`: every replayed candidate's trade log.
- `replayed_top10_comparison.png`: comparison when `MAKE_PLOT=True`.
- `custom_replays/run_index.json`: registry of customized replay runs; separate
  from the original search registry.

## 5. Important Behavior

- Original saved results and `run_index.json` are never edited.
- The top 10 are selected using their **original saved score**, then rerun and
  ranked by the current/custom score. This is intentional: you can see whether
  a previously strong strategy survives different costs, dates or products.
- Replayed candidates keep their exact saved strategy classes and parameter
  dictionaries.
- Templates are prepared once per replay invocation and reused for all ten.
- Non-score gauges are still lazy in normal search, but each of the ten replay
  rows materializes all gauges for complete comparison/reporting.

