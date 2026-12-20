"""Interactive customized replay runner for saved top-N configurations.

Edit ``quant_trading/custom_replay.py`` to change the default source run,
products, engine settings and score formula, then run:

    python -m quant_trading replay

Useful commands:
    python -m quant_trading replay --dry-run
    python -m quant_trading replay --top 5 --products gyfl,lxjm,zghx,cjdl,zsyh
    python -m quant_trading replay --run-id 20261217_215359_989700 --no-plot
    python -m quant_trading replay --cash 200000 --commission 0.0003 --slippage 0.001
"""

from __future__ import annotations

import argparse
import time

from . import config
from . import custom_replay
from . import plots
from . import replay


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Load top saved strategy configurations and rerun them using "
            "customized engine settings and products."
        )
    )
    parser.add_argument(
        "--run-id",
        default=custom_replay.SOURCE_RUN_ID,
        help="Saved run id/path, or omit/latest for latest completed run.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=custom_replay.TOP_N,
        help="How many top configurations to load.",
    )
    parser.add_argument(
        "--products",
        default=None,
        help=(
            "Comma-separated product keys overriding custom_replay.PRODUCT_KEYS. "
            "Use 'all' for every configured product."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load and print selected configurations without backtesting.",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not write customized replay results to disk.",
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Do not save the comparison PNG.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Show plot window when supported.",
    )
    parser.add_argument("--cash", type=float, default=None)
    parser.add_argument("--commission", type=float, default=None)
    parser.add_argument("--stamp", type=float, default=None)
    parser.add_argument("--slippage", type=float, default=None)
    parser.add_argument("--timespan", default=None)
    parser.add_argument("--start-date", default=None)
    parser.add_argument("--end-date", default=None)
    parser.add_argument("--mode", choices=["t+1", "t+0"], default=None)
    parser.add_argument("--refresh", action="store_true")
    return parser.parse_args(argv)


def _engine_cli_overrides(args):
    values = {
        "cash": args.cash,
        "commission": args.commission,
        "stamp": args.stamp,
        "slippage": args.slippage,
        "timespan": args.timespan,
        "start_date": args.start_date,
        "end_date": args.end_date,
        "mode": args.mode,
    }
    overrides = {
        key: value for key, value in values.items() if value is not None
    }
    if args.refresh:
        overrides["refresh"] = True
    return overrides


def main(argv=None):
    args = parse_args(argv)
    product_keys = args.products
    if product_keys is not None and product_keys.strip().lower() == "all":
        product_keys = None
    run_settings = replay.build_replay_settings(
        custom_module=custom_replay,
        product_keys=product_keys,
        engine_overrides=_engine_cli_overrides(args),
    )
    source_run_dir = replay.resolve_run_directory(args.run_id)
    configurations = replay.load_top_configurations(
        source_run_dir,
        top_n=args.top,
        unique_configurations=custom_replay.UNIQUE_CONFIGURATIONS,
    )

    if args.dry_run:
        plots.print_replay_plan(configurations, source_run_dir, run_settings)
        print("\nDry run only: no backtests executed and nothing saved.")
        return configurations

    progress = plots.ReplayProgressPrinter()
    started = time.perf_counter()
    result = replay.replay_top_configurations(
        configurations,
        run_settings=run_settings,
        progress=progress,
    )
    result.source_run_dir = source_run_dir

    results_dir = None
    should_save = custom_replay.SAVE_RESULTS and not args.no_save
    if should_save:
        replay_id, results_dir = replay.save_replay_results(
            result,
            source_run_dir=source_run_dir,
            custom_module=custom_replay,
        )
        print(f"\nCustom replay id: {replay_id}")
        plot_path = results_dir / "replayed_top10_comparison.png"
        if plot_path.exists():
            print(f"Comparison plot: {plot_path.resolve()}")

    progress.finished(
        len(result.leaderboard),
        time.perf_counter() - started,
        results_dir=results_dir,
    )
    plots.print_replay_summary(result.leaderboard, results_dir)

    show_plot = bool(args.show or getattr(custom_replay, "SHOW_PLOT", False))
    if show_plot and result.curves:
        plots.plot_result_equity_curves(
            result.curves,
            column="portfolio_value",
            output_path=(
                results_dir / "replayed_top10_comparison.png"
                if results_dir is not None
                else None
            ),
            show=True,
            title="Customized replay: top saved configurations",
        )
    return result


if __name__ == "__main__":
    main()

