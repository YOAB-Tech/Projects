"""Read-only catalog for saved backtests, replays and studio quick runs."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import threading

import numpy as np
import pandas as pd

from quant_trading import config


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_ROOT = Path(config.RESULTS_ROOT)
STUDIO_RUNS_ROOT = RESULTS_ROOT / "studio_runs"
CUSTOM_REPLAYS_ROOT = RESULTS_ROOT / "custom_replays"

_CACHE_LOCK = threading.RLock()
_CSV_CACHE: dict[tuple[str, float, int], pd.DataFrame] = {}
_DOC_CACHE: dict[tuple[str, float], object] = {}


def _read_json_cached(path: Path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    key = (str(path), stat.st_mtime_ns)
    with _CACHE_LOCK:
        if key in _DOC_CACHE:
            return _DOC_CACHE[key]
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    with _CACHE_LOCK:
        _DOC_CACHE[key] = value
    return value


def _read_csv_cached(path: Path) -> pd.DataFrame:
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _CACHE_LOCK:
        cached = _CSV_CACHE.get(key)
        if cached is not None:
            return cached.copy()
    frame = pd.read_csv(path)
    with _CACHE_LOCK:
        if len(_CSV_CACHE) > 64:
            _CSV_CACHE.clear()
        _CSV_CACHE[key] = frame
    return frame.copy()


def _finite(value, default=None):
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def _json_number(value, digits=None):
    number = _finite(value)
    if number is None:
        return None
    if digits is not None:
        number = round(number, digits)
    return number


def _json_safe(value):
    """Convert pandas/numpy values into strict JSON-compatible values."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is pd.NA or value is pd.NaT:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def _source_definition(source: str):
    definitions = {
        "search": {
            "root": RESULTS_ROOT,
            "runs_dir": RESULTS_ROOT / config.RUNS_SUBDIR,
            "index": RESULTS_ROOT / config.RUN_INDEX_FILENAME,
            "kind": "search",
        },
        "replay": {
            "root": CUSTOM_REPLAYS_ROOT,
            "runs_dir": CUSTOM_REPLAYS_ROOT / "runs",
            "index": CUSTOM_REPLAYS_ROOT / "run_index.json",
            "kind": "replay",
        },
        "studio": {
            "root": STUDIO_RUNS_ROOT,
            "runs_dir": STUDIO_RUNS_ROOT / "runs",
            "index": STUDIO_RUNS_ROOT / "run_index.json",
            "kind": "quick",
        },
        "legacy": {
            "root": RESULTS_ROOT,
            "runs_dir": RESULTS_ROOT,
            "index": None,
            "kind": "legacy",
        },
    }
    if source not in definitions:
        raise KeyError(f"Unknown run source: {source}")
    return definitions[source]


def _normalize_timestamp(value):
    if value is None:
        return None
    text = str(value)
    return text.replace("T", " ")[:19]


