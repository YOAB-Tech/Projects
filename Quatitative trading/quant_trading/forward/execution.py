"""Adapters that reuse the existing strategy and portfolio execution engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib import import_module
import hashlib
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from fool.analysis import Indicators
from fool.core import Portfolio, Stock, corporate_actions
from fool.strategy import Sizer
from fool.utils import Helper
from quant_trading import config
from quant_trading.forward.market import bars_to_frame
from quant_trading.strategies import (
    canonical_strategy_name,
    normalize_strategy_configuration,
)


FORWARD_ENGINE_VERSION = "1.0.0"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENGINE_COMPONENT_PATHS = (
    "fool/core/Portfolio.py",
    "fool/core/corporate_actions.py",
    "fool/core/Stock.py",
    "fool/strategy/Strategy.py",
    "fool/strategy/Sizer.py",
    "fool/analysis/Indicators.py",
    "fool/analysis/IndicatorFunctions.py",
)
EXECUTION_TIMING_EXISTING = "existing_strategy_same_session"


class AccountStateError(RuntimeError):
    """Persisted account checkpoints do not reconcile with replayable fills."""


class StrategyCompatibilityError(RuntimeError):
    """A running instance no longer matches its frozen implementation."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _source_fingerprint(source: str) -> str:
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def strategy_fingerprint(strategy_class) -> str:
    return _source_fingerprint(inspect.getsource(strategy_class))


def engine_fingerprint() -> str:
    digest = hashlib.sha256()
    for relative in ENGINE_COMPONENT_PATHS:
        path = PROJECT_ROOT / relative
        digest.update(relative.encode("utf-8"))
        source = path.read_text(encoding="utf-8")
        digest.update(
            source.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        )
    return digest.hexdigest()


def available_strategy_classes(settings_module=config) -> dict[str, type]:
    return {
        strategy_class.__name__: strategy_class
        for strategy_class in settings_module.ALL_STRATEGIES
    }


def strategy_catalog(settings_module=config):
    return [
        {
            "strategy_id": strategy_class.__name__,
            "strategy_name": getattr(
                strategy_class,
                "name",
                strategy_class.__name__,
            ),
            "strategy_version": str(
                getattr(strategy_class, "version", "1")
            ),
            "phase": getattr(strategy_class, "phase", "entry"),
            "priority": getattr(strategy_class, "priority", 0),
            "class_path": (
                f"{strategy_class.__module__}.{strategy_class.__qualname__}"
            ),
            "fingerprint": strategy_fingerprint(strategy_class),
            "functionparameter": dict(
                getattr(strategy_class, "functionparameter", {})
            ),
            "sizerparameter": dict(
                getattr(strategy_class, "sizerparameter", {})
            ),
        }
        for strategy_class in settings_module.ALL_STRATEGIES
    ]


def strategy_compatibility_report(settings_module=config):
    """Document how each registered strategy maps to incremental daily runs."""
    notes = {
        "TakeProfitStrategy": {
            "state": "Persisted stock attribute target_price; advanced by on_fill.",
            "warmup": "None beyond visible daily history.",
        },
        "SwingLevelBreakoutStrategy": {
            "state": "Derived signal cache rebuilt deterministically from the visible prefix.",
            "warmup": "effective_span plus pivot_width completed bars.",
        },
        "DownGapBreakoutStrategy": {
            "state": "Derived gap cache rebuilt deterministically from the visible prefix.",
            "warmup": "effective_span completed bars.",
        },
    }
    output = []
    for item in strategy_catalog(settings_module):
        strategy_id = item["strategy_id"]
        note = notes.get(
            strategy_id,
            {
                "state": "Stateless across sessions; portfolio holdings come from replayed fills.",
                "warmup": "Indicator requirements over the visible daily prefix.",
            },
        )
        output.append(
            {
                **item,
                "incremental_compatible": True,
                "integration": "existing Strategy + CaptureSizer + original Sizer.operate",
                "execution_timing": EXECUTION_TIMING_EXISTING,
                "persistent_state": note["state"],
                "warmup": note["warmup"],
                "future_isolation": (
                    "Stock frames are truncated through the processed session; "
                    "tomorrow's bars are never loaded."
                ),
            }
        )
    return output


def default_strategy_ids(settings_module=config) -> list[str]:
    ordered = []
    for strategy_class in (
        *settings_module.BASIC_BACKTEST_STRATEGIES,
        *settings_module.EXIT_STRATEGIES,
    ):
        if strategy_class.__name__ not in ordered:
            ordered.append(strategy_class.__name__)
    return ordered


