"""Background worker implementation used by :mod:`studio.jobs`.

This module only composes existing public/backtest helpers. It does not modify
``config.py``, strategy classes, the engine or saved runs.
"""

from __future__ import annotations

from contextlib import closing
from copy import deepcopy
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import time
import traceback

from fool.core import Stock as stock_data
from quant_trading import analyze, universe
from quant_trading import config
from quant_trading import execute
from quant_trading import plots
from quant_trading import replay
from quant_trading.strategies import (
    canonical_strategy_name,
    normalize_strategy_configuration,
)

from studio import catalog, instruments, jobs, market_proxy


PROJECT_ROOT = Path(__file__).resolve().parent.parent
STUDIO_RUNS_ROOT = Path(config.RESULTS_ROOT) / "studio_runs"


class JobCancelled(Exception):
    """The worker reached a safe stop point."""


def _checkpoint(stage=None):
    job_id = os.environ["STUDIO_JOB_ID"]
    if jobs.cancellation_requested(job_id):
        raise JobCancelled()
    if stage is not None:
        jobs.update_job(job_id, stage=stage)


class SearchProgress(plots.SearchProgressPrinter):
    def prepared(self, *args):
        _checkpoint("Evaluating candidates")
        return super().prepared(*args)

    def saving(self, *args):
        _checkpoint("Writing results")
        return super().saving(*args)


