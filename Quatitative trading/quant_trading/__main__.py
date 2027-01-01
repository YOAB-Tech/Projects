"""Command dispatcher for the quant trading package.

Examples:
    python -m quant_trading basic
    python -m quant_trading search --no-plot
    python -m quant_trading replay --dry-run --top 5
    python -m quant_trading resume --run-id <run-id>
    python -m quant_trading studio --app
"""

from __future__ import annotations

import argparse


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m quant_trading",
        description="Run a quantitative trading workflow.",
    )
    parser.add_argument(
        "command",
        choices=("basic", "search", "replay", "resume", "studio", "forward-test", "corporate-actions"),
        help=(
            "basic: one default backtest; search: full strategy search; "
            "replay: saved top-N configurations; resume: Stage 2 resume; "
            "studio: local research terminal; forward-test: persistent "
            "daily paper trading"
        ),
    )
    parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="Arguments forwarded to the selected command.",
    )
    parsed = parser.parse_args(argv)

    if parsed.command == "basic":
        from . import instance

        return instance.main()
    if parsed.command == "search":
        from . import main as search

        return search.main(parsed.args)
    if parsed.command == "replay":
        from . import test as replay_cli

        return replay_cli.main(parsed.args)
    if parsed.command == "resume":
        from . import resume_stage2

        return resume_stage2.main(parsed.args)
    if parsed.command == "forward-test":
        from .forward import cli as forward_cli

        raise SystemExit(forward_cli.main(parsed.args))

    if parsed.command == "corporate-actions":
        from . import corporate_actions
        raise SystemExit(corporate_actions.main(parsed.args))

    from studio import launcher

    return launcher.main(parsed.args)


if __name__ == "__main__":
    main()
