"""Resume Stage 2 from a saved ``subset_ranking.csv``.

Usage:
    python -m quant_trading resume
    python -m quant_trading resume --run-id 20261220_125432_058106

Verify the original market inputs and recover finished trials. The resumed
search gets a new result directory, preserving all interrupted artifacts.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import types

from . import config
from . import execute,publication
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
            item.get("status") in {"running", "failed", "cancelled"}
            and (directory / "candidates.jsonl").exists()
            and not publication.committed(directory)
        ):
            return directory.resolve()
    raise RuntimeError(
        "No interrupted run with a checkpoint was found. "
        "Pass --run-id explicitly."
    )


def _settings_from_saved_run(saved: dict, scorer=None):
    """Build a settings namespace matching the interrupted run snapshot."""
    current_description = str(getattr(config, "SCORE_DESCRIPTION", ""))
    score_function = config.SCORE_FUNCTION
    if scorer is not None:
        score_function, current_description, _ = scorer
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
            "SCORE_FUNCTION": score_function,
            "SCORE_PRESET": saved.get("score_preset", "config"),
            "DATA_PROVIDER": saved.get("data_provider", "yfinance"),
            "STOCK_TAGS": deepcopy(saved.get("stock_tags", {})),
            "STRATEGY_SCOPES": deepcopy(saved.get("strategy_scopes", {})),
            "STAGE2_OPTIMIZER": saved.get("stage2_optimizer", "exhaustive"),
            "COORDINATE_PASSES": saved.get("coordinate_passes", 3),
            "TPE_SPACE": saved.get("tpe_space", "ranges"),
            "TPE_BOUNDS": deepcopy(saved.get("tpe_bounds", {})),
            "TPE_TRIALS": saved.get("tpe_trials", 100),
            "STAGE1_ACTIVATED": bool(saved.get("stage1_activated", True)),
            "SCORE_DESCRIPTION": saved_metric or current_description,
        }
    )
    return types.SimpleNamespace(**values)


def restore_inputs(run_dir, saved):
    scorer = None
    if saved.get("score_preset", "config") != "config":
        from studio.worker import _score_selection
        scorer = _score_selection(saved)
    run_settings = _settings_from_saved_run(saved, scorer)
    frozen = execute.snapshots.load(run_dir, saved, run_settings)
    return run_settings, frozen


def resume_stage2(
    run_id=None,
    top_n=None,
    progress=None,
    recover_top_stage1=True,
):
    run_dir = _resume_run_directory(run_id)
    if publication.committed(run_dir):
        # Complete-looking legacy runs remain protected; partial artifacts may
        # be resumed in a new directory without changing the source.
        raise ValueError("Cannot resume a completed search or overwrite existing results")
    run_config_path = run_dir / "run_config.json"
    if not run_config_path.exists():
        raise FileNotFoundError("Resume requires run_config.json")
    saved = json.loads(run_config_path.read_text(encoding="utf-8"))
    if not saved.get("input_snapshot"):
        raise ValueError("Cannot safely resume a legacy search without verified inputs")
    if saved["input_snapshot"].get("version")==1 and all((run_dir/name).is_file() for name in publication.SEARCH_REQUIRED):
        raise ValueError("Cannot resume complete-looking legacy results")
    run_settings, frozen = restore_inputs(run_dir, saved)
    records = execute.snapshots.recovered(run_dir, saved["input_snapshot"])
    if not recover_top_stage1:
        records = {n: r for n, r in records.items() if r["phase"] != "subset_random"}
    if top_n is not None:
        if int(top_n) < 1:
            raise ValueError("Specify a positive subset count")
        run_settings.TOP_SUBSET_COUNT = int(top_n)
    run_settings.RESULTS_ROOT = run_dir.parent.parent
    templates = execute._prepare_data_templates(run_settings, frozen)
    result = execute.run_strategy_search(run_settings, prepared_templates=templates,
                                         progress=progress, recovered=records)
    counts_path=result.results_dir/"recovery_counts.json"
    counts=json.loads(counts_path.read_text(encoding="utf-8")) if counts_path.exists() else {}
    execute._atomic_write_json(result.results_dir / "resume_info.json", {
        "source": run_dir.name, "verified_candidates": len(records), "candidate_recovery":counts,
        "top_subset_count":run_settings.TOP_SUBSET_COUNT,"recover_top_stage1":bool(recover_top_stage1),
        "source_snapshot": saved["input_snapshot"]["sha256"],
    })
    return result.best_record, result.best_engine, result.results_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description="Resume search from verified candidate checkpoints")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--top", type=int, default=None)
    args = parser.parse_args(argv)
    best, _, run_dir = resume_stage2(run_id=args.run_id, top_n=args.top)
    print(f"\nBest score: {best['score']:.6f}")
    print(f"Results saved to: {run_dir.resolve()}")


if __name__ == "__main__":
    main()
