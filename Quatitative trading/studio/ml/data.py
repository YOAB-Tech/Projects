"""Read-only market cache access, universe metadata and coverage planning."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
import math
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterable

import numpy as np
import pandas as pd

from quant_trading import config as qt_config
from fool.core import corporate_actions
from fool.core.Stock import cache_path
from studio import instruments

from . import FEATURE_VERSION
from .features import CATEGORY_BY_ID, FEATURE_BY_ID, required_warmup, resolved_params
from .candles import effective_lookback


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STOCKS_DB = Path(qt_config.DATABASE_PATH)


def canonical_code(value: str) -> str:
    return re.sub(r"\.SS$", ".SH", str(value).strip().upper())


def db_signature(path: Path = STOCKS_DB) -> dict:
    try:
        stat = path.stat()
        return {"path": str(path.resolve()), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    except FileNotFoundError:
        return {"path": str(path), "size": 0, "mtime_ns": 0}


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    except Exception:
        return None


@lru_cache(maxsize=8)
def _catalog_cached(revision: tuple) -> tuple[list[dict], dict[str, dict], dict[str, list[str]]]:
    """Return (stock entries, universe map, universe sizes)."""
    symbols = instruments.symbols()
    state = instruments.snapshot()
    custom = state.get("custom", {}) if isinstance(state, dict) else {}
    entries: list[dict] = []
    by_key: dict[str, dict] = {}
    by_code: dict[str, dict] = {}
    for key, raw_code in symbols.items():
        code = canonical_code(raw_code)
        meta = custom.get(key, {}) if isinstance(custom, dict) else {}
        name = (meta or {}).get("name") or key
        entry = {
            "key": key,
            "code": code,
            "name": name,
            "sector": (meta or {}).get("theme") or None,
            "table": key,
        }
        entries.append(entry)
        by_key[key] = entry
        by_code[code] = entry
    entries.sort(key=lambda item: (item["code"], item["key"]))
    raw_universes = state.get("universes", {}) if isinstance(state, dict) else {}
    universes: dict[str, list[str]] = {}
    for name, members in (raw_universes or {}).items():
        resolved: list[str] = []
        for member in members or []:
            entry = by_key.get(member) or by_code.get(canonical_code(member))
            if entry and entry["key"] not in resolved:
                resolved.append(entry["key"])
        if resolved:
            universes[str(name)] = resolved
    return entries, universes, by_key


def stock_catalog() -> list[dict]:
    revision = _registry_revision()
    entries, _, _ = _catalog_cached(revision)
    return [deepcopy(item) for item in entries]


def _registry_revision() -> tuple:
    paths = [
        Path(instruments._path()),
        PROJECT_ROOT / "quant_trading" / "config.py",
    ]
    parts = []
    for path in paths:
        try:
            stat = path.stat()
            parts.extend([str(path), stat.st_size, stat.st_mtime_ns])
        except OSError:
            parts.extend([str(path), 0, 0])
    return tuple(parts)


def universe_options() -> list[dict]:
    revision = _registry_revision()
    entries, universes, _ = _catalog_cached(revision)
    options = [{"value": "all", "label": f"All local stocks ({len(entries)})"}]
    for name, members in sorted(universes.items()):
        options.append({"value": name, "label": f"{name} ({len(members)} stocks)"})
    return options


def universe_names() -> list[str]:
    return [option["value"] for option in universe_options()]


def resolve_universe(name: str) -> list[dict]:
    """Resolve all/saved-universe name to ordered stock entries."""
    revision = _registry_revision()
    entries, universes, by_key = _catalog_cached(revision)
    if name in (None, "", "all"):
        return [deepcopy(item) for item in entries]
    if name not in universes:
        raise ValueError("Choose a stock universe listed in Studio.")
    return [deepcopy(by_key[key]) for key in universes[name] if key in by_key]


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


@lru_cache(maxsize=256)
def _read_ohlcv_cached(signature: tuple, table: str) -> pd.DataFrame:
    path = Path(signature[0])
    if not path.exists():
        return _empty_ohlcv()
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        frame = pd.read_sql_query(
            f"SELECT Date, Open, High, Low, Close, Volume FROM {_quote(table)} ORDER BY Date",
            connection,
        )
    finally:
        connection.close()
    if frame.empty:
        return _empty_ohlcv()
    dates = pd.to_datetime(frame["Date"], format="mixed", errors="coerce").dt.normalize()
    frame = frame.drop(columns=["Date"])
    frame.index = pd.DatetimeIndex(dates, name="Date")
    for column in ("Open", "High", "Low", "Close", "Volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame[~frame.index.isna()].sort_index()
    return frame[~frame.index.duplicated(keep="last")]


def _empty_ohlcv() -> pd.DataFrame:
    columns = ["Open", "High", "Low", "Close", "Volume"]
    return pd.DataFrame({column: pd.Series(dtype=float) for column in columns}, index=pd.DatetimeIndex([], name="Date"))


def _signature_tuple() -> tuple:
    sig = db_signature()
    return (sig["path"], sig["size"], sig["mtime_ns"])


def load_ohlcv(key: str) -> pd.DataFrame:
    """Load one stock/index table from the read-only cache."""
    frame = _read_ohlcv_cached(_signature_tuple(), key)
    return frame.copy()


def source_signature(dataset):
    if dataset.get("adjustment") == "tushare_causal_adjusted":
        raw = cache_path(STOCKS_DB, "tushare")
        return {"basis": "tushare_causal_adjusted", "bars": db_signature(raw),
                "actions": db_signature(corporate_actions.cache_file(raw))}
    return db_signature()


def load_config_ohlcv(key, dataset):
    """Use one explicit model price basis; never silently mix vendors."""
    if dataset.get("adjustment") != "tushare_causal_adjusted":
        return load_ohlcv(key)
    raw = cache_path(STOCKS_DB, "tushare")
    sig = db_signature(raw)
    if not sig["size"]:
        raise corporate_actions.CoverageError("TuShare raw cache is empty. Sync raw bars and factors.")
    try:
        frame = _read_ohlcv_cached((sig["path"],sig["size"],sig["mtime_ns"]), key).copy()
    except pd.errors.DatabaseError:
        raise corporate_actions.CoverageError(f"TuShare raw bars not cached for {key}") from None
    if dataset.get("end"):
        frame = frame.loc[:pd.Timestamp(dataset["end"])]
    if frame.empty or key in qt_config.INDEX_DICTIONARY:
        return frame
    entry = (dataset.get("_frozen_codes") or {}).get(key)
    entry = {"code": entry} if entry else catalog_entry(key)
    if entry is None:
        raise ValueError(f"Unknown stock {key}")
    factors = corporate_actions.load_factors(raw, entry["code"], frame.index)
    return corporate_actions.causal_adjusted_prices(frame, factors)


def load_panel_ohlcv(key, dataset):
    """Frozen missing members stay in the panel as missing; never substitute."""
    if "_frozen_codes" not in dataset:
        return load_config_ohlcv(key, dataset)
    live = catalog_entry(key)
    if live and canonical_code(live["code"]) != canonical_code(dataset["_frozen_codes"][key]):
        raise ValueError(f"Frozen table identity changed for {key}")
    try:
        return load_config_ohlcv(key, dataset)
    except (pd.errors.DatabaseError, corporate_actions.CoverageError):
        return _empty_ohlcv()


def load_index(key: str = "szzs") -> pd.DataFrame:
    if key not in qt_config.INDEX_DICTIONARY:
        raise ValueError(f"Unknown benchmark: {key}")
    return load_ohlcv(key)


def _date_set(frame: pd.DataFrame) -> set[pd.Timestamp]:
    return set(frame.index)


def _count_pre_bars(frame: pd.DataFrame, start: pd.Timestamp) -> int:
    if frame.empty:
        return 0
    prior = frame[frame.index < start]
    if prior.empty:
        return 0
    valid = (
        np.isfinite(prior[["Open", "High", "Low", "Close"]].to_numpy(dtype=float)).all(axis=1)
        & (prior["Close"].to_numpy(dtype=float) > 0)
        & np.isfinite(prior["Volume"].to_numpy(dtype=float))
    )
    return int(valid.sum())


def _feature_requirements(selected: Iterable[str]) -> dict:
    sources = {"market"}
    for feature_id in selected:
        spec = FEATURE_BY_ID.get(feature_id)
        if spec is not None:
            sources.add(spec.requires)
    return {
        "sources": sorted(sources),
        "selected_count": len(list(selected)),
    }


CALENDAR_VERSION = 2


def valid_bar_mask(frame):
    prices=frame[["Open","High","Low","Close"]].to_numpy(dtype=float)
    volume=frame["Volume"].to_numpy(dtype=float)
    return (np.isfinite(prices).all(axis=1) & (prices>0).all(axis=1)
            & np.isfinite(volume) & (volume>=0)
            & (prices[:,1]>=np.maximum(prices[:,0],prices[:,3]))
            & (prices[:,2]<=np.minimum(prices[:,0],prices[:,3]))
            & (prices[:,1]>=prices[:,2]))


def build_session_calendar(frames, cutoff, quarantine_bad_sessions=True, *, open_only=False):
    """Observed-only calendar; a zero-volume row is present but not tradable."""
    present,zero=Counter(),Counter()
    for key, frame in frames.items():
        if frame.empty:
            continue
        dates=frame.index
        if not isinstance(dates,pd.DatetimeIndex) or dates.hasnans or dates.has_duplicates:
            raise ValueError(f"Malformed or duplicate session dates for {key}")
        valid=(np.isfinite(frame["Open"].to_numpy(dtype=float)) & (frame["Open"].to_numpy(dtype=float)>0) if open_only else valid_bar_mask(frame)) & (dates<=cutoff)
        present.update(dates[valid])
        if not open_only:
            zero.update(dates[valid & (frame["Volume"].to_numpy(dtype=float)==0)])
    canonical,quarantined=[],[]
    for day in sorted(present):
        count=present[day]
        bad=zero.get(day,0)
        ratio=bad/count
        if not open_only and quarantine_bad_sessions and count>=2 and ratio>.5:
            quarantined.append({"date":_iso(day),"present":count,"zero_volume":bad,
                                "flat_ratio":round(ratio,4),"reason":"Widespread zero-volume / flat bars"})
        else:
            canonical.append(day)
    return canonical,quarantined


def plan_coverage(config: dict, *, entries_override=None, frames_override=None) -> dict:
    """Fast coverage/eligibility audit with no feature computation or writes."""
    dataset = config.get("dataset", {})
    selected_features = list(config.get("features", {}).get("selected") or [])
    overrides = config.get("features", {}).get("periods") or {}
    lookback = effective_lookback(config)
    horizon = int(dataset["horizon"])
    start = pd.Timestamp(dataset["start"])
    end = pd.Timestamp(dataset["end"])
    quarantine = bool(dataset.get("quarantine_bad_sessions", True))
    min_coverage = float(dataset.get("min_coverage", 0.98))
    entries = resolve_universe(dataset.get("universe", "all")) if entries_override is None else entries_override
    opening=dataset.get("decision_phase")=="open"
    warmup = required_warmup(selected_features, overrides,
                             candle_price_encoding=config["features"].get("candle_price_encoding", "previous_close_relative")) + int(opening)
    required_pre = max(0, lookback - 1) + warmup

    frames = {entry["key"]:load_panel_ohlcv(entry["key"],dataset) for entry in entries} if frames_override is None else frames_override
    canonical,quarantined=build_session_calendar(frames,end,quarantine,open_only=opening)
    canonical_set=set(canonical)

    span_dates = [day for day in canonical if start <= day <= end]
    span_set = set(span_dates)
    span_positions = {day: idx for idx, day in enumerate(span_dates)}
    pre_dates = [day for day in canonical if day < start]
    window_ready = len(pre_dates) >= max(0, lookback - 1)

    eligible: list[dict] = []
    excluded: list[dict] = []
    for entry in entries:
        frame = frames.get(entry["key"], _empty_ohlcv())
        present_dates = set(frame.index[(np.isfinite(frame["Open"]) & (frame["Open"]>0)) if opening else valid_bar_mask(frame)]) if not frame.empty else set()
        bars_in_span = [day for day in span_dates if day in present_dates]
        coverage = (len(bars_in_span) / len(span_dates)) if span_dates else 0.0
        pre_bars = sum(day < start and day in present_dates for day in canonical)
        zero_in_span = 0
        if not frame.empty:
            subset = frame.loc[(frame.index >= start) & (frame.index <= end)]
            zero_in_span = int((subset["Volume"].to_numpy(dtype=float) <= 0).sum()) if len(subset) else 0
        info = {
            "key": entry["key"],
            "code": entry["code"],
            "name": entry["name"],
            "sector": entry["sector"],
            "first_date": _iso(frame.index.min()) if not frame.empty else None,
            "last_date": _iso(frame.index.max()) if not frame.empty else None,
            "total_bars": int(len(frame)),
            "span_bars": int(len(bars_in_span)),
            "coverage": round(coverage, 5),
            "missing_span_sessions": int(len(span_dates) - len(bars_in_span)),
            "zero_volume_span_sessions": zero_in_span,
            "pre_history_bars": int(pre_bars),
            "required_pre_history": int(required_pre),
        }
        reasons: list[dict] = []
        if not frame.empty and frame.index.min() > end:
            reasons.append({"code": "outside_span", "message": "No observations on or before the effective end."})
        if len(bars_in_span) == 0:
            reasons.append({"code": "no_span_data", "message": "No valid observations inside the effective span."})
        else:
            if pre_bars < required_pre:
                reasons.append({
                    "code": "insufficient_prehistory",
                    "message": f"Insufficient history for lookback + feature warm-up: {pre_bars} of {required_pre} prior sessions available.",
                })
            if coverage + 1e-12 < min_coverage:
                reasons.append({
                    "code": "low_coverage",
                    "message": f"Span coverage {coverage:.1%} is below the {min_coverage:.0%} minimum ({info['missing_span_sessions']} missing sessions).",
                })
        info["reasons"] = reasons
        if reasons:
            excluded.append(info)
        else:
            eligible.append(info)

    quarantined_span = [item for item in quarantined if start <= pd.Timestamp(item["date"]) <= end]

    # Estimations count candidate windows; exact exclusions are known only after
    # labels and tradability masks are built during preparation.
    candidate_dates = max(0, len(span_dates) - horizon)
    exact_upper = len(eligible) * candidate_dates
    top_reasons = Counter(reason["code"] for item in excluded for reason in item["reasons"])
    fallback = " All saved universes were curated from a 2026 screen; selecting one reintroduces selection bias." if dataset.get("universe") != "all" else ""
    requirements = _feature_requirements(selected_features)
    warnings: list[str] = []
    if dataset.get("universe", "all") != "all":
        warnings.append("This is a curated 2026 universe, not a historical index constituent list; training/evaluation carries extra selection and survivorship bias." + fallback)
    if len(eligible) < 2:
        warnings.append("Fewer than two eligible stocks: cross-sectional IC/Rank IC and peer features will be unavailable or unstable.")
    if warmup:
        warnings.append(f"Feature warm-up requires {warmup} prior sessions; eligibility includes {(lookback - 1)} window sessions plus warm-up ({required_pre} total).")
    if quarantined_span:
        warnings.append(f"{len(quarantined_span)} widespread zero-volume/flat session(s) inside the effective span were quarantined from the calendar.")
    if not window_ready:
        warnings.append("Not enough sessions exist before the effective start for the configured lookback window.")

    return {
        "universe": dataset.get("universe", "all"),
        "universe_count": len(entries),
        "eligible": eligible,
        "excluded": excluded,
        "counts": {
            "total_considered": len(entries),
            "eligible": len(eligible),
            "excluded": len(excluded),
            "estimates_only": True,
            "estimated_samples_upper_bound": int(exact_upper),
            "excluded_by_reason": dict(top_reasons),
        },
        "calendar": {
            "requested_start": _iso(start),
            "requested_end": _iso(end),
            "actual_start": _iso(span_dates[0]) if span_dates else None,
            "actual_end": _iso(span_dates[-1]) if span_dates else None,
            "sessions": len(span_dates),
            "candidate_sample_dates": candidate_dates,
            "pre_sessions_available": len(pre_dates),
            "panel_dates": [_iso(day) for day in pre_dates[-(required_pre+2):] + span_dates],
            "all_dates": [_iso(day) for day in canonical],
            "lookback": lookback,
            "horizon": horizon,
            "window_ready": window_ready,
            "quarantined_sessions": quarantined_span,
            "all_quarantined_sessions": quarantined,
            "calendar_version": CALENDAR_VERSION,
            "calendar_source": "observed_open_sessions" if opening else "observed_valid_bars",
        },
        "features": {
            **requirements,
            "warmup_sessions": warmup,
            "required_prehistory_sessions": required_pre,
            "channel_count": (len(selected_features)+int(opening)) * (2 if dataset.get("missing_flags") and dataset.get("missing_policy") == "median_impute" else 1),
        },
        "warnings": warnings,
        "source_signature": {**source_signature(dataset), "feature_version": FEATURE_VERSION, "registry_revision": list(_registry_revision())},
    }


def catalog_entry(key: str) -> dict | None:
    revision = _registry_revision()
    _, _, by_key = _catalog_cached(revision)
    entry = by_key.get(key)
    return deepcopy(entry) if entry else None
