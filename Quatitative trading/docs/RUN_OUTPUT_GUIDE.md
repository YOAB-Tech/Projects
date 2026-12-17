# Guide to Files in `backtest_results/runs/<run_id>/`

Example completed run: `backtest_results/runs/20261217_215359_989700/`.
That run evaluated **1,016 candidates**: 192 stage-1 random trials and 824
stage-2 exhaustive/combined runs.

## Per-run files

### `run_config.json`

Complete configuration snapshot at run start: engine settings, all products
and benchmark indexes, strategy lists, all search ranges, subset/trial counts,
random seed, score description/function name and benchmark weights. Use it to
reproduce the search setup exactly.

### `subset_ranking.csv`

Stage-1 results, one row per factor subset (`64` in the completed run).

Important columns:

- `rank`: ordering by mean score (ties by mean final profit)
- `subset_size`: number of optional factor strategies; both exits are always
  required and appended to that subset
- `subset`, `strategies`: selected factor classes plus mandatory exits
- `trials_requested`, `trials_valid`: random trials expected/completed
- `mean_score`: average custom score across valid trials
- `mean_total_return`: average total return across trials
- `mean_max_drawdown`: average max drawdown across trials
- `mean_final_profit`: average final profit across trials
- `best_trial_score`: best individual random trial in that subset

### `exhaustive_summary.csv`

Stage-2 summary, one row per selected subset × strategy sweep plus one
`__combined__` row per subset (`12` rows in completed run).

- `subset_rank`: which top subset (`1` or `2`)
- `subset`: full strategy combination including mandatory exits
- `strategy`: strategy whose Cartesian grid was swept
- `grid_size`: number of parameter variants in that sweep
- `best_parameter_label`: winning parameter combination for that strategy
- `best_run`: leaderboard run number for that sweep winner
- `best_score`, `best_total_return`, `best_max_drawdown`: its result
- `strategy="__combined__"`: final assembled per-strategy winners test

### `leaderboard.csv`

Every candidate from both stages (`1,016` rows). Includes:

- identity: `run`, `phase`, `strategy`, `configuration_json`, `subset`, `trial`,
  `parameter_variant`
- core gauges: capital/value/profit/return/max profit/max drawdown, operations
- score and runtime/error
- optional gauge columns requested by score plus full metrics materialized for
  the winning row

Because optional gauges are lazy, blank optional cells such as `sortino` on a
non-winning row mean that metric was not requested for that candidate—not that
the run failed. A full metric null/skip is different from an `error` entry.

### `best_strategy.json`

The best global candidate:

- `run_id`, `selection_metric`
- `record`: winning metrics, run number, strategy label, configuration JSON
- `configuration`: parsed settings by strategy class
- `search`: stage candidate counts and top-two subset labels

It is the main file to inspect for exact winning parameters.

### `best_equity_curve.csv`

Daily equity curve of the best candidate, indexed by date:

- `cash`: cash after that day's executed trades
- `position_value`: market value of held shares at close
- `portfolio_value`: `cash + position_value`
- `profit`: `portfolio_value - initial_cash`
- `returnrate`: `profit / initial_cash`

### `best_operations.csv`

Executed trade ledger for the winner:

- `name`: stock key
- `date`: execution date
- `price`: actual execution price after configured slippage
- `volume`: shares traded
- `buy`: `True` buy / `False` sell
- `totalprice`: signed gross value (`+` buy cash outflow convention in engine,
  negative for sell)

### `equity_curves/run_XXXXX.csv`

Equity curves for the top `SAVED_EQUITY_COUNT` candidates (10 by default).
`XXXXX` is the candidate's `run` number from `leaderboard.csv`, not its final
rank. For example `run_00888.csv` belongs to the run-888 candidate, which also
happened to be overall best in the completed run. Columns match
`best_equity_curve.csv`.

### `plots/best_strategy_return.png`

Two-panel chart created by `main.py`:

- top: cumulative return (%) from starting capital
- bottom: drawdown (%) from running portfolio-value peak

## Registry outside the run folder

`backtest_results/run_index.json` is not inside each run folder. It records:

- `latest_run_id`
- every run's directory and status (`running`, `completed`, `failed`)
- completion time, candidate count and best summary for completed runs
- error message for a handled failure

An interrupted/killed process may remain marked `running`; that indicates the
folder was allocated but completion was not registered.

## Other files

`backtest_results/` currently also contains legacy result files from the old
search (`best_equity_curve.csv`, `best_operations.csv`, `best_strategy.json`,
`leaderboard.csv`, `equity_curves/`, comparison PNG). They were preserved and
are not part of the timestamped `runs/` layout.

Custom replay results are stored separately under
`backtest_results/custom_replays/`; see `REPLAY_GUIDE.md`.