def list_runs():
    runs = []
    seen = set()

    # Registered search runs.
    search_index = _read_json_cached(RESULTS_ROOT / config.RUN_INDEX_FILENAME)
    if isinstance(search_index, dict):
        for item in search_index.get("runs", []):
            directory = Path(str(item.get("directory", "")))
            if not str(directory):
                continue
            run_id = str(item.get("run_id") or directory.name)
            status = str(item.get("status", "unknown"))
            if status == "running" and not directory.exists():
                status = "interrupted"
            run = {
                "id": run_id,
                "source": "search",
                "kind": "search",
                "status": status,
                "directory": str(directory),
                "created_at": _normalize_timestamp(item.get("created_at")),
                "completed_at": _normalize_timestamp(item.get("completed_at")),
                "best_run": item.get("best_run"),
                "best_strategy": item.get("best_strategy"),
                "best_score": _json_number(item.get("best_score"), 6),
                "best_total_return": _json_number(item.get("best_total_return"), 6),
                "best_max_drawdown": _json_number(item.get("best_max_drawdown"), 6),
                "total_candidates": item.get("total_candidates"),
                "has_subset_ranking": (directory / "subset_ranking.csv").exists(),
                "has_leaderboard": (directory / "leaderboard.csv").exists(),
                "resumable": (
                    status == "running"
                    and (directory / "subset_ranking.csv").exists()
                    and not (directory / "leaderboard.csv").exists()
                ),
            }
            best_path = directory / "best_strategy.json"
            best = _read_json_cached(best_path)
            if isinstance(best, dict):
                record = best.get("record", {})
                run["best_score"] = _json_number(record.get("score"), 6)
                run["best_total_return"] = _json_number(record.get("total_return"), 6)
                run["best_max_drawdown"] = _json_number(record.get("max_drawdown"), 6)
                run["best_run"] = record.get("run", run.get("best_run"))
                run["best_strategy"] = record.get("strategy", run.get("best_strategy"))
            runs.append(run)
            seen.add((run["source"], run["id"]))

    # Registered custom replays.
    replay_index = _read_json_cached(CUSTOM_REPLAYS_ROOT / "run_index.json")
    if isinstance(replay_index, dict):
        for item in replay_index.get("runs", []):
            directory = Path(str(item.get("directory", "")))
            run_id = str(item.get("run_id") or directory.name)
            best_score = _json_number(item.get("best_custom_score"), 6)
            runs.append(
                {
                    "id": run_id,
                    "source": "replay",
                    "kind": "replay",
                    "status": item.get("status", "completed"),
                    "directory": str(directory),
                    "created_at": _normalize_timestamp(item.get("created_at")),
                    "completed_at": _normalize_timestamp(item.get("created_at")),
                    "best_run": item.get("best_source_run"),
                    "best_strategy": "Top-N saved configurations",
                    "best_score": best_score,
                    "best_total_return": None,
                    "best_max_drawdown": None,
                    "total_candidates": item.get("replayed_count"),
                    "has_subset_ranking": False,
                    "has_leaderboard": (directory / "replayed_leaderboard.csv").exists(),
                    "resumable": False,
                }
            )
            seen.add(("replay", run_id))

    # Registered Quick Backtest runs created by the Studio.
    studio_index = _read_json_cached(STUDIO_RUNS_ROOT / "run_index.json")
    if isinstance(studio_index, dict):
        for item in studio_index.get("runs", []):
            directory = Path(str(item.get("directory", "")))
            run_id = str(item.get("run_id") or directory.name)
            runs.append(
                {
                    "id": run_id,
                    "source": "studio",
                    "kind": "quick",
                    "status": item.get("status", "completed"),
                    "directory": str(directory),
                    "created_at": _normalize_timestamp(item.get("created_at")),
                    "completed_at": _normalize_timestamp(item.get("completed_at")),
                    "best_run": 1,
                    "best_strategy": item.get("strategy", "Quick backtest"),
                    "best_score": _json_number(item.get("score"), 6),
                    "best_total_return": _json_number(item.get("total_return"), 6),
                    "best_max_drawdown": _json_number(item.get("max_drawdown"), 6),
                    "total_candidates": 1,
                    "has_subset_ranking": False,
                    "has_leaderboard": (directory / "result.json").exists(),
                    "resumable": False,
                }
            )
            seen.add(("studio", run_id))

    # Legacy result files directly in backtest_results/.
    legacy_best = _read_json_cached(RESULTS_ROOT / "best_strategy.json")
    if isinstance(legacy_best, dict) and ("legacy", "legacy-root") not in seen:
        record = legacy_best.get("record", {})
        runs.append(
            {
                "id": "legacy-root",
                "source": "legacy",
                "kind": "legacy",
                "status": "completed",
                "directory": str(RESULTS_ROOT),
                "created_at": "legacy result",
                "completed_at": None,
                "best_run": record.get("run"),
                "best_strategy": record.get("strategy", "legacy best"),
                "best_score": _json_number(record.get("score"), 6),
                "best_total_return": _json_number(record.get("total_return"), 6),
                "best_max_drawdown": _json_number(record.get("max_drawdown"), 6),
                "total_candidates": (
                    len(_read_csv_cached(RESULTS_ROOT / "leaderboard.csv"))
                    if (RESULTS_ROOT / "leaderboard.csv").exists()
                    else None
                ),
                "has_subset_ranking": False,
                "has_leaderboard": (RESULTS_ROOT / "leaderboard.csv").exists(),
                "resumable": False,
            }
        )

    source_order = {"search": 0, "replay": 1, "studio": 2, "legacy": 3}
    status_order = {"running": 0, "completed": 1, "failed": 2}
    runs.sort(
        key=lambda r: (
            -int("".join(ch for ch in str(r["created_at"] or "")[:19] if ch.isdigit()) or 0),
            status_order.get(r["status"], 9),
            source_order.get(r["source"], 9),
        )
    )
    return _json_safe(runs)


