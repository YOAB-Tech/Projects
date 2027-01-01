"""Load saved top configurations and replay them on a customized setup.

This module contains no console printing or plotting. Progress and reports are
handled by ``plots.py``; the interactive entry point is ``test.py`` and its
user-editable settings are in ``custom_replay.py``.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd

from . import analyze, snapshots
from . import config
from . import execute
from fool.core.Stock import cache_path
from .strategies import (
    canonical_strategy_subset_label,
    normalize_strategy_configuration,
)


@dataclass
class TopConfiguration:
    source_rank: int
    source_run: int
    source_phase: str
    strategy_label: str
    source_score: float
    source_total_return: float
    source_max_drawdown: float
    source_final_profit: float
    configuration: dict


@dataclass
class ReplayResult:
    leaderboard: pd.DataFrame
    records: list[dict]
    curves: dict[str, pd.DataFrame]
    operations: dict[str, pd.DataFrame]
    source_run_dir: Path
    run_settings: SimpleNamespace
    configurations: list[TopConfiguration]
    templates: tuple | None = None
    corporate_actions: dict = field(default_factory=dict)


def _as_float(value, default=float("nan")):
    try:
        number = float(value)
        return number
    except (TypeError, ValueError):
        return default


def _atomic_json(path: Path, payload) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{datetime.now().timestamp():.6f}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    temporary.replace(path)


# ---------------------------------------------------------------------------
# Saved-run discovery and top-N configuration loading
# ---------------------------------------------------------------------------
def resolve_run_directory(
    run_id=None,
    results_root=None,
) -> Path:
    """Resolve an explicit run id/path or the latest completed registry run."""
    results_root = Path(results_root or config.RESULTS_ROOT)
    if run_id is not None:
        candidate = Path(str(run_id))
        if candidate.is_dir():
            if (candidate / "leaderboard.csv").exists():
                return candidate.resolve()
            raise FileNotFoundError(
                f"Directory has no leaderboard.csv: {candidate}"
            )

    if run_id in (None, "", "latest"):
        index_path = results_root / config.RUN_INDEX_FILENAME
        if not index_path.exists():
            raise FileNotFoundError(f"Run index not found: {index_path}")
        registry = json.loads(index_path.read_text(encoding="utf-8"))
        completed = [
            item
            for item in registry.get("runs", [])
            if item.get("status") == "completed"
            and (Path(item["directory"]) / "leaderboard.csv").is_file()
        ]
        if not completed:
            raise RuntimeError("No completed search run is registered")
        directory = Path(completed[-1]["directory"])
    else:
        directory = results_root / config.RUNS_SUBDIR / str(run_id)

    if not (directory / "leaderboard.csv").exists():
        available = []
        index_path = results_root / config.RUN_INDEX_FILENAME
        if index_path.exists():
            registry = json.loads(index_path.read_text(encoding="utf-8"))
            available = [
                item.get("run_id", "")
                for item in registry.get("runs", [])
                if item.get("status") == "completed"
            ]
        raise FileNotFoundError(
            f"Completed run not found: {directory}. "
            f"Available completed run ids: {available}"
        )
    return directory.resolve()


def load_leaderboard(run_dir) -> pd.DataFrame:
    run_dir = Path(run_dir)
    frame = pd.read_csv(run_dir / "leaderboard.csv")
    required = {"run", "strategy", "configuration_json", "score", "final_profit"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"leaderboard.csv is missing required columns: {sorted(missing)}"
        )
    return frame


def load_top_configurations(
    run_dir,
    top_n=10,
    unique_configurations=True,
) -> list[TopConfiguration]:
    """Load the highest-scoring saved configurations from a completed run."""
    frame = load_leaderboard(run_dir)
    frame = frame.copy()
    frame["_score"] = pd.to_numeric(frame["score"], errors="coerce")
    frame["_profit"] = pd.to_numeric(frame["final_profit"], errors="coerce")
    errors = (
        frame["error"].astype("string").fillna("").astype(str)
        if "error" in frame.columns
        else pd.Series("", index=frame.index)
    )
    frame = frame[
        np.isfinite(frame["_score"]) & np.isfinite(frame["_profit"]) & (errors == "")
    ]
    frame = frame.sort_values(
        ["_score", "_profit"], ascending=[False, False], kind="stable"
    )

    selected: list[TopConfiguration] = []
    seen = set()
    for _, row in frame.iterrows():
        try:
            configuration = normalize_strategy_configuration(
                json.loads(row["configuration_json"])
            )
        except (TypeError, json.JSONDecodeError):
            continue
        if not isinstance(configuration, dict) or not configuration:
            continue
        identity = json.dumps(configuration, sort_keys=True, default=str)
        if unique_configurations and identity in seen:
            continue
        seen.add(identity)
        selected.append(
            TopConfiguration(
                source_rank=len(selected) + 1,
                source_run=int(row["run"]),
                source_phase=str(row.get("phase", "")),
                strategy_label=canonical_strategy_subset_label(
                    str(row["strategy"])
                ),
                source_score=float(row["_score"]),
                source_total_return=_as_float(row.get("total_return", np.nan)),
                source_max_drawdown=_as_float(row.get("max_drawdown", np.nan)),
                source_final_profit=float(row["_profit"]),
                configuration=configuration,
            )
        )
        if len(selected) >= int(top_n):
            break
    if not selected:
        raise RuntimeError("No valid saved configurations were found")
    return selected


# ---------------------------------------------------------------------------
# Custom engine / product settings
# ---------------------------------------------------------------------------
def _selected_mapping(source_mapping, keys, name):
    source_mapping = dict(source_mapping)
    if keys is None:
        return source_mapping
    if isinstance(keys, str):
        keys = [item.strip() for item in keys.split(",") if item.strip()]
    keys = list(keys)
    unknown = [key for key in keys if key not in source_mapping]
    if unknown:
        raise KeyError(
            f"Unknown {name} keys: {unknown}. Available: {list(source_mapping)}"
        )
    selected = {key: source_mapping[key] for key in keys}
    if not selected:
        raise ValueError(f"At least one {name} entry must be selected")
    return selected


def _validate_database_tables(products, indexes, database_path):
    if not database_path.is_file():
        raise ValueError(f"No price cache at {database_path}. Enable Refresh market data to download it.")
    connection = sqlite3.connect(str(database_path))
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    finally:
        connection.close()
    missing = [key for key in [*products, *indexes] if key not in tables]
    if missing:
        raise ValueError(
            f"Missing cached product or index tables in {database_path.name}: {missing}. "
            "Enable Refresh market data to download them."
        )


def build_replay_settings(
    custom_module=None,
    product_keys=None,
    engine_overrides=None,
) -> SimpleNamespace:
    """Create a settings namespace from config.py + custom_replay.py overrides."""
    custom = custom_module
    if custom is None:
        from . import custom_replay as custom

    product_source = getattr(custom, "CUSTOM_PRODUCTS", None)
    if product_source is None:
        product_source = config.STOCK_DICTIONARY
    selected_keys = (
        product_keys
        if product_keys is not None
        else getattr(custom, "PRODUCT_KEYS", None)
    )
    products = _selected_mapping(product_source, selected_keys, "products")

    index_source = getattr(custom, "CUSTOM_INDEXES", None)
    if index_source is None:
        index_source = config.INDEX_DICTIONARY
    index_keys = getattr(custom, "INDEX_KEYS", None)
    indexes = (
        _selected_mapping(index_source, index_keys, "indexes")
        if index_source
        else {}
    )

    engine = deepcopy(config.ENGINE_SETTINGS)
    configured_overrides = getattr(custom, "ENGINE_OVERRIDES", {}) or {}
    supplied_overrides = engine_overrides or {}
    engine.update(configured_overrides)
    engine.update(supplied_overrides)
    allowed_engine_keys = set(config.ENGINE_SETTINGS)
    unknown_engine = set(engine).difference(allowed_engine_keys)
    if unknown_engine:
        raise KeyError(
            f"Unknown ENGINE_OVERRIDES keys: {sorted(unknown_engine)}. "
            f"Allowed: {sorted(allowed_engine_keys)}"
        )
    provider = getattr(custom, "DATA_PROVIDER", config.DATA_PROVIDER)
    database = cache_path(config.DATABASE_PATH, provider)
    if not engine.get("refresh"):
        _validate_database_tables(products, indexes, database)

    benchmark_weights = getattr(custom, "BENCHMARK_INDEX_WEIGHTS", None)
    if benchmark_weights is None:
        benchmark_weights = dict(config.BENCHMARK_INDEX_WEIGHTS)
    benchmark_weights = {
        name: weight
        for name, weight in dict(benchmark_weights).items()
        if name in indexes
    }

    score_function = getattr(custom, "SCORE_FUNCTION", None)
    if score_function is None:
        score_function = config.SCORE_FUNCTION
    score_description = getattr(custom, "SCORE_DESCRIPTION", None)
    if not score_description:
        score_description = getattr(config, "SCORE_DESCRIPTION", "")

    values = {
        name: getattr(config, name)
        for name in dir(config)
        if name.isupper()
    }
    values.update(
        {
            "ENGINE_SETTINGS": engine,
            "DATA_PROVIDER": provider,
            "STOCK_DICTIONARY": products,
            "INDEX_DICTIONARY": indexes,
            "BENCHMARK_INDEX_WEIGHTS": benchmark_weights,
            "SCORE_FUNCTION": score_function,
            "SCORE_DESCRIPTION": str(score_description),
            "SCORE_MIN_DRAWDOWN": float(
                getattr(config, "SCORE_MIN_DRAWDOWN", 0.01)
            ),
        }
    )
    return SimpleNamespace(**values)


def settings_snapshot(run_settings, custom_module=None) -> dict:
    from .universe import snapshot

    custom = custom_module
    return {
        **snapshot(run_settings),
        "engine_settings": dict(run_settings.ENGINE_SETTINGS),
        "products": dict(run_settings.STOCK_DICTIONARY),
        "indexes": dict(run_settings.INDEX_DICTIONARY),
        "benchmark_index_weights": dict(
            getattr(run_settings, "BENCHMARK_INDEX_WEIGHTS", {})
        ),
        "score_description": getattr(run_settings, "SCORE_DESCRIPTION", ""),
        "score_function": getattr(
            getattr(run_settings, "SCORE_FUNCTION", None),
            "__name__",
            "custom",
        ),
        "product_count": len(run_settings.STOCK_DICTIONARY),
        "index_count": len(run_settings.INDEX_DICTIONARY),
        "source_run_id": (
            getattr(custom, "SOURCE_RUN_ID", None) if custom is not None else None
        ),
    }


# ---------------------------------------------------------------------------
# Replay execution and result saving
# ---------------------------------------------------------------------------
def replay_top_configurations(
    configurations,
    run_settings=None,
    progress=None,
    prepared_templates=None,
) -> ReplayResult:
    """Replay loaded configurations once with the customized engine/products."""
    if run_settings is None:
        run_settings = build_replay_settings()
    started = time.perf_counter()
    if progress is not None:
        progress.preparing(run_settings)
    stock_templates, index_templates = prepared_templates or execute._prepare_data_templates(run_settings)
    if progress is not None:
        progress.prepared(time.perf_counter() - started)

    class_by_name = {
        strategy_class.__name__: strategy_class
        for strategy_class in run_settings.ALL_STRATEGIES
    }
    records: list[dict] = []
    curves: dict[str, pd.DataFrame] = {}
    operations: dict[str, pd.DataFrame] = {}
    corporate_actions = {}

    for index, item in enumerate(configurations, start=1):
        item.configuration = normalize_strategy_configuration(
            item.configuration
        )
        item.strategy_label = canonical_strategy_subset_label(
            item.strategy_label
        )
        if progress is not None:
            progress.replay_started(index, len(configurations), item)
        unknown = [
            name for name in item.configuration if name not in class_by_name
        ]
        if unknown:
            record = {
                "source_rank": item.source_rank,
                "source_run": item.source_run,
                "source_score": item.source_score,
                "strategy": item.strategy_label,
                "configuration_json": json.dumps(
                    item.configuration, sort_keys=True, default=str
                ),
                "score": -np.inf,
                "final_profit": -np.inf,
                "error": f"Unknown strategy classes in saved config: {unknown}",
                "runtime_seconds": 0.0,
            }
            records.append(record)
            if progress is not None:
                progress.replay_finished(record, index, len(configurations))
            continue

        strategy_classes = tuple(
            strategy_class
            for strategy_class in run_settings.ALL_STRATEGIES
            if strategy_class.__name__ in item.configuration
        )
        configuration = {
            strategy_class: deepcopy(
                item.configuration[strategy_class.__name__]
            )
            for strategy_class in strategy_classes
        }
        record, engine = execute._run_candidate(
            strategy_classes,
            configuration,
            phase=f"custom_replay_rank_{item.source_rank:02d}",
            stock_templates=stock_templates,
            index_templates=index_templates,
            run_number=item.source_run,
            run_settings=run_settings,
        )
        record["source_rank"] = item.source_rank
        record["source_run"] = item.source_run
        record["source_phase"] = item.source_phase
        record["source_score"] = item.source_score
        record["source_total_return"] = item.source_total_return
        record["source_max_drawdown"] = item.source_max_drawdown
        record["source_final_profit"] = item.source_final_profit
        record["strategy_label"] = item.strategy_label
        if engine is not None:
            # Materialize every gauge for this top-N report, including metrics
            # not referenced by the scoring formula.
            record.update(
                analyze.evaluate_engine(
                    engine,
                    score_function=getattr(
                        run_settings, "SCORE_FUNCTION", None
                    ),
                    benchmark_weights=getattr(
                        run_settings, "BENCHMARK_INDEX_WEIGHTS", None
                    ),
                    fallback_min_drawdown=float(
                        getattr(run_settings, "SCORE_MIN_DRAWDOWN", 0.01)
                    ),
                    include_all=True,
                )
            )
            label = f"rank {item.source_rank:02d} | source run {item.source_run}"
            curves[label] = engine.portfolio.equity_curve.copy()
            operations[label] = engine.portfolio.operations.copy()
            if engine.portfolio.dividend_ledger is not None:
                corporate_actions[label] = list(engine.portfolio.dividend_ledger.records)
        records.append(record)
        if progress is not None:
            progress.replay_finished(record, index, len(configurations))

    leaderboard = pd.DataFrame(records)
    if "score" in leaderboard.columns:
        leaderboard = leaderboard.sort_values(
            ["score", "final_profit"],
            ascending=[False, False],
            kind="stable",
        ).reset_index(drop=True)
        leaderboard.insert(0, "custom_rank", np.arange(1, len(leaderboard) + 1))
    return ReplayResult(
        leaderboard=leaderboard,
        records=records,
        curves=curves,
        operations=operations,
        corporate_actions=corporate_actions,
        source_run_dir=Path(""),
        run_settings=run_settings,
        configurations=list(configurations),
        templates=(stock_templates, index_templates),
    )


from . import publication

def save_replay_results(
    result: ReplayResult,
    source_run_dir,
    custom_module=None,
) -> tuple[str, Path]:
    """Save a replay in a fresh directory and update its own run registry."""
    custom = custom_module
    subdir = (
        getattr(custom, "REPLAYS_SUBDIR", "custom_replays")
        if custom is not None
        else "custom_replays"
    )
    root = Path(config.RESULTS_ROOT) / subdir
    runs_dir = root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    for suffix in range(100):
        replay_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        if suffix:
            replay_id = f"{replay_id}_{suffix:02d}"
        directory = runs_dir / replay_id
        try:
            directory.mkdir(exist_ok=False)
            break
        except FileExistsError:
            continue
    else:
        raise RuntimeError("Could not allocate a custom replay directory")

    publication.atomic_csv(result.leaderboard,directory / "replayed_leaderboard.csv",index=False)
    saved_settings = settings_snapshot(result.run_settings, custom)
    if hasattr(result.run_settings, "COST_EXPERIMENT"):
        saved_settings["cost_experiment"] = result.run_settings.COST_EXPERIMENT
    if result.templates is not None:
        snapshots.save(directory, result.run_settings, result.templates, saved_settings)
    configuration_payload = {
        "source_run_dir": str(Path(source_run_dir).resolve()),
        "settings": saved_settings,
        "configurations": [
            {
                "source_rank": item.source_rank,
                "source_run": item.source_run,
                "source_phase": item.source_phase,
                "source_score": item.source_score,
                "source_total_return": item.source_total_return,
                "source_max_drawdown": item.source_max_drawdown,
                "source_final_profit": item.source_final_profit,
                "strategy_label": item.strategy_label,
                "configuration": item.configuration,
            }
            for item in result.configurations
        ],
    }
    _atomic_json(directory / "replay_config.json", configuration_payload)

    equity_dir = directory / "equity_curves"
    operations_dir = directory / "operations"
    equity_dir.mkdir()
    operations_dir.mkdir()
    for label, curve in result.curves.items():
        rank = label.split("|")[0].strip().split()[-1]
        source_run = label.split("source run")[-1].strip()
        stem = f"rank_{int(rank):02d}_source_run_{source_run}"
        publication.atomic_csv(curve,equity_dir / f"{stem}.csv")
        operation_frame = result.operations.get(label)
        if operation_frame is not None:
            publication.atomic_csv(operation_frame,operations_dir / f"{stem}.csv",index=False)
        if label in result.corporate_actions:
            _atomic_json(operations_dir / f"{stem}.corporate_actions.json",result.corporate_actions[label])

    make_plot = (
        bool(getattr(custom, "MAKE_PLOT", True))
        if custom is not None
        else True
    )
    if make_plot and result.curves:
        from . import plots

        plots.plot_result_equity_curves(
            result.curves,
            column="portfolio_value",
            output_path=directory / "replayed_top10_comparison.png",
            title="Customized replay: top saved configurations",
        )

    publication.seal(directory,["replayed_leaderboard.csv","replay_config.json"],checkpoint=getattr(custom,"CHECKPOINT",None))
    registry_path = root / "run_index.json"
    if registry_path.exists():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    else:
        registry = {"schema_version": 1, "latest_run_id": None, "runs": []}
    best = result.leaderboard.iloc[0].to_dict() if len(result.leaderboard) else {}
    entry = {
        "run_id": replay_id,
        "status": "completed",
        "directory": str(directory.resolve()),
        "source_run_dir": str(Path(source_run_dir).resolve()),
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "top_n_requested": len(result.configurations),
        "replayed_count": len(result.leaderboard),
        "best_source_run": int(best.get("source_run", -1)),
        "best_custom_score": _as_float(best.get("score", np.nan)),
        "engine_settings": dict(result.run_settings.ENGINE_SETTINGS),
        "product_count": len(result.run_settings.STOCK_DICTIONARY),
    }
    registry.setdefault("runs", []).append(entry)
    registry["latest_run_id"] = replay_id
    registry["updated_at"] = entry["created_at"]
    _atomic_json(registry_path, registry)
    return replay_id, directory