def build_strategy_specs(
    strategy_ids: list[str] | None = None,
    parameter_overrides: dict | None = None,
    settings_module=config,
) -> list[dict]:
    classes = available_strategy_classes(settings_module)
    selected = (
        default_strategy_ids(settings_module)
        if not strategy_ids
        else list(
            dict.fromkeys(
                canonical_strategy_name(strategy_id)
                for strategy_id in strategy_ids
            )
        )
    )
    overrides = normalize_strategy_configuration(
        dict(parameter_overrides or {})
    )
    unknown_overrides = set(overrides) - set(selected)
    if unknown_overrides:
        raise ValueError(
            "Parameter overrides reference strategies not selected: "
            f"{sorted(unknown_overrides)}"
        )
    specs = []
    for strategy_id in selected:
        if strategy_id not in classes:
            raise ValueError(
                f"Unknown strategy {strategy_id!r}. Available: "
                f"{sorted(classes)}"
            )
        strategy_class = classes[strategy_id]
        function_parameter = json.loads(
            json.dumps(
                getattr(strategy_class, "functionparameter", {}),
                default=str,
            )
        )
        sizer_parameter = json.loads(
            json.dumps(
                getattr(strategy_class, "sizerparameter", {}),
                default=str,
            )
        )
        override = overrides.get(strategy_id) or {}
        for group_name, target in (
            ("functionparameter", function_parameter),
            ("sizerparameter", sizer_parameter),
        ):
            provided = override.get(group_name) or {}
            unknown = set(provided) - set(target)
            if unknown:
                raise ValueError(
                    f"Unknown {group_name} keys for {strategy_id}: "
                    f"{sorted(unknown)}"
                )
            target.update(provided)
        specs.append(
            {
                "strategy_id": strategy_id,
                "strategy_name": getattr(
                    strategy_class,
                    "name",
                    strategy_id,
                ),
                "strategy_version": str(
                    getattr(strategy_class, "version", "1")
                ),
                "class_path": (
                    f"{strategy_class.__module__}.{strategy_class.__qualname__}"
                ),
                "source_fingerprint": strategy_fingerprint(strategy_class),
                "functionparameter": function_parameter,
                "sizerparameter": sizer_parameter,
                "execution_semantics": EXECUTION_TIMING_EXISTING,
            }
        )
    return specs


def resolve_strategy_class(spec: dict):
    try:
        module_name, qualname = spec["class_path"].rsplit(".", 1)
        module = import_module(module_name)
        strategy_class = module
        for part in qualname.split("."):
            strategy_class = getattr(strategy_class, part)
    except (ImportError, AttributeError, ValueError) as error:
        raise StrategyCompatibilityError(
            f"Cannot resolve frozen strategy {spec.get('strategy_id')}: {error}"
        ) from error
    current_fingerprint = strategy_fingerprint(strategy_class)
    if current_fingerprint != spec["source_fingerprint"]:
        raise StrategyCompatibilityError(
            f"Strategy source changed for {spec['strategy_id']}. "
            "The existing forward-testing account will not silently adopt "
            "the new implementation; clone it as a new instance instead."
        )
    return strategy_class


def configured_strategy(spec: dict):
    strategy_class = resolve_strategy_class(spec)
    strategy = Helper.build_strategy(strategy_class)
    strategy.scope = spec.get("scope")
    strategy.sizerparameter.update(spec.get("sizerparameter") or {})
    strategy.functionparameter.update(spec.get("functionparameter") or {})
    return strategy


class CaptureSizer(Sizer.Sizer):
    """An existing ``Sizer`` that captures instead of executing orders."""

    def __init__(self):
        super().__init__()
        self.captured_orders = []

    def operate(self, date):
        self.captured_orders = list(self.orders)


@dataclass
class RebuiltAccount:
    portfolio: Portfolio.Portfolio
    stocks: dict[str, Stock.Stock]
    products: list[dict]
    sizer: CaptureSizer
    strategies: list = field(default_factory=list)


def _strategy_state_key(product_key: str) -> str:
    return product_key


def _execution_attribution(execution: dict) -> dict:
    return {
        "strategy_id": execution.get("strategy_id"),
        "strategy_name": execution.get("strategy_name"),
        "strategy_version": str(execution.get("strategy_version") or "1"),
        "signal_id": execution.get("signal_id"),
        "order_id": execution.get("order_id"),
        "order_phase": execution.get("order_phase"),
        "reason": execution.get("reason"),
    }


