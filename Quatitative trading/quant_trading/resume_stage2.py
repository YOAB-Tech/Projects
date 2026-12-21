"""Resume Stage 2 from a saved ``subset_ranking.csv``.

Usage:
    python -m quant_trading resume
    python -m quant_trading resume --run-id 20261220_125432_058106

The saved run_config.json supplies the exact engine/search settings. The top
subsets' Stage-1 trials are deterministically reconstructed, then Stage 2
continues in the existing run directory.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import time
import types

import numpy as np
import pandas as pd

from . import analyze
from . import config
from . import execute
from . import plots
from .strategies import canonical_strategy_name


def _resume_run_directory(run_id=None, results_root=None) -> Path:
    root = Path(results_root or config.RESULTS_ROOT)
    if run_id:
        candidate = Path(str(run_id))
        if not candidate.is_dir():
            candidate = root / config.RUNS_SUBDIR / str(run_id)
        if not candidate.is_dir():
            raise FileNotFoundError(f"Run directory not found: {candidate}")
        return candidate.resolve()

    registry = json.loads(
        (root / config.RUN_INDEX_FILENAME).read_text(encoding="utf-8")
    )
    for item in reversed(registry.get("runs", [])):
        directory = Path(item.get("directory", ""))
        if (
            item.get("status") == "running"
            and (directory / "subset_ranking.csv").exists()
            and not (directory / "leaderboard.csv").exists()
        ):
            return directory.resolve()
    raise RuntimeError(
        "No interrupted run with subset_ranking.csv was found. "
        "Pass --run-id explicitly."
    )


def _settings_from_saved_run(saved: dict):
    """Build a settings namespace matching the interrupted run snapshot."""
    current_description = str(getattr(config, "SCORE_DESCRIPTION", ""))
    saved_metric = str(saved.get("selection_metric", ""))
    if saved_metric and current_description and saved_metric != current_description:
        raise RuntimeError(
            "Current SCORE_DESCRIPTION differs from the saved run's scoring "
            "metric. Restore the scoring formula before resuming so Stage-2 "
            "scores remain comparable."
        )

    available = {cls.__name__: cls for cls in config.ALL_STRATEGIES}
    all_classes = tuple(
        available[canonical_strategy_name(name)]
        for name in saved["all_strategies"]
    )
    factor_classes = tuple(
        available[canonical_strategy_name(name)]
        for name in saved["factor_strategies"]
    )
    exit_classes = tuple(
        available[canonical_strategy_name(name)]
        for name in saved["exit_strategies"]
    )
    ranges = {
        available[canonical_strategy_name(name)]: deepcopy(settings)
        for name, settings in saved["search_ranges"].items()
    }
    values = {
        name: getattr(config, name)
        for name in dir(config)
        if name.isupper()
    }
    values.update(
        {
            "ENGINE_SETTINGS": deepcopy(saved["engine_settings"]),
            "STOCK_DICTIONARY": dict(saved["stocks"]),
            "INDEX_DICTIONARY": dict(saved["indexes"]),
            "BENCHMARK_INDEX_WEIGHTS": dict(
                saved.get("benchmark_index_weights", {})
            ),
            "ALL_STRATEGIES": all_classes,
            "FACTOR_STRATEGIES": factor_classes,
            "EXIT_STRATEGIES": exit_classes,
            "SEARCH_RANGES": ranges,
            "TOP_SUBSET_COUNT": int(saved["top_subset_count"]),
            "RANDOM_CONFIGURATIONS_PER_SUBSET": int(
                saved["random_configurations_per_subset"]
            ),
            "STAGE1_USE_DEFAULT_CONFIGURATIONS": bool(
                saved.get("stage1_use_default_configurations", False)
            ),
            "RANDOM_SEED": int(saved["random_seed"]),
            "SAVED_EQUITY_COUNT": int(saved["saved_equity_count"]),
            "SCORE_FUNCTION": config.SCORE_FUNCTION,
            "SCORE_DESCRIPTION": saved_metric or current_description,
        }
    )
    return types.SimpleNamespace(**values)


def resume_stage2(
    run_id=None,
    top_n=None,
    progress=None,
    recover_top_stage1=True,
):
    run_dir = _resume_run_directory(run_id)
    run_config_path = run_dir / "run_config.json"
    subset_path = run_dir / "subset_ranking.csv"
    if not run_config_path.exists() or not subset_path.exists():
        raise FileNotFoundError(
            "Resume requires run_config.json and subset_ranking.csv"
        )
    saved = json.loads(run_config_path.read_text(encoding="utf-8"))
    run_settings = _settings_from_saved_run(saved)
    subset_summary = pd.read_csv(subset_path)
    if "rank" in subset_summary.columns:
        subset_summary = subset_summary.sort_values("rank").reset_index(drop=True)
    top_count = min(
        int(top_n or run_settings.TOP_SUBSET_COUNT),
        len(subset_summary),
    )
    class_by_name = {
        cls.__name__: cls for cls in run_settings.ALL_STRATEGIES
    }
    top_subsets = [
        tuple(
            class_by_name[canonical_strategy_name(name)]
            for name in label.split("+")
        )
        for label in subset_summary.head(top_count)["subset"]
    ]

    progress = progress or plots.SearchProgressPrinter()
    stock_templates, index_templates = execute._prepare_data_templates(
        run_settings
    )
    results = []
    exhaustive_rows = []
    curve_store = execute._TopCurveStore(run_settings.SAVED_EQUITY_COUNT)
    global_best_record = None
    global_best_engine = None
    stage1_count = len(subset_summary) * (
        1
        if (
            run_settings.STAGE1_USE_DEFAULT_CONFIGURATIONS
            or int(run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET) == 0
        )
        else int(run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET)
    )
    run_number = stage1_count + 1

    def register(record, engine):
        nonlocal global_best_record, global_best_engine
        results.append(record)
        if engine is not None:
            curve_store.consider(record, engine)
        if execute._is_better(record, global_best_record):
            global_best_record = record
            global_best_engine = engine

    started = time.perf_counter()
    if recover_top_stage1:
        for strategy_classes in top_subsets:
            label = execute._strategy_label(strategy_classes)
            trials = (
                [execute._default_configuration(strategy_classes)]
                if run_settings.STAGE1_USE_DEFAULT_CONFIGURATIONS
                or int(run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET) == 0
                else execute._random_configurations(
                    strategy_classes,
                    run_settings.RANDOM_CONFIGURATIONS_PER_SUBSET,
                    run_settings.RANDOM_SEED,
                    run_settings,
                )
            )
            for trial, configuration in enumerate(trials):
                candidate_run = run_number
                run_number += 1
                if progress is not None:
                    progress.candidate_started(
                        candidate_run,
                        "RESUME Stage 1",
                        f"top subset trial {trial + 1}/{len(trials)} | {label}",
                    )
                record, engine = execute._run_candidate(
                    strategy_classes,
                    configuration,
                    "subset_random",
                    stock_templates,
                    index_templates,
                    candidate_run,
                    run_settings=run_settings,
                )
                record["subset"] = label
                record["trial"] = trial
                register(record, engine)
                if progress is not None:
                    progress.candidate_finished(
                        record, new_global_best=record is global_best_record
                    )

    planned = sum(
        sum(
            execute._strategy_grid_size(strategy_class, run_settings)
            for strategy_class in strategy_classes
        )
        + 1
        for strategy_classes in top_subsets
    )
    if progress is not None:
        progress.stage2_start(top_subsets, planned)

    for subset_rank, strategy_classes in enumerate(top_subsets, start=1):
        label = execute._strategy_label(strategy_classes)
        default_configuration = execute._default_configuration(strategy_classes)
        combined_configuration = deepcopy(default_configuration)
        for strategy_index, strategy_class in enumerate(strategy_classes, start=1):
            best_record = None
            best_settings = deepcopy(default_configuration[strategy_class])
            best_label = f"{strategy_class.__name__}[default]"
            grid_size = execute._strategy_grid_size(strategy_class, run_settings)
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
            for variant_index, (parameter_label, settings) in enumerate(
                execute._strategy_grid(strategy_class, run_settings), start=1
            ):
                configuration = deepcopy(default_configuration)
                configuration[strategy_class] = settings
                candidate_run = run_number
                run_number += 1
                if progress is not None:
                    progress.candidate_started(
                        candidate_run,
                        "RESUME STAGE 2/2",
                        (
                            f"subset {subset_rank}/{len(top_subsets)} | "
                            f"strategy {strategy_index}/{len(strategy_classes)} "
                            f"{strategy_class.__name__} | "
                            f"variant {variant_index}/{grid_size} | "
                            f"{parameter_label}"
                        ),
                    )
                record, engine = execute._run_candidate(
                    strategy_classes,
                    configuration,
                    f"exhaustive_subset_{subset_rank}_{strategy_class.__name__}",
                    stock_templates,
                    index_templates,
                    candidate_run,
                    run_settings=run_settings,
                )
                record["subset"] = label
                record["trial"] = -1
                record["parameter_variant"] = parameter_label
                register(record, engine)
                if progress is not None:
                    progress.candidate_finished(
                        record, new_global_best=record is global_best_record
                    )
                if execute._is_better(record, best_record):
                    best_record = record
                    best_settings = deepcopy(settings)
                    best_label = parameter_label
            combined_configuration[strategy_class] = deepcopy(best_settings)
            if progress is not None:
                progress.stage2_strategy_done(
                    subset_rank,
                    strategy_class.__name__,
                    best_label,
                    (
                        float(best_record["score"])
                        if best_record is not None
                        else float("-inf")
                    ),
                )
            exhaustive_rows.append(
                {
                    "subset_rank": subset_rank,
                    "subset": label,
                    "strategy": strategy_class.__name__,
                    "grid_size": grid_size,
                    "best_parameter_label": best_label,
                    "best_run": int(best_record["run"]) if best_record else -1,
                    "best_score": float(best_record["score"]) if best_record else -np.inf,
                    "best_total_return": float(best_record["total_return"]) if best_record else np.nan,
                    "best_max_drawdown": float(best_record["max_drawdown"]) if best_record else np.nan,
                }
            )
        combined_run = run_number
        run_number += 1
        if progress is not None:
            progress.candidate_started(
                combined_run,
                "RESUME STAGE 2/2",
                f"subset {subset_rank}/{len(top_subsets)} | combined winners | {label}",
            )
        combined_record, combined_engine = execute._run_candidate(
            strategy_classes,
            combined_configuration,
            f"exhaustive_subset_{subset_rank}_combined",
            stock_templates,
            index_templates,
            combined_run,
            run_settings=run_settings,
        )
        combined_record["subset"] = label
        combined_record["trial"] = -1
        combined_record["parameter_variant"] = "combined_per_strategy_winners"
        register(combined_record, combined_engine)
        if progress is not None:
            progress.candidate_finished(
                combined_record, new_global_best=combined_record is global_best_record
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

    if global_best_record is None or global_best_engine is None:
        raise RuntimeError("No valid Stage-2 candidate was produced")
    global_best_record.update(
        analyze.evaluate_engine(
            global_best_engine,
            score_function=run_settings.SCORE_FUNCTION,
            benchmark_weights=run_settings.BENCHMARK_INDEX_WEIGHTS,
            fallback_min_drawdown=run_settings.SCORE_MIN_DRAWDOWN,
            include_all=True,
        )
    )
    exhaustive_summary = pd.DataFrame(exhaustive_rows)
    if progress is not None:
        progress.saving(run_dir)
    execute._save_search_results(
        results,
        subset_summary,
        exhaustive_summary,
        global_best_record,
        global_best_engine,
        curve_store,
        run_dir,
        saved.get("run_id", run_dir.name),
        run_settings,
    )
    execute._update_run_index(
        saved.get("run_id", run_dir.name),
        run_dir,
        "completed",
        run_settings,
        completed_at=execute._now_iso(),
        total_candidates=stage1_count + len(results),
        resumed_stage2_candidates=len(results),
        best_run=int(global_best_record["run"]),
        best_strategy=global_best_record["strategy"],
        best_score=float(global_best_record["score"]),
        best_total_return=float(global_best_record["total_return"]),
        best_max_drawdown=float(global_best_record["max_drawdown"]),
    )
    (run_dir / "resume_info.json").write_text(
        json.dumps(
            {
                "resumed_at": execute._now_iso(),
                "top_subsets": [
                    execute._strategy_label(s) for s in top_subsets
                ],
                "recovered_stage1_trials": recover_top_stage1,
                "stage2_candidates": planned,
                "runtime_seconds": time.perf_counter() - started,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    if progress is not None:
        progress.finished(stage1_count + len(results), time.perf_counter() - started)
    return global_best_record, global_best_engine, run_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description="Resume Stage 2 from subset_ranking.csv")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--top", type=int, default=None)
    args = parser.parse_args(argv)
    best, _, run_dir = resume_stage2(run_id=args.run_id, top_n=args.top)
    print(f"\nBest score: {best['score']:.6f}")
    print(f"Results saved to: {run_dir.resolve()}")


if __name__ == "__main__":
    main()
