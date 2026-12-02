# Quantitative Trading Backtester

A small, single-process A-share backtesting prototype. It downloads daily
market data with `yfinance`, caches price history and technical indicators in
SQLite, runs a rule-based portfolio simulation, and plots the resulting equity
curve and trades.

The project is currently an experiment rather than a production trading
system. The active simulation, indicator calculations, and plotting workflow
live in `old_version_references.py`.

## Project structure

```text
Quatitative trading/
├── main.py          # Data access, indicators, backtest engine, and plots
├── stocks.db        # Local SQLite cache, with one table per symbol
├── README.md        # Project overview and usage
├── Strategy.md      # Empty placeholder for future strategy documentation
├── .idea/           # Local JetBrains IDE metadata
├── .vscode/         # Local VS Code settings
└── __pycache__/     # Generated Python bytecode
```

`.idea/`, `.vscode/`, and `__pycache__/` are local development artifacts and
do not contain application logic.

## Current workflow

`old_version_references.py` implements the following high-level pipeline:

1. Map short aliases such as `gyfl` and `szzs` to Yahoo Finance symbols.
2. Open `stocks.db` in the current working directory.
3. Load each symbol from its SQLite table.
4. Refresh only missing date ranges from Yahoo Finance when stale data is
   detected.
5. Calculate moving averages, volume moving averages, MACD, crossover flags,
   and weekly/monthly percentage changes.
6. Iterate over trading dates and evaluate buy and sell rules.
7. Record cash, positions, portfolio value, profit, and individual
   transactions.
8. Display a portfolio equity chart and a buy/sell chart for one stock.

Run the default backtest from the project directory:

```powershell
python main.py
```

The default `backtest()` configuration uses:

| Setting | Current value |
| --- | --- |
| History | 2 years |
| Starting capital | CNY 100,000 |
| Active factors | `macd`, `devour`, `ma` |
| Stop price | 95% of average purchase price |
| Target price | 150% of average purchase price |
| Trading unit | 100 shares |

## Main components

### `Stock`

Represents one tradable symbol or market index. It is responsible for:

- downloading and updating OHLCV data;
- loading and replacing a symbol table in `stocks.db`;
- calculating technical indicators; and
- recording each stock's related index aliases.

### `Operation`

Acts as the current backtest engine. Its main methods are:

| Method | Responsibility |
| --- | --- |
| `initialize()` | Loads or downloads the portfolio and prepares cached indicators |
| `buy()` / `sell()` | Updates cash, holdings, realized profit, and trade records |
| `readandexecute()` | Walks through all dates and evaluates entry and exit rules |
| `prepare_closing_price()` | Builds a date-aligned close-price matrix for valuation |
| `showresult()` | Plots portfolio value, cash, and cumulative profit |
| `showstock()` | Plots executed buys and sells for one symbol |

The current buy rules recognize MACD momentum, a bullish engulfing pattern
(`devour`), and a fast/slow moving-average crossover. Exit rules include MACD
death crosses, bearish engulfing patterns, stop levels, and target levels.

### Strategy class placeholders

`Strategy`, `Sizer`, and `Judge` are scaffolds for a planned refactor. They
currently have no active influence on the backtest:

- `Sizer` declares a per-stock weight list.
- `Judge` declares methods for MACD, engulfing, moving-average, and index
  fluctuation decisions.

## Symbols and index relationships

Tradable aliases are defined in `old_version_references.py` and resolved to Yahoo Finance symbols:

| Alias | Yahoo Finance symbol |
| --- | --- |
| `gyfl` | `601138.SS` |
| `zgly` | `601600.SS` |
| `lxjm` | `002475.SZ` |
| `hgkj` | `000988.SZ` |
| `sydl` | `603920.SS` |

Market-index aliases are:

| Alias | Yahoo Finance symbol |
| --- | --- |
| `szzs` | `000001.SS` |
| `szcz` | `399001.SZ` |
| `kczj` | `000680.SS` |
| `cybz` | `399006.SZ` |

`stockrelation` associates every tradable alias with `szzs` and `szcz`.
`gyfl`, `lxjm`, `hgkj`, and `sydl` are also associated with `cybz`. These
relationships are wired into `Stock.related_index`, but they do not yet affect
trading decisions.

## SQLite cache

`stocks.db` contains one table per security alias. The current snapshot has
nine tables: `gyfl`, `zgly`, `lxjm`, `hgkj`, `sydl`, `szzs`, `szcz`, `kczj`,
and `cybz`.

The usual table columns are:

```text
Date, Open, High, Low, Close, Volume,
MA5, MA20, VMA5, VMA20,
DIF, DEA, MACD, goldencross, deadcross
```

The database snapshot currently contains roughly two years of daily rows for
most symbols, from 2024-11-06 through 2026-11-06. `cybz` and `kczj` contain
only one row in the current snapshot. The schema has no explicit primary key,
and `Stock.committodatabase()` replaces a symbol table when indicators are
written back.

## Dependencies

The source currently imports:

- `yfinance`
- `pandas`
- `curl_cffi`
- `seaborn`
- `matplotlib`

`sqlite3` and `re` are part of the Python standard library. There is no
`requirements.txt` or `pyproject.toml` yet. A minimal environment can be
created manually with:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install yfinance pandas curl_cffi seaborn matplotlib
python main.py
```

The first run may require network access if a symbol is absent from
`stocks.db` or its cached history is incomplete.

## Current limitations

- The project is a single-file prototype with no package boundaries or test
  suite.
- Index-aware trading is scaffolded but inactive: `Operation.indexs` is
  initialized to an empty tuple, so index data is not loaded by the default
  backtest.
- The `buylow` factor has no scoring logic yet and therefore does not generate
  a signal on its own.
- `Strategy`, `Sizer`, and `Judge` are placeholders rather than the active
  architecture.
- The simulation does not model commissions, slippage, taxes, market impact,
  order rejection, or limit-up/limit-down constraints.
- Fills use open, stop, or target prices from daily OHLC data and are therefore
  optimistic approximations.
- Backtest parameters are hard-coded in `backtest()` rather than loaded from a
  configuration file or command-line arguments.
- `Strategy.md` is currently empty.

## Planned work

The TODOs embedded in `old_version_references.py` point toward:

- integrating the required market indexes into the engine;
- finishing index-fluctuation and buy-low judgments;
- moving signal, sizing, and execution logic into `Strategy`, `Sizer`,
  `Judge`, and related classes;
- improving result reporting;
- running parameter sweeps across different backtest configurations; and
- documenting all intended strategies in `Strategy.md`.
