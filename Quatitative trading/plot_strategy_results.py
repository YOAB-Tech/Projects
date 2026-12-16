from __future__ import annotations
from pathlib import Path
import argparse
from pathlib import Path

from strategy_search import (
    load_result_equity_curves,
    plot_result_equity_curves,
    rebuild_equity_curves_from_leaderboard,
)

##todo: understand parser
def parse_args():
    parser = argparse.ArgumentParser(
        description="Plot saved strategy-search equity curves.",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("backtest_results"),
    )
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument(
        "--column",
        default="portfolio_value",
        choices=[
            "portfolio_value",
            "cash",
            "position_value",
            "profit",
        ],
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
    )
    parser.add_argument("--show", action="store_true")
    parser.add_argument(
        "--no-rebuild",
        action="store_true",
        help="Do not rerun missing saved configurations.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    leaderboard, curves = load_result_equity_curves(
        args.results_dir,
        top_n=args.top,
    )

    if len(curves) < args.top and not args.no_rebuild:
        rebuilt = rebuild_equity_curves_from_leaderboard(
            args.results_dir,
            top_n=args.top,
        )
        print(f"Rebuilt {rebuilt} missing equity curves")
        leaderboard, curves = load_result_equity_curves(
            args.results_dir,
            top_n=args.top,
        )

    output = args.output or (
        args.results_dir / f"equity_comparison_{args.column}.png"
    )
    plot_result_equity_curves(
        curves,
        column=args.column,
        output_path=output,
        show=args.show,
    )
    print(
        leaderboard.head(args.top)[
            [
                "run",
                "strategy",
                "final_profit",
                "max_drawdown",
                "score",
            ]
        ].to_string(index=False)
    )
    print(f"Plot saved to {output.resolve()}")


if __name__ == "__main__":
    main()
