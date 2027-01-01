"""Command-line controls for persistent forward testing."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from quant_trading.forward import analytics as forward_analytics
from quant_trading.forward.execution import strategy_compatibility_report
from quant_trading.forward.scheduler import watch
from quant_trading.forward.service import AUTO_BENCHMARK, ForwardTradingService


def _json_object(value, name: str):
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    try:
        payload = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f"{name} must be valid JSON") from error
    if not isinstance(payload, dict):
        raise ValueError(f"{name} must be a JSON object")
    return payload


def _load_json_argument(inline, file_path, name: str):
    if inline is not None and file_path is not None:
        raise ValueError(f"Use either --{name}-json or --{name}-file")
    if file_path is not None:
        return json.loads(Path(file_path).read_text(encoding="utf-8"))
    return _json_object(inline, f"--{name}-json")


def _common_parser():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--database", help="Forward-testing SQLite database path")
    parser.add_argument("--market-database", help="Existing OHLCV SQLite database path")
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def build_parser():
    common = _common_parser()
    parser = argparse.ArgumentParser(
        prog="python -m quant_trading forward-test",
        description="Persistent simulated daily forward testing.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "strategies",
        parents=[common],
        help="List reusable strategy IDs and frozen parameter defaults.",
    )

    create = subparsers.add_parser(
        "create",
        parents=[common],
        help="Create an independent simulated account.",
    )
    create.add_argument("--instance-id")
    create.add_argument("--data-provider", choices=("yfinance", "tushare"))
    create.add_argument("--strategies", nargs="+", help="Strategy IDs/class names")
    create.add_argument("--symbols", nargs="+", help="Product keys; omitted means configured universe")
    create.add_argument("--market", default="cn_a")
    create.add_argument("--benchmark", help="Benchmark product key; default from market profile")
    create.add_argument("--no-benchmark", action="store_true")
    create.add_argument("--start-date")
    create.add_argument("--cash", type=float, default=100_000.0)
    create.add_argument("--commission", type=float)
    create.add_argument("--stamp-duty", type=float)
    create.add_argument("--slippage", type=float)
    create.add_argument("--mode", choices=("t+1", "t+0"))
    create.add_argument("--risk-json", help="Risk limit JSON object")
    create.add_argument("--params-json", help="Per-strategy parameter override JSON object")
    create.add_argument("--params-file", help="Path to parameter override JSON")
    create.add_argument("--market-profile-file", help="JSON overrides for market timezone/calendar")
    create.add_argument("--activate", action="store_true", help="Start after creation")

    subparsers.add_parser("list", parents=[common], help="List accounts.")

    for action in ("inspect", "start", "pause", "resume", "stop", "archive"):
        command = subparsers.add_parser(action, parents=[common], help=f"{action.title()} an account.")
        command.add_argument("instance_id")
        if action == "inspect":
            command.add_argument("--as-of", help="Aware timestamp or date")

    plan = subparsers.add_parser(
        "engine-compatibility", parents=[common], help="Check engine compatibility without applying an upgrade."
    )
    plan.add_argument("instance_id")
    upgrade = subparsers.add_parser(
        "upgrade-engine", parents=[common], allow_abbrev=False,
        help="Apply a reviewed engine-compatibility plan without processing any sessions.",
    )
    upgrade.add_argument("instance_id")
    upgrade.add_argument("--transition-id", required=True)
    upgrade.add_argument("--expected-old-fingerprint", required=True)
    upgrade.add_argument("--expected-new-fingerprint", required=True)
    upgrade.add_argument("--expected-checkpoint", required=True)
    upgrade.add_argument("--reason", required=True)
    upgrade.add_argument("--confirm", action="store_true", required=True)

    run = subparsers.add_parser("run", parents=[common], help="Process missing sessions chronologically.")
    run.add_argument("instance_id")
    run.add_argument("--next", action="store_true", help="Process only the next available session")
    run.add_argument("--as-of", help="Aware timestamp or date; defaults to current time")
    run.add_argument("--refresh-provider", choices=("cached", "yfinance", "tushare"))

    ingest = subparsers.add_parser("ingest", parents=[common], help="Refresh/validate canonical daily data.")
    ingest.add_argument("--market", default="cn_a")
    ingest.add_argument("--provider", default="cached", choices=("cached", "yfinance", "tushare"))
    ingest.add_argument("--symbols", nargs="+")
    ingest.add_argument("--as-of")

    due = subparsers.add_parser("run-due", parents=[common], help="Run one scheduler cycle.")
    due.add_argument("--provider", default="cached", choices=("cached", "yfinance", "tushare"))
    due.add_argument("--as-of")

    for name in ("positions", "orders", "executions", "signals", "sessions", "trades"):
        command = subparsers.add_parser(name, parents=[common], help=f"Inspect {name}.")
        command.add_argument("instance_id")
        if name in {"positions", "orders", "executions", "signals"}:
            command.add_argument("--date")
        if name == "orders":
            command.add_argument(
                "--status",
                choices=(
                    "created",
                    "submitted",
                    "pending",
                    "partially_filled",
                    "filled",
                    "cancelled",
                    "rejected",
                    "expired",
                ),
            )

    report = subparsers.add_parser("report", parents=[common], help="Show persisted daily report(s).")
    report.add_argument("instance_id")
    report.add_argument("--date")
    report.add_argument("--format", choices=("json", "markdown"), default="json")

    export = subparsers.add_parser("export", parents=[common], help="Export complete JSON/CSV history.")
    export.add_argument("instance_id")
    export.add_argument("--output-dir")

    compare = subparsers.add_parser("compare", parents=[common], help="Compare instances/backtests.")
    compare.add_argument("instance_ids", nargs="+")
    compare.add_argument("--reference-backtest", action="store_true")
    compare.add_argument("--saved-run", help="Saved search run ID for expected performance")
    compare.add_argument("--end-date", help="Reference backtest end date")

    clone = subparsers.add_parser("clone", parents=[common], help="Clone configuration or full independent state.")
    clone.add_argument("instance_id")
    clone.add_argument("--config-only", action="store_true")
    clone.add_argument("--start-date")
    clone.add_argument("--new-id")

    watch_parser = subparsers.add_parser("watch", parents=[common], help="Run a foreground polling scheduler.")
    watch_parser.add_argument("--interval", type=float, default=300.0)
    watch_parser.add_argument("--provider", default="yfinance", choices=("cached", "yfinance", "tushare"))
    watch_parser.add_argument("--iterations", type=int)
    return parser


def _print(payload, as_json=False):
    print(
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
            default=str,
        )
    )


def _print_instances(instances):
    if not instances:
        print("No forward-testing instances.")
        return
    print("INSTANCE ID                         STATUS    LAST SESSION  EQUITY          STRATEGY")
    for item in instances:
        print(
            f"{item['instance_id']:<35} {item['status']:<9} "
            f"{str(item.get('last_processed_session') or '-'):<13} "
            f"{float(item['equity']):>14,.2f}  {item['strategy_id']}"
        )


def _cycle_printer(result, error):
    if error:
        print(f"[scheduler] cycle failed: {error}", flush=True)
        return
    completed = sum(
        item["completed_sessions"] for item in result.get("instances", [])
    )
    print(
        f"[scheduler] cycle complete: {completed} session(s) processed",
        flush=True,
    )


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "strategies":
        payload = {"strategies": strategy_compatibility_report()}
        if args.as_json:
            _print(payload, True)
        else:
            for item in payload["strategies"]:
                print(
                    f"{item['strategy_id']:<32} phase={item['phase']:<9} "
                    f"v{item['strategy_version']}  compatible={item['incremental_compatible']} "
                    f"{item['fingerprint'][:12]}"
                )
        return 0

    command = args.command
    try:
        service = ForwardTradingService(
            database_path=args.database,
            market_database_path=args.market_database,
            read_only=command in {"engine-compatibility", "upgrade-engine"},
        )
        if command == "engine-compatibility":
            _print(service.plan_engine_upgrade(args.instance_id), True)
            return 0
        if command == "upgrade-engine":
            # A mistyped database must never initialize a new file or modify another SQLite schema.
            if service.store.get_instance(args.instance_id) is None:
                raise KeyError(f"Forward-testing instance not found: {args.instance_id}")
            service = ForwardTradingService(service.store.database_path, args.market_database)
            result = service.apply_engine_upgrade(
                args.instance_id,
                transition_id=args.transition_id,
                expected_old_fingerprint=args.expected_old_fingerprint,
                expected_new_fingerprint=args.expected_new_fingerprint,
                expected_checkpoint=args.expected_checkpoint,
                reason=args.reason,
                confirmed=args.confirm,
            )
            _print(result, True)
            return 0
        if command == "create":
            parameter_overrides = _load_json_argument(
                args.params_json,
                args.params_file,
                "params",
            )
            risk = _json_object(args.risk_json, "--risk-json")
            market_overrides = (
                json.loads(
                    Path(args.market_profile_file).read_text(encoding="utf-8")
                )
                if args.market_profile_file
                else None
            )
            benchmark = (
                None
                if args.no_benchmark
                else args.benchmark
                if args.benchmark
                else AUTO_BENCHMARK
            )
            symbols = (
                [
                    token
                    for value in args.symbols
                    for token in str(value).split(",")
                    if token
                ]
                if args.symbols
                else None
            )
            result = service.create_instance(
                data_provider=args.data_provider,
                strategy_ids=args.strategies,
                parameter_overrides=parameter_overrides,
                symbols=symbols,
                market=args.market,
                market_overrides=market_overrides,
                benchmark_key=benchmark,
                start_date=args.start_date,
                initial_capital=args.cash,
                commission=args.commission,
                stamp_duty=args.stamp_duty,
                slippage=args.slippage,
                settlement_mode=args.mode,
                risk=risk,
                instance_id=args.instance_id,
            )
            if args.activate:
                result = service.start_instance(result["instance_id"])
            if args.as_json:
                _print(result, True)
            else:
                print(f"Created {result['instance_id']} ({result['status']})")
                print(f"Strategy: {result['strategy_id']}")
                print(
                    f"Capital: {result['initial_capital']:,.2f}; "
                    f"start date: {result['start_date']}"
                )
            return 0
        if command == "list":
            instances = service.list_instances()
            _print_instances(instances) if not args.as_json else _print(
                {"instances": instances}, True
            )
            return 0
        if command == "inspect":
            result = service.inspect_instance(args.instance_id, as_of=args.as_of)
            _print(result, True)
            return 0
        if command in {"start", "pause", "resume", "stop", "archive"}:
            transition = {
                "start": service.start_instance,
                "pause": service.pause_instance,
                "resume": service.resume_instance,
                "stop": service.stop_instance,
                "archive": service.archive_instance,
            }[command]
            result = transition(args.instance_id)
            _print(result if args.as_json else {"instance_id": result["instance_id"], "status": result["status"]}, args.as_json)
            return 0
        if command == "run":
            if args.next:
                results = [
                    service.process_next_session(
                        args.instance_id,
                        provider_name=args.refresh_provider,
                        as_of=args.as_of,
                    )
                ]
            else:
                results = service.catch_up(
                    args.instance_id,
                    provider_name=args.refresh_provider,
                    as_of=args.as_of,
                )
            _print({"instance_id": args.instance_id, "results": results}, True)
            return 0 if all(
                item["status"] in {"completed", "no_due_sessions"}
                for item in results
            ) else 1
        if command == "ingest":
            result = service.ingest_market(
                args.market,
                args.provider,
                product_keys=args.symbols,
                as_of=args.as_of,
            )
            _print(result, True)
            return 0 if result["status"] in {
                "completed",
                "completed_with_warnings",
            } else 1
        if command == "run-due":
            result = service.run_due(
                provider_name=args.provider,
                as_of=args.as_of,
            )
            _print(result, True)
            return 0
        if command == "positions":
            result = service.positions(args.instance_id, args.date)
        elif command == "orders":
            result = service.list_orders(args.instance_id, args.date, args.status)
        elif command == "executions":
            result = service.list_executions(args.instance_id, args.date)
        elif command == "signals":
            result = service.list_signals(args.instance_id, args.date)
        elif command == "sessions":
            result = service.list_sessions(args.instance_id)
        elif command == "trades":
            result = service.trades(args.instance_id)
        elif command == "report":
            result = service.report(args.instance_id, args.date)
            if (
                args.format == "markdown"
                and not isinstance(result, list)
            ):
                print(forward_analytics.render_report_markdown(result), end="")
                return 0
            if args.format == "markdown":
                print(
                    "\n\n".join(
                        forward_analytics.render_report_markdown(item)
                        for item in result
                    ),
                    end="",
                )
                return 0
        elif command == "export":
            result = service.export_instance(args.instance_id, args.output_dir)
        elif command == "compare":
            if len(args.instance_ids) > 1:
                result = service.compare_instances(args.instance_ids)
            else:
                instance_id = args.instance_ids[0]
                if args.reference_backtest:
                    result = service.compare_backtest(
                        instance_id,
                        end_date=args.end_date,
                    )
                elif args.saved_run:
                    result = service.compare_saved_backtest(
                        instance_id,
                        args.saved_run,
                    )
                else:
                    result = service.analytics(instance_id)
        elif command == "clone":
            result = service.clone_instance(
                args.instance_id,
                config_only=args.config_only,
                new_start_date=args.start_date,
                instance_id_override=args.new_id,
            )
        elif command == "watch":
            count = watch(
                service,
                interval_seconds=args.interval,
                provider_name=args.provider,
                iterations=args.iterations,
                on_cycle=_cycle_printer,
            )
            return 0 if count else 1
        else:
            raise ValueError(f"Unsupported command: {command}")
        _print(result, True)
        return 0
    except (KeyError, ValueError, FileNotFoundError, RuntimeError, sqlite3.Error) as error:
        if getattr(args, "as_json", False):
            _print({"error": str(error)}, True)
        else:
            print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
