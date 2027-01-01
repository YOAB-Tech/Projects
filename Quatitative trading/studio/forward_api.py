"""Thin Studio API adapter over :mod:`quant_trading.forward.service`."""

from __future__ import annotations

from contextlib import closing
import sqlite3
import threading

from quant_trading.forward import ForwardTradingService
from quant_trading.forward.service import AUTO_BENCHMARK
from studio import instruments, market_proxy, storage


_ACCOUNT_CREATION = threading.Lock()


def _service(database=None, *, read_only=False):
    state = instruments.snapshot()
    settings = instruments.settings(state)
    return ForwardTradingService(database_path=database, read_only=read_only, settings_module=settings, catalog={
        **instruments.symbols(state, include_inactive=True), **settings.INDEX_DICTIONARY,
    })


def _validate_database(path):
    if not path.exists():
        return
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
            row = connection.execute(
                "SELECT value FROM schema_metadata WHERE key = 'schema_version' "
                "AND EXISTS (SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'instances')"
            ).fetchone()
        if row is None:
            raise ValueError(f"Missing forward schema version in {path}")
    except sqlite3.Error as error:
        raise ValueError(f"Cannot open {path} as a forward-testing database: {error}") from error


def _database_services(*, read_only=False):
    for database in storage.forward_databases():
        if database.is_file():
            _validate_database(database)
            yield _service(database, read_only=read_only)


def _find_service(instance_id, *, read_only=False):
    matches = [
        service for service in _database_services(read_only=read_only)
        if service.store.get_instance(instance_id) is not None
    ]
    if len(matches) > 1:
        raise ValueError(f"Account {instance_id} exists in more than one forward database")
    return matches[0] if matches else None


def _require_service(instance_id, *, read_only=False):
    service = _find_service(instance_id, read_only=read_only)
    if service is None:
        raise KeyError(f"Forward-testing instance not found in registered databases: {instance_id}")
    return service


def _new_service(override=""):
    database = storage.new_forward_database(override)
    _validate_database(database)
    storage.register_forward_database(database)
    return _service(database)


def list_instances():
    instances = [
        {**item, "database_path": str(service.store.database_path)}
        for service in _database_services()
        for item in service.list_instances()
    ]
    instances.sort(key=lambda item: item["created_at"], reverse=True)
    return {"instances": instances}


def delete_instances(payload: dict):
    if not isinstance(payload, dict) or payload.get("confirmed") is not True:
        raise ValueError("Confirm permanent account deletion")
    ids = payload.get("instance_ids")
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or not i.strip() for i in ids):
        raise ValueError("Select one or more archived accounts")
    requested = set(ids)
    if len(requested) != len(ids):
        raise ValueError("Duplicate account IDs")

    # A WAL transaction cannot guarantee atomic deletion across database files.
    with _ACCOUNT_CREATION:
        target = None
        for service in _database_services():
            with closing(service.store.connect()) as db:
                matches = requested.intersection(row[0] for row in db.execute("SELECT instance_id FROM instances"))
            if not matches:
                continue
            if target is not None or matches != requested:
                raise ValueError("Select accounts from a single database and refresh if any are missing")
            target = service.store
        if target is None:
            raise ValueError("Selected accounts were not found")
        target.delete_archived_instances(ids)
    return {"deleted": ids}


