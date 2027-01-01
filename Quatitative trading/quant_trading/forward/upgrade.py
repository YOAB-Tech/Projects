"""Read a single SQLite snapshot and prove its last completed account boundary."""
import hashlib
import math

import pandas as pd

from . import compatibility, execution
from .market import bar_fingerprint
from .store import canonical_json


def _equal(label, left, right):
    if not math.isclose(float(left), float(right), rel_tol=0, abs_tol=1e-5):
        raise ValueError(f"{label} checkpoint mismatch")


def _preflight(store, db, account):
    key = account["instance_id"]
    last = account["last_processed_session"]
    ledger = hashlib.sha256()

    def records(table, order):
        rows = db.execute(f"SELECT * FROM {table} WHERE instance_id=? ORDER BY {order}", (key,))
        result = [store._row_to_dict(row) for row in rows]
        if any(row.get("_json_errors") for row in result):
            raise ValueError(f"Invalid {table} JSON")
        # v1 dry-run and v2 apply must agree across the additive schema change.
        if table == "sessions":
            for row in result:
                row.setdefault("claim_revision", None)
                row.setdefault("claim_fingerprint", None)
        ledger.update(canonical_json(result).encode())
        return result

    sessions = records("sessions", "trading_date")
    if any(row["status"] == "processing" for row in sessions):
        raise ValueError("A processing claim must be resolved before upgrading.")
    completed = [row["trading_date"] for row in sessions if row["status"] == "completed"]
    snapshots = records("snapshots", "trading_date")
    for item in [*sessions, *snapshots]:
        metadata = item.get("report") or item.get("payload") or {}
        if (item.get("claim_fingerprint") not in (None, account["engine_fingerprint"])
                or metadata.get("engine_fingerprint") not in (None, account["engine_fingerprint"])
                or metadata.get("engine_version") not in (None, account["engine_version"])):
            raise ValueError("Historical engine identity conflicts with the account")
    if ([s["trading_date"] for s in snapshots] != completed or (completed[-1] if completed else None) != last
            or any(s["status"] != "completed" and last and s["trading_date"] <= last for s in sessions)):
        raise ValueError("Completed session and snapshot boundary mismatch")
    for name, prefix in (("signal", "sig"), ("order", "ord"), ("execution", "exec")):
        rows = records(name + "s", name + "_id")
        if len(rows) + 1 != account[f"next_{name}_sequence"] or any(
            row[name + "_id"] != f"{key}:{prefix}:{n:08d}" or row["trading_date"] not in completed
            for n, row in enumerate(rows, 1)
        ):
            raise ValueError(f"{name} sequence mismatch")
        if name == "execution":
            fills = rows

    products = records("instance_symbols", "role DESC, product_key")
    positions = records("position_snapshots", "trading_date, product_key")
    if set(account["symbols"]) != {p["product_key"] for p in products if p["role"] == "product"}:
        raise ValueError("Pinned product mismatch")
    _equal("Reserved cash", account["reserved_cash"], 0)
    evidence = dict(sessions=len(completed), executions=len(fills), cash=account["cash"],
                    equity=account["equity"], positions=len(account["positions"]),
                    strategy_state_digest=compatibility.digest(account["strategy_state"]))
    if not completed:
        if account["positions"] or positions or account["strategy_state"]:
            raise ValueError("Unexpected state before first session")
        for field in ("cash", "equity", "realized_pnl", "unrealized_pnl", "commissions", "slippage_cost"):
            _equal(field, account[field], account["initial_capital"] if field in ("cash", "equity") else 0)
        return dict(evidence, ledger_digest=ledger.hexdigest())

    bars = {}
    fingerprints = {date: {} for date in completed}
    for row in db.execute("""SELECT product_key,date,open,high,low,close,volume,fingerprint
                            FROM instance_market_bars WHERE instance_id=? AND date<=?
                            ORDER BY product_key,date""", (key, last)):
        symbol, day = row["product_key"], row["date"]
        if bar_fingerprint(row) != row["fingerprint"]:
            raise ValueError(f"Pinned bar mismatch on {day}")
        ledger.update(repr(tuple(row)).encode())
        bars.setdefault(symbol, []).append(dict(row))
        if day in fingerprints:
            fingerprints[day][symbol] = row["fingerprint"]
    for snap in snapshots:
        actual = fingerprints[snap["trading_date"]]
        saved = snap["payload"]["market_data_fingerprints"]
        if (any(name not in actual for name in account["symbols"])
                or actual != {k: v for k, v in saved.items() if v}):
            raise ValueError("Session bar fingerprints disagree")
    rebuilt = execution.rebuild_account(account, products, bars, fills, last, checkpoint_only=True)
    if execution.export_strategy_state(rebuilt) != account["strategy_state"]:
        raise ValueError("Persisted strategy state cannot round-trip")
    for fill in fills:
        qty = fill["quantity"]
        gross = qty * fill["fill_price"]
        _equal("gross value", gross, fill["gross_value"])
        _equal("commission", gross * rebuilt.portfolio.commission, fill["commission"])
        _equal("stamp", gross * rebuilt.portfolio.stamp_duty if fill["side"] == "SELL" else 0, fill["stamp_duty"])
        _equal("slippage", abs(fill["fill_price"] - fill["quoted_price"]) * qty, fill["slippage_cost"])

    latest = snapshots[-1]
    for field, counterpart in (("cash", "cash"), ("equity", "ending_equity"), ("realized_pnl", "realized_pnl"),
                               ("unrealized_pnl", "unrealized_pnl"), ("commissions", "cumulative_commissions"),
                               ("slippage_cost", "cumulative_slippage")):
        _equal(field, account[field], latest[counterpart])
    portfolio = rebuilt.portfolio
    restored, summary = execution.snapshot_positions(rebuilt, fills, last)
    saved_positions = [p for p in positions if p["trading_date"] == last]
    if summary != account["positions"] or len(restored) != len(saved_positions) or len(restored) != latest["open_positions"]:
        raise ValueError("Position history mismatch")
    lots = {}
    for row, saved in zip(restored, saved_positions):
        symbol = row["product_key"]
        if symbol != saved["product_key"]:
            raise ValueError("Position symbol mismatch")
        for field in ("quantity", "average_entry_price", "valuation_price", "market_value", "unrealized_pnl", "realized_pnl"):
            _equal(field, row[field], saved[field])
        lots[symbol] = portfolio._remaining_lots(rebuilt.stocks[symbol], pd.Timestamp(last))
        _equal("lot quantity", sum(item["volume"] for item in lots[symbol]), row["quantity"])
    pending, basis = portfolio.pending_bonus_value(pd.Timestamp(last))
    receivable = portfolio.dividend_receivable
    _equal("pending bonus", pending, latest["payload"].get("pending_bonus_value", 0))
    _equal("receivable", receivable, latest["payload"].get("dividend_receivable", 0))
    _equal("position value", sum(p["market_value"] for p in restored) + pending, latest["position_value"])
    _equal("unrealized", sum(p["unrealized_pnl"] for p in restored) + pending - basis, account["unrealized_pnl"])
    _equal("equity", portfolio.cash + latest["position_value"] + receivable, account["equity"])
    return dict(evidence, ledger_digest=ledger.hexdigest(), lots_digest=compatibility.digest(lots),
                pinned_bars=sum(map(len, bars.values())), pending_bonus=pending, dividend_receivable=receivable)


def plan(store, db, instance_id):
    account = store._row_to_dict(db.execute("SELECT * FROM instances WHERE instance_id=?", (instance_id,)).fetchone())
    if not account:
        raise KeyError(instance_id)
    account.setdefault("engine_revision", 0)
    account.setdefault("engine_identity", {})
    review = compatibility.assess_compatibility(account)
    last = account["last_processed_session"]
    review.update(instance_id=instance_id, last_processed_date=last, effective_after=last,
                  preflight={}, expected_checkpoint=None)
    if not review["can_upgrade"]:
        return review
    try:
        evidence = _preflight(store, db, account)
    except (ValueError, KeyError, TypeError, IndexError, execution.AccountStateError) as error:
        return dict(review, can_upgrade=False, reason=f"Preflight blocked: {error}")
    token = compatibility.digest([str(store.database_path), account, compatibility.current_identity(), evidence])
    return dict(review, preflight=evidence, expected_checkpoint=token)