class ReplayProgress(plots.ReplayProgressPrinter):
    def replay_started(self, index, total, item):
        _checkpoint(f"Replaying candidate {index} of {total}")
        return super().replay_started(index, total, item)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(
            catalog._json_safe(payload),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    temporary.replace(path)


def _as_bool(value, default=False) -> bool:
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _as_int(value, name: str, default: int, minimum: int, maximum: int) -> int:
    if value is None or value == "":
        return int(default)
    try:
        number = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be an integer") from error
    if not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return number


def _as_float(value, name: str, default: float, minimum=None, maximum=None) -> float:
    if value is None or value == "":
        return float(default)
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be a number") from error
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return number


def _metric_return(metrics):
    return float(metrics["total_return"])


def _metric_sharpe(metrics):
    return float(metrics["sharpe"])


def _metric_sortino(metrics):
    return float(metrics["sortino"])


def _metric_calmar(metrics):
    return float(metrics["calmar"])


def _metric_return_drawdown(metrics):
    return float(metrics["total_return"]) - 0.5 * abs(float(metrics["max_drawdown"]))


def _metric_profit_drawdown(metrics):
    initial = float(metrics["initial_cash"])
    profit_rate = float(metrics["final_profit"]) / initial if initial else 0.0
    return profit_rate - 3.0 * abs(float(metrics["max_drawdown"]))


SCORE_PRESETS = {
    "config": (None, "Current config.py score"),
    "total_return": (_metric_return, "Total return"),
    "sharpe": (_metric_sharpe, "Sharpe ratio"),
    "sortino": (_metric_sortino, "Sortino ratio"),
    "calmar": (_metric_calmar, "Calmar ratio"),
    "return_drawdown": (
        _metric_return_drawdown,
        "Total return - 0.5 * abs(max drawdown)",
    ),
    "profit_drawdown": (
        _metric_profit_drawdown,
        "Profit rate - 3 * abs(max drawdown)",
    ),
}


def _score_selection(options: dict):
    preset = str(options.get("score_preset") or "config")
    if preset not in SCORE_PRESETS:
        raise ValueError(f"Unknown score preset: {preset}")
    function, description = SCORE_PRESETS[preset]
    if preset == "config":
        return config.SCORE_FUNCTION, getattr(config, "SCORE_DESCRIPTION", "config.py score"), "config"
    return function, description, preset


def _clean_engine(options: dict) -> dict:
    supplied = options.get("engine") or {}
    if not isinstance(supplied, dict):
        raise ValueError("engine overrides must be an object")
    allowed = set(config.ENGINE_SETTINGS)
    unknown = sorted(set(supplied) - allowed)
    if unknown:
        raise ValueError(f"Unknown engine settings: {unknown}")

    defaults = dict(config.ENGINE_SETTINGS)
    cleaned = {}
    for key in ("cash", "commission", "stamp", "slippage"):
        if key in supplied:
            minimum = 1.0 if key == "cash" else 0.0
            cleaned[key] = _as_float(
                supplied[key],
                key,
                defaults.get(key, 0.0),
                minimum=minimum,
                maximum=1.0 if key != "cash" else None,
            )
    if "timespan" in supplied:
        value = supplied["timespan"]
        cleaned["timespan"] = str(value).strip() if value not in (None, "") else None
    for key in ("start_date", "end_date"):
        if key in supplied:
            value = supplied[key]
            cleaned[key] = str(value).strip() if value not in (None, "") else None
    if "mode" in supplied:
        mode = str(supplied["mode"]).strip().lower()
        if mode not in {"t+0", "t+1"}:
            raise ValueError("mode must be 't+0' or 't+1'")
        cleaned["mode"] = mode
    if "refresh" in supplied:
        cleaned["refresh"] = _as_bool(supplied["refresh"])
    return cleaned


def _selected_products(options: dict):
    products = options.get("products")
    if products in (None, "", "all"):
        return None
    if not isinstance(products, list) or not products:
        raise ValueError("Select at least one product")
    known = instruments.symbols()
    keys = list(dict.fromkeys(str(item) for item in products))
    unknown = [item for item in keys if item not in known]
    if unknown:
        raise ValueError(f"Unknown products: {unknown}")
    return keys


def _selected_strategies(options: dict):
    requested = options.get("strategies")
    if not isinstance(requested, list) or not requested:
        raise ValueError("Select at least one entry strategy")
    requested = [canonical_strategy_name(name) for name in requested]
    allowed = {cls.__name__: cls for cls in config.FACTOR_STRATEGIES}
    unknown = [str(name) for name in requested if str(name) not in allowed]
    if unknown:
        raise ValueError(f"Unknown or locked strategies: {unknown}")
    wanted = {str(name) for name in requested}
    selected = tuple(cls for cls in config.FACTOR_STRATEGIES if cls.__name__ in wanted)
    if not selected:
        raise ValueError("Select at least one entry strategy")
    return selected


def _custom_module(options: dict, product_keys, score_function, score_description):
    return SimpleNamespace(
        PRODUCT_KEYS=product_keys,
        DATA_PROVIDER=options.get("data_provider", config.DATA_PROVIDER),
        CUSTOM_PRODUCTS=instruments.symbols(),
        INDEX_KEYS=None,
        CUSTOM_INDEXES=None,
        ENGINE_OVERRIDES=_clean_engine(options),
        BENCHMARK_INDEX_WEIGHTS=dict(config.BENCHMARK_INDEX_WEIGHTS),
        SCORE_FUNCTION=score_function,
        SCORE_DESCRIPTION=score_description,
        SAVE_RESULTS=True,
        MAKE_PLOT=False,
        SHOW_PLOT=False,
        REPLAYS_SUBDIR="custom_replays",
        SOURCE_RUN_ID=options.get("source_run"),
    )


def _build_settings(options: dict):
    product_keys = _selected_products(options)
    score_function, score_description, score_name = _score_selection(options)
    custom = _custom_module(
        options,
        product_keys,
        score_function,
        score_description,
    )
    settings = replay.build_replay_settings(
        custom_module=custom,
        product_keys=product_keys,
        engine_overrides=_clean_engine(options),
    )
    settings.STOCK_TAGS, settings.STRATEGY_SCOPES = universe.eligibility(
        instruments.settings(), options.get("stock_tags"), options.get("strategy_scopes")
    )
    if os.environ.get("STUDIO_JOB_ID"):
        settings.CHECKPOINT = _checkpoint
    if options.get("benchmark_index_weights") is not None:
        weights = options["benchmark_index_weights"]
        if not isinstance(weights, dict) or set(weights) - set(settings.INDEX_DICTIONARY):
            raise ValueError("Unavailable saved benchmark")
        settings.BENCHMARK_INDEX_WEIGHTS = {
            key: _as_float(value, key, 0, minimum=0) for key, value in weights.items()
        }
    settings.SCORE_PRESET = score_name
    settings.SCORE_DESCRIPTION = score_description
    return settings, product_keys, score_function, score_description, score_name


def _merge_configuration(configuration: dict, overrides) -> None:
    if overrides in (None, {}):
        return
    if not isinstance(overrides, dict):
        raise ValueError("strategy_parameters must be an object")
    overrides = normalize_strategy_configuration(overrides)
    known = {cls.__name__: cls for cls in configuration}
    for name, section in overrides.items():
        if name not in known:
            raise ValueError(f"Parameter override is for an inactive strategy: {name}")
        if not isinstance(section, dict):
            raise ValueError(f"Parameter override for {name} must be an object")
        unknown_sections = set(section) - {"sizerparameter", "functionparameter"}
        if unknown_sections:
            raise ValueError(
                f"Unknown parameter sections for {name}: {sorted(unknown_sections)}"
            )
        for parameter_type, values in section.items():
            if not isinstance(values, dict):
                raise ValueError(f"{name}.{parameter_type} must be an object")
            defaults = configuration[known[name]][parameter_type]
            unknown_keys = set(values) - set(defaults)
            if unknown_keys:
                raise ValueError(
                    f"Unknown {name}.{parameter_type} keys: {sorted(unknown_keys)}"
                )
            for key, value in values.items():
                if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                    raise ValueError(f"{name}.{key} must be a finite number")
                if key in {"effective_span", "pivot_width"} and (value < 1 or int(value) != value):
                    raise ValueError(f"{key} must be a positive integer")
                defaults[key] = int(value) if key in {"effective_span", "pivot_width"} else value


def _read_studio_index(index_path):
    try:
        value = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(value, dict):
            return value
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        pass
    return {"schema_version": 1, "latest_run_id": None, "runs": []}


def _register_studio_run(run_id: str, directory: Path, **fields):
    index_path = directory.parent.parent / "run_index.json"
    index = _read_studio_index(index_path)
    runs = index.setdefault("runs", [])
    existing = next((item for item in runs if item.get("run_id") == run_id), None)
    if existing is None:
        existing = {"run_id": run_id, "created_at": _now()}
        runs.append(existing)
    existing.update(
        {
            "directory": str(directory.resolve()),
            **fields,
            "updated_at": _now(),
        }
    )
    index["latest_run_id"] = run_id
    index["updated_at"] = _now()
    _atomic_json(index_path, index)


def _allocate_studio_run(output_directory):
    root = output_directory / "studio_runs" if output_directory is not None else STUDIO_RUNS_ROOT
    runs_directory = root / "runs"
    runs_directory.mkdir(parents=True, exist_ok=True)
    for suffix in range(100):
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if suffix:
            run_id = f"{run_id}_{suffix:02d}"
        directory = runs_directory / run_id
        try:
            directory.mkdir(exist_ok=False)
            break
        except FileExistsError:
            continue
    else:
        raise RuntimeError("Could not allocate a studio run directory")
    _register_studio_run(
        run_id,
        directory,
        status="running",
        completed_at=None,
        strategy="Quick backtest",
    )
    return run_id, directory


def _run_quick(options: dict, output_directory=None):
    settings, _, score_function, score_description, score_name = _build_settings(options)
    selected = _selected_strategies(options)
    exits = tuple(dict.fromkeys(config.EXIT_STRATEGIES))
    classes = tuple(dict.fromkeys((*selected, *exits)))
    settings.ALL_STRATEGIES = classes
    settings.FACTOR_STRATEGIES = selected
    settings.EXIT_STRATEGIES = exits
    settings.BASIC_BACKTEST_STRATEGIES = selected

    configuration = execute._default_configuration(classes)
    _merge_configuration(configuration, options.get("strategy_parameters"))

    run_id, directory = _allocate_studio_run(output_directory)
    jobs.update_job(os.environ.get("STUDIO_JOB_ID", ""), run_id=run_id)
    strategy_label = "+".join(cls.__name__ for cls in classes)
    print(f"[QUICK] Run {run_id} | {strategy_label}", flush=True)
    print(
        f"[QUICK] {len(settings.STOCK_DICTIONARY)} products | "
        f"score: {score_description}",
        flush=True,
    )
    try:
        _checkpoint("Loading market data")
        stock_templates, index_templates = execute._prepare_data_templates(settings)
        _checkpoint("Simulating historical sessions")
        print("[QUICK] Price data and indicators ready; running one backtest.", flush=True)
        record, engine = execute._run_candidate(
            classes,
            configuration,
            phase="studio_quick",
            stock_templates=stock_templates,
            index_templates=index_templates,
            run_number=1,
            run_settings=settings,
        )
        if engine is None:
            raise RuntimeError(record.get("error") or "The backtest returned no engine")

        _checkpoint("Calculating performance")
        metrics = analyze.evaluate_engine(
            engine,
            score_function=score_function,
            benchmark_weights=getattr(settings, "BENCHMARK_INDEX_WEIGHTS", None),
            fallback_min_drawdown=float(getattr(settings, "SCORE_MIN_DRAWDOWN", 0.01)),
            include_all=True,
        )
        record.update(metrics)
        _checkpoint("Writing results")
        engine.portfolio.equity_curve.to_csv(directory / "equity_curve.csv")
        engine.portfolio.operations.to_csv(directory / "operations.csv", index=False)

        result = {
            "run_id": run_id,
            "created_at": _now(),
            "strategy": strategy_label,
            "score_preset": score_name,
            "score_description": score_description,
            "metrics": metrics,
            "configuration": {
                cls.__name__: configuration[cls] for cls in classes
            },
            "run_config": execute._run_config_snapshot(settings),
        }
        _atomic_json(directory / "result.json", result)
        _atomic_json(
            directory / "run_config.json",
            result["run_config"],
        )
        _register_studio_run(
            run_id,
            directory,
            status="completed",
            completed_at=_now(),
            strategy=strategy_label,
            score=metrics.get("score"),
            total_return=metrics.get("total_return"),
            max_drawdown=metrics.get("max_drawdown"),
        )
        print(
            f"[DONE] score={float(metrics['score']):.3f} | "
            f"return={float(metrics['total_return']):.2%} | "
            f"max DD={float(metrics['max_drawdown']):.2%}",
            flush=True,
        )
        return run_id
    except Exception as error:
        _register_studio_run(
            run_id,
            directory,
            status="cancelled" if isinstance(error, JobCancelled) else "failed",
            completed_at=_now(),
            strategy=strategy_label,
            error=f"{type(error).__name__}: {error}",
        )
        raise


def _run_replay(options: dict, output_directory=None):
    source_id = str(options.get("source_run") or "")
    source_run, source_directory = catalog.resolve_run("search", source_id)
    if not (source_directory / "leaderboard.csv").exists():
        raise ValueError("The selected search has no leaderboard.csv")
    top_n = _as_int(options.get("top_n"), "top_n", 10, 1, 100)
    settings, _, _, _, score_name = _build_settings(options)
    configurations = replay.load_top_configurations(
        source_directory,
        top_n=top_n,
        unique_configurations=_as_bool(options.get("unique"), True),
    )
    print(
        f"[REPLAY] Source {source_id} | {len(configurations)} saved configurations",
        flush=True,
    )
    progress = ReplayProgress()
    result = replay.replay_top_configurations(
        configurations,
        run_settings=settings,
        progress=progress,
    )
    result.source_run_dir = source_directory
    _checkpoint("Writing results")
    custom = _custom_module(
        options, _selected_products(options), settings.SCORE_FUNCTION, settings.SCORE_DESCRIPTION,
    )
    if output_directory is not None:
        custom.REPLAYS_SUBDIR = str(output_directory / "custom_replays")
    replay_id, directory = replay.save_replay_results(
        result,
        source_run_dir=source_directory,
        custom_module=custom,
    )
    jobs.update_job(os.environ.get("STUDIO_JOB_ID", ""), run_id=replay_id)
    print(f"[DONE] Replay {replay_id}: {directory}", flush=True)
    return replay_id


def _run_search(options: dict, output_directory=None):
    if options.get("confirmed") is not True:
        raise ValueError("Full searches require explicit confirmation")
    settings, _, _, score_description, _ = _build_settings(options)
    if output_directory is not None:
        settings.RESULTS_ROOT = output_directory
    selected = _selected_strategies(options)
    exits = tuple(dict.fromkeys(config.EXIT_STRATEGIES))
    settings.FACTOR_STRATEGIES = selected
    settings.EXIT_STRATEGIES = exits
    settings.ALL_STRATEGIES = tuple(dict.fromkeys((*selected, *exits)))
    settings.BASIC_BACKTEST_STRATEGIES = selected
    settings.RANDOM_CONFIGURATIONS_PER_SUBSET = _as_int(
        options.get("random_configurations"),
        "random_configurations",
        config.RANDOM_CONFIGURATIONS_PER_SUBSET,
        0,
        50,
    )
    settings.TOP_SUBSET_COUNT = _as_int(
        options.get("top_subsets"),
        "top_subsets",
        config.TOP_SUBSET_COUNT,
        1,
        10,
    )
    settings.RANDOM_SEED = _as_int(
        options.get("random_seed"),
        "random_seed",
        config.RANDOM_SEED,
        0,
        2**63 - 1,
    )
    settings.SAVED_EQUITY_COUNT = _as_int(
        options.get("saved_equities"),
        "saved_equities",
        config.SAVED_EQUITY_COUNT,
        0,
        100,
    )
    settings.STAGE1_ACTIVATED = _as_bool(options.get("stage1_activated"), config.STAGE1_ACTIVATED)
    settings.STAGE1_USE_DEFAULT_CONFIGURATIONS = _as_bool(
        options.get("stage1_defaults"),
        getattr(config, "STAGE1_USE_DEFAULT_CONFIGURATIONS", False),
    )
    print(
        f"[SEARCH] {len(selected)} entry strategies | score: {score_description}",
        flush=True,
    )
    result = execute.run_strategy_search(
        run_settings=settings,
        progress=SearchProgress(),
        progress_callback=lambda record: _checkpoint(),
    )
    jobs.update_job(os.environ.get("STUDIO_JOB_ID", ""), run_id=result.run_id)
    return result.run_id


def _run_refresh(options: dict, output_directory=None):
    options = jobs.refresh_options(options)
    provider = options["data_provider"]
    products, benchmarks = options["products"], options["benchmarks"]
    keys = products + benchmarks
    scope = f"{len(products)} stocks · {len(benchmarks)} benchmarks"
    database = stock_data.cache_path(config.DATABASE_PATH, provider)
    print(f"[Market data] Full history · {scope} · {database}", flush=True)
    pro = stock_data.tushare_pro() if provider == "tushare" else None
    retry_available = True
    staged = []
    stocks = instruments.symbols(include_inactive=options.get("activate", False))
    for number, key in enumerate(keys, 1):
        is_index = key in benchmarks
        symbols = config.INDEX_DICTIONARY if is_index else stocks
        stock = stock_data.Stock(symbols[key], key, provider=provider, is_index=is_index,
                                 database_activation=False)
        stock.checkpoint = _checkpoint
        stage = f"{number}/{len(keys)} · {key} · {stock.symbol}"
        _checkpoint(f"Downloading {stage}")
        try:
            prices = stock.fetch_full_history(pro=pro)
        except stock_data.YahooRateLimited:
            if not retry_available:
                raise
            retry_available = False
            delay = stock_data.YAHOO_RETRY_SECONDS
            print(f"[Market data] Yahoo rate-limited {stock.symbol}. Retrying once in {delay}s.", flush=True)
            stock_data._wait_for_yahoo_retry(_checkpoint)
            prices = stock.fetch_full_history(pro=pro)
        staged.append((stock, prices))
        print(f"[Market data] {stage} · {len(prices)} bars · "
              f"{prices.index.min().date()} to {prices.index.max().date()}", flush=True)

    # No price writes or SQLite locks during downloads. A late failure or
    # cancellation rolls back the entire selection, including new tables.
    _checkpoint("Saving verified history")
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, timeout=15)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        for stock, prices in staged:
            _checkpoint()
            retained = stock.replace_history(connection, prices)
            if retained:
                print(f"[Market data] {stock.symbol} · retaining {retained} cached rows "
                      "without valid replacements.", flush=True)
        _checkpoint()
    if options.get("activate"):
        instruments.activate(products)
    total = sum(len(prices) for _, prices in staged)
    print(f"[Market data] Saved {total} daily bars · {scope} · {database}", flush=True)