def _actual_positions(portfolio: Portfolio.Portfolio, stocks) -> dict:
    output = {}
    for product_key, stock in stocks.items():
        volume = int(stock.getheldvolume())
        if volume <= 0:
            continue
        row = portfolio.transactions.loc[stock]
        output[product_key] = {
            "quantity": volume,
            "average_entry_price": float(row["averageprice"]),
        }
    return output


def rebuild_account(
    instance: dict,
    products: list[dict],
    bars_by_product: dict[str, list[dict]],
    executions: list[dict],
    session_date: str,
    *,
    checkpoint_only: bool = False,
) -> RebuiltAccount:
    """Restore cash, positions, lots, fees and strategy state from the ledger."""
    assumptions = instance["assumptions"]
    product_definitions = [
        item for item in products if item["role"] == "product"
    ]
    stock_objects = []
    stocks: dict[str, Stock.Stock] = {}
    for product in product_definitions:
        product_key = product["product_key"]
        frame = bars_to_frame(bars_by_product.get(product_key) or [])
        if frame.empty:
            raise AccountStateError(
                f"No pinned market bars for {product_key}"
            )
        stock = Stock.Stock(
            index=product["symbol"],
            name=product_key,
            data=frame,
            database_activation=False,
            provider=assumptions.get("data_provider", "yfinance"),
        )
        stock.tags = frozenset(assumptions.get("stock_tags", {}).get(product_key, []))
        stock.table_name = product_key
        stock_objects.append(stock)
        stocks[product_key] = stock

    portfolio = Portfolio.Portfolio(stock_objects)
    portfolio.settimespan(None)
    portfolio.setperiod(instance["start_date"], session_date)
    portfolio.initialize(refresh=False)
    portfolio.setcash(float(instance["initial_capital"]))
    portfolio.setcommision(float(assumptions.get("commission") or 0.0))
    portfolio.setstampduty(float(assumptions.get("stamp_duty") or 0.0))
    portfolio.setslippage(float(assumptions.get("slippage") or 0.0))
    portfolio.set_settlement_mode(
        str(assumptions.get("settlement_mode") or "t+1")
    )
    portfolio.indexstock = []
    engine_holder = SimpleNamespace(portfolio=portfolio)
    for stock in stock_objects:
        stock.Engine = engine_holder

    def replay_execution(execution):
        product_key = execution["product_key"]
        stock = stocks.get(product_key)
        if stock is None:
            raise AccountStateError(
                f"Execution references unknown product {product_key}"
            )
        quantity = int(execution["quantity"])
        quoted_price = float(execution["quoted_price"])
        execution_date = pd.Timestamp(execution["trading_date"])
        attribution = _execution_attribution(execution)
        if execution["side"] == "BUY":
            accepted = portfolio.buy(
                stock,
                quantity,
                quoted_price,
                execution_date,
                attribution=attribution,
            )
        else:
            accepted = portfolio.sell(
                stock,
                execution_date,
                quoted_price,
                quantity,
                attribution=attribution,
            )
        if not accepted:
            raise AccountStateError(
                f"Could not replay execution {execution.get('execution_id')}"
            )

    ordered = sorted(executions, key=lambda item: (
        str(item.get("trading_date") or ""),
        int(str(item.get("execution_id") or "").rsplit(":", 1)[-1]),
    ))
    if assumptions.get("data_provider") == "tushare":
        pinned = assumptions.get("corporate_actions")
        if not pinned or set(pinned) != set(stocks):
            raise AccountStateError("Raw forward account lacks pinned corporate actions")
        snapshots = {key: corporate_actions.ActionSnapshot.from_dict(item) for key, item in pinned.items()}
        for key, snap in snapshots.items():
            if snap.code != corporate_actions.canonical_symbol(stocks[key].symbol) or snap.through < session_date:
                raise AccountStateError("Pinned corporate-action data does not cover this session")
        portfolio.configure_dividends(snapshots, assumptions.get("dividend_tax", "gross"))
        by_day = {}
        for execution in ordered:
            by_day.setdefault(execution["trading_date"], []).append(execution)
        last = instance.get("last_processed_session")
        for day in portfolio.all_dates:
            key = corporate_actions.iso(day)
            if not last or key > last:
                break
            portfolio.before_session(day)
            for execution in by_day.pop(key, ()):
                replay_execution(execution)
            portfolio.after_session(day)
        if by_day:
            raise AccountStateError("Execution ledger references a missing processed session")
    else:
        for execution in ordered:
            replay_execution(execution)

    restored_state = instance.get("strategy_state") or {}
    for product_key, stock in stocks.items():
        stock.attributes.clear()
        saved = restored_state.get(_strategy_state_key(product_key)) or {}
        if isinstance(saved, dict):
            stock.attributes.update(saved)

    if checkpoint_only:
        # End-of-day replay stops before initializing strategies or starting another session.
        account = RebuiltAccount(portfolio, stocks, product_definitions, CaptureSizer(), [])
        _validate_checkpoint(account, instance, executions)
        return account

    if assumptions.get("signal_basis") == "causal":
        for key, stock in stocks.items():
            factors = assumptions["signal_factors"][key]
            stock.data["AdjFactor"] = [factors[corporate_actions.iso(day)] for day in stock.data.index]
            stock.use_causal_signals()
    indicators = Indicators.Indicators(engine_holder)
    indicators.calculateallindex()

    portfolio.strategy = []
    configured = []
    for spec in instance["strategy_specs"]:
        strategy = configured_strategy(spec)
        configured.append(strategy)
        portfolio.addstrategy(strategy)
    sizer = CaptureSizer()
    sizer.initialize(portfolio)
    for strategy in configured:
        strategy.addsizer(sizer)

    account = RebuiltAccount(
        portfolio=portfolio,
        stocks=stocks,
        products=product_definitions,
        sizer=sizer,
        strategies=configured,
    )
    _validate_checkpoint(account, instance, executions)
    portfolio.before_session(session_date)
    return account


