# Analyzer API and Gauge Reference

Canonical analysis module: **`analyze.py`** (project root, outside `fool/`).

- `execute.py` calls `analyze.evaluate_engine(...)` for every backtest.
- `main.py` imports `print_strategy_statistics`, `plot_best_strategy` and
  `SearchProgressPrinter` from `plots.py`.
- `instance.py` uses `analyze.Analyzer` for calculations and `plots.py` for all
  printed output.
- `plots.py` owns all visualization: printing, live progress display and chart
  plotting. `analyze.py` performs calculations only and writes no console output.
- `fool/analysis/Analyzer.py` is left untouched as legacy core compatibility; new code should use root `analyze.py`.

## 1. Scoring Hook in `config.py`

Edit `calculate_score(metrics)` in `config.py`:

```python
def calculate_score(metrics: dict) -> float:
    total_return = float(metrics["total_return"])
    max_drawdown = float(metrics["max_drawdown"])
    return total_return / max(abs(max_drawdown), SCORE_MIN_DRAWDOWN)


SCORE_FUNCTION = calculate_score
SCORE_DESCRIPTION = (
    "total_return / max(abs(max_drawdown), SCORE_MIN_DRAWDOWN)"
)
```

Every candidate computes the full `metrics` dictionary below and then calls this
function. Higher is better. Return a finite numeric value.

## 2. Metrics Returned by `evaluate_engine`

### Signature

```python
analyze.evaluate_engine(
    engine,
    score_function=None,
    benchmark_weights=None,
    fallback_min_drawdown=0.01,
    include_all=False,
) -> dict
```

`execute._evaluate_engine(engine, run_settings)` supplies
`run_settings.SCORE_FUNCTION` and `run_settings.BENCHMARK_INDEX_WEIGHTS`.
When `score_function=None`, the legacy fallback formula is used.

### Lazy calculation policy

The returned object is a `LazyMetrics` dict.

- **Always calculated:** `initial_cash`, `final_value`, `final_profit`,
  `total_return`, `max_profit`, `max_drawdown`, `operations`, `buys`, `sells`
  and `score` (plus `runtime_seconds` added by the search runner). These are
  needed for ranking, progress display and final-profit tie-breaking.
- **Calculated on first access:** every other gauge in section 2. If
  `calculate_score` reads `metrics["sharpe"]`, only Sharpe plus its shared
  intermediate daily returns are computed. If it never reads benchmark keys,
  the weighted index comparison is not run for that candidate.
- **Winning candidate reporting:** after the search, the winner is evaluated
  once with `include_all=True` so `best_strategy.json` and the final statistics
  contain the complete schema. Candidate leaderboard columns therefore include
  the core fields plus only optional gauges requested by the score function.

This avoids computing unused gauges while keeping `config.calculate_score`
simple: ordinary `metrics["key"]` lookup triggers the required calculation.

Let:

- `E_t` = portfolio value on equity-curve date `t`
- `E_0` = first equity value, `E_N` = final equity value
- `C_0` = `initial_cash`
- `r_t = E_t / E_{t-1} - 1` = daily portfolio return
- `P_t = max(E_0 ... E_t)` = running peak
- `DD_t = E_t / P_t - 1` = current drawdown
- `sqrt252` uses 252 trading days; annualized return uses 365 calendar days

### Capital and return gauges

| Metric key | Formula / meaning |
|---|---|
| `initial_cash` | Starting capital `C_0` |
| `final_value` | Final portfolio value `E_N` |
| `final_profit` | `E_N - C_0` |
| `total_return` | `(E_N - C_0) / C_0`; decimal, `0.20 = 20%` |
| `annualized_return` | `(E_N / C_0) ** (365 / elapsed_days) - 1`; falls back to `total_return` if elapsed days or values are invalid |
| `cagr` | Alias of `annualized_return` |
| `monthly_return` / `average_monthly_return` | Arithmetic mean of month-end-to-month-end portfolio returns after the first observed month-end; `0` when fewer than two month-ends exist |
| `max_profit` | Maximum of the equity curve's `profit` column (maximum equity minus initial cash reached) |
| `trading_days` | Number of valid equity observations |
| `elapsed_days` | Calendar days from first to last equity observation |

### Drawdown gauges

