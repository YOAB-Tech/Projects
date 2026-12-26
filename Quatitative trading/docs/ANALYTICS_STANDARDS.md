# Studio analytics and execution guide

## Inspect or reuse a result

Open Backtests, choose a run and select a candidate. The identity above the chart applies to the metrics, equity, drawdown, trades, fills, parameter snapshot and exports. **Edit in Quick Backtest** loads that candidate. The previous-run picker in a fresh editor loads the winner. Check highlighted parameters, costs, dates, scope and provider before starting. Reset restores current strategy defaults. Older snapshots may lack settings or rely on earlier strategy implementations.

Select local runs and confirm **Move to trash** to hide them. Studio renames each result folder to `.trash-<id>` beside its original location. Restore reverses this action. The index stays in place. This is recoverable and retains disk usage.

## Stock tags and strategy scope

In `quant_trading/config.py` use the exact product key and strategy class name.

```python
STOCK_TAGS = {"工业富联": ["technology", "large-cap"]}
STRATEGY_SCOPES = {"MACDStrategy": ["technology"]}
DATA_PROVIDER = "yfinance"
```

All strategies inherit `scope = None`. The mapping overrides the class default. A single matching tag is enough. Tags are case-sensitive. None allows every product, including untagged ones. An empty list disables the strategy. In **Settings → Execution defaults** or a run's **Stock tags & strategy scopes**, enter comma-separated tags, leave the scope blank for all, or enter ∅ for none. Browser defaults apply to new forms. Run and paper-account snapshots preserve their own choices.

Scope filters single-stock signals and the global rebalance universe. It also gates order and close requests. Each exit has its own scope. Restricting StopLoss or TakeProfit can leave a holding without that exit. Mandatory attachment does not bypass scope.

## Market data

Yahoo uses adjusted prices. For Tushare set `DATA_PROVIDER = "tushare"` or choose Tushare in Studio. Set `TUSHARE_TOKEN` or put only the token in the ignored file `data/tushare.key`. The environment takes priority. A token is needed for downloads. Use refresh for a new date range. Check provider and coverage before comparing returns. The providers use separate SQLite caches. New paper accounts require cached history and retain the chosen provider. Existing accounts default to Yahoo.