def _validate_checkpoint(
    account: RebuiltAccount,
    instance: dict,
    executions: list[dict],
):
    portfolio = account.portfolio
    tolerance = 1e-5
    expected_cash = float(instance.get("cash", instance["initial_capital"]))
    if abs(float(portfolio.cash) - expected_cash) > tolerance:
        raise AccountStateError(
            f"Cash checkpoint mismatch: ledger={portfolio.cash:.6f}, "
            f"stored={expected_cash:.6f}"
        )
    saved_positions = {
        item["product_key"]: item
        for item in (instance.get("positions") or [])
    }
    actual_positions = _actual_positions(portfolio, account.stocks)
    if set(actual_positions) != set(saved_positions):
        raise AccountStateError(
            "Position checkpoint mismatch: open symbols differ from the ledger"
        )
    for product_key, actual in actual_positions.items():
        saved = saved_positions[product_key]
        if int(saved["quantity"]) != int(actual["quantity"]):
            raise AccountStateError(
                f"Position quantity mismatch for {product_key}"
            )
        if (
            abs(
                float(saved["average_entry_price"])
                - float(actual["average_entry_price"])
            )
            > tolerance
        ):
            raise AccountStateError(
                f"Average entry price mismatch for {product_key}"
            )
    expected_fees = float(instance.get("commissions") or 0.0)
    if abs(float(portfolio.commissioncost) - expected_fees) > tolerance:
        raise AccountStateError("Cumulative commission checkpoint mismatch")
    expected_realized = float(instance.get("realized_pnl") or 0.0)
    if abs(float(portfolio.total_realized_profit) - expected_realized) > tolerance:
        raise AccountStateError("Realized P&L checkpoint mismatch")
    expected_slippage = float(instance.get("slippage_cost") or 0.0)
    actual_slippage = sum(float(item.get("slippage_cost") or 0.0) for item in executions)
    if abs(actual_slippage - expected_slippage) > tolerance:
        raise AccountStateError("Slippage checkpoint mismatch")


@dataclass(frozen=True)
class RiskPolicy:
    max_position_fraction: float = 1.0
    max_gross_exposure: float = 1.0
    max_open_positions: int | None = None
    lot_size: int = 100
    allow_leverage: bool = False

    @classmethod
    def from_assumptions(cls, assumptions: dict):
        risk = assumptions.get("risk") or {}
        policy = cls(
            max_position_fraction=float(
                risk.get("max_position_fraction", 1.0)
            ),
            max_gross_exposure=float(risk.get("max_gross_exposure", 1.0)),
            max_open_positions=(
                None
                if risk.get("max_open_positions") in {None, "", 0}
                else int(risk["max_open_positions"])
            ),
            lot_size=int(risk.get("lot_size", 100)),
            allow_leverage=bool(risk.get("allow_leverage", False)),
        )
        policy.validate()
        return policy

    def validate(self):
        if not (0.0 < self.max_position_fraction <= 1.0):
            raise ValueError("max_position_fraction must be in (0, 1]")
        if not (0.0 < self.max_gross_exposure <= 1.0):
            raise ValueError("max_gross_exposure must be in (0, 1]")
        if self.max_open_positions is not None and self.max_open_positions < 1:
            raise ValueError("max_open_positions must be >= 1 or null")
        if self.lot_size < 1:
            raise ValueError("lot_size must be positive")
        if self.allow_leverage:
            raise ValueError(
                "The existing Portfolio is cash-only long-only; leverage is "
                "not supported"
            )