| Metric key | Formula / meaning |
|---|---|
| `max_drawdown` | `min(DD_t)`, negative decimal (`-0.25 = -25%`) |
| `max_drawdown_amount` | `E_trough - running_peak_at_trough`, negative currency amount |
| `max_drawdown_peak_date` | ISO date of the running peak for the worst trough |
| `max_drawdown_trough_date` | ISO date of worst trough |
| `max_drawdown_duration_days` | Calendar days from that peak to that trough |
| `longest_underwater_bars` | Longest consecutive run of trading-day observations with `DD_t < 0` |

### Risk-adjusted gauges

| Metric key | Formula / meaning |
|---|---|
| `average_daily_return` | Arithmetic mean of `r_t` after dropping first NaN |
| `daily_volatility` | Population standard deviation of `r_t` (`ddof=0`) |
| `annualized_volatility` | `daily_volatility * sqrt(252)` |
| `sharpe` | `average_daily_return / daily_volatility * sqrt(252)`; `0` if volatility is zero |
| `sortino` | `average_daily_return / downside_std * sqrt(252)`; `downside_std` is population std of negative `r_t` observations; `0` if none/variance zero |
| `calmar` | `annualized_return / abs(max_drawdown)`; `0` when max drawdown is zero |
| `return_to_drawdown` | `total_return / abs(max_drawdown)` without the 1% floor; `0` when max drawdown is zero |

Implementation notes:

- These definitions intentionally preserve the existing project convention:
  Sharpe/Sortino use arithmetic mean daily return and population std (`ddof=0`),
  with no risk-free rate.
- Sortino downside std is computed over negative daily returns only. It is
  not the full-target downside deviation definition used by some libraries.
- Because `max_drawdown` is negative, always apply `abs(...)` before using it
  as a risk denominator.

### Daily-distribution gauges

| Metric key | Formula / meaning |
|---|---|
| `positive_days` | Count of `r_t > 0` |
| `negative_days` | Count of `r_t < 0` |
| `flat_days` | Count of `r_t == 0` |
| `win_day_rate` | `positive_days / (positive_days + negative_days)`; flat days excluded |
| `best_day_return` | `max(r_t)` |
| `worst_day_return` | `min(r_t)` |
| `profit_factor` | Sum of positive daily returns divided by absolute sum of negative daily returns; returns `0` if there are no losing days |

### Portfolio activity / cost gauges

| Metric key | Formula / meaning |
|---|---|
| `average_exposure` | Arithmetic mean of `position_value / portfolio_value` over equity dates |
| `turnover` | Sum of absolute operation `totalprice` divided by `initial_cash`; `1.0` means gross traded value equal to starting capital |
| `transaction_cost` | Portfolio `commissioncost`, which accumulates buy/sell commission plus sell-side stamp duty; slippage changes execution prices and is not separately added to this counter |
| `operations` | Total executed buy + sell operations |
| `buys` | Executed buys |
| `sells` | Executed sells |

### Integrated related-index benchmark gauges

These implement the weighted related-index comparison from the legacy
`monthly_performance_comparison_index_related` method and integrate it into
every candidate's metrics.

Weights come from `config.BENCHMARK_INDEX_WEIGHTS`, normalized to sum to 1:

```python
BENCHMARK_INDEX_WEIGHTS = {
    "szzs": 0.5,
    "szcz": 0.5,
}
```

For each calendar-year period (`YE`, legacy convention):

```text
weighted_index_return_period = sum_i(normalized_weight_i * index_i_period_return)
```

This is the legacy weighted sum of index period returns. It is not a daily
rebalanced portfolio and not a geometric weighted blend.

| Metric key | Formula / meaning |
|---|---|
| `benchmark_return` | `product(1 + weighted_index_return_period) - 1` across all annual comparison periods |
| `excess_return` | `total_return - benchmark_return` |
| `information_ratio` | Active daily return = portfolio daily return minus weighted index daily return; `mean(active) / std(active, ddof=0) * sqrt(252)`; `0` if insufficient/degenerate data |
| `tracking_error` | `std(active_daily_return, ddof=0) * sqrt(252)` |

If no related index stock or no matching weight is available, these four
metrics are `0.0` so a score formula can still access the keys safely.

## 3. Example Score Standards for `config.py`

