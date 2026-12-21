"""Explicit foreground scheduler for forward-testing cycles.

There is no hidden daemon or OS task. Automatic operation works only while
``forward-test watch`` or an equivalent caller keeps invoking ``run_cycle``.
"""

from __future__ import annotations

import time


def run_cycle(
    service,
    *,
    provider_name: str = "yfinance",
    as_of=None,
):
    """Refresh active markets, then catch up every active account chronologically."""
    return service.run_due(provider_name=provider_name, as_of=as_of)


def watch(
    service,
    *,
    interval_seconds: float = 300.0,
    provider_name: str = "yfinance",
    iterations: int | None = None,
    on_cycle=None,
    stop_event=None,
):
    interval = float(interval_seconds)
    if interval < 1.0:
        raise ValueError("interval_seconds must be at least 1")
    if iterations is not None and int(iterations) < 1:
        raise ValueError("iterations must be positive or omitted")
    completed = 0
    while True:
        try:
            result = run_cycle(
                service,
                provider_name=provider_name,
            )
            error = None
        except Exception as exc:
            result = None
            error = f"{type(exc).__name__}: {exc}"
        completed += 1
        if on_cycle is not None:
            on_cycle(result, error)
        if iterations is not None and completed >= int(iterations):
            return completed
        if stop_event is not None:
            if stop_event.wait(interval):
                return completed
        else:
            time.sleep(interval)