def _position_mark(stock: Stock.Stock, date: pd.Timestamp, field="Open") -> float:
    value = stock.latest_price(field, date)
    if pd.isna(value):
        value = stock.latest_price("Close", date)
    return 0.0 if pd.isna(value) else float(value)


def _equity_and_positions(account: RebuiltAccount, date: pd.Timestamp):
    portfolio = account.portfolio
    pending_value, _ = portfolio.pending_bonus_value(date, "Open")
    equity = float(portfolio.cash) + portfolio.dividend_receivable + pending_value
    gross = pending_value
    open_count = 0
    for stock in account.stocks.values():
        held = int(stock.getheldvolume())
        if held <= 0:
            continue
        value = held * _position_mark(stock, date, "Open")
        equity += value
        gross += value
        open_count += 1
    return equity, gross, open_count


def _requested_quantity(
    account: RebuiltAccount,
    order_tuple,
    date: pd.Timestamp,
) -> int | None:
    stock, _, size, tag, price, *_ = order_tuple
    if tag == "direct":
        return abs(int(size))
    if tag == "signal":
        if size > 0:
            return max(
                0,
                int(
                    account.sizer._buying_volume(
                        stock,
                        float(price),
                        float(size),
                        date,
                    )
                ),
            )
        held = int(stock.getheldvolume())
        return Helper.volumetransformation(held, abs(float(size)))
    return None


def _risk_decision(
    account: RebuiltAccount,
    order_tuple,
    date: pd.Timestamp,
    policy: RiskPolicy,
):
    stock, order_date, size, tag, price, juncture, phase, priority, on_fill, attribution = order_tuple
    side = "BUY" if float(size) > 0 else "SELL"
    requested_quantity = _requested_quantity(account, order_tuple, date)
    metadata = {
        "policy": {
            "max_position_fraction": policy.max_position_fraction,
            "max_gross_exposure": policy.max_gross_exposure,
            "max_open_positions": policy.max_open_positions,
            "lot_size": policy.lot_size,
            "allow_leverage": policy.allow_leverage,
        },
        "requested_quantity": requested_quantity,
        "approved_quantity": requested_quantity,
        "binding_limit": None,
        "daily_ohlc_policy": "existing_sizer_priority",
    }
    if side == "SELL":
        if tag in {"proportion_loss", "proportion_profit"}:
            return order_tuple, requested_quantity, None, metadata
        return order_tuple, requested_quantity, None, metadata

    if tag in {"proportion_loss", "proportion_profit"}:
        return order_tuple, requested_quantity, None, metadata

    requested_quantity = int(requested_quantity or 0)
    if requested_quantity <= 0:
        metadata["approved_quantity"] = 0
        metadata["binding_limit"] = "zero_size"
        return None, 0, "zero_size", metadata

    equity, existing_gross, open_count = _equity_and_positions(
        account,
        date,
    )
    held = int(stock.getheldvolume())
    current_position_value = held * float(price)
    per_position_value = equity * policy.max_position_fraction
    position_room = max(0.0, per_position_value - current_position_value)
    exposure_room = max(
        0.0,
        equity * policy.max_gross_exposure - existing_gross,
    )
    limits = {
        "max_position_fraction": position_room,
        "max_gross_exposure": exposure_room,
    }
    if (
        held <= 0
        and policy.max_open_positions is not None
        and open_count >= policy.max_open_positions
    ):
        metadata["approved_quantity"] = 0
        metadata["binding_limit"] = "max_open_positions"
        return None, 0, "max_open_positions", metadata

    approved = requested_quantity
    binding = None
    for limit_name, room in limits.items():
        allowed_quantity = int(
            (room / float(price)) // policy.lot_size
        ) * policy.lot_size
        if allowed_quantity < approved:
            approved = allowed_quantity
            binding = limit_name
    if binding is None and approved != requested_quantity:
        binding = "lot_size"
    approved = max(0, int(approved))
    metadata["approved_quantity"] = approved
    metadata["binding_limit"] = binding
    if approved <= 0:
        return None, 0, binding or "risk_limit", metadata

    normalized = (
        stock,
        order_date,
        approved,
        "direct",
        price,
        juncture,
        phase,
        priority,
        on_fill,
        dict(attribution),
    )
    return normalized, approved, None, metadata