Change the body of `calculate_score` and update `SCORE_DESCRIPTION`.

### Default: return / drawdown with 1% floor

```python
def calculate_score(metrics: dict) -> float:
    return metrics["total_return"] / max(
        abs(metrics["max_drawdown"]), SCORE_MIN_DRAWDOWN
    )

SCORE_DESCRIPTION = "total_return / max(abs(max_drawdown), 1%)"
```

### Sharpe ratio

```python
def calculate_score(metrics: dict) -> float:
    return metrics["sharpe"]

SCORE_DESCRIPTION = "annualized sharpe"
```

### Sortino ratio

```python
def calculate_score(metrics: dict) -> float:
    return metrics["sortino"]

SCORE_DESCRIPTION = "annualized sortino"
```

### Calmar ratio

```python
def calculate_score(metrics: dict) -> float:
    return metrics["calmar"]

SCORE_DESCRIPTION = "annualized return / abs(max_drawdown)"
```

### Excess return over weighted related indexes

```python
def calculate_score(metrics: dict) -> float:
    return metrics["excess_return"]

SCORE_DESCRIPTION = "total_return - weighted_index_return"
```

### Information ratio

```python
def calculate_score(metrics: dict) -> float:
    return metrics["information_ratio"]

SCORE_DESCRIPTION = "information ratio vs weighted related indexes"
```

### Risk-controlled excess return (composite example)

```python
def calculate_score(metrics: dict) -> float:
    return (
        0.60 * metrics["excess_return"]
        + 0.20 * metrics["sharpe"]
        + 0.20 * metrics["sortino"]
        - 0.50 * abs(metrics["max_drawdown"])
    )

SCORE_DESCRIPTION = "0.6*excess + 0.2*sharpe + 0.2*sortino - 0.5*abs(maxDD)"
```

### Return penalized for turnover, drawdown and transaction cost

```python
def calculate_score(metrics: dict) -> float:
    return (
        metrics["total_return"]
        - 0.01 * metrics["turnover"]
        - 0.50 * abs(metrics["max_drawdown"])
        - 0.001 * metrics["transaction_cost"]
    )

SCORE_DESCRIPTION = "return minus turnover/drawdown/cost penalties"
```

### Require minimum trading activity before ranking

```python
def calculate_score(metrics: dict) -> float:
    if metrics["operations"] < 20:
        return -1_000_000.0
    return metrics["sharpe"] + 0.25 * metrics["excess_return"]

SCORE_DESCRIPTION = "sharpe + 0.25*excess return; minimum 20 operations"
```

Notes:

- Stage 1 ranks factor-strategy subsets by the average score of three random
  configurations; both exit strategies are always included in every subset.
  The same formula therefore changes both stage-1 ranking and
  final global best selection.
- Stage 2 exhaustive grid results still use the same score.
- Exact score ties are broken by higher `final_profit` in `_is_better`.
- `SCORE_FUNCTION` is read at process start. Restart `main.py` after editing.
- Existing saved leaderboards are not re-scored. New runs save the formula
  description in `run_config.json` and `best_strategy.json`.

## 4. Public Function Reference

### Core gauges

| Function | Returns |
|---|---|
| `daily_return_series(equity_curve)` | `pd.Series` of `r_t`; first value NaN |
| `drawdown_series(equity_curve)` | `pd.Series` of `DD_t`, decimal negative/zero |
| `cumulative_return_series(equity_curve, initial_cash=None)` | Decimal cumulative return series |
| `max_profit(equity_curve, show=False)` | `{"value", "date"}` |
| `max_drawdown(equity_curve, show=False)` | `{"value", "amount", "date", "peak_date", "trough_date"}` |
| `operations_gauge(operations, show=False)` | `{"total", "buys", "sells"}` |
| `evaluate_engine(engine, score_function=None, benchmark_weights=None, fallback_min_drawdown=0.01)` | Full metrics dict from section 2 |
| `apply_score(metrics, score_function=None, fallback_min_drawdown=0.01)` | Float score |

All curve functions validate that the equity curve exists and has a
`portfolio_value` column. Date-resampling functions require a
`DatetimeIndex`.

### Monthly / yearly reports

