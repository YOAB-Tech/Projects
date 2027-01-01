"""Run the full strategy search, save results, print statistics and plot.

Command:
    python -m quant_trading search
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from quant_trading import config, optimizers
from quant_trading.execute import run_strategy_search
from quant_trading.plots import (
    SearchProgressPrinter,
    plot_best_strategy,
    print_strategy_statistics,
)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Run the configured strategy search. Every run is saved in its own "
            "timestamped folder under backtest_results/runs/."
        )
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Do not save the best-strategy return/drawdown PNG.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Also open the return/drawdown plot window when supported.",
    )
    parser.add_argument("--optimizer", choices=optimizers.METHODS, default=config.STAGE2_OPTIMIZER,
                        help="Stage 2 method. Coordinate retains improvements, tpe tunes jointly.")
    parser.add_argument("--coordinate-passes", type=int, default=config.COORDINATE_PASSES,
                        help="Maximum coordinate passes per subset (1-50).")
    parser.add_argument("--tpe-space", choices=("ranges", "choices"), default=config.TPE_SPACE,
                        help="Search between numeric bounds or use listed choices only.")
    parser.add_argument("--tpe-trials", type=int, default=config.TPE_TRIALS,
                        help="Joint trials per subset including warm-up (1-10000).")
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED,
                        help="Seed for Stage 1 and Bayesian sampling.")
    args = parser.parse_args(argv)
    try:
        optimizers.options(config, {**vars(args), "stage2_optimizer": args.optimizer})
    except ValueError as exc:
        parser.error(str(exc))
    return args


def main(argv=None):
    args = parse_args(argv)
    if not config.STAGE1_ACTIVATED:
        print("Stage 1 disabled. Running Stage 2 with all configured strategies as one subset.", flush=True)
    settings = SimpleNamespace(**{k: getattr(config, k) for k in dir(config) if k.isupper()})
    settings.STAGE2_OPTIMIZER = args.optimizer
    settings.COORDINATE_PASSES = args.coordinate_passes
    settings.TPE_TRIALS = args.tpe_trials
    settings.TPE_SPACE = args.tpe_space
    settings.RANDOM_SEED = args.seed
    print(f"Stage 2 optimizer = {args.optimizer} | seed = {args.seed}", flush=True)
    result = run_strategy_search(run_settings=settings, progress=SearchProgressPrinter())
    results_dir = result.results_dir

    display_columns = [
        "run",
        "phase",
        "strategy",
        "final_profit",
        "total_return",
        "max_drawdown",
        "sharpe",
        "sortino",
        "operations",
        "score",
    ]
    available = [
        column
        for column in display_columns
        if column in result.leaderboard.columns
    ]
    print("\nTop configurations")
    print(result.leaderboard.head(10)[available].to_string(index=False))

    if result.subset_summary["trials_requested"].any():
        print("\nTop strategy combinations from Stage 1")
        print(
            result.subset_summary.head(10)[
                ["rank", "subset", "trials_valid", "mean_score", "mean_total_return", "mean_max_drawdown"]
            ].to_string(index=False)
        )

    best_payload = json.loads(
        (results_dir / "best_strategy.json").read_text(encoding="utf-8")
    )
    print_strategy_statistics(result.best_record, best_payload)

    plot_path = None
    if not args.no_plot:
        plot_path = results_dir / "plots" / "best_strategy_return.png"
        plot_best_strategy(
            result.best_engine.portfolio.equity_curve,
            output_path=plot_path,
            title=(
                "Best strategy return: "
                f"{result.best_record['strategy']}"
            ),
            show=args.show,
        )
        print(f"Return plot saved to {plot_path.resolve()}")

    print(f"\nRun id: {result.run_id}")
    print(f"All results saved to {results_dir.resolve()}")
    print(
        "Run registry updated: "
        f"{(Path(config.RESULTS_ROOT) / config.RUN_INDEX_FILENAME).resolve()}"
    )
    return result


if __name__ == "__main__":
    main()