def _order_type(tag: str) -> str:
    return {
        "signal": "market_on_existing_strategy_price",
        "direct": "market_on_existing_strategy_price",
        "proportion_loss": "stop",
        "proportion_profit": "take_profit",
    }.get(tag, tag)


@dataclass
class SequenceAllocator:
    instance_id: str
    next_signal: int
    next_order: int
    next_execution: int

    def signal_id(self):
        value = f"{self.instance_id}:sig:{self.next_signal:08d}"
        self.next_signal += 1
        return value

    def order_id(self):
        value = f"{self.instance_id}:ord:{self.next_order:08d}"
        self.next_order += 1
        return value

    def execution_id(self):
        value = f"{self.instance_id}:exec:{self.next_execution:08d}"
        self.next_execution += 1
        return value


@dataclass
class EvaluatedSession:
    signals: list[dict]
    orders: list[dict]
    order_events: list[dict]
    executions: list[dict]
    raw_order_count: int


def evaluate_and_execute(
    account: RebuiltAccount,
    instance: dict,
    date_text: str,
    allocator: SequenceAllocator,
    phase_callback=None,
) -> EvaluatedSession:
    """Capture strategy orders, enforce risk and fill through the original Sizer."""
    date = pd.Timestamp(date_text)
    policy = RiskPolicy.from_assumptions(instance["assumptions"])
    account.sizer.captured_orders = []
    account.sizer.runstrategy(date)
    captured = list(account.sizer.captured_orders)
    if phase_callback is not None:
        phase_callback("generating_orders")

    signals: list[dict] = []
    orders: list[dict] = []
    events: list[dict] = []
    executions: list[dict] = []
    simulation_started = False

    for raw_order in captured:
        (
            stock,
            order_date,
            size,
            tag,
            reference_price,
            juncture,
            phase_priority,
            strategy_priority,
            on_fill,
            attribution,
        ) = raw_order
        created_at = utc_now()
        signal_id = allocator.signal_id()
        order_id = allocator.order_id()
        attribution = dict(attribution or {})
        attribution["signal_id"] = signal_id
        attribution["order_id"] = order_id
        requested_quantity = _requested_quantity(account, raw_order, date)
        side = "BUY" if float(size) > 0 else "SELL"
        product_key = stock.name
        signals.append(
            {
                "signal_id": signal_id,
                "trading_date": date_text,
                "created_at": created_at,
                "strategy_id": attribution.get("strategy_id"),
                "strategy_name": attribution.get("strategy_name"),
                "strategy_version": str(
                    attribution.get("strategy_version") or "1"
                ),
                "order_phase": attribution.get("order_phase"),
                "product_key": product_key,
                "symbol": stock.symbol,
                "side": side,
                "tag": tag,
                "reference_price": float(reference_price),
                "requested_size": float(size),
                "requested_quantity": requested_quantity,
                "payload": {
                    "juncture": juncture,
                    "phase_priority": phase_priority,
                    "strategy_priority": strategy_priority,
                    "execution_semantics": EXECUTION_TIMING_EXISTING,
                },
            }
        )

        normalized_attribution = dict(attribution)
        normalized_raw = (
            stock,
            order_date,
            size,
            tag,
            reference_price,
            juncture,
            phase_priority,
            strategy_priority,
            on_fill,
            normalized_attribution,
        )
        executable, approved_quantity, risk_reason, risk_metadata = _risk_decision(
            account,
            normalized_raw,
            date,
            policy,
        )
        submitted_at = utc_now()
        order_record = {
            "order_id": order_id,
            "signal_id": signal_id,
            "trading_date": date_text,
            "created_at": created_at,
            "submitted_at": submitted_at if executable is not None else None,
            "finalized_at": None,
            "strategy_id": attribution.get("strategy_id"),
            "strategy_name": attribution.get("strategy_name"),
            "strategy_version": str(
                attribution.get("strategy_version") or "1"
            ),
            "order_phase": attribution.get("order_phase"),
            "product_key": product_key,
            "symbol": stock.symbol,
            "side": side,
            "order_type": _order_type(tag),
            "tag": tag,
            "reference_price": float(reference_price),
            "requested_size": float(size),
            "requested_quantity": requested_quantity,
            "approved_quantity": approved_quantity,
            "filled_quantity": 0,
            "status": "created",
            "reason": risk_reason,
            "fill_price": None,
            "execution_timing": EXECUTION_TIMING_EXISTING,
            "risk": risk_metadata,
        }
        events.append(
            {
                "order_id": order_id,
                "event_type": "created",
                "occurred_at": created_at,
                "details": {
                    "requested_quantity": requested_quantity,
                    "side": side,
                },
            }
        )
        if executable is None:
            order_record["status"] = "rejected"
            order_record["finalized_at"] = utc_now()
            order_record["reason"] = risk_reason
            events.append(
                {
                    "order_id": order_id,
                    "event_type": "rejected",
                    "occurred_at": order_record["finalized_at"],
                    "details": {"reason": risk_reason},
                }
            )
            orders.append(order_record)
            continue

        order_record["status"] = "submitted"
        if phase_callback is not None and not simulation_started:
            phase_callback("simulating_executions")
            simulation_started = True
        events.append(
            {
                "order_id": order_id,
                "event_type": "submitted",
                "occurred_at": submitted_at,
                "details": {
                    "approved_quantity": approved_quantity,
                    "order_type": order_record["order_type"],
                },
            }
        )
        cash_before = float(account.portfolio.cash)
        realized_before = float(account.portfolio.total_realized_profit)
        operation_count_before = len(account.portfolio.operation_records)
        account.sizer.orders = [executable]
        Sizer.Sizer.operate(account.sizer, date)
        account.sizer.orders = []
        filled = len(account.portfolio.operation_records) > operation_count_before

        if not filled:
            if tag in {"proportion_loss", "proportion_profit"}:
                status = "expired"
                reason = "trigger_not_met"
            elif side == "SELL":
                status = "rejected"
                reason = "no_sellable_volume"
            else:
                status = "rejected"
                reason = "cash_or_execution_constraint"
            order_record["status"] = status
            order_record["reason"] = reason
            order_record["finalized_at"] = utc_now()
            events.append(
                {
                    "order_id": order_id,
                    "event_type": status,
                    "occurred_at": order_record["finalized_at"],
                    "details": {"reason": reason},
                }
            )
            orders.append(order_record)
            continue

        operation = account.portfolio.operation_records[-1]
        quoted_price = float(reference_price)
        fill_price = float(operation["price"])
        quantity = int(operation["volume"])
        gross_value = fill_price * quantity
        commission = float(account.portfolio.commission) * gross_value
        stamp_duty = (
            float(account.portfolio.stamp_duty) * gross_value
            if side == "SELL"
            else 0.0
        )
        slippage_cost = abs(fill_price - quoted_price) * quantity
        cash_flow = float(account.portfolio.cash) - cash_before
        realized_delta = float(account.portfolio.total_realized_profit) - realized_before
        execution_id = allocator.execution_id()
        executed_at = utc_now()
        execution = {
            "execution_id": execution_id,
            "order_id": order_id,
            "signal_id": signal_id,
            "trading_date": date_text,
            "executed_at": executed_at,
            "strategy_id": attribution.get("strategy_id"),
            "strategy_name": attribution.get("strategy_name"),
            "strategy_version": str(
                attribution.get("strategy_version") or "1"
            ),
            "order_phase": attribution.get("order_phase"),
            "product_key": product_key,
            "symbol": stock.symbol,
            "side": side,
            "quantity": quantity,
            "quoted_price": quoted_price,
            "fill_price": fill_price,
            "gross_value": gross_value,
            "commission": commission,
            "stamp_duty": stamp_duty,
            "slippage_cost": slippage_cost,
            "cash_flow": cash_flow,
            "realized_pnl_delta": realized_delta,
        }
        executions.append(execution)
        order_record["status"] = "filled"
        order_record["reason"] = None
        order_record["filled_quantity"] = quantity
        order_record["fill_price"] = fill_price
        order_record["finalized_at"] = executed_at
        events.append(
            {
                "order_id": order_id,
                "event_type": "filled",
                "occurred_at": executed_at,
                "details": {
                    "execution_id": execution_id,
                    "quantity": quantity,
                    "fill_price": fill_price,
                },
            }
        )
        orders.append(order_record)

    return EvaluatedSession(
        signals=signals,
        orders=orders,
        order_events=events,
        executions=executions,
        raw_order_count=len(captured),
    )


