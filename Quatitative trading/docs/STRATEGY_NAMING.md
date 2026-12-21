# Strategy Naming Convention

Strategy classes now use semantic PascalCase names ending in `Strategy`. The
class name is also the stable strategy ID serialized by searches, Studio,
reports and forward-testing instances.

## Canonical names

| Strategy ID | Display name | Role | Legacy alias |
|---|---|---|---|
| `MACDStrategy` | MACD Golden Cross | Managed entry/exit | `macdstrategy` |
| `MovingAverageCrossoverStrategy` | Moving Average Crossover | Managed entry/exit | `ma_strategy` |
| `VolumeSurgeMomentumStrategy` | Volume Surge Momentum | Entry | `pursue_trending` |
| `OutsideBarReversalStrategy` | Outside Bar Reversal | Entry/exit | `devourstrategy` |
| `TwoBarContinuationStrategy` | Two-Bar Continuation | Entry/partial exit | `halfdevourstrategy` |
| `LoserToWinnerRebalanceStrategy` | Loser-to-Winner Rebalance | Global rebalance | `adjust` |
| `MonthlyDipBuyStrategy` | Monthly Dip Buy | Contrarian entry | `buy_lowstrategy` |
| `SwingLevelBreakoutStrategy` | Swing Level Breakout | Entry/exit | `jumpthrough` |
| `OpeningGapStrategy` | Opening Gap | Entry/exit | `Gap` |
| `DownGapBreakoutStrategy` | Down-Gap Breakout | Entry | `BreakGap` |
| `StopLossStrategy` | Stop Loss | Mandatory exit | `limit_prevent_loss_strategy` |
| `TakeProfitStrategy` | Take Profit | Mandatory exit | `limit_sell_profit_strategy` |

The names describe behavior instead of implementation shorthand. For example,
`TakeProfitStrategy` is the laddered profit-target exit.

## Parameter names

Existing strategy parameter keys such as `buy_parameter`, `selllimit`,
`run_profit` and `adjust_lossing` are unchanged. The swing-level breakout
gauge now uses the consistent key `breakout_gauge`.

## Project-wide migration

All project-owned references were migrated together:

- strategy classes, configuration tuples, search ranges and default backtests;
- Studio catalogs, worker validation and frontend placeholders;
- saved leaderboards, configurations, replay definitions, operation logs,
  run registries and job output;
- tests and documentation.

## Legacy alias record

`LEGACY_STRATEGY_ALIASES` and `LEGACY_PARAMETER_ALIASES` in
`quant_trading/strategies.py` preserve supported old identifiers for external
scripts and pre-migration configuration files. Compatibility lookup covers:

- Python imports from `strategies`, `config` and `instance`;
- replay and equity-curve rebuilding;
- Stage-2 resume;
- Studio worker inputs and parameter overrides;
- research configuration comparison;
- forward-test creation inputs.

Legacy inputs are normalized before use and are never written into new
results. The renamed parameter `jumpthrough_gauge` is accepted as an input
alias for `breakout_gauge`.

Saved files under `backtest_results` are already migrated to canonical names;
they do not rely on compatibility aliases.

A forward-testing account created before the rename retains the fingerprint of
its original strategy source and fails safely with
`StrategyCompatibilityError`; create a fresh version with
`forward-test clone <id> --config-only` instead of changing the historic
account.