def resolve_run(source: str, run_id: str):
    for run in list_runs():
        if run["source"] == source and run["id"] == run_id:
            directory = Path(run["directory"]).resolve()
            if not directory.exists():
                raise FileNotFoundError(f"Run directory missing: {directory}")
            return run, directory
    raise KeyError(f"Run not found: {source}/{run_id}")


def _equity_payload(frame: pd.DataFrame):
    if frame is None or frame.empty:
        return {"dates": [], "points": []}
    frame = frame.copy()
    first_col = frame.columns[0]
    if not isinstance(frame.index, pd.DatetimeIndex):
        try:
            frame.index = pd.to_datetime(frame.index)
        except Exception:
            pass
    points = []
    for timestamp, row in frame.iterrows():
        def val(name):
            return _json_number(row.get(name, 0.0), 4)
        points.append(
            {
                "date": pd.Timestamp(timestamp).strftime("%Y-%m-%d"),
                "cash": val("cash"),
                "position_value": val("position_value"),
                "portfolio_value": val("portfolio_value"),
                "profit": val("profit"),
                "returnrate": _json_number(row.get("returnrate", 0.0), 8),
            }
        )
    return {"dates": [p["date"] for p in points], "points": points}


def _operations_payload(frame: pd.DataFrame):
    if frame is None or frame.empty:
        return []
    records = []
    for _, row in frame.iterrows():
        date = row.get("date", "")
        try:
            date = pd.Timestamp(date).strftime("%Y-%m-%d")
        except Exception:
            date = str(date)
        records.append(
            {
                "name": str(row.get("name", "")),
                "date": date,
                "price": _json_number(row.get("price"), 4),
                "volume": int(_finite(row.get("volume"), 0)),
                "buy": bool(row.get("buy", False)),
                "totalprice": _json_number(row.get("totalprice"), 2),
                "strategy_id": _json_safe(row.get("strategy_id")) if "strategy_id" in row else None,
                "strategy_name": _json_safe(row.get("strategy_name")) if "strategy_name" in row else None,
                "strategy_version": _json_safe(row.get("strategy_version")) if "strategy_version" in row else None,
                "signal_id": _json_safe(row.get("signal_id")) if "signal_id" in row else None,
                "order_id": _json_safe(row.get("order_id")) if "order_id" in row else None,
                "execution_id": _json_safe(row.get("execution_id")) if "execution_id" in row else None,
                "order_phase": _json_safe(row.get("order_phase")) if "order_phase" in row else None,
                "reason": _json_safe(row.get("reason")) if "reason" in row else None,
            }
        )
    return records


def _leaderboard_payload(frame: pd.DataFrame, limit=100):
    if frame is None or frame.empty:
        return {"columns": [], "rows": [], "total": 0}
    columns = list(frame.columns)
    rows = []
    for _, row in frame.head(limit).iterrows():
        item = {}
        for col in columns:
            value = row[col]
            if col == "configuration_json":
                continue
            if isinstance(value, (np.integer,)):
                item[col] = int(value)
            elif isinstance(value, (np.floating, float)):
                item[col] = _json_number(value, 8)
            else:
                item[col] = _json_safe(value)
        rows.append(item)
    return {"columns": columns, "rows": rows, "total": int(len(frame))}


def _quick_detail(run, directory):
    result = _read_json_cached(directory / "result.json") or {}
    metrics = result.get("metrics", {})
    best_payload = {
        "selection_metric": result.get("score_description"),
        "record": {
            **metrics,
            "strategy": result.get("strategy", ""),
            "run": 1,
        },
        "configuration": result.get("configuration", {}),
    }
    return {
        "run": run,
        "best_strategy": best_payload,
        "metrics": metrics,
        "run_config": result.get("run_config", {}),
        "leaderboard": {"columns": [], "rows": [], "total": 1},
        "files": sorted(p.name for p in directory.iterdir() if p.is_file()),
        "is_quick": True,
    }