def open_attribution(executions: list[dict], actions=()) -> dict[str, list[dict]]:
    """Allocate remaining open quantities to their entry strategy provenance."""
    state: dict[str, dict] = {}
    additions = [{"trading_date":e["date"],"product_key":e["stock"],"quantity":e["quantity"],
                  "side":"BUY","strategy_id":"corporate_action","strategy_name":"Corporate action",
                  "_corporate":True}
                 for e in actions if e["kind"]=="bonus_listing" and e["quantity"]>0]
    for execution in sorted(
        [*executions,*additions],
        key=lambda item: (
            str(item.get("trading_date") or ""),
            0 if item.get("_corporate") else 1,
            0 if item.get("_corporate") else int(str(item.get("execution_id") or "").rsplit(":", 1)[-1]),
        ),
    ):
        product_key = execution["product_key"]
        quantity = int(execution["quantity"])
        position = state.setdefault(
            product_key,
            {"quantity": 0, "contributions": []},
        )
        if execution["side"] == "BUY":
            strategy_id = execution.get("strategy_id")
            strategy_name = execution.get("strategy_name")
            strategy_version = execution.get("strategy_version")
            contribution = next(
                (
                    item
                    for item in position["contributions"]
                    if item["strategy_id"] == strategy_id
                    and item["strategy_name"] == strategy_name
                    and item["strategy_version"] == strategy_version
                ),
                None,
            )
            if contribution is None:
                contribution = {
                    "strategy_id": strategy_id,
                    "strategy_name": strategy_name,
                    "strategy_version": strategy_version,
                    "quantity": 0.0,
                    "execution_ids": [],
                }
                position["contributions"].append(contribution)
            contribution["quantity"] += quantity
            if execution.get("execution_id"):
                contribution["execution_ids"].append(execution["execution_id"])
            position["quantity"] += quantity
        else:
            held_before = position["quantity"]
            sold = min(quantity, held_before)
            if held_before > 0:
                remaining_ratio = (held_before - sold) / held_before
                for contribution in position["contributions"]:
                    contribution["quantity"] *= remaining_ratio
            position["quantity"] = held_before - sold
            if position["quantity"] <= 0:
                position["quantity"] = 0
                position["contributions"] = []
    return {
        product_key: item["contributions"]
        for product_key, item in state.items()
        if item["quantity"] > 0 and item["contributions"]
    }


