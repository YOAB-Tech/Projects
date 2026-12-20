"""Run the full strategy search, save results, print statistics and plot.

Command:
    python -m quant_trading search
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import config
from .execute import run_strategy_search
from .plots import (
    SearchProgressPrinter,
    plot_best_strategy,
    print_strategy_statistics,
)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Run the two-stage strategy search. Every run is saved in its own "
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
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    result = run_strategy_search(progress=SearchProgressPrinter())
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

    print("\nTop strategy combinations (average of 3 holistic random trials)")
    print(
        result.subset_summary.head(10)[
            [
                "rank",
                "subset",
                "trials_valid",
                "mean_score",
                "mean_total_return",
                "mean_max_drawdown",
            ]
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