| Function | Returns |
|---|---|
| `monthly_profit(equity_curve, operations=None, initial_cash=None, show=False)` | DataFrame indexed by month-end with `monthly_profit` and optional monthly `operations` count |
| `summarize_operations(operations, transactions=None, show=False)` | Per-stock buy/sell counts; if transactions supplied, merges `realizedprofit` and `unrealizedprofit` |
| `yearly_returnrate(equity_curve)` | Change between year-end equity values |
| `monthly_returnrate(equity_curve)` | Change between month-end equity values |
| `monthly_performance_comparison_index_related(equity_curve, index_stocks, parameter=None, frequency="YE")` | DataFrame with `index_return`, `port_return`, `excess_return` per period |
| `compare_index(...)` | Completed alias with the same arguments/return as above |

`monthly_performance_comparison_index_related` keeps its legacy name. Default
`frequency="YE"` matches the screenshot/original implementation (annual
period returns). Pass `frequency="ME"` for actual calendar-month periods.

Example:

```python
comparison = analyze.monthly_performance_comparison_index_related(
    engine.portfolio.equity_curve,
    engine.portfolio.indexstock,
    config.BENCHMARK_INDEX_WEIGHTS,
)
print(comparison)
```

### Stateful facade

`analyze.Analyzer` preserves the old interface and delegates to functions above:

- `initialize(engine)`
- `performance_metrics()`
- `monthly_profit(show=False)`
- `summarizeoperations()`
- `printoperations()`, `printprofit()`
- `maxprofit()`, `maxdrawdown()`, `operations()`
- `monthly_performance_comparison_index_related(parameter)`
- `yearly_returnrate()`, `monthly_returnrate()`
- `compare_index(parameter=None, frequency="YE")`
- `plot(show=True)`

Example:

```python
report = analyze.Analyzer().initialize(engine)
print(report.performance_metrics())
print(report.monthly_profit())
```

`max_profit`, `max_drawdown`, `operations_gauge`, `monthly_profit` and
`summarize_operations` keep their optional `show=False` argument for legacy
compatibility; when `show=True`, they delegate display to `plots.py`.

### `plots.py` — printing, progress display and plotting

| Function | Purpose |
|---|---|
| `print_profit(equity_curve)` | Prints final profit |
| `print_operations(operations)` | Prints operations DataFrame |
| `print_performance_metrics(metrics, keys=None)` | Prints selected calculated gauges |
| `print_monthly_profit(result, final_profit=None)` | Prints monthly profit DataFrame |
| `print_operations_summary(summary)` | Prints operation summary DataFrame |
| `print_index_comparison(comparison)` | Prints weighted related-index comparison |
| `print_max_profit(result)` | Prints analyze.max_profit result |
| `print_max_drawdown(result)` | Prints analyze.max_drawdown result |
| `print_operations_gauge(result)` | Prints analyze.operations_gauge result |
| `print_strategy_statistics(record, best_payload=None)` | Prints return, annualized return, drawdown, volatility, Sharpe, Sortino, Calmar, benchmark, excess return, information ratio, win rate, exposure, turnover, operations, runtime and optional configuration |
| `SearchProgressPrinter(stream=None)` | Flushes live search stage/strategy/variant progress and results |
| `plot_best_strategy(equity_curve, output_path=None, title=..., show=False, initial_cash=None)` | Two-panel cumulative return (%) and drawdown (%) chart |
| `plot_result_equity_curves(curves, column="portfolio_value", output_path=None, show=False, title=None)` | Compare multiple curves on a column |
| `plot_equity_comparison` | Alias of `plot_result_equity_curves` |
| `plot_top_results(results_dir, top_n=5, column="portfolio_value", output_path=None, show=False, rebuild=True)` | Load/replay and plot top saved candidates |

New printing or charting code belongs in `plots.py`; new metric formulas belong
in `analyze.py`.

## 5. Adding a New Gauge Standard

If a desired score ingredient is not in section 2:

1. Compute it in `analyze.evaluate_engine` and add it to the returned
   `metrics` dictionary.
2. Add a pure helper function in `analyze.py` if the calculation is reusable.
3. Document its formula and edge cases in this file.
4. Use it in `config.calculate_score`:

```python
def calculate_score(metrics: dict) -> float:
    return metrics["my_new_gauge"]
```

5. Update `SCORE_DESCRIPTION`; restart the search.