def snapshot_positions(
    account: RebuiltAccount,
    executions: list[dict],
    date_text: str,
):
    date = pd.Timestamp(date_text)
    attribution = open_attribution(executions, account.portfolio.dividend_ledger.records if account.portfolio.dividend_ledger else ())
    rows = []
    summary = []
    portfolio = account.portfolio
    for product in account.products:
        product_key = product["product_key"]
        stock = account.stocks[product_key]
        quantity = int(stock.getheldvolume())
        if quantity <= 0:
            continue
        transaction = portfolio.transactions.loc[stock]
        average_entry = float(transaction["averageprice"])
        valuation_price = stock.latest_price("Close", date)
        if pd.isna(valuation_price):
            raise AccountStateError(
                f"No visible close valuation price for {product_key} on {date_text}"
            )
        valuation_price = float(valuation_price)
        market_value = quantity * valuation_price
        unrealized = (valuation_price - average_entry) * quantity
        realized = float(transaction["realizedprofit"])
        row = {
            "product_key": product_key,
            "symbol": product["symbol"],
            "quantity": quantity,
            "average_entry_price": average_entry,
            "valuation_price": valuation_price,
            "market_value": market_value,
            "unrealized_pnl": unrealized,
            "realized_pnl": realized,
            "attribution": attribution.get(product_key, []),
        }
        rows.append(row)
        summary.append(
            {
                "product_key": product_key,
                "symbol": product["symbol"],
                "quantity": quantity,
                "average_entry_price": average_entry,
            }
        )
    return rows, summary


def export_strategy_state(account: RebuiltAccount) -> dict:
    output = {}
    for product_key, stock in account.stocks.items():
        values = {}
        for key, value in stock.attributes.items():
            if isinstance(value, (str, bool, int, float)) or value is None:
                values[key] = value
        if values:
            output[_strategy_state_key(product_key)] = values
    return output


def cumulative_slippage(executions: list[dict]) -> float:
    return sum(float(item.get("slippage_cost") or 0.0) for item in executions)