Stock selects the configured provider, normalizes its output and uses its own SQLite cache. Tushare initializes the official Python SDK with `tushare.pro_api` and uses it over HTTPS. `Stock.py` calls `pro.daily(ts_code=..., start_date=..., end_date=...)` for individual stocks and `pro.index_daily(...)` for indexes. For short gaps shared by several stocks, Studio calls `pro.daily(trade_date=...)` once per date, with pagination as needed, and saves only the selected symbols. The loader maps .SS to .SH, parses trade_date as Date, and normalizes the bars to ascending OHLCV with volume in shares. Raw returns may reflect splits or dividends. Run settings record provider and download batches with symbol, row count, dates and retrieval time. Current cache contents can change after a run. [Python SDK setup](https://tushare.pro/document/1?doc_id=40) · [Stock daily bars](https://tushare.pro/document/2?doc_id=27) · [Index daily bars](https://tushare.pro/document/2?doc_id=95)

Studio’s **Refresh market data** option fills missing history at the edges of the provider's cache. With refresh off, a missing cache or empty requested window produces an error. Both providers must pass the same OHLCV checks before Stock saves a batch. Stock logs and excludes malformed legacy rows when it reads the cache. A refresh appends validated sessions in a transaction and can replace an unusable cached row with a verified bar for the same date. When Yahoo returns an incomplete batch, valid rows can be saved and skipped dates appear in the worker or terminal log and the run configuration. A warning identifies benchmark history that ends before the last simulation session. If Yahoo rate limits a Studio or CLI backtest, the refresh pauses for 60 seconds and tries once more. If the retry also hits the limit, the job stops with the provider error. Tushare code 40101 can indicate an invalid token or request. If the job says the token was rejected, replace it with the current Pro API token. Index data has its own access requirements. [Tushare response codes](https://tushare.pro/document/1?doc_id=130) · [Index daily access](https://tushare.pro/document/2?doc_id=95)

## Scoring and Top-N replay

- With Stage 1 disabled, Stage 2 uses one subset containing all selected factors. The existing exhaustive grid and mandatory exits still apply.
- The default score is `final_profit / initial_cash − 3 × abs(max_drawdown) + win_day_rate + sharpe + 5 × excess_return`. Higher wins. Fractions use 0.10 for 10%. Check the saved selection metric for alternative presets.
- Top-N filters source rows with errors or nonfinite score or profit. Sort descending by score then final profit. By default skip duplicate normalized configurations and take the first N available. Source rank is the selection order after filtering. Source run is the original candidate ID.
- Replay runs the selected parameter sets under the replay settings and ranks the new scores, breaking ties by final profit. Custom rank 1 is the replay winner. Equity and operations filenames use **source rank and source run**. A change in rank must never switch those files independently.
- In replay `20261223_213907_455544`, rank 1 is original rank 2, source #1115, ending at ¥415,403.91. Rank 2 is original rank 1, source #1384, ending at ¥337,039.98.
- Historical search results may store only the winning fills and a limited set of curves. Missing fills cannot support trade statistics. Replay a configuration to generate its own records. Selecting on historical performance can bias comparisons. A replay on overlapping dates is not an independent validation.

## Measurement conventions

| Measure | Calculation |
| --- | --- |
| Equity and return | Cash plus marked holdings. Profit equals ending equity minus starting cash. Total return divides profit by starting cash. |
| Daily return | Successive saved closing values, current divided by prior minus one. The first close has no prior observation. |
| Calendar returns | Period-end equity divided by the preceding period close minus one. Use starting cash for the first partial period. Chain by multiplying growth factors. The engine's average monthly return uses successive month ends only. |
| CAGR | (Ending equity / starting cash) raised to 365 / elapsed calendar days, minus one. Historical evaluation falls back to total return when undefined. |
| Drawdown | Equity divided by the running peak of saved closes minus one. The minimum is max drawdown. Recovery ends when the peak is regained. |
| Volatility and Sharpe | Population standard deviation of daily returns × √252. Sharpe is mean daily return divided by daily population standard deviation × √252, with zero risk-free rate. |
| Sortino and Calmar | Sortino uses population standard deviation of negative days in the Sharpe denominator. Calmar divides annualized return by absolute max drawdown. Historical ratios return zero for a zero denominator. |
| Win day rate | Positive days divided by positive plus negative days. Flat days are excluded. |
| Benchmark | Normalize index weights, compound each index within each calendar year, combine with those weights and chain annual growth factors. Excess return is portfolio return minus benchmark return. Daily active risk uses weighted daily index returns. Studio reconstructs index charts from the selected cache. Saved scores remain authoritative. |
| Research risk | Beta divides covariance by benchmark variance. Annual alpha is 252 × (mean portfolio return − beta × mean benchmark return). Tracking error annualizes active return dispersion. Tail summaries use the lower 5% of daily returns. |
| Trade analysis | Each matched sell closes a quantity at average acquisition cost including allocated buy commission. Net P&L deducts sell commission and stamp duty. Gross P&L adds both fee components back. Execution prices already reflect slippage. One position may generate several closed trades. |
| Trade win rate and expectancy | Positive net trades divided by all closed trades, and arithmetic mean net P&L per closed trade. Realized P&L omits open exposure. Holding days are calendar days. |
| Attribution | Entry fills may span strategies. Exit identity comes from the sell execution. Missing attribution stays unknown. Cached daily highs and lows estimate favorable and adverse excursions without proving intraday order. |
| Forward accounts | Use persisted session returns and account snapshots. Sharpe and Sortino require 60 daily returns and nonzero denominators. CAGR also requires at least 365 calendar days. |

Core definitions live in `quant_trading/analyze.py`, `quant_trading/replay.py` and `quant_trading/forward/analytics.py`. Studio derives additional views in `studio/analytics.py` and `studio/research.py`. To reconcile a replay, match the two source identifiers, verify cash plus holdings at each close, compare final equity and drawdown, then compound the calendar returns and independently recalculate Sharpe.
