"""Compare saved best equity curves on a normalized common starting value."""

from __future__ import annotations

from studio import catalog, research


MAX_COMPARISON_RUNS = 6


def compare_runs(selections):
    if not isinstance(selections, list):
        raise ValueError("runs must be a list")
    if len(selections) < 2:
        raise ValueError("Select at least two saved runs")
    if len(selections) > MAX_COMPARISON_RUNS:
        raise ValueError(
            f"Select at most {MAX_COMPARISON_RUNS} saved runs"
        )
    seen = set()
    results = []
    for selection in selections:
        if not isinstance(selection, dict):
            raise ValueError("Each comparison selection must be an object")
        source = str(selection.get("source") or "")
        run_id = str(selection.get("id") or "")
        identity = (source, run_id)
        if identity in seen:
            continue
        seen.add(identity)
        detail = catalog.run_detail(source, run_id)
        equity = catalog.run_equity(source, run_id)
        points = equity.get("points") or []
        if not points:
            raise ValueError(f"No saved equity curve for {source}/{run_id}")
        base = float((detail.get("metrics") or {}).get("initial_cash")
                     or (points[0].get("portfolio_value") or 0) - (points[0].get("profit") or 0))
        if base == 0:
            raise ValueError(f"Equity curve starts at zero for {source}/{run_id}")
        normalized = [
            {
                "date": point["date"],
                "value": round(
                    float(point["portfolio_value"]) / base * 100.0,
                    6,
                ),
            }
            for point in points
            if point.get("portfolio_value") is not None
        ]
        record = detail.get("metrics") or detail.get("best_strategy", {}).get("record", {})
        run_config = detail.get("run_config") or {}
        configuration = (
            detail.get("best_strategy", {}).get("configuration")
            or detail.get("best_strategy", {}).get("record", {}).get("configuration")
            or {}
        )
        results.append(
            {
                "source": source,
                "id": run_id,
                "label": f"{source.upper()} · {run_id}",
                "strategy": (
                    detail.get("best_strategy", {}).get("record", {}).get("strategy")
                    or detail.get("run", {}).get("best_strategy")
                    or "Saved best"
                ),
                "status": detail.get("run", {}).get("status"),
                "metrics": record,
                "configuration": configuration,
                "comparison_snapshot": {
                    "strategy": configuration,
                    "engine_settings": (
                        run_config.get("engine_settings")
                        or run_config.get("settings", {}).get("engine_settings")
                        or run_config.get("current_config", {}).get("engine_settings")
                        or {}
                    ),
                    "random_seed": run_config.get("random_seed"),
                    "benchmark_index_weights": (
                        run_config.get("benchmark_index_weights")
                        or run_config.get("settings", {}).get("benchmark_index_weights")
                        or {}
                    ),
                    "saved_products": list(
                        (
                            run_config.get("stocks")
                            or run_config.get("products")
                            or run_config.get("settings", {}).get("products", {})
                        ).keys()
                    ),
                },
                "points": normalized,
            }
        )
    if len(results) < 2:
        raise ValueError("Select at least two distinct saved runs")
    baseline = results[0].get("comparison_snapshot") or {}
    for result in results:
        result["configuration_diff_from_first"] = research.configuration_diff(
            baseline,
            result.get("comparison_snapshot") or {},
        )
    return {"runs": catalog._json_safe(results)}