def run_request(request: dict):
    job_id = str(request["job_id"])
    kind = str(request["kind"])
    options = request.get("options") or {}
    output = request.get("output_directory")
    output_directory = Path(output) if output else None
    os.environ["STUDIO_JOB_ID"] = job_id
    jobs.update_job(
        job_id,
        status="running",
        pid=os.getpid(),
        started_at=_now(),
        error=None,
    )
    print(f"[STUDIO] {kind.upper()} job {job_id}", flush=True)
    started = time.perf_counter()
    try:
        _checkpoint("Preparing")
        runner = {"quick": _run_quick, "replay": _run_replay, "search": _run_search,
                  "refresh": _run_refresh}.get(kind)
        if runner is None:
            raise ValueError(f"Unknown job kind: {kind}")
        refresh = kind == "refresh" or _clean_engine(options).get("refresh", config.ENGINE_SETTINGS["refresh"])
        provider = options.get("data_provider", config.DATA_PROVIDER) if refresh else "cached"
        with market_proxy.connection(provider, log=True):
            run_id = runner(options, output_directory)
        elapsed = time.perf_counter() - started
        if kind != "refresh":  # The final refresh checkpoint precedes the SQLite commit.
            _checkpoint()
        jobs.update_job(
            job_id,
            status="completed",
            run_id=run_id,
            completed_at=_now(),
            elapsed_seconds=round(elapsed, 3),
            error=None,
            stage=None,
        )
        suffix = f": {run_id}" if run_id else ""
        print(f"[STUDIO] Completed in {elapsed:.2f} s{suffix}", flush=True)
        return run_id
    except JobCancelled:
        print("[STUDIO] Stopped at a safe checkpoint.", flush=True)
        jobs.update_job(
            job_id, status="cancelled", completed_at=_now(), stage=None,
            elapsed_seconds=round(time.perf_counter() - started, 3), error=None,
        )
        return None
    except Exception as error:
        elapsed = time.perf_counter() - started
        traceback.print_exc()
        jobs.update_job(
            job_id,
            status="failed",
            completed_at=_now(),
            elapsed_seconds=round(elapsed, 3),
            error=f"{type(error).__name__}: {error}",
        )
        raise


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        raise SystemExit("Usage: python -m studio.worker <request.json>")
    path = Path(arguments[0])
    request = json.loads(path.read_text(encoding="utf-8"))
    run_request(request)


if __name__ == "__main__":
    main()