def run_detail(source: str, run_id: str):
    run, directory = resolve_run(source, run_id)
    base = {
        "run": run,
        "directory": str(directory),
        "files": sorted(
            str(path.relative_to(directory))
            for path in directory.rglob("*")
            if path.is_file() and len(path.relative_to(directory).parts) <= 2
        ),
    }
    if source == "studio":
        return {**base, **_quick_detail(run, directory)}
    if source == "legacy":
        best = _read_json_cached(directory / "best_strategy.json")
        lb_path = directory / "leaderboard.csv"
        leaderboard_df = _read_csv_cached(lb_path) if lb_path.exists() else pd.DataFrame()
        return {
            **base,
            "run": run,
            "best_strategy": best,
            "metrics": (best or {}).get("record", {}),
            "run_config": {
                "note": "Legacy result: run_config.json was not saved by the old search.",
                "current_config": {
                    "engine_settings": config.ENGINE_SETTINGS,
                    "strategy_ranges": {
                        cls.__name__: config.SEARCH_RANGES.get(cls, {})
                        for cls in config.ALL_STRATEGIES
                    },
                },
            },
            "leaderboard": _leaderboard_payload(leaderboard_df, 100),
        }
    if source == "replay":
        lb_path = directory / "replayed_leaderboard.csv"
        leaderboard_df = _read_csv_cached(lb_path) if lb_path.exists() else pd.DataFrame()
        replay_config = _read_json_cached(directory / "replay_config.json") or {}
        best_payload = None
        metrics = {}
        if not leaderboard_df.empty:
            top = leaderboard_df.sort_values(["score", "final_profit"], ascending=False).iloc[0]
            metrics = {k: top[k] for k in leaderboard_df.columns if k != "configuration_json"}
            best_payload = {
                "selection_metric": replay_config.get("settings", {}).get("score_description"),
                "record": metrics,
                "configuration": json.loads(top["configuration_json"])
                if isinstance(top.get("configuration_json"), str)
                else {},
            }
        return _json_safe({
            **base,
            "best_strategy": best_payload,
            "metrics": metrics,
            "run_config": replay_config,
            "leaderboard": _leaderboard_payload(leaderboard_df, 100),
        })

    run_config = _read_json_cached(directory / "run_config.json") or {}
    best_strategy = _read_json_cached(directory / "best_strategy.json")
    leaderboard_df = (
        _read_csv_cached(directory / "leaderboard.csv")
        if (directory / "leaderboard.csv").exists()
        else pd.DataFrame()
    )
    metrics = (best_strategy or {}).get("record", {}) if isinstance(best_strategy, dict) else {}
    if not metrics and not leaderboard_df.empty:
        top = leaderboard_df.sort_values(["score", "final_profit"], ascending=False).iloc[0]
        metrics = {k: _json_number(top[k], 8) for k in leaderboard_df.columns if k not in {"configuration_json"}}
    return _json_safe({
        **base,
        "best_strategy": best_strategy,
        "metrics": metrics,
        "run_config": run_config,
        "leaderboard": _leaderboard_payload(leaderboard_df, 150),
        "subset_ranking": (
            _leaderboard_payload(_read_csv_cached(directory / "subset_ranking.csv"), 100)
            if (directory / "subset_ranking.csv").exists()
            else {"columns": [], "rows": [], "total": 0}
        ),
        "exhaustive_summary": (
            _leaderboard_payload(_read_csv_cached(directory / "exhaustive_summary.csv"), 100)
            if (directory / "exhaustive_summary.csv").exists()
            else {"columns": [], "rows": [], "total": 0}
        ),
    })


def run_equity(source: str, run_id: str, candidate_run=None):
    run, directory = resolve_run(source, run_id)
    if source == "studio":
        path = directory / "equity_curve.csv"
    elif candidate_run is not None:
        path = directory / "equity_curves" / f"run_{int(candidate_run):05d}.csv"
        if not path.exists():
            raise FileNotFoundError(f"No saved equity curve for candidate run {candidate_run}")
    elif source == "replay":
        curves = sorted((directory / "equity_curves").glob("*.csv"))
        if not curves:
            raise FileNotFoundError("No saved replay equity curves")
        matches = sorted(
            (directory / "equity_curves").glob(
                f"rank_{int(candidate_run):02d}_source_run_*.csv"
            )
        )
        path = matches[0] if matches else curves[0]
    else:
        path = directory / "best_equity_curve.csv"
    if not path.exists():
        raise FileNotFoundError("Equity curve not yet written")
    frame = pd.read_csv(path, index_col=0, parse_dates=True)
    payload = _equity_payload(frame)
    payload["file"] = str(path.relative_to(directory))
    return payload


