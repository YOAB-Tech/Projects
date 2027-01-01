"""Two-stage strategy search, evaluation and result persistence.

Stage 1 optionally ranks strategy subsets with mandatory exits.
Stage 2 tunes each retained subset using independent grids plus a combined
candidate (default), block coordinate descent, or joint multivariate Bayesian TPE.
All evaluated candidates compete under the same score and profit tie-break.

Every search gets its own timestamped directory under
``backtest_results/runs/<run_id>/``. ``backtest_results/run_index.json`` is
updated atomically and records all known run directories and their status.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from itertools import combinations, product
import json
import math
import os
from pathlib import Path
import random
import time
from types import MappingProxyType
import weakref

import numpy as np
import pandas as pd

from . import analyze, universe, snapshots, history, optimizers
from . import config as settings
from fool.core import Engine
from fool.core import Stock
from fool.utils import Helper
from .trial_memory import TrialMemory
from .plots import SearchProgressPrinter
from .strategies import normalize_strategy_configuration


# ---------------------------------------------------------------------------
# Configuration and universe helpers
# ---------------------------------------------------------------------------
def _engine_setup_kwargs(run_settings=settings) -> dict:
    """Use the research cutoff for an omitted end and reject later requests."""
    engine = dict(run_settings.ENGINE_SETTINGS)
    engine.pop("refresh", None)
    cutoff = getattr(run_settings, "_research_cutoff", None)
    if cutoff is None:
        return engine

    end = pd.Timestamp(engine.get("end_date") or cutoff)
    if pd.isna(end) or end > cutoff:
        raise ValueError(f"Choose an end_date on or before the research cutoff ({cutoff.date()}).")
    engine["end_date"] = end
    if engine.get("start_date"):
        start = pd.Timestamp(engine["start_date"])
        if pd.isna(start) or start > end:
            raise ValueError(f"Choose a start_date on or before end_date ({end.date()}).")
    elif engine.get("timespan"):
        engine.update(start_date=Helper.period_start(engine["timespan"], end_date=end),
                      timespan=None)
    return engine


def _default_configuration(strategy_classes) -> dict:
    return {
        strategy_class: {
            "sizerparameter": deepcopy(strategy_class.sizerparameter),
            "functionparameter": deepcopy(strategy_class.functionparameter),
        }
        for strategy_class in strategy_classes
    }


def _build_configured_strategy(strategy_class, configuration):
    strategy = Helper.build_strategy(strategy_class)
    configured = configuration[strategy_class]
    strategy.sizerparameter.update(configured["sizerparameter"])
    strategy.functionparameter.update(configured["functionparameter"])
    return strategy


def _strategy_label(strategy_classes) -> str:
    return "+".join(
        strategy_class.__name__ for strategy_class in strategy_classes
    ) or "empty"


class _TrialStock(Stock.Stock):
    """A portfolio owns its stocks. A trial stock may look up its live engine."""

    # The transaction DataFrame indexes rows by stock. Its object array hides
    # a strong reference from cyclic GC, so a strong back-link leaks the trial.
    @property
    def Engine(self):
        return self._engine_ref() if self._engine_ref is not None else None

    @Engine.setter
    def Engine(self, engine):
        self._engine_ref = weakref.ref(engine) if engine is not None else None


class _StockTemplates(dict):
    """Share only read-only date lookups, for the lifetime of these price frames."""

    def __init__(self, frames):
        super().__init__(frames)
        self.positions = {}
        from fool.core.corporate_actions import ActionSnapshot
        self.action_snapshots = {
            name: ActionSnapshot.from_dict(frame.attrs["corporate_actions"])
            for name, frame in frames.items() if "corporate_actions" in frame.attrs
        }

    def bind_dates(self, stock):
        stock.action_snapshot = self.action_snapshots.get(stock.name)
        index = stock.data.index
        cached = self.positions.get(stock.name)
        if cached is None or cached[0] is not index:
            positions = stock._date_positions()
            if positions is None:
                return
            cached = self.positions[stock.name] = (index, MappingProxyType(positions))
        stock._date_position_cache = cached[1]


def _make_stock_universe(
    stock_templates=None,
    index_templates=None,
    run_settings=settings,
):
    provider = getattr(run_settings, "DATA_PROVIDER", "yfinance")
    stock_type = history.ResearchStock if stock_templates is None else _TrialStock
    stocklist = []
    for name, symbol in run_settings.STOCK_DICTIONARY.items():
        data = (
            stock_templates[name]
            if stock_templates is not None
            else None
        )
        stocklist.append(
            stock_type(
                name=name,
                index=symbol,
                data=data,
                databasename=run_settings.DATABASE_PATH,
                database_activation=stock_templates is None,
                provider=provider,
            )
        )

    indexstocklist = []
    for name, symbol in run_settings.INDEX_DICTIONARY.items():
        data = (
            index_templates[name]
            if index_templates is not None
            else None
        )
        indexstocklist.append(
            stock_type(
                name=name,
                index=symbol,
                data=data,
                databasename=run_settings.DATABASE_PATH,
                database_activation=index_templates is None,
                provider=provider,
                is_index=True,
            )
        )

    for stock in stocklist:
        stock.tags = frozenset(universe.tag_list(getattr(run_settings, "STOCK_TAGS", {}).get(stock.name, [])))
        stock.addrelated(indexstocklist)
        if isinstance(stock_templates, _StockTemplates):
            stock_templates.bind_dates(stock)
    if stock_templates is None:
        products = [*stocklist, *indexstocklist]
        run_settings._research_cutoff = min(s._last_completed_date() for s in products)
        for stock in products:
            stock.checkpoint = getattr(run_settings, "CHECKPOINT", None)
        if run_settings.ENGINE_SETTINGS.get("refresh"):
            try:
                history.prepare_calendar(products)
            except Exception:
                for stock in products:
                    stock.conn.close()
                raise
    return stocklist, indexstocklist


def _clean_market_data(data: pd.DataFrame) -> pd.DataFrame:
    required = data[["Open", "High", "Low", "Close", "Volume"]]
    return data.loc[required.notna().all(axis=1)].copy()


def _prepare_data_templates(run_settings=settings, frozen=None):
    """Load data and calculate every indicator once for all candidates."""
    stocklist, indexes = _make_stock_universe(*(frozen or ()), run_settings=run_settings)
    engine = Engine.Engine()
    try:
        engine.setup(products=stocklist, **_engine_setup_kwargs(run_settings))
        engine.initialize(
            refresh=frozen is None and bool(run_settings.ENGINE_SETTINGS.get("refresh")),
            calculate_indicators=True,
            copy_data_buffer=False,
        )
    finally:
        for stock in [*stocklist, *indexes]:
            stock.Engine = None  # This preparation engine never leaves the function.
            if stock.conn is not None:
                stock.conn.close()
    products = [*stocklist, *indexes]
    run_settings.DOWNLOADS = [batch for stock in products for batch in stock.downloads]
    run_settings.MARKET_DATA_WARNINGS = [
        warning for stock in products for warning in stock.refresh_warnings
    ]
    if run_settings.ENGINE_SETTINGS.get("refresh"):
        saved = sum(batch["rows"] for batch in run_settings.DOWNLOADS)
        last_session = engine.all_dates[-1]
        print(f"[Market data] Saved {saved} daily bar(s). Last simulation session: "
              f"{last_session.date()}.", flush=True)
        for index in indexes:
            last_index_date = index.data.index.max()
            if last_index_date < last_session:
                warning = (
                    f"Benchmark {index.name} ({index.symbol}) has bars through {last_index_date.date()}, "
                    f"before the last simulation session on {last_session.date()}. "
                    "Benchmark metrics require complete coverage."
                )
                run_settings.MARKET_DATA_WARNINGS.append(warning)
                print(f"[Market data] {warning}", flush=True)
    stock_templates = {
        stock.name: _clean_market_data(stock.data) for stock in stocklist
    }
    index_templates = {
        stock.name: _clean_market_data(stock.data)
        for stock in engine.portfolio.indexstock
    }
    run_settings._research_sessions = (str(engine.all_dates[0].date()), str(engine.all_dates[-1].date()))
    return _StockTemplates(stock_templates), index_templates


# ---------------------------------------------------------------------------
# Gauging
# ---------------------------------------------------------------------------
def _calculate_score(metrics: dict, run_settings=settings) -> float:
    """Apply the user-editable scoring function from config.py."""
    scorer = getattr(run_settings, "SCORE_FUNCTION", None)
    return analyze.apply_score(
        metrics,
        score_function=scorer,
        fallback_min_drawdown=float(
            getattr(run_settings, "SCORE_MIN_DRAWDOWN", 0.01)
        ),
    )


def _score_description(run_settings=settings) -> str:
    description = getattr(run_settings, "SCORE_DESCRIPTION", "")
    if description:
        return str(description)
    scorer = getattr(run_settings, "SCORE_FUNCTION", None)
    return getattr(scorer, "__name__", "custom_score")


def _evaluate_engine(engine: Engine.Engine, run_settings=settings) -> dict:
    """Delegate every gauge to package analyze.py, then apply config score."""
    scorer = getattr(run_settings, "SCORE_FUNCTION", None)
    return analyze.evaluate_engine(
        engine,
        score_function=scorer,
        benchmark_weights=getattr(run_settings, "BENCHMARK_INDEX_WEIGHTS", None),
        fallback_min_drawdown=float(
            getattr(run_settings, "SCORE_MIN_DRAWDOWN", 0.01)
        ),
    )


def _configuration_json(strategy_classes, configuration) -> str:
    payload = {
        strategy_class.__name__: configuration[strategy_class]
        for strategy_class in strategy_classes
    }
    return json.dumps(payload, sort_keys=True, default=str)


def _run_candidate(
    strategy_classes,
    configuration,
    phase,
    stock_templates,
    index_templates,
    run_number,
    run_settings=settings,
):
    label = _strategy_label(strategy_classes)
    started = time.perf_counter()
    try:
        stocklist, _ = _make_stock_universe(
            stock_templates=stock_templates,
            index_templates=index_templates,
            run_settings=run_settings,
        )
        engine = Engine.Engine()
        engine.setup(
            products=stocklist,
            **_engine_setup_kwargs(run_settings),
        )
        strategies = [
            _build_configured_strategy(strategy_class, configuration)
            for strategy_class in strategy_classes
        ]
        for strategy, cls in zip(strategies, strategy_classes):
            strategy.scope = universe.strategy_scope(run_settings, cls)
        engine.addstrategy(strategies)
        engine.initialize(
            refresh=False,
            calculate_indicators=False,
            copy_data_buffer=False,
        )
        engine.run(printcontents=False)
        return {
            "run": run_number,
            "phase": phase,
            "strategy": label,
            "configuration_json": _configuration_json(
                strategy_classes, configuration
            ),
            **_evaluate_engine(engine, run_settings),
            "runtime_seconds": time.perf_counter() - started,
            "error": "",
        }, engine
    except Exception as error:  # recorded so one bad candidate cannot kill a search
        return {
            "run": run_number,
            "phase": phase,
            "strategy": label,
            "configuration_json": _configuration_json(
                strategy_classes, configuration
            ),
            "initial_cash": float(run_settings.ENGINE_SETTINGS.get("cash", 0.0)),
            "final_value": np.nan,
            "final_profit": -np.inf,
            "total_return": np.nan,
            "max_profit": np.nan,
            "max_drawdown": np.nan,
            "sharpe": np.nan,
            "sortino": np.nan,
            "operations": 0,
            "buys": 0,
            "sells": 0,
            "score": -np.inf,
            "runtime_seconds": time.perf_counter() - started,
            "error": f"{type(error).__name__}: {error}",
        }, None


def _is_better(record, current_best) -> bool:
    if current_best is None:
        return bool(np.isfinite(record["score"]))
    if not np.isfinite(record["score"]):
        return False
    return (record["score"], record["final_profit"]) > (
        current_best["score"],
        current_best["final_profit"],
    )


def _record_sort_key(record) -> tuple[float, float]:
    score = record["score"]
    profit = record["final_profit"]
    return (
        float(score) if np.isfinite(score) else -np.inf,
        float(profit) if np.isfinite(profit) else -np.inf,
    )


# ---------------------------------------------------------------------------
# Stage 1: random holistic configurations for every strategy combination
# ---------------------------------------------------------------------------
def _random_configuration(
    strategy_classes,
    rng: random.Random,
    run_settings=settings,
) -> dict:
    configuration = _default_configuration(strategy_classes)
    for strategy_class in strategy_classes:
        ranges = run_settings.SEARCH_RANGES.get(strategy_class, {})
        for group_name, parameters in ranges.items():
            for parameter_name, values in parameters.items():
                if values:
                    configuration[strategy_class][group_name][parameter_name] = (
                        rng.choice(values)
                    )
    return configuration


def _random_configurations(
    strategy_classes,
    count,
    seed,
    run_settings=settings,
) -> list[dict]:
    """Draw complete, distinct configurations (all parameters change together)."""
    base_key = f"{seed}|{_strategy_label(strategy_classes)}"
    configurations: list[dict] = []
    seen = set()
    for trial in range(count):
        for attempt in range(50):
            rng = random.Random(f"{base_key}|{trial}|{attempt}")
            candidate = _random_configuration(strategy_classes, rng, run_settings)
            key = _configuration_json(strategy_classes, candidate)
            if key not in seen:
                break
        else:
            # Grid has fewer distinct configurations than requested.
            if not configurations:
                configurations.append(candidate)
            continue
        seen.add(key)
        configurations.append(candidate)
    return configurations


# ---------------------------------------------------------------------------
# Stage 2: holistic exhaustive Cartesian grid for one strategy at a time
# ---------------------------------------------------------------------------
def _strategy_grid(strategy_class, run_settings=settings):
    """Yield every complete tunable parameter configuration of one strategy."""
    ranges = run_settings.SEARCH_RANGES.get(strategy_class, {})
    axes = []
    for group_name in ("sizerparameter", "functionparameter"):
        group_ranges = ranges.get(group_name, {})
        for parameter_name, values in group_ranges.items():
            if values:
                axes.append((group_name, parameter_name, list(values)))
    if not axes:
        yield (
            f"{strategy_class.__name__}[default]",
            {
                "sizerparameter": deepcopy(strategy_class.sizerparameter),
                "functionparameter": deepcopy(strategy_class.functionparameter),
            },
        )
        return
    for values in product(*(axis[2] for axis in axes)):
        candidate = {
            "sizerparameter": deepcopy(strategy_class.sizerparameter),
            "functionparameter": deepcopy(strategy_class.functionparameter),
        }
        parts = []
        for (group_name, parameter_name, _), value in zip(axes, values):
            candidate[group_name][parameter_name] = value
            parts.append(f"{parameter_name}={value}")
        yield f"{strategy_class.__name__}[{', '.join(parts)}]", candidate


def _strategy_grid_size(strategy_class, run_settings=settings) -> int:
    size = 1
    ranges = run_settings.SEARCH_RANGES.get(strategy_class, {})
    for group_name in ("sizerparameter", "functionparameter"):
        for values in ranges.get(group_name, {}).values():
            if values:
                size *= len(values)
    return size


# ---------------------------------------------------------------------------
# Saving: unique run folders and a durable index of all runs
# ---------------------------------------------------------------------------
@dataclass
class SearchResult:
    leaderboard: pd.DataFrame
    best_record: dict
    best_engine: Engine.Engine
    results_dir: Path
    run_id: str
    subset_summary: pd.DataFrame
    exhaustive_summary: pd.DataFrame


class _TopCurveStore:
    """Keep only the top-N equity curves in memory."""

    def __init__(self, limit):
        self.limit = max(0, int(limit))
        self.items: list[dict] = []

    def consider(self, record, engine):
        if self.limit <= 0 or engine is None:
            return
        key = _record_sort_key(record)
        if not np.isfinite(key[0]):
            return
        if len(self.items) >= self.limit:
            worst = min(self.items, key=lambda item: item["key"])
            if key <= worst["key"]:
                return
        self.items.append(
            {
                "key": key,
                "run": int(record["run"]),
                "label": record["strategy"],
                "curve": engine.portfolio.equity_curve.copy(),
            }
        )
        self.items.sort(key=lambda item: item["key"], reverse=True)
        if len(self.items) > self.limit:
            self.items = self.items[: self.limit]


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_write_json(path: Path, payload) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _index_path(run_settings=settings) -> Path:
    return Path(run_settings.RESULTS_ROOT) / run_settings.RUN_INDEX_FILENAME


def _load_run_index(run_settings=settings) -> dict:
    path = _index_path(run_settings)
    if not path.exists():
        return {
            "schema_version": 1,
            "updated_at": _now_iso(),
            "latest_run_id": None,
            "runs": [],
        }
    index = json.loads(path.read_text(encoding="utf-8"))
    index.setdefault("schema_version", 1)
    index.setdefault("runs", [])
    index.setdefault("latest_run_id", None)
    return index


def _update_run_index(
    run_id,
    directory,
    status,
    run_settings=settings,
    **details,
):
    path = _index_path(run_settings)
    index = _load_run_index(run_settings)
    entry = next(
        (item for item in index["runs"] if item.get("run_id") == run_id),
        None,
    )
    if entry is None:
        entry = {
            "run_id": run_id,
            "directory": str(directory),
            "created_at": _now_iso(),
        }
        index["runs"].append(entry)
    entry["status"] = status
    entry["updated_at"] = _now_iso()
    root = Path(run_settings.RESULTS_ROOT).resolve()
    try:
        entry["relative_directory"] = str(Path(directory).resolve().relative_to(root.parent))
    except ValueError:
        entry["relative_directory"] = str(directory)
    for key, value in details.items():
        entry[key] = value
    index["latest_run_id"] = run_id
    index["updated_at"] = _now_iso()
    _atomic_write_json(path, index)
    return entry


def allocate_results_directory(run_settings=settings):
    """Create a collision-proof timestamped run directory and register it."""
    root = Path(run_settings.RESULTS_ROOT)
    runs_dir = root / run_settings.RUNS_SUBDIR
    runs_dir.mkdir(parents=True, exist_ok=True)
    for attempt in range(100):
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if attempt:
            run_id = f"{run_id}_{attempt:02d}"
        directory = runs_dir / run_id
        try:
            directory.mkdir(exist_ok=False)
            break
        except FileExistsError:
            continue
    else:
        raise RuntimeError("Could not allocate a unique results directory")
    _update_run_index(run_id, directory, "running", run_settings)
    return run_id, directory


def _run_config_snapshot(run_settings=settings) -> dict:
    return {
        **universe.snapshot(run_settings),
        "engine_settings": dict(run_settings.ENGINE_SETTINGS),
        "stocks": dict(run_settings.STOCK_DICTIONARY),
        "indexes": dict(run_settings.INDEX_DICTIONARY),
        "benchmark_index_weights": dict(
            getattr(run_settings, "BENCHMARK_INDEX_WEIGHTS", {})
        ),
        "all_strategies": [cls.__name__ for cls in run_settings.ALL_STRATEGIES],
        "factor_strategies": [cls.__name__ for cls in run_settings.FACTOR_STRATEGIES],
        "exit_strategies": [cls.__name__ for cls in run_settings.EXIT_STRATEGIES],
        "search_ranges": {
            cls.__name__: deepcopy(run_settings.SEARCH_RANGES.get(cls, {}))
            for cls in run_settings.ALL_STRATEGIES
        },
        "stage1_activated": bool(getattr(run_settings, "STAGE1_ACTIVATED", True)),
        "top_subset_count": (
            run_settings.TOP_SUBSET_COUNT if getattr(run_settings, "STAGE1_ACTIVATED", True) else 1
        ),
        "random_configurations_per_subset": run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET,
        "stage1_use_default_configurations": bool(
            getattr(run_settings, "STAGE1_USE_DEFAULT_CONFIGURATIONS", False)
        ),
        "random_seed": run_settings.RANDOM_SEED,
        "saved_equity_count": run_settings.SAVED_EQUITY_COUNT,
        "selection_metric": _score_description(run_settings),
        "score_function": getattr(
            getattr(run_settings, "SCORE_FUNCTION", None),
            "__name__",
            "fallback_return_to_drawdown",
        ),
    }


from . import publication

def _save_search_results(
    results,
    subset_summary,
    exhaustive_summary,
    best_record,
    best_engine,
    curve_store,
    results_dir,
    run_id,
    run_settings=settings,
):
    results_dir = Path(results_dir)
    leaderboard = pd.DataFrame(results).sort_values(
        ["score", "final_profit"],
        ascending=False,
    )
    publication.atomic_csv(leaderboard,results_dir / "leaderboard.csv", index=False)
    publication.atomic_csv(subset_summary,results_dir / "subset_ranking.csv", index=False)
    publication.atomic_csv(exhaustive_summary,results_dir / "exhaustive_summary.csv",index=False)

    best_payload = {
        "run_id": run_id,
        "selection_metric": _score_description(run_settings),
        "record": {
            key: value.item() if isinstance(value, np.generic) else value
            for key, value in best_record.items()
        },
        "configuration": json.loads(best_record["configuration_json"]),
        "search": {
            "stage1_candidates": int(
                (leaderboard["phase"] == "subset_random").sum()
            ),
            "stage2_optimizer": getattr(run_settings, "STAGE2_OPTIMIZER", "exhaustive"),
            "stage2_candidates": int(
                (leaderboard["phase"] != "subset_random").sum()
            ),
            "top_subsets": subset_summary.head(
                run_settings.TOP_SUBSET_COUNT if getattr(run_settings, "STAGE1_ACTIVATED", True) else 1
            )["subset"].tolist(),
        },
    }
    _atomic_write_json(results_dir / "best_strategy.json", best_payload)
    publication.atomic_csv(best_engine.portfolio.equity_curve,results_dir / "best_equity_curve.csv")
    publication.atomic_csv(best_engine.portfolio.operations,results_dir / "best_operations.csv",index=False)

    if best_engine.portfolio.dividend_ledger is not None:
        _atomic_write_json(results_dir / "best_corporate_actions.json", best_engine.portfolio.dividend_ledger.records)
    equity_dir = results_dir / "equity_curves"
    equity_dir.mkdir(exist_ok=True)
    for item in curve_store.items:
        publication.atomic_csv(item["curve"],equity_dir / f"run_{item['run']:05d}.csv")
    return leaderboard, best_payload


# ---------------------------------------------------------------------------
# Search orchestration
# ---------------------------------------------------------------------------
def run_strategy_search(
    run_settings=settings,
    prepared_templates=None,
    progress_callback=None,
    progress=None,
    recovered=None,
):
    config_snapshot = _run_config_snapshot(run_settings)
    config_snapshot.update(optimizers.options(run_settings))
    method = config_snapshot["stage2_optimizer"]
    if method == "tpe":
        import optuna
        config_snapshot["optuna_version"] = optuna.__version__
    # Optional dependency imports can retain their calling frame via a
    # traceback. Keep live candidates and result lists out of that frame.
    return _run_search(run_settings, prepared_templates, progress_callback, progress,
                       recovered, config_snapshot)


def _run_search(run_settings, prepared_templates, progress_callback, progress,
                recovered, config_snapshot):
    method = config_snapshot["stage2_optimizer"]
    passes = config_snapshot["coordinate_passes"]
    trials = config_snapshot["tpe_trials"]
    run_id, results_dir = allocate_results_directory(run_settings)
    _atomic_write_json(results_dir / "run_config.json", config_snapshot)
    if progress is not None:
        progress.run_started(run_id, results_dir)
    try:
        if prepared_templates is None:
            if progress is not None:
                progress.preparing()
            prepare_started = time.perf_counter()
            stock_templates, index_templates = _prepare_data_templates(run_settings)
            if progress is not None:
                progress.prepared(
                    len(run_settings.STOCK_DICTIONARY),
                    time.perf_counter() - prepare_started,
                )
        else:
            stock_templates, index_templates = prepared_templates

        config_snapshot.update(universe.snapshot(run_settings))
        snapshots.save(results_dir, run_settings, (stock_templates, index_templates), config_snapshot)
        _atomic_write_json(results_dir / "run_config.json", config_snapshot)

        # Restore metrics only. Re-run the retained leaders to rebuild their
        # equity curves and the winning engine without serializing live objects.
        cached = recovered or {}
        cache_stats={"reused":0,"rebuilt":0,"discarded":0}
        consumed=set()

        memory = TrialMemory(results_dir, getattr(run_settings, "SEARCH_MEMORY_DIAGNOSTICS", True))

        def evaluate(classes, parameters, **kwargs):
            number = kwargs["run_number"]
            previous = cached.get(number)
            if previous is not None:
                consumed.add(number)
                if (previous["phase"] != kwargs["phase"] or previous["strategy"] != _strategy_label(classes)
                        or previous["configuration_json"] != _configuration_json(classes, parameters)):
                    # A narrowed or changed active subset cannot alias old run
                    # numbering. Re-evaluate rather than reuse its score.
                    cache_stats["discarded"]+=1
                    previous=None
                else:
                    key=_record_sort_key(previous)
                    retain=(curve_store.limit>0 and np.isfinite(key[0]) and
                            (len(curve_store.items)<curve_store.limit or key>curve_store.items[-1]["key"]))
                    if not _is_better(previous,global_best_record) and not retain:
                        cache_stats["reused"]+=1
                        return dict(previous), None
                    cache_stats["rebuilt"]+=1
            with memory.measure(number):
                record, engine = _run_candidate(classes, parameters, **kwargs)
            if previous is not None and _record_sort_key(record) != _record_sort_key(previous):
                raise ValueError(f"Rebuilt candidate {number} no longer matches its saved score")
            return record, engine

        results: list[dict] = []
        subset_summary_rows: list[dict] = []
        exhaustive_rows: list[dict] = []
        curve_store = _TopCurveStore(run_settings.SAVED_EQUITY_COUNT)
        global_best_record = None
        global_best_engine = None
        run_number = 1
        stage1_activated = getattr(run_settings, "STAGE1_ACTIVATED", True)

        def register(record, engine, engine_keep=True):
            nonlocal global_best_record, global_best_engine
            snapshots.checkpoint(results_dir, config_snapshot["input_snapshot"], record)
            results.append(record)
            if engine is not None:
                curve_store.consider(record, engine)
            if _is_better(record, global_best_record):
                global_best_record = record
                global_best_engine = engine
            if progress_callback is not None:
                progress_callback(record)

        if stage1_activated:
            fixed_exit_strategies = tuple(
                dict.fromkeys(run_settings.EXIT_STRATEGIES)
            )
            searchable_strategies = tuple(
                strategy_class
                for strategy_class in run_settings.ALL_STRATEGIES
                if strategy_class not in fixed_exit_strategies
            )
            start_subset_size = 0 if fixed_exit_strategies else 1
            total_stage1_combinations = (1 << len(searchable_strategies)) - (
                0 if fixed_exit_strategies else 1
            )
            use_default_stage1 = bool(
                getattr(run_settings, "STAGE1_USE_DEFAULT_CONFIGURATIONS", False)
            ) or int(run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET) == 0
            if int(run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET) < 0:
                raise ValueError("RANDOM_CONFIGURATIONS_PER_SUBSET must be >= 0")
            stage1_trials_per_combination = (
                1 if use_default_stage1 else int(run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET)
            )
            if progress is not None:
                progress.stage1_start(
                    total_stage1_combinations,
                    stage1_trials_per_combination,
                )

            # ---------------- Stage 1: optional factors + mandatory exits -------
            stage1_combination_number = 0
            for subset_size in range(
                start_subset_size, len(searchable_strategies) + 1
            ):
                for searchable_subset in combinations(
                    searchable_strategies, subset_size
                ):
                    # Exits are never optional: every combination includes both.
                    strategy_classes = (
                        *searchable_subset,
                        *fixed_exit_strategies,
                    )
                    stage1_combination_number += 1
                    label = _strategy_label(strategy_classes)
                    trial_records = []
                    if use_default_stage1:
                        random_configs = [
                            _default_configuration(strategy_classes)
                        ]
                    else:
                        random_configs = _random_configurations(
                            strategy_classes,
                            run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET,
                            run_settings.RANDOM_SEED,
                            run_settings,
                        )
                    for trial, configuration in enumerate(random_configs):
                        candidate_run = run_number
                        run_number += 1
                        if progress is not None:
                            progress.candidate_started(
                                candidate_run,
                                "STAGE 1/2",
                                (
                                    f"combo {stage1_combination_number}/"
                                    f"{total_stage1_combinations} | "
                                    f"trial {trial + 1}/{len(random_configs)} | "
                                    f"{label}"
                                ),
                            )
                        record, engine = evaluate(
                            strategy_classes,
                            configuration,
                            phase="subset_random",
                            stock_templates=stock_templates,
                            index_templates=index_templates,
                            run_number=candidate_run,
                            run_settings=run_settings,
                        )
                        record["subset"] = label
                        record["trial"] = trial
                        trial_records.append(record)
                        register(record, engine)
                        if progress is not None:
                            progress.candidate_finished(
                                record,
                                new_global_best=record is global_best_record,
                            )

                    valid = [
                        record
                        for record in trial_records
                        if np.isfinite(record["score"])
                    ]
                    if valid:
                        subset_summary_rows.append(
                            {
                                "subset_size": len(strategy_classes),
                                "subset": label,
                                "strategies": tuple(
                                    cls.__name__ for cls in strategy_classes
                                ),
                                "trials_requested": len(random_configs),
                                "trials_valid": len(valid),
                                "mean_score": float(
                                    np.mean([record["score"] for record in valid])
                                ),
                                "mean_total_return": float(
                                    np.mean(
                                        [record["total_return"] for record in valid]
                                    )
                                ),
                                "mean_max_drawdown": float(
                                    np.mean(
                                        [record["max_drawdown"] for record in valid]
                                    )
                                ),
                                "mean_final_profit": float(
                                    np.mean(
                                        [record["final_profit"] for record in valid]
                                    )
                                ),
                                "best_trial_score": float(
                                    max(record["score"] for record in valid)
                                ),
                            }
                        )

            subset_summary = pd.DataFrame(subset_summary_rows)
            if subset_summary.empty:
                raise RuntimeError("No valid strategy combination was found in stage 1")
            subset_summary = subset_summary.sort_values(
                ["mean_score", "mean_final_profit"],
                ascending=False,
            ).reset_index(drop=True)
            subset_summary.insert(0, "rank", np.arange(1, len(subset_summary) + 1))

            class_by_name = {
                cls.__name__: cls for cls in run_settings.ALL_STRATEGIES
            }
            top_subsets = []
            for subset_label in subset_summary.head(
                run_settings.TOP_SUBSET_COUNT
            )["subset"]:
                members = subset_label.split("+")
                top_subsets.append(tuple(class_by_name[name] for name in members))

            if progress is not None:
                progress.stage1_done(
                    subset_summary,
                    top_subsets,
                    min(run_settings.TOP_SUBSET_COUNT, len(top_subsets)),
                )
        else:
            full_subset = tuple(dict.fromkeys(run_settings.ALL_STRATEGIES))
            if not full_subset:
                raise ValueError("Stage 2 requires at least one strategy")
            top_subsets = [full_subset]
            subset_summary = pd.DataFrame([{
                "rank": 1,
                "subset_size": len(full_subset),
                "subset": _strategy_label(full_subset),
                "strategies": tuple(cls.__name__ for cls in full_subset),
                "trials_requested": 0,
                "trials_valid": 0,
                "mean_score": None,
                "mean_total_return": None,
                "mean_max_drawdown": None,
                "mean_final_profit": None,
                "best_trial_score": None,
            }])

        publication.atomic_csv(subset_summary,results_dir / "subset_ranking.csv", index=False)
        if progress is not None:
            if method == "tpe":
                planned_stage2 = sum(
                    optimizers.tpe_budget(optimizers.axes(group, run_settings), trials)
                    for group in top_subsets
                )
            else:
                repeats = passes if method == "coordinate" else 1
                planned_stage2 = sum(
                    1 + repeats * sum(_strategy_grid_size(cls, run_settings) for cls in group)
                    for group in top_subsets
                )
            progress.stage2_start(top_subsets, planned_stage2)

        # ---------------- Stage 2: tune each retained subset ----------------
        for subset_rank, strategy_classes in enumerate(top_subsets, start=1):
            label = _strategy_label(strategy_classes)
            default_configuration = _default_configuration(strategy_classes)
            if method != "exhaustive":
                # Revisited coordinates reuse metrics without duplicating leaderboard
                # entries. Keep engines only through the existing registration path.
                seen = {}

                def score_trial(parameters, trial, block, variant):
                    nonlocal run_number
                    if method == "coordinate":
                        key = _configuration_json(strategy_classes, parameters)
                        if key in seen:
                            return seen[key]
                    number = run_number
                    run_number += 1
                    step = "Bayesian TPE"
                    if method == "coordinate":
                        step = f"Coordinate pass {trial}/{passes}" if trial else "Coordinate baseline"
                    if progress is not None:
                        progress.candidate_started(
                            number, "STAGE 2/2",
                            f"subset {subset_rank}/{len(top_subsets)} | {step} | {variant}",
                        )
                    record, engine = evaluate(
                        strategy_classes, parameters,
                        phase=f"{method}_subset_{subset_rank}_{block}",
                        stock_templates=stock_templates, index_templates=index_templates,
                        run_number=number, run_settings=run_settings,
                    )
                    record.update(subset=label, trial=trial, parameter_variant=variant)
                    register(record, engine)
                    if method == "coordinate":
                        seen[key] = record
                    if progress is not None:
                        progress.candidate_finished(record, new_global_best=record is global_best_record)
                    return record

                if method == "coordinate":
                    steps = optimizers.coordinate(
                        default_configuration, lambda cls: _strategy_grid(cls, run_settings),
                        passes, score_trial, _is_better,
                    )
                else:
                    steps = optimizers.tpe(
                        default_configuration, optimizers.axes(strategy_classes, run_settings),
                        trials, f"{run_settings.RANDOM_SEED}|{label}", score_trial, _is_better,
                    )
                previous_run = run_number
                for sweep, block, best in steps:
                    exhaustive_rows.append({
                        "subset_rank": subset_rank,
                        "step": f"Pass {sweep}" if sweep and method == "coordinate" else method,
                        "strategy": block, "evaluated": run_number - previous_run,
                        "best_run": best["run"] if best else None,
                        "best_score": best["score"] if best else None,
                        "best_total_return": best["total_return"] if best else None,
                        "best_max_drawdown": best["max_drawdown"] if best else None,
                        "best_parameter_label": best["parameter_variant"] if best else None,
                        "subset": label,
                    })
                    previous_run = run_number
                continue

            # Legacy independent per-strategy grids and combined winners.
            combined_configuration = deepcopy(default_configuration)

            for strategy_index, strategy_class in enumerate(
                strategy_classes, start=1
            ):
                strategy_best_record = None
                strategy_best_settings = deepcopy(
                    default_configuration[strategy_class]
                )
                strategy_best_label = f"{strategy_class.__name__}[default]"
                grid_size = _strategy_grid_size(strategy_class, run_settings)

                if progress is not None:
                    progress.stage2_strategy_start(
                        subset_rank,
                        len(top_subsets),
                        strategy_index,
                        len(strategy_classes),
                        strategy_class.__name__,
                        grid_size,
                        label,
                    )
                for variant_index, (
                    parameter_label,
                    candidate_settings,
                ) in enumerate(
                    _strategy_grid(strategy_class, run_settings), start=1
                ):
                    candidate_configuration = deepcopy(default_configuration)
                    candidate_configuration[strategy_class] = candidate_settings
                    candidate_run = run_number
                    run_number += 1
                    if progress is not None:
                        progress.candidate_started(
                            candidate_run,
                            "STAGE 2/2",
                            (
                                f"subset {subset_rank}/{len(top_subsets)} | "
                                f"strategy {strategy_index}/{len(strategy_classes)} "
                                f"{strategy_class.__name__} | "
                                f"variant {variant_index}/{grid_size} | "
                                f"{parameter_label}"
                            ),
                        )
                    record, engine = evaluate(
                        strategy_classes,
                        candidate_configuration,
                        phase=(
                            f"exhaustive_subset_{subset_rank}_"
                            f"{strategy_class.__name__}"
                        ),
                        stock_templates=stock_templates,
                        index_templates=index_templates,
                        run_number=candidate_run,
                        run_settings=run_settings,
                    )
                    record["subset"] = label
                    record["trial"] = -1
                    record["parameter_variant"] = parameter_label
                    register(record, engine)
                    if progress is not None:
                        progress.candidate_finished(
                            record,
                            new_global_best=record is global_best_record,
                        )
                    if _is_better(record, strategy_best_record):
                        strategy_best_record = record
                        strategy_best_settings = deepcopy(candidate_settings)
                        strategy_best_label = parameter_label

                combined_configuration[strategy_class] = deepcopy(
                    strategy_best_settings
                )
                if progress is not None:
                    progress.stage2_strategy_done(
                        subset_rank,
                        strategy_class.__name__,
                        strategy_best_label,
                        (
                            float(strategy_best_record["score"])
                            if strategy_best_record is not None
                            else float("-inf")
                        ),
                    )
                exhaustive_rows.append(
                    {
                        "subset_rank": subset_rank,
                        "subset": label,
                        "strategy": strategy_class.__name__,
                        "grid_size": _strategy_grid_size(
                            strategy_class, run_settings
                        ),
                        "best_parameter_label": strategy_best_label,
                        "best_run": (
                            int(strategy_best_record["run"])
                            if strategy_best_record is not None
                            else -1
                        ),
                        "best_score": (
                            float(strategy_best_record["score"])
                            if strategy_best_record is not None
                            else -np.inf
                        ),
                        "best_total_return": (
                            float(strategy_best_record["total_return"])
                            if strategy_best_record is not None
                            else np.nan
                        ),
                        "best_max_drawdown": (
                            float(strategy_best_record["max_drawdown"])
                            if strategy_best_record is not None
                            else np.nan
                        ),
                    }
                )

            combined_run = run_number
            run_number += 1
            if progress is not None:
                progress.candidate_started(
                    combined_run,
                    "STAGE 2/2",
                    (
                        f"subset {subset_rank}/{len(top_subsets)} | "
                        "combined per-strategy winners | "
                        f"{label}"
                    ),
                )
            combined_record, combined_engine = evaluate(
                strategy_classes,
                combined_configuration,
                phase=f"exhaustive_subset_{subset_rank}_combined",
                stock_templates=stock_templates,
                index_templates=index_templates,
                run_number=combined_run,
                run_settings=run_settings,
            )
            combined_record["subset"] = label
            combined_record["trial"] = -1
            combined_record["parameter_variant"] = "combined_per_strategy_winners"
            register(combined_record, combined_engine)
            if progress is not None:
                progress.candidate_finished(
                    combined_record,
                    new_global_best=combined_record is global_best_record,
                )
            exhaustive_rows.append(
                {
                    "subset_rank": subset_rank,
                    "subset": label,
                    "strategy": "__combined__",
                    "grid_size": 1,
                    "best_parameter_label": "combined_per_strategy_winners",
                    "best_run": int(combined_record["run"]),
                    "best_score": float(combined_record["score"]),
                    "best_total_return": float(combined_record["total_return"]),
                    "best_max_drawdown": float(combined_record["max_drawdown"]),
                }
            )

        if recovered is not None:
            cache_stats["discarded"]+=len(set(cached)-consumed)
            _atomic_write_json(results_dir/"recovery_counts.json",cache_stats)
        if global_best_record is None or global_best_engine is None:
            first_error = next((row["error"] for row in results if row.get("error")), "")
            raise RuntimeError(f"No valid strategy configuration was found. {first_error}".strip())
        # Optional gauges are lazy during the search. Materialize the complete
        # reporting schema once for the winning candidate only.
        global_best_record.update(
            analyze.evaluate_engine(
                global_best_engine,
                score_function=getattr(run_settings, "SCORE_FUNCTION", None),
                benchmark_weights=getattr(
                    run_settings, "BENCHMARK_INDEX_WEIGHTS", None
                ),
                fallback_min_drawdown=float(
                    getattr(run_settings, "SCORE_MIN_DRAWDOWN", 0.01)
                ),
                include_all=True,
            )
        )
        exhaustive_summary = pd.DataFrame(exhaustive_rows)
        if progress is not None:
            progress.saving(results_dir)
        leaderboard, best_payload = _save_search_results(
            results,
            subset_summary,
            exhaustive_summary,
            global_best_record,
            global_best_engine,
            curve_store,
            results_dir,
            run_id,
            run_settings,
        )
        publication.seal(results_dir,publication.SEARCH_REQUIRED,checkpoint=getattr(run_settings,"CHECKPOINT",None))
        _update_run_index(
            run_id,
            results_dir,
            "completed",
            run_settings,
            completed_at=_now_iso(),
            total_candidates=len(results),
            best_run=int(global_best_record["run"]),
            best_strategy=global_best_record["strategy"],
            best_score=float(global_best_record["score"]),
            best_total_return=float(global_best_record["total_return"]),
            best_max_drawdown=float(global_best_record["max_drawdown"]),
        )
        if progress is not None:
            progress.finished(global_best_record, len(results))
        return SearchResult(
            leaderboard=leaderboard,
            best_record=global_best_record,
            best_engine=global_best_engine,
            results_dir=results_dir,
            run_id=run_id,
            subset_summary=subset_summary,
            exhaustive_summary=exhaustive_summary,
        )
    except Exception as error:
        _update_run_index(
            run_id,
            results_dir,
            "failed",
            run_settings,
            completed_at=_now_iso(),
            error=f"{type(error).__name__}: {error}",
        )
        if progress is not None:
            progress.failed(error)
        raise


# ---------------------------------------------------------------------------
# Saved-result loading / replay (used by plotting CLI and tests)
# ---------------------------------------------------------------------------
def load_result_equity_curves(results_dir, top_n=5):
    results_dir = Path(results_dir)
    leaderboard = pd.read_csv(results_dir / "leaderboard.csv")
    curves = {}
    finite = leaderboard[np.isfinite(leaderboard["score"].astype(float))]
    for _, row in finite.head(top_n).iterrows():
        run = int(row["run"])
        path = results_dir / "equity_curves" / f"run_{run:05d}.csv"
        if not path.exists():
            continue
        curve = pd.read_csv(path, index_col=0, parse_dates=True)
        curves[f"run {run}: {row['strategy']}"] = curve
    return leaderboard, curves


def rebuild_equity_curves_from_leaderboard(
    results_dir,
    top_n=5,
    run_settings=settings,
    prepared_templates=None,
):
    """Replay missing top-candidate equity curves from saved configurations."""
    results_dir = Path(results_dir)
    leaderboard = pd.read_csv(results_dir / "leaderboard.csv")
    if prepared_templates is None:
        from .resume_stage2 import restore_inputs
        path = results_dir / "run_config.json"
        saved = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
        if not saved.get("input_snapshot"):
            raise ValueError("Cannot rebuild historical curves without frozen inputs. Use updated replay.")
        run_settings, frozen = restore_inputs(results_dir, saved)
        stock_templates, index_templates = _prepare_data_templates(run_settings, frozen)
    else:
        stock_templates, index_templates = prepared_templates
    class_by_name = {
        cls.__name__: cls for cls in run_settings.ALL_STRATEGIES
    }
    equity_dir = results_dir / "equity_curves"
    equity_dir.mkdir(parents=True, exist_ok=True)
    rebuilt = 0
    finite = leaderboard[np.isfinite(leaderboard["score"].astype(float))]
    for _, row in finite.head(top_n).iterrows():
        run = int(row["run"])
        destination = equity_dir / f"run_{run:05d}.csv"
        if destination.exists():
            continue
        payload = normalize_strategy_configuration(
            json.loads(row["configuration_json"])
        )
        configuration = {
            class_by_name[name]: configuration
            for name, configuration in payload.items()
        }
        # Keep canonical order from config rather than JSON's sorted keys.
        strategy_classes = tuple(
            cls for cls in run_settings.ALL_STRATEGIES
            if cls.__name__ in payload
        )
        _, engine = _run_candidate(
            strategy_classes,
            configuration,
            phase=f"replay_run_{run}",
            stock_templates=stock_templates,
            index_templates=index_templates,
            run_number=run,
            run_settings=run_settings,
        )
        if engine is None:
            continue
        engine.portfolio.equity_curve.to_csv(destination, mode="x")
        rebuilt += 1
    return rebuilt

