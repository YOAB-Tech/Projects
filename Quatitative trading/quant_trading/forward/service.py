"""High-level forward-testing service and chronological daily orchestrator."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, time as datetime_time, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid

import pandas as pd

from quant_trading import config
from quant_trading.forward import analytics as forward_analytics, compatibility
from quant_trading.forward.execution import (
    AccountStateError,
    FORWARD_ENGINE_VERSION,
    RiskPolicy,
    SequenceAllocator,
    StrategyCompatibilityError,
    build_strategy_specs,
    cumulative_slippage,
    default_strategy_ids,
    engine_fingerprint,
    evaluate_and_execute,
    export_strategy_state,
    rebuild_account,
    snapshot_positions,
)
from fool.core.Stock import ProviderUnavailable, cache_path
from fool.core import corporate_actions
from quant_trading.forward.market import (
    MarketProfile,
    bars_to_frame,
    canonical_rows,
    completed_session_dates,
    get_market_profile,
    get_provider,
    load_canonical_frame,
    market_freshness,
    parse_as_of,
    validate_ohlcv,
)
from quant_trading.forward.store import (
    ForwardStore,
    canonical_json,
    utc_now,
)


INSTANCE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,63}$")
AUTO_BENCHMARK = object()


class ForwardTradingService:
    def __init__(
        self,
        database_path=None,
        market_database_path=None,
        catalog=None,
        settings_module=config,
        read_only=False,
    ):
        self.settings = settings_module
        self.store = ForwardStore(
            database_path
            or getattr(
                settings_module,
                "FORWARD_DATABASE_PATH",
                Path(settings_module.PROJECT_ROOT)
                / "data"
                / "forward_trading.db",
            ), read_only=read_only,
        )
        self.market_database_path = Path(
            market_database_path or settings_module.DATABASE_PATH
        ).resolve()
        self.catalog = self._normalize_catalog(catalog, settings_module)

    @staticmethod
    def _normalize_catalog(catalog, settings_module):
        if catalog is None:
            raw = {
                **settings_module.STOCK_DICTIONARY,
                **settings_module.INDEX_DICTIONARY,
            }
        else:
            raw = catalog
        normalized = {}
        for key, value in raw.items():
            if isinstance(value, str):
                normalized[key] = {
                    "product_key": key,
                    "symbol": value,
                    "table_name": key,
                }
            else:
                normalized[key] = {
                    "product_key": key,
                    "symbol": value.get("symbol") or value.get("index") or key,
                    "table_name": value.get("table_name") or key,
                }
        return normalized

    def _now_id(self):
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        return f"ft_{timestamp}_{uuid.uuid4().hex[:6]}"

    def _validate_instance_id(self, instance_id: str):
        if not INSTANCE_ID_PATTERN.fullmatch(instance_id):
            raise ValueError(
                "instance_id must be 3-64 characters using letters, digits, "
                "underscore or hyphen"
            )

    def _get_instance(self, instance_id: str):
        instance = self.store.get_instance(instance_id)
        if instance is None:
            raise KeyError(f"Forward-testing instance not found: {instance_id}")
        if instance.get("_json_errors"):
            raise AccountStateError(
                "Corrupted persisted instance JSON fields: "
                + ", ".join(instance["_json_errors"])
            )
        return instance

    def _profile_for(self, instance: dict) -> MarketProfile:
        return get_market_profile(
            instance["market"],
            instance.get("config", {}).get("market_profile"),
        )

    def create_instance(
        self,
        *,
        strategy_ids: list[str] | None = None,
        data_provider: str | None = None,
        stock_tags: dict | None = None,
        strategy_scopes: dict | None = None,
        parameter_overrides: dict | None = None,
        skip_invalid_history: bool = False,
        symbols: list[str] | None = None,
        market: str = "cn_a",
        market_overrides: dict | None = None,
        benchmark_key=AUTO_BENCHMARK,
        start_date=None,
        initial_capital: float = 100_000.0,
        commission: float | None = None,
        stamp_duty: float | None = None,
        slippage: float | None = None,
        settlement_mode: str | None = None,
        dividend_tax: str | None = None,
        signal_basis: str | None = None,
        risk: dict | None = None,
        instance_id: str | None = None,
        engine_settings: dict | None = None,
    ):
        identifier = instance_id or self._now_id()
        if not isinstance(skip_invalid_history, bool):
            raise ValueError("skip_invalid_history must be true or false")
        self._validate_instance_id(identifier)
        if self.store.get_instance(identifier) is not None:
            raise ValueError(f"Instance ID already exists: {identifier}")
        profile = get_market_profile(market, market_overrides)
        engine_defaults = dict(
            getattr(self.settings, "ENGINE_SETTINGS", {}) or {}
        )
        engine_settings = {**engine_defaults, **(engine_settings or {})}
        initial_capital = float(
            initial_capital
            if initial_capital is not None
            else engine_settings.get("cash", 100_000.0)
        )
        if initial_capital <= 0:
            raise ValueError("initial_capital must be positive")
        commission = float(
            engine_settings.get("commission", 0.0)
            if commission is None
            else commission
        )
        stamp_duty = float(
            engine_settings.get("stamp", 0.0)
            if stamp_duty is None
            else stamp_duty
        )
        slippage = float(
            engine_settings.get("slippage", 0.0)
            if slippage is None
            else slippage
        )
        if min(commission, stamp_duty, slippage) < 0:
            raise ValueError("Commission, stamp duty and slippage cannot be negative")
        settlement_mode = str(
            settlement_mode
            or engine_settings.get("mode")
            or "t+1"
        ).lower()
        if settlement_mode not in {"t+0", "t+1"}:
            raise ValueError("settlement_mode must be t+0 or t+1")
        risk_values = {
            "max_position_fraction": 1.0,
            "max_gross_exposure": 1.0,
            "max_open_positions": None,
            "lot_size": 100,
            "allow_leverage": False,
        }
        risk_values.update(risk or {})
        risk_policy = RiskPolicy(
            max_position_fraction=float(risk_values["max_position_fraction"]),
            max_gross_exposure=float(risk_values["max_gross_exposure"]),
            max_open_positions=(
                None
                if risk_values.get("max_open_positions") in {None, "", 0}
                else int(risk_values["max_open_positions"])
            ),
            lot_size=int(risk_values["lot_size"]),
            allow_leverage=bool(risk_values["allow_leverage"]),
        )
        risk_policy.validate()
        risk_values = {
            "max_position_fraction": risk_policy.max_position_fraction,
            "max_gross_exposure": risk_policy.max_gross_exposure,
            "max_open_positions": risk_policy.max_open_positions,
            "lot_size": risk_policy.lot_size,
            "allow_leverage": False,
        }

        selected_symbols = (
            [
                key
                for key in self.settings.STOCK_DICTIONARY
                if key in self.catalog
            ]
            if symbols is None
            else list(dict.fromkeys(str(item) for item in symbols))
        )
        if not selected_symbols:
            raise ValueError("At least one symbol is required")
        unknown_symbols = [item for item in selected_symbols if item not in self.catalog]
        if unknown_symbols:
            raise ValueError(f"Unknown products: {unknown_symbols}")

        if benchmark_key is AUTO_BENCHMARK:
            selected_benchmark = profile.benchmark_key
            if selected_benchmark not in self.catalog:
                selected_benchmark = None
        else:
            selected_benchmark = benchmark_key
        if selected_benchmark is not None:
            if selected_benchmark not in self.catalog:
                raise ValueError(f"Unknown benchmark product: {selected_benchmark}")
            if selected_benchmark in selected_symbols:
                raise ValueError("Benchmark must be separate from traded symbols")

        strategy_specs = build_strategy_specs(
            strategy_ids,
            parameter_overrides,
            self.settings,
        )
        from ..universe import eligibility

        data_provider = data_provider or getattr(self.settings, "DATA_PROVIDER", "yfinance")
        database = cache_path(self.market_database_path, data_provider)
        if not database.is_file():
            raise ValueError(f"No {data_provider} cache. Download the selected products before creating an account.")
        tags, scopes = eligibility(self.settings, stock_tags, strategy_scopes, product_keys=self.catalog)
        for spec in strategy_specs:
            spec["scope"] = scopes.get(spec["strategy_id"])
        local_now = parse_as_of(None, profile)
        start_value = (
            local_now.date().isoformat()
            if start_date is None
            else pd.Timestamp(start_date).date().isoformat()
        )

        product_rows = []
        bar_rows: dict[str, list[tuple]] = {}
        data_warnings = []
        for role, keys in (
            ("product", selected_symbols),
            (
                "benchmark",
                [selected_benchmark] if selected_benchmark else [],
            ),
        ):
            for key in keys:
                item = self.catalog[key]
                frame = load_canonical_frame(
                    database,
                    item["table_name"],
                )
                validation = validate_ohlcv(frame)
                if not validation.valid:
                    if role == "product":
                        # Only explicitly approved pre-start history can be omitted.
                        # Never guess between duplicates or suppress an account session.
                        dates = pd.to_datetime(frame.index, errors="coerce", format="mixed").tz_localize(None).normalize()
                        skipped = dates.difference(validation.frame.index)
                        if (not skip_invalid_history or validation.frame.empty
                                or dates.hasnans or dates.has_duplicates or skipped.empty
                                or skipped.max() >= pd.Timestamp(start_value)):
                            raise ValueError(f"Invalid canonical data for {key}: " + "; ".join(validation.errors))
                        data_warnings.append(
                            f"{key} excluded {len(skipped)} invalid pre-start bars on "
                            + ", ".join(skipped.strftime("%Y-%m-%d"))
                        )
                    else:
                        data_warnings.append(
                            f"Benchmark {key} contained invalid rows that were "
                            "excluded from valuation data: "
                            + "; ".join(validation.errors)
                        )
                rows = canonical_rows(validation.frame, source="instance_snapshot")
                bar_rows[key] = rows
                product_rows.append(
                    {
                        "product_key": key,
                        "symbol": item["symbol"],
                        "role": role,
                    }
                )

        dataset_digest = hashlib.sha256()
        for product in product_rows:
            key = product["product_key"]
            dataset_digest.update(key.encode("utf-8"))
            for row in bar_rows[key]:
                dataset_digest.update(row[0].encode("ascii"))
                dataset_digest.update(row[-1].encode("ascii"))
        dividend_tax = corporate_actions.validate_tax_policy(
            engine_settings.get("dividend_tax", "gross") if dividend_tax is None else dividend_tax,
            data_provider == "tushare",
        )
        if signal_basis is None:
            signal_basis = engine_settings.get("signal_basis", "provider")
        if signal_basis not in ("provider", "causal") or (signal_basis == "causal" and data_provider != "tushare"):
            raise ValueError("Causal signal basis requires raw TuShare equities")
        pinned_factors = {}
        pinned_actions = {}
        if data_provider == "tushare":
            if start_value < corporate_actions.COVERAGE_START:
                raise ValueError("Corporate-action coverage begins in 2000")
            for product in product_rows:
                if product["role"] != "product":
                    continue
                key = product["product_key"]
                latest = max((row[0] for row in bar_rows[key]), default=start_value)
                snap = corporate_actions.load_snapshot(database, product["symbol"], max(start_value, latest))
                pinned_actions[key] = snap.to_dict()
                dataset_digest.update(snap.digest.encode("ascii"))
                if signal_basis == "causal":
                    days = [row[0] for row in bar_rows[key]]
                    factors = corporate_actions.load_factors(database, product["symbol"], days)
                    pinned_factors[key] = dict(zip(days, factors.tolist()))
                    dataset_digest.update(factors.to_numpy().tobytes())
        dataset_version = dataset_digest.hexdigest()

        benchmark = (
            {
                "product_key": selected_benchmark,
                "symbol": self.catalog[selected_benchmark]["symbol"],
            }
            if selected_benchmark
            else None
        )
        assumptions = {
            "data_provider": data_provider,
            "stock_tags": {key: tags.get(key, []) for key in selected_symbols},
            "initial_capital": initial_capital,
            "commission": commission,
            "stamp_duty": stamp_duty,
            "slippage": slippage,
            "settlement_mode": settlement_mode,
            "dividend_tax": dividend_tax,
            "signal_basis": signal_basis,
            "risk": risk_values,
            "execution": {
                "timing": "existing_strategy_same_session",
                "daily_ohlc_policy": "existing_sizer_phase_and_priority",
                "partial_fills": False,
                "limit_order_assumption": "none",
                "leverage": False,
                "shorts": False,
            },
        }
        if pinned_factors:
            assumptions["signal_factors"] = pinned_factors
        if pinned_actions:
            assumptions["corporate_actions"] = pinned_actions
        configuration = {
            "strategy_specs": strategy_specs,
            "strategy_ids": [
                spec["strategy_id"] for spec in strategy_specs
            ],
            "market_profile": profile.as_dict(),
            "symbols": [
                {
                    "product_key": key,
                    "symbol": self.catalog[key]["symbol"],
                }
                for key in selected_symbols
            ],
            "benchmark": benchmark,
            "parameters": {
                spec["strategy_id"]: {
                    "functionparameter": deepcopy(spec["functionparameter"]),
                    "sizerparameter": deepcopy(spec["sizerparameter"]),
                }
                for spec in strategy_specs
            },
            "data_warnings": data_warnings,
            "skip_invalid_history": skip_invalid_history,
        }
        strategy_id = "+".join(
            spec["strategy_id"] for spec in strategy_specs
        )
        strategy_name = "+".join(
            spec["strategy_name"] for spec in strategy_specs
        )
        strategy_versions = ",".join(
            f"{spec['strategy_id']}@{spec['strategy_version']}"
            for spec in strategy_specs
        )
        created_at = utc_now()
        instance_record = {
            "instance_id": identifier,
            "strategy_id": strategy_id,
            "strategy_name": strategy_name,
            "strategy_version": strategy_versions,
            "strategy_specs_json": canonical_json(strategy_specs),
            "config_json": canonical_json(configuration),
            "assumptions_json": canonical_json(assumptions),
            "market": market,
            "symbols_json": canonical_json([item["product_key"] for item in product_rows if item["role"] == "product"]),
            "benchmark_json": canonical_json(benchmark) if benchmark else None,
            "start_date": start_value,
            "initial_capital": initial_capital,
            "status": "created",
            "processing_status": "idle",
            "last_processed_session": None,
            "last_successful_ingestion_at": created_at,
            "created_at": created_at,
            "updated_at": created_at,
            "engine_version": FORWARD_ENGINE_VERSION,
            "engine_identity_json": canonical_json(compatibility.current_identity()),
            "engine_revision": 0,
            "engine_fingerprint": engine_fingerprint(),
            "dataset_version": dataset_version,
            "cash": initial_capital,
            "reserved_cash": 0.0,
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "commissions": 0.0,
            "slippage_cost": 0.0,
            "equity": initial_capital,
            "positions_json": "[]",
            "strategy_state_json": "{}",
            "next_signal_sequence": 1,
            "next_order_sequence": 1,
            "next_execution_sequence": 1,
            "last_error": None,
        }
        self.store.insert_instance(instance_record, product_rows, bar_rows)
        return self._get_instance(identifier)

    def list_instances(self):
        return self.store.list_instances()

    def inspect_instance(self, instance_id: str, as_of=None):
        instance = self._get_instance(instance_id)
        profile = self._profile_for(instance)
        latest_dates = self.store.product_latest_dates(instance_id)
        benchmark_key = (
            instance.get("benchmark") or {}
        ).get("product_key")
        latest_market_date = None
        if benchmark_key in latest_dates:
            latest_market_date = latest_dates[benchmark_key]["latest_date"]
        elif latest_dates:
            latest_market_date = max(
                item["latest_date"] for item in latest_dates.values()
            )
        freshness = market_freshness(
            latest_market_date,
            instance.get("last_successful_ingestion_at"),
            profile,
            as_of,
        )
        sessions = self.store.list_sessions(instance_id)
        next_sessions = self._remaining_session_dates(instance, as_of)
        return {
            **instance,
            "engine_compatibility": compatibility.assess_compatibility(instance),
            "products": self.store.get_products(instance_id),
            "freshness": freshness,
            "sessions": sessions,
            "next_available_session": next_sessions[0] if next_sessions else None,
            "remaining_available_sessions": len(next_sessions),
            "counts": {
                "signals": len(self.store.list_signals(instance_id)),
                "orders": len(self.store.list_orders(instance_id)),
                "executions": len(self.store.list_executions(instance_id)),
                "snapshots": len(self.store.list_snapshots(instance_id)),
                "corrections": len(self.store.list_corrections(instance_id)),
            },
        }

    def plan_engine_upgrade(self, instance_id):
        self._validate_instance_id(instance_id)
        return self.store.plan_engine_upgrade(instance_id)

    def apply_engine_upgrade(self, instance_id, *, transition_id, expected_old_fingerprint,
                             expected_new_fingerprint, expected_checkpoint, confirmed, reason):
        self._validate_instance_id(instance_id)
        return self.store.apply_engine_upgrade(
            instance_id, transition_id=transition_id, expected_old_fingerprint=expected_old_fingerprint,
            expected_new_fingerprint=expected_new_fingerprint, expected_checkpoint=expected_checkpoint,
            confirmed=confirmed, reason=reason)

    def start_instance(self, instance_id: str, as_of=None):
        return self._transition(instance_id, "active", {"created", "stopped"})

    def pause_instance(self, instance_id: str, as_of=None):
        return self._transition(instance_id, "paused", {"active"})

    def resume_instance(self, instance_id: str, as_of=None):
        return self._transition(instance_id, "active", {"paused", "stopped"})

    def stop_instance(self, instance_id: str, as_of=None):
        return self._transition(
            instance_id,
            "stopped",
            {"created", "active", "paused"},
        )

    def archive_instance(self, instance_id: str, as_of=None):
        instance = self._get_instance(instance_id)
        if instance["status"] == "active":
            raise ValueError("Pause or stop the instance before archiving it")
        return self._transition(
            instance_id,
            "archived",
            {"created", "paused", "stopped"},
        )

    def _transition(self, instance_id: str, target: str, sources: set[str]):
        instance = self._get_instance(instance_id)
        if instance["status"] not in sources:
            raise ValueError(
                f"Cannot move instance from {instance['status']} to {target}"
            )
        self.store.update_instance(
            instance_id,
            status=target,
            processing_status="idle" if target != "active" else instance["processing_status"],
            updated_at=utc_now(),
            last_error=None,
        )
        return self._get_instance(instance_id)

    def _catalog_products(self, product_keys):
        output = []
        for key in product_keys:
            if key not in self.catalog:
                raise KeyError(f"Unknown product: {key}")
            item = self.catalog[key]
            output.append(
                {
                    "product_key": key,
                    "symbol": item["symbol"],
                    "table_name": item["table_name"],
                }
            )
        return output

    def sync_instance_data(self, instance_id: str, as_of=None):
        instance = self._get_instance(instance_id)
        profile = self._profile_for(instance)
        local_now = parse_as_of(as_of, profile)
        product_keys = [item["product_key"] for item in self.store.get_products(instance_id)]
        products = self._catalog_products(product_keys)
        return self.store.sync_from_canonical(
            instance_id,
            cache_path(self.market_database_path, instance["assumptions"].get("data_provider", "yfinance")),
            products,
            as_of_date=local_now.date().isoformat(),
        )

    def ingest_market(
        self,
        market: str = "cn_a",
        provider_name: str = "cached",
        product_keys: list[str] | None = None,
        as_of=None,
        market_overrides: dict | None = None,
        cached_provider: str = "yfinance",
    ):
        profile = get_market_profile(market, market_overrides)
        provider = get_provider(provider_name, index_keys=self.settings.INDEX_DICTIONARY)
        database = self.market_database_path
        if provider.name == "cached":
            database = cache_path(database, cached_provider)
        keys = (
            list(self.catalog)
            if product_keys is None
            else list(dict.fromkeys(product_keys))
        )
        local_now = parse_as_of(as_of, profile)
        target_end = local_now.date().isoformat()
        run_id = self.store.create_ingestion_run(market, provider.name)
        errors = []
        warnings = []
        updated = 0
        rows_added = 0
        latest_dates = []
        completed = 0
        for key in keys:
            if key not in self.catalog:
                error = f"Unknown product: {key}"
                errors.append(f"{key}: {error}")
                self.store.upsert_ingestion_product(
                    market=market,
                    product_key=key,
                    symbol="",
                    provider=provider.name,
                    last_available_date=None,
                    last_successful_ingestion=None,
                    row_count=0,
                    error=error,
                )
                continue
            item = self.catalog[key]
            try:
                result = provider.update(
                    product_key=key,
                    symbol=item["symbol"],
                    database_path=database,
                    target_end=target_end,
                )
                completed += 1
                updated += int(bool(result.get("updated")))
                rows_added += int(result.get("rows_added") or 0)
                if result.get("latest_date"):
                    latest_dates.append(result["latest_date"])
                if result.get("warning"):
                    warnings.append(f"{key}: {result['warning']}")
                self.store.upsert_ingestion_product(
                    market=market,
                    product_key=key,
                    symbol=item["symbol"],
                    provider=provider.name,
                    last_available_date=result.get("latest_date"),
                    last_successful_ingestion=utc_now(),
                    row_count=int(result.get("rows_after") or 0),
                    error=result.get("warning"),
                )
            except Exception as error:
                message = f"{type(error).__name__}: {error}"
                errors.append(f"{key}: {message}")
                self.store.upsert_ingestion_product(
                    market=market,
                    product_key=key,
                    symbol=item["symbol"],
                    provider=provider.name,
                    last_available_date=None,
                    last_successful_ingestion=None,
                    row_count=0,
                    error=message,
                )
                if isinstance(error, ProviderUnavailable):
                    break
        if not errors:
            status = "completed_with_warnings" if warnings else "completed"
        elif not completed:
            status = "failed"
        else:
            status = "partial"
        messages = [*errors[:8], *warnings[:8]]
        latest_market = max(latest_dates) if latest_dates else None
        self.store.finish_ingestion_run(
            run_id,
            status=status,
            symbols_total=len(keys),
            symbols_updated=updated,
            rows_added=rows_added,
            latest_market_timestamp=latest_market,
            message="; ".join(messages) if messages else None,
        )
        return {
            "ingestion_run_id": run_id,
            "market": market,
            "provider": provider.name,
            "status": status,
            "symbols_total": len(keys),
            "symbols_updated": updated,
            "rows_added": rows_added,
            "latest_market_timestamp": latest_market,
            "errors": errors,
            "warnings": warnings,
        }

    def _remaining_session_dates(self, instance: dict, as_of=None):
        profile = self._profile_for(instance)
        benchmark_key = (instance.get("benchmark") or {}).get("product_key")
        available = self.store.session_dates(
            instance["instance_id"],
            benchmark_key=benchmark_key,
            start_date=instance["start_date"],
            after_date=instance.get("last_processed_session"),
        )
        return completed_session_dates(available, profile, as_of)

    def process_next_session(
        self,
        instance_id: str,
        *,
        provider_name: str | None = None,
        as_of=None,
        market_overrides: dict | None = None,
    ):
        instance = self._get_instance(instance_id)
        if instance["status"] != "active":
            raise ValueError(
                "Instance is not active. Start or resume it before processing."
            )
        if instance["status"] == "archived":
            raise ValueError("Archived instances are read-only")
        review = compatibility.assess_compatibility(instance)
        if review.get("strategy_error"):
            return dict(status="failed", instance_id=instance_id,
                        error=f"StrategyCompatibilityError: {review['reason']}")
        if engine_fingerprint() != instance["engine_fingerprint"] or not review["can_process"]:
            raise StrategyCompatibilityError(review["reason"])
        if provider_name and provider_name not in {"cached", "cache", "offline"}:
            pinned = instance["assumptions"].get("data_provider", "yfinance")
            if get_provider(provider_name).name != pinned:
                raise ValueError(f"This account uses {pinned}. Create a new account to switch provider.")
            product_keys = [
                item["product_key"]
                for item in self.store.get_products(instance_id)
            ]
            ingestion = self.ingest_market(
                instance["market"],
                provider_name,
                product_keys=product_keys,
                as_of=as_of,
                market_overrides=market_overrides
                or instance.get("config", {}).get("market_profile"),
            )
            if ingestion["errors"]:
                raise ValueError("Refresh failed. " + "; ".join(ingestion["errors"][:3]))
        self.sync_instance_data(instance_id, as_of=as_of)
        refreshed = self._get_instance(instance_id)
        if (refreshed["engine_revision"] != instance["engine_revision"]
                or not compatibility.assess_compatibility(refreshed)["can_process"]):
            raise StrategyCompatibilityError("Engine changed during sync. Retry from a fresh account view.")
        instance = refreshed
        remaining = self._remaining_session_dates(instance, as_of)
        if not remaining:
            profile = self._profile_for(instance)
            latest_dates = self.store.product_latest_dates(instance_id)
            benchmark_key = (instance.get("benchmark") or {}).get("product_key")
            latest_date = (
                latest_dates.get(benchmark_key, {}).get("latest_date")
                if benchmark_key
                else max(
                    (
                        item["latest_date"]
                        for item in latest_dates.values()
                    ),
                    default=None,
                )
            )
            freshness = market_freshness(
                latest_date,
                instance.get("last_successful_ingestion_at"),
                profile,
                as_of,
            )
            return {
                "status": "no_due_sessions",
                "instance_id": instance_id,
                "last_processed_session": instance.get("last_processed_session"),
                "freshness": freshness,
            }
        trading_date = remaining[0]
        return self._process_session(
            instance,
            trading_date,
            as_of=as_of,
        )

    def _process_session(self, instance: dict, trading_date: str, *, as_of=None):
        instance_id = instance["instance_id"]
        profile = self._profile_for(instance)
        owner = (
            f"pid:{os.getpid()}:thread:{threading.get_ident()}:"
            f"{uuid.uuid4().hex[:8]}"
        )
        claimed, _ = self.store.claim_session(
            instance_id,
            trading_date,
            owner,
            expected=instance,
        )
        if not claimed:
            existing = self.store.get_session(instance_id, trading_date)
            return {
                "status": "completed",
                "already_processed": True,
                "instance_id": instance_id,
                "trading_date": trading_date,
                "report": existing.get("report"),
            }
        def phase(name):
            self.store.session_phase(instance_id, trading_date, owner, name)

        started = time.perf_counter()
        try:
            phase("validating_data")
            products = self.store.get_products(instance_id)
            product_keys = [
                item["product_key"]
                for item in products
                if item["role"] == "product"
            ]
            bars_by_product = self.store.load_market_bars(
                instance_id,
                through_date=trading_date,
            )
            presence = self.store.products_with_bars_on_date(
                instance_id,
                trading_date,
            )
            missing = sorted(set(product_keys) - presence)
            if missing:
                message = (
                    f"Waiting for complete market data on {trading_date}; "
                    f"missing: {', '.join(missing)}"
                )
                self.store.mark_session(
                    instance_id,
                    trading_date,
                    "waiting_data",
                    owner=owner,
                    error=message,
                    processing_status="waiting_for_market_data",
                )
                return {
                    "status": "waiting_data",
                    "instance_id": instance_id,
                    "trading_date": trading_date,
                    "message": message,
                }
            for product_key in product_keys:
                if product_key not in bars_by_product:
                    continue
                validation = validate_ohlcv(
                    bars_to_frame(bars_by_product[product_key])
                )
                if not validation.valid:
                    raise ValueError(
                        f"Pinned market data validation failed for {product_key}: "
                        + "; ".join(validation.errors)
                    )

            close = datetime_time.fromisoformat(profile.close_time)
            from zoneinfo import ZoneInfo

            close_at = datetime.combine(
                pd.Timestamp(trading_date).date(),
                close,
                tzinfo=ZoneInfo(profile.timezone),
            )
            data_timestamp = close_at.isoformat()

            phase("evaluating_strategy")
            prior_executions = self.store.list_executions(instance_id)
            updated_assumptions = None
            if instance["assumptions"].get("data_provider") == "tushare":
                pinned = instance["assumptions"].get("corporate_actions")
                if not pinned:
                    raise AccountStateError("Raw account has no pinned corporate actions; create a new account")
                new_pinned = dict(pinned)
                factors = instance["assumptions"].get("signal_factors", {})
                extended = dict(factors)
                db = cache_path(self.market_database_path, "tushare")
                for item in products:
                    if item["role"] != "product":
                        continue
                    key = item["product_key"]
                    if instance["assumptions"].get("signal_basis") == "causal":
                        missing_days = [row["date"] for row in bars_by_product[key] if row["date"] not in factors[key]]
                        if missing_days:
                            if min(missing_days) <= (instance.get("last_processed_session") or ""):
                                raise AccountStateError("Missing previously processed adjustment factor")
                            extra = corporate_actions.load_factors(db, item["symbol"], missing_days)
                            extended[key] = {**factors[key], **dict(zip(missing_days, extra.tolist()))}
                    old = corporate_actions.ActionSnapshot.from_dict(pinned[key])
                    if old.through >= trading_date:
                        continue
                    new = corporate_actions.load_snapshot(db, item["symbol"], trading_date)
                    processed = instance.get("last_processed_session")
                    if processed:
                        prior = [event for event in old.events if event.record_date <= processed]
                        current = [event for event in new.events if event.record_date <= processed]
                        if prior != current:
                            raise AccountStateError("Corporate-action correction conflicts with processed history")
                    new_pinned[key] = new.to_dict()
                if new_pinned != pinned or extended != factors:
                    updated_assumptions = {**instance["assumptions"], "corporate_actions": new_pinned,
                                           "signal_factors": extended}
                    instance = {**instance, "assumptions": updated_assumptions}
            account = rebuild_account(
                instance,
                products,
                bars_by_product,
                prior_executions,
                trading_date,
            )
            allocator = SequenceAllocator(
                instance_id=instance_id,
                next_signal=int(instance["next_signal_sequence"]),
                next_order=int(instance["next_order_sequence"]),
                next_execution=int(instance["next_execution_sequence"]),
            )
            evaluated = evaluate_and_execute(
                account,
                instance,
                trading_date,
                allocator,
                phase_callback=phase,
            )

            phase("updating_portfolio")
            all_executions = [*prior_executions, *evaluated.executions]
            account.portfolio.after_session(trading_date)
            account.portfolio.record_equity(pd.Timestamp(trading_date))
            equity_row = account.portfolio.equity_curve.loc[
                pd.Timestamp(trading_date)
            ]
            ending_equity = float(equity_row["portfolio_value"])
            cash = float(equity_row["cash"])
            position_value = float(equity_row["position_value"])
            prior_snapshots = self.store.list_snapshots(instance_id)
            start_equity = (
                float(prior_snapshots[-1]["ending_equity"])
                if prior_snapshots
                else float(instance["initial_capital"])
            )
            daily_pnl = ending_equity - start_equity
            daily_return = daily_pnl / start_equity if start_equity else 0.0
            peak = max(
                [
                    float(item["ending_equity"])
                    for item in prior_snapshots
                ]
                + [float(instance["initial_capital"]), ending_equity]
            )
            drawdown = ending_equity / peak - 1.0 if peak else 0.0
            realized = float(account.portfolio.total_realized_profit)
            unrealized = sum(
                float(account.portfolio.transactions.loc[stock, "unrealizedprofit"])
                for stock in account.portfolio.stocks
                if int(stock.getheldvolume()) > 0
            )
            pending_value, pending_basis = account.portfolio.pending_bonus_value(pd.Timestamp(trading_date))
            unrealized += pending_value - pending_basis
            commission_cost = float(account.portfolio.commissioncost)
            slippage_cost = cumulative_slippage(all_executions)
            positions, position_summary = snapshot_positions(
                account,
                all_executions,
                trading_date,
            )
            open_positions = len(positions)
            exposure = position_value / ending_equity if ending_equity else 0.0
            trades, _, _ = forward_analytics.derive_forward_trades(
                instance,
                all_executions,
                account.portfolio.dividend_ledger.records if account.portfolio.dividend_ledger else (),
            )
            provenance = {
                "engine_version": instance["engine_version"],
                "engine_fingerprint": instance["engine_fingerprint"],
                "engine_revision": instance["engine_revision"],
                "engine_identity": compatibility.current_identity(),
                "engine_effective_after": self.store.engine_boundary(instance_id),
            }
            snapshot = {
                "trading_date": trading_date,
                "data_timestamp": data_timestamp,
                "start_equity": start_equity,
                "ending_equity": ending_equity,
                "cash": cash,
                "position_value": position_value,
                "daily_pnl": daily_pnl,
                "daily_return": daily_return,
                "realized_pnl": realized,
                "unrealized_pnl": unrealized,
                "cumulative_commissions": commission_cost,
                "cumulative_slippage": slippage_cost,
                "open_positions": open_positions,
                "trades": len(trades),
                "exposure": exposure,
                "drawdown": drawdown,
                "cumulative_return": (
                    ending_equity / float(instance["initial_capital"]) - 1.0
                    if float(instance["initial_capital"])
                    else 0.0
                ),
                "payload": {
                    **provenance,
                    "dataset_version": instance["dataset_version"],
                    "signal_count": len(evaluated.signals),
                    "order_count": len(evaluated.orders),
                    "execution_count": len(evaluated.executions),
                    "dividend_tax": instance["assumptions"].get("dividend_tax", "gross"),
                    "dividend_receivable": account.portfolio.dividend_receivable,
                    "pending_bonus_value": pending_value,
                    "corporate_actions": [
                        item for item in account.portfolio.dividend_ledger.records
                        if (instance.get("last_processed_session") or "") < item["date"] <= trading_date
                    ] if account.portfolio.dividend_ledger else [],
                    "corporate_action_source": {
                        key: corporate_actions.ActionSnapshot.from_dict(value).digest
                        for key, value in instance["assumptions"].get("corporate_actions", {}).items()
                    },
                    "market_data_fingerprints": {
                        key: next(
                            (
                                row["fingerprint"]
                                for row in rows
                                if row["date"] == trading_date
                            ),
                            None,
                        )
                        for key, rows in bars_by_product.items()
                    },
                },
            }
            processing_ms = (time.perf_counter() - started) * 1000.0
            report = forward_analytics.build_daily_report(
                instance,
                snapshot,
                positions,
                evaluated.signals,
                evaluated.orders,
                evaluated.executions,
                trades,
                processing_ms=processing_ms,
                data_timestamp=data_timestamp,
            )
            report.update(provenance)
            now = utc_now()
            instance_updates = {
                "processing_status": "completed",
                "last_processed_session": trading_date,
                "last_successful_ingestion_at": now,
                "cash": cash,
                "reserved_cash": 0.0,
                "realized_pnl": realized,
                "unrealized_pnl": unrealized,
                "commissions": commission_cost,
                "slippage_cost": slippage_cost,
                "equity": ending_equity,
                "positions_json": canonical_json(position_summary),
                "strategy_state_json": canonical_json(
                    export_strategy_state(account)
                ),
                "next_signal_sequence": allocator.next_signal,
                "next_order_sequence": allocator.next_order,
                "next_execution_sequence": allocator.next_execution,
                "last_error": None,
            }
            if updated_assumptions is not None:
                instance_updates["assumptions_json"] = canonical_json(updated_assumptions)
            phase("writing_records")
            committed = self.store.commit_session(
                instance_id,
                trading_date,
                owner=owner,
                signals=evaluated.signals,
                orders=evaluated.orders,
                order_events=evaluated.order_events,
                executions=evaluated.executions,
                snapshot=snapshot,
                positions=positions,
                report=report,
                instance_updates=instance_updates,
                processing_ms=processing_ms,
                data_timestamp=data_timestamp,
            )
            if not committed:
                existing = self.store.get_session(instance_id, trading_date)
                return {
                    "status": "completed",
                    "already_processed": True,
                    "instance_id": instance_id,
                    "trading_date": trading_date,
                    "report": existing.get("report"),
                }
            return {
                "status": "completed",
                "already_processed": False,
                "instance_id": instance_id,
                "trading_date": trading_date,
                "signals": len(evaluated.signals),
                "orders": len(evaluated.orders),
                "executions": len(evaluated.executions),
                "snapshot": snapshot,
                "report": report,
            }
        except Exception as error:
            message = f"{type(error).__name__}: {error}"
            try:
                self.store.mark_session(
                    instance_id,
                    trading_date,
                    "failed",
                    owner=owner,
                    error=message,
                    processing_status="failed",
                )
            except Exception:
                pass
            return {
                "status": "failed",
                "instance_id": instance_id,
                "trading_date": trading_date,
                "error": message,
            }

    def catch_up(
        self,
        instance_id: str,
        *,
        provider_name: str | None = None,
        as_of=None,
        max_sessions: int | None = None,
        market_overrides: dict | None = None,
    ):
        results = []
        first = True
        while max_sessions is None or len(results) < int(max_sessions):
            try:
                result = self.process_next_session(
                    instance_id,
                    provider_name=provider_name if first else None,
                    as_of=as_of,
                    market_overrides=market_overrides,
                )
            except StrategyCompatibilityError as error:
                results.append(dict(status="blocked", instance_id=instance_id, error=str(error)))
                break
            first = False
            if result["status"] == "completed" and result.get("already_processed"):
                break
            if result["status"] == "no_due_sessions":
                break
            results.append(result)
            if result["status"] != "completed":
                break
        return results

    def run_due(
        self,
        *,
        provider_name: str = "cached",
        as_of=None,
    ):
        active = [
            item
            for item in self.store.list_instances()
            if item["status"] == "active"
        ]
        ingestion = []
        requested = get_provider(provider_name).name
        if requested != "cached":
            active = [item for item in active
                      if item["assumptions"].get("data_provider", "yfinance") == requested]
        runs = []
        eligible = []
        for instance in active:
            review = compatibility.assess_compatibility(instance)
            if review["can_process"]:
                eligible.append(instance)
            else:
                runs.append(dict(instance_id=instance["instance_id"], results=[], completed_sessions=0,
                                 final_status="blocked", error=review["reason"]))
        active = eligible
        by_market: dict[tuple[str, str], set[str]] = {}
        for instance in active:
            pinned = instance["assumptions"].get("data_provider", "yfinance")
            keys = by_market.setdefault((instance["market"], pinned), set())
            for product in self.store.get_products(instance["instance_id"]):
                keys.add(product["product_key"])
        for (market, pinned), keys in by_market.items():
            overrides = None
            for instance in active:
                if instance["market"] == market and instance["assumptions"].get("data_provider", "yfinance") == pinned:
                    overrides = instance.get("config", {}).get("market_profile")
                    break
            ingestion.append(
                self.ingest_market(
                    market,
                    provider_name,
                    product_keys=sorted(keys),
                    cached_provider=pinned,
                    as_of=as_of,
                    market_overrides=overrides,
                )
            )
        for instance in active:
            results = self.catch_up(
                instance["instance_id"],
                as_of=as_of,
            )
            runs.append(
                {
                    "instance_id": instance["instance_id"],
                    "results": results,
                    "completed_sessions": sum(
                        item["status"] == "completed" for item in results
                    ),
                    "final_status": (
                        results[-1]["status"] if results else "no_due_sessions"
                    ),
                }
            )
        return {"ingestion": ingestion, "instances": runs}

    def list_signals(self, instance_id: str, trading_date=None):
        self._get_instance(instance_id)
        return self.store.list_signals(instance_id, trading_date)

    def list_orders(self, instance_id: str, trading_date=None, status=None):
        self._get_instance(instance_id)
        return self.store.list_orders(instance_id, trading_date, status)

    def list_executions(self, instance_id: str, trading_date=None):
        self._get_instance(instance_id)
        return self.store.list_executions(instance_id, trading_date)

    def list_sessions(self, instance_id: str):
        self._get_instance(instance_id)
        return self.store.list_sessions(instance_id)

    def positions(self, instance_id: str, trading_date=None):
        self._get_instance(instance_id)
        if trading_date is None:
            snapshots = self.store.list_snapshots(instance_id)
            if not snapshots:
                return []
            trading_date = snapshots[-1]["trading_date"]
        return self.store.list_position_snapshots(instance_id, trading_date)

    def trades(self, instance_id: str):
        instance = self._get_instance(instance_id)
        trades, _, _ = forward_analytics.derive_forward_trades(
            instance,
            self.store.list_executions(instance_id),
            [event for snap in self.store.list_snapshots(instance_id)
             for event in (snap.get("payload") or {}).get("corporate_actions", [])],
        )
        return trades

    def _benchmark_bars(self, instance: dict):
        benchmark = instance.get("benchmark") or {}
        key = benchmark.get("product_key")
        if not key:
            return None, None
        rows = self.store.load_market_bars(instance["instance_id"]).get(key, [])
        return rows, key

    def analytics(self, instance_id: str, as_of=None):
        instance = self._get_instance(instance_id)
        snapshots = self.store.list_snapshots(instance_id)
        executions = self.store.list_executions(instance_id)
        benchmark_bars, benchmark_key = self._benchmark_bars(instance)
        benchmark = forward_analytics.benchmark_comparison(
            snapshots,
            benchmark_bars,
            benchmark_key,
        )
        return forward_analytics.performance_metrics(
            instance,
            snapshots,
            executions,
            benchmark,
        )

    def report(self, instance_id: str, trading_date=None, as_of=None):
        self._get_instance(instance_id)
        sessions = self.store.list_sessions(instance_id)
        if trading_date is not None:
            session = next(
                (
                    item
                    for item in sessions
                    if item["trading_date"] == str(trading_date)[:10]
                ),
                None,
            )
            if session is None or not session.get("report"):
                raise KeyError(
                    f"No completed report for {instance_id} on {trading_date}"
                )
            return session["report"]
        return [
            item["report"]
            for item in sessions
            if item.get("report")
        ]

    def engine_history(self, instance_id):
        """Public provenance excludes private backup paths and checkpoint tokens."""
        events = self.store.engine_upgrades(instance_id)
        if not events:
            return []
        sessions = self.store.list_sessions(instance_id)
        history = []
        for event in events:
            review = event["details"]["review"]
            first = next((row["trading_date"] for row in sessions
                          if row["status"] == "completed" and row["claim_revision"] == event["revision"]), None)
            history.append({
                **{k: event[k] for k in ("event_id", "revision", "recorded_at", "effective_after")},
                **{k: review[k] for k in ("transition_id", "classification", "old_version", "new_version",
                                          "old_fingerprint", "new_fingerprint", "strategies")},
                "first_completed_session": first,
                "reason": event["details"]["reason"],
            })
        return history

    def export_instance(self, instance_id: str, output_directory=None):
        instance = self._get_instance(instance_id)
        directory = Path(
            output_directory
            or (
                self.settings.PROJECT_ROOT
                / "backtest_results"
                / "forward_exports"
                / instance_id
            )
        )
        return forward_analytics.write_export(
            directory,
            instance=instance,
            sessions=self.store.list_sessions(instance_id),
            signals=self.store.list_signals(instance_id),
            orders=self.store.list_orders(instance_id),
            executions=self.store.list_executions(instance_id),
            snapshots=self.store.list_snapshots(instance_id),
            positions=self.store.list_position_snapshots(instance_id),
            analytics=self.analytics(instance_id),
            corrections=self.store.list_corrections(instance_id),
            engine_history=self.engine_history(instance_id),
        )

    def clone_instance(
        self,
        instance_id: str,
        *,
        config_only: bool = False,
        new_start_date=None,
        instance_id_override: str | None = None,
    ):
        source = self._get_instance(instance_id)
        target_id = instance_id_override or self._now_id()
        self._validate_instance_id(target_id)
        if self.store.get_instance(target_id) is not None:
            raise ValueError(f"Instance ID already exists: {target_id}")
        if config_only:
            specs = source["strategy_specs"]
            parameter_overrides = {
                spec["strategy_id"]: {
                    "functionparameter": deepcopy(spec["functionparameter"]),
                    "sizerparameter": deepcopy(spec["sizerparameter"]),
                }
                for spec in specs
            }
            assumptions = source["assumptions"]
            benchmark = source.get("benchmark")
            return self.create_instance(
                strategy_ids=[spec["strategy_id"] for spec in specs],
                parameter_overrides=parameter_overrides,
                symbols=list(source["symbols"]),
                data_provider=assumptions.get("data_provider", "yfinance"),
                stock_tags={key: assumptions.get("stock_tags", {}).get(key, []) for key in source["symbols"]},
                strategy_scopes={spec["strategy_id"]: spec.get("scope") for spec in specs},
                market=source["market"],
                market_overrides=source["config"].get("market_profile"),
                benchmark_key=(
                    benchmark.get("product_key")
                    if benchmark
                    else None
                ),
                start_date=new_start_date or source["start_date"],
                initial_capital=float(assumptions["initial_capital"]),
                commission=float(assumptions["commission"]),
                stamp_duty=float(assumptions["stamp_duty"]),
                slippage=float(assumptions["slippage"]),
                settlement_mode=assumptions["settlement_mode"],
                dividend_tax=assumptions.get("dividend_tax", "gross"),
                signal_basis=assumptions.get("signal_basis", "provider"),
                risk=assumptions["risk"],
                instance_id=target_id,
            )
        now = utc_now()
        self.store.clone_instance(
            instance_id,
            {
                "instance_id": target_id,
                "status": "paused",
                "processing_status": "idle",
                "created_at": now,
                "updated_at": now,
                "last_error": None,
            },
        )
        return self._get_instance(target_id)

    def compare_instances(self, instance_ids: list[str]):
        unique = list(dict.fromkeys(instance_ids))
        if not unique:
            raise ValueError("At least one instance ID is required")
        output = []
        series: dict[str, dict[str, float]] = {}
        for instance_id in unique:
            instance = self._get_instance(instance_id)
            snapshots = self.store.list_snapshots(instance_id)
            analytics = self.analytics(instance_id)
            output.append(
                {
                    "instance_id": instance_id,
                    "strategy_id": instance["strategy_id"],
                    "start_date": instance["start_date"],
                    "last_processed_session": instance.get(
                        "last_processed_session"
                    ),
                    "engine_history": self.engine_history(instance_id),
                    "sample": analytics["sample"],
                    "metrics": analytics["metrics"],
                    "warnings": analytics["warnings"],
                }
            )
            initial = float(instance["initial_capital"])
            for snapshot in snapshots:
                series.setdefault(snapshot["trading_date"], {})[
                    instance_id
                ] = (
                    float(snapshot["ending_equity"]) / initial - 1.0
                    if initial
                    else 0.0
                )
        points = [
            {"date": day, "cumulative_returns": values}
            for day, values in sorted(series.items())
        ]
        return {
            "instances": output,
            "series": points,
            "method": (
                "Cumulative simple returns from each account's own initial "
                "capital. Compare equivalent date ranges; different start "
                "dates are shown explicitly."
            ),
        }

    def compare_backtest(self, instance_id: str, *, end_date=None):
        from quant_trading.forward.comparison import (
            compare_with_reference_backtest,
        )

        return compare_with_reference_backtest(
            self,
            instance_id,
            end_date=end_date,
        )

    def compare_saved_backtest(self, instance_id: str, run_id: str):
        from quant_trading.forward.comparison import compare_with_saved_run

        return compare_with_saved_run(self, instance_id, run_id)
