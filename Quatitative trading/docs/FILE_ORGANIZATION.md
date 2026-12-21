# File Organization

Date: **2026-12-20**

The project root is now free of application Python files. Trading code lives
in the `quant_trading` package, the local studio lives in `studio`, cached
market data lives in `data`, and non-runtime evidence lives in `research` and
`logs`.

## Current layout

```text
Quatitative trading/
├── pyproject.toml / uv.lock / .gitignore
├── quant_trading/
│   ├── __init__.py
│   ├── __main__.py
│   ├── config.py
│   ├── strategies.py
│   ├── execute.py
│   ├── analyze.py
│   ├── plots.py
│   ├── kline_patterns.py
│   ├── replay.py
│   ├── custom_replay.py
│   ├── instance.py
│   ├── main.py
│   ├── test.py
│   └── resume_stage2.py
├── data/
│   └── stocks.db
├── fool/
├── studio/
│   ├── launcher.py
│   ├── server.py
│   ├── worker.py
│   ├── analytics.py          # Derived trade/rolling/replay analytics
│   ├── market.py             # Market and dataset cache adapters
│   ├── presets.py            # Persistent backtest configuration presets
│   ├── preferences.py        # Persistent appearance settings
│   ├── run_metadata.py       # Favorites, tags, notes and archive markers
│   └── static/
├── tests/
├── docs/
├── research/
│   ├── raw/
│   └── visualizations/
├── logs/
├── backtest_results/
└── backups/
```

## Runtime commands

Run workflows through the package dispatcher:

```powershell
.\.venv\Scripts\python.exe -m quant_trading basic
.\.venv\Scripts\python.exe -m quant_trading search
.\.venv\Scripts\python.exe -m quant_trading replay --dry-run --top 5
.\.venv\Scripts\python.exe -m quant_trading resume --run-id <run-id>
.\.venv\Scripts\python.exe -m quant_trading studio --app
```

Individual modules also remain runnable:

```powershell
.\.venv\Scripts\python.exe -m quant_trading.main --no-plot
.\.venv\Scripts\python.exe -m quant_trading.instance
.\.venv\Scripts\python.exe -m quant_trading.test --dry-run
.\.venv\Scripts\python.exe -m studio.launcher --app
```

The compatibility module `quant_trading/test.py` is the replay CLI. Automated
tests live separately under `tests/`.

## Responsibilities

| Location | Responsibility |
|---|---|
| `quant_trading/` | Trading application: configuration, strategies, search, analysis, replay and commands |
| `fool/` | Low-level engine, portfolio, stock, sizer and indicator package |
| `studio/` | Local loopback web application, job workers, APIs and frontend assets |
| `data/` | Runtime database files |
| `tests/` | Automated unit and integration tests |
| `docs/` | Every project Markdown document |
| `research/raw/` | Historical research snapshots and K-line JSON |
| `research/visualizations/` | Research-only visualization code and images |
| `logs/` | Editor and research hook logs |
| `backtest_results/` | Generated runs, comparisons, quick tests and job output |
| `backups/` | Timestamped source/data snapshots |

## Import rules

Code inside `quant_trading` uses package-relative imports:

```python
from . import config
from . import analyze
from .strategies import MACDStrategy
```

Studio and test code imports through the package:

```python
from quant_trading import config
from quant_trading import execute
from studio import catalog
```

`quant_trading/config.py` resolves the project root as its package parent.
The default database path is:

```text
data/stocks.db
```

Saved results still resolve to `backtest_results/`.

## Placement guide

- Trading logic belongs in `quant_trading/`.
- Low-level engine mechanics belong in `fool/`.
- UI, API and browser assets belong in `studio/`.
- Database files belong in `data/`.
- Tests belong in `tests/test_*.py`.
- Guides and decisions belong in `docs/*.md`.
- Raw research snapshots belong in `research/raw/`.
- Research visualizations belong in `research/visualizations/<topic>/`.
- Diagnostics belong in `logs/`.
- Generated backtests belong only below `backtest_results/`.
- Pre-change snapshots belong in `backups/`.

## Backups for this reorganization

Artifact-only cleanup:

```text
backups/workspace_before_file_organization_20261220_162701.zip
```

Package and database move:

```text
backups/workspace_before_package_refactor_20261220_162907.zip
```

The package-refactor archive contains 207 entries and includes the former
root modules, database, studio, tests, docs, core and research artifacts.