def run_operations(source: str, run_id: str, candidate_run=None):
    run, directory = resolve_run(source, run_id)
    if source == "studio":
        path = directory / "operations.csv"
    elif source == "replay":
        rank = 1 if candidate_run is None else int(candidate_run)
        matches = sorted(
            (directory / "operations").glob(
                f"rank_{rank:02d}_source_run_*.csv"
            )
        )
        if not matches:
            return []
        path = matches[0]
    else:
        path = directory / "best_operations.csv"
    if not path.exists():
        return []
    return _json_safe(_operations_payload(pd.read_csv(path)))


def products_catalog():
    names = {}
    products_md = PROJECT_ROOT / "docs" / "products.md"
    if products_md.exists():
        text = products_md.read_text(encoding="utf-8")
        for match in re.finditer(
            r"^\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([0-9]{6})(?:\.S[HSZ])?\s*\|\s*([^|]+?)\s*\|",
            text,
            re.MULTILINE,
        ):
            names[match.group(1)] = {
                "name": match.group(2).strip(),
                "ticker": match.group(3),
                "theme": match.group(4).strip(),
            }
    items = []
    for key, symbol in config.STOCK_DICTIONARY.items():
        info = names.get(key, {})
        items.append(
            {
                "key": key,
                "symbol": symbol,
                "name": info.get("name", key),
                "ticker": info.get("ticker", symbol.split(".")[0]),
                "theme": info.get("theme", "Watchlist" if key in list(config.STOCK_DICTIONARY)[:12] else "Other"),
            }
        )
    return items


def strategy_catalog():
    items = []
    exit_set = set(config.EXIT_STRATEGIES)
    strategy_source = PROJECT_ROOT / "quant_trading" / "strategies.py"
    try:
        source_modified = pd.Timestamp(
            strategy_source.stat().st_mtime,
            unit="s",
            tz="UTC",
        ).isoformat()
    except OSError:
        source_modified = None
    for cls in config.ALL_STRATEGIES:
        items.append(
            {
                "strategy_id": cls.__name__,
                "version": str(getattr(cls, "version", "1")),
                "class_name": cls.__name__,
                "name": getattr(cls, "name", cls.__name__),
                "phase": getattr(cls, "phase", "entry"),
                "juncture": getattr(cls, "juncture", "open"),
                "priority": getattr(cls, "priority", 0),
                "mandatory_exit": cls in exit_set,
                "sizer_defaults": getattr(cls, "sizerparameter", {}),
                "function_defaults": getattr(cls, "functionparameter", {}),
                "ranges": config.SEARCH_RANGES.get(cls, {}),
                "doc": (cls.__doc__ or "").strip(),
                "source": "quant_trading/strategies.py",
                "source_modified": source_modified,
                "supported_markets": ["Configured A-share universe"],
                "supported_timeframes": ["1d"],
                "required_indicators": [],
            }
        )
    return items


def defaults_catalog():
    return _json_safe({
        "engine": config.ENGINE_SETTINGS,
        "timespan": config.BACKTEST_TIMESPAN,
        "random_configurations_per_subset": config.RANDOM_CONFIGURATIONS_PER_SUBSET,
        "stage1_use_default_configurations": bool(
            getattr(config, "STAGE1_USE_DEFAULT_CONFIGURATIONS", False)
        ),
        "random_seed": config.RANDOM_SEED,
        "top_subset_count": config.TOP_SUBSET_COUNT,
        "saved_equity_count": config.SAVED_EQUITY_COUNT,
        "score_description": getattr(config, "SCORE_DESCRIPTION", ""),
        "strategy_ranges": {
            cls.__name__: config.SEARCH_RANGES.get(cls, {})
            for cls in config.ALL_STRATEGIES
        },
        "factor_strategies": [cls.__name__ for cls in config.FACTOR_STRATEGIES],
        "exit_strategies": [cls.__name__ for cls in config.EXIT_STRATEGIES],
        "basic_strategies": [cls.__name__ for cls in config.BASIC_BACKTEST_STRATEGIES],
        "application": {
            "project_root": str(config.PROJECT_ROOT),
            "database_path": str(config.DATABASE_PATH),
            "results_root": str(config.RESULTS_ROOT),
            "package": "quant_trading",
            "interface": "studio",
            "entry_points": {
                "basic": "python -m quant_trading basic",
                "search": "python -m quant_trading search",
                "replay": "python -m quant_trading replay",
                "resume": "python -m quant_trading resume",
                "studio": "python -m quant_trading studio",
            },
            "connection": {
                "adapter": "local loopback HTTP",
                "engine_import": "available",
            },
        },
    })

