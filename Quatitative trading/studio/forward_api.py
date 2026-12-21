"""Thin Studio API adapter over :mod:`quant_trading.forward.service`."""

from __future__ import annotations

from quant_trading.forward import ForwardTradingService
from quant_trading.forward.service import AUTO_BENCHMARK


def _service():
    return ForwardTradingService()


def list_instances():
    return {"instances": _service().list_instances()}


def create_instance(payload: dict):
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    allowed = {
        "strategy_ids",
        "strategies",
        "parameter_overrides",
        "symbols",
        "market",
        "market_overrides",
        "benchmark_key",
        "start_date",
        "initial_capital",
        "cash",
        "commission",
        "stamp_duty",
        "slippage",
        "settlement_mode",
        "mode",
        "risk",
        "instance_id",
    }
    unknown = set(payload) - allowed
    if unknown:
        raise ValueError(f"Unsupported create fields: {sorted(unknown)}")
    values = dict(payload)
    if "strategies" in values and "strategy_ids" not in values:
        values["strategy_ids"] = values.pop("strategies")
    if "cash" in values and "initial_capital" not in values:
        values["initial_capital"] = values.pop("cash")
    if "mode" in values and "settlement_mode" not in values:
        values["settlement_mode"] = values.pop("mode")
    if "benchmark_key" not in values:
        values["benchmark_key"] = AUTO_BENCHMARK
    return _service().create_instance(**values)


def instance_get(instance_id: str, action: str | None, query: dict):
    service = _service()
    if action is None or action == "inspect":
        return service.inspect_instance(
            instance_id,
            as_of=(query.get("as_of") or [None])[0],
        )
    date_value = (query.get("date") or [None])[0]
    if action == "positions":
        return {"positions": service.positions(instance_id, date_value)}
    if action == "orders":
        return {
            "orders": service.list_orders(
                instance_id,
                date_value,
                (query.get("status") or [None])[0],
            )
        }
    if action == "executions":
        return {"executions": service.list_executions(instance_id, date_value)}
    if action == "signals":
        return {"signals": service.list_signals(instance_id, date_value)}
    if action == "sessions":
        return {"sessions": service.list_sessions(instance_id)}
    if action == "trades":
        return {"trades": service.trades(instance_id)}
    if action == "report":
        return {"reports": service.report(instance_id, date_value)}
    if action == "analytics":
        return service.analytics(instance_id)
    if action == "corrections":
        instance = service._get_instance(instance_id)
        return {"corrections": service.store.list_corrections(instance["instance_id"])}
    if action == "export":
        return service.export_instance(instance_id)
    raise ValueError(f"Unsupported forward-test action: {action}")


def instance_post(instance_id: str, action: str, payload):
    body = {} if payload is None else payload
    if not isinstance(body, dict):
        raise ValueError("Request body must be a JSON object")
    service = _service()
    if action == "start":
        return service.start_instance(instance_id)
    if action == "pause":
        return service.pause_instance(instance_id)
    if action == "resume":
        return service.resume_instance(instance_id)
    if action == "stop":
        return service.stop_instance(instance_id)
    if action == "archive":
        return service.archive_instance(instance_id)
    if action == "run":
        provider = body.get("provider_name", body.get("provider"))
        as_of = body.get("as_of")
        if body.get("next"):
            return service.process_next_session(
                instance_id,
                provider_name=provider,
                as_of=as_of,
            )
        return {
            "results": service.catch_up(
                instance_id,
                provider_name=provider,
                as_of=as_of,
            )
        }
    if action == "clone":
        return service.clone_instance(
            instance_id,
            config_only=bool(body.get("config_only", False)),
            new_start_date=body.get("start_date"),
            instance_id_override=body.get("instance_id"),
        )
    raise ValueError(f"Unsupported forward-test action: {action}")


def ingest(payload: dict):
    body = payload if isinstance(payload, dict) else {}
    return _service().ingest_market(
        body.get("market", "cn_a"),
        body.get("provider", "cached"),
        product_keys=body.get("symbols"),
        as_of=body.get("as_of"),
    )


def run_due(payload: dict):
    body = payload if isinstance(payload, dict) else {}
    return _service().run_due(
        provider_name=body.get("provider", "cached"),
        as_of=body.get("as_of"),
    )