def create_instance(payload: dict):
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    allowed = {
        "strategy_ids",
        "strategies",
        "parameter_overrides",
        "skip_invalid_history",
        "symbols",
        "market",
        "market_overrides",
        "benchmark_key",
        "start_date",
        "initial_capital",
        "cash",
        "data_provider",
        "stock_tags",
        "strategy_scopes",
        "commission",
        "stamp_duty",
        "slippage",
        "settlement_mode",
        "dividend_tax",
        "signal_basis",
        "mode",
        "risk",
        "instance_id",
        "output_directory",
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
    override = values.pop("output_directory", "")
    if not isinstance(override, str):
        raise ValueError("Output directory must be a path string")
    with _ACCOUNT_CREATION:
        if values.get("symbols") is not None and set(values["symbols"]) - instruments.symbols().keys():
            raise ValueError("Select active stocks for the new account")
        instance_id = values.get("instance_id")
        if instance_id and _find_service(instance_id):
            raise ValueError(f"Instance ID already exists: {instance_id}")
        service = _new_service(override.strip())
        return {**service.create_instance(**values), "database_path": str(service.store.database_path)}


def instance_get(instance_id: str, action: str | None, query: dict):
    if action == "engine-compatibility":
        if query:
            raise ValueError("Engine compatibility does not accept query parameters")
        return _require_service(instance_id, read_only=True).plan_engine_upgrade(instance_id)
    service = _require_service(instance_id)
    if action is None or action == "inspect":
        result = service.inspect_instance(
            instance_id,
            as_of=(query.get("as_of") or [None])[0],
        )
        return {**result, "database_path": str(service.store.database_path)}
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
        return service.export_instance(instance_id, storage.allocate_export())
    raise ValueError(f"Unsupported forward-test action: {action}")


def instance_post(instance_id: str, action: str, payload):
    body = {} if payload is None else payload
    if not isinstance(body, dict):
        raise ValueError("Request body must be a JSON object")
    if action == "upgrade-engine":
        # Resolve ambiguity before opening any registered account database for writing.
        with _ACCOUNT_CREATION:
            target = _require_service(instance_id, read_only=True)
            fields = {"transition_id", "expected_old_fingerprint", "expected_new_fingerprint",
                      "expected_checkpoint", "reason"}
            if set(body) != fields | {"confirmed"} or body["confirmed"] is not True:
                raise ValueError("Confirm the upgrade and supply the exact reviewed plan and reason")
            if any(not isinstance(body[key], str) or not body[key].strip() for key in fields):
                raise ValueError("Upgrade fields must be non-empty strings")
            return _service(target.store.database_path).apply_engine_upgrade(instance_id, **body)
    service = _require_service(instance_id)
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
    if action == "export":
        return service.export_instance(instance_id, storage.allocate_export(body.get("output_directory", "")))
    if action == "run":
        provider = body.get("provider_name", body.get("provider"))
        as_of = body.get("as_of")
        with market_proxy.connection(provider):
            if body.get("next"):
                return service.process_next_session(instance_id, provider_name=provider, as_of=as_of)
            return {"results": service.catch_up(instance_id, provider_name=provider, as_of=as_of)}
    if action == "clone":
        with _ACCOUNT_CREATION:
            target = body.get("instance_id")
            if target and _find_service(target):
                raise ValueError(f"Instance ID already exists: {target}")
            return service.clone_instance(
                instance_id,
                config_only=bool(body.get("config_only", False)),
                new_start_date=body.get("start_date"),
                instance_id_override=target,
            )
    raise ValueError(f"Unsupported forward-test action: {action}")


def ingest(payload: dict):
    body = payload if isinstance(payload, dict) else {}
    services = list(_database_services()) or [_new_service()]
    results = []
    provider = body.get("provider", "cached")
    with market_proxy.connection(provider):
        for index, service in enumerate(services):
            result = service.ingest_market(
                body.get("market", "cn_a"),
                provider if index == 0 else "cached",
                product_keys=body.get("symbols"),
                as_of=body.get("as_of"),
            )
            results.append({**result, "database_path": str(service.store.database_path)})
    return results[0] if len(results) == 1 else {**results[0], "databases": results}


def run_due(payload: dict):
    body = payload if isinstance(payload, dict) else {}
    combined = {"ingestion": [], "instances": []}
    provider = body.get("provider", "cached")
    with market_proxy.connection(provider):
        for service in _database_services():
            result = service.run_due(provider_name=provider, as_of=body.get("as_of"))
            for key in combined:
                combined[key].extend(result[key])
    return combined


def ingestion_history():
    return {
        "runs": [row for service in _database_services() for row in service.store.list_ingestion_runs()],
        "products": [row for service in _database_services() for row in service.store.list_ingestion_products()],
    }

