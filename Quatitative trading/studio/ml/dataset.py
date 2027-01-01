"""Dataset preparation, feature-panel caching, PIT alignment and split plans."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import uuid
from typing import Any, Iterable

import numpy as np
import pandas as pd

from quant_trading import config as qt_config

from . import FEATURE_VERSION, SCHEMA_VERSION
from . import artifacts
from .targets import TargetSpec,label_panel
from . import data as ml_data
from . import features as ml_features
from .candles import CANDLE_IDS, candle_contract, effective_lookback
from .schema import normalize_config


class DatasetError(RuntimeError):
    """Actionable dataset preparation failure."""


class FeatureDataUnavailable(DatasetError):
    """A selected feature source has no cached data yet."""


class DataSyncCancelled(Exception):
    pass


def ml_root() -> Path:
    override = os.getenv("STUDIO_ML_ROOT", "").strip()
    return Path(override) if override else Path(qt_config.RESULTS_ROOT) / "ml"


def datasets_root() -> Path:
    return ml_root() / "datasets"


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _source_requirements(config: dict) -> set[str]:
    sources = set()
    for feature_id in config.get("features", {}).get("selected") or []:
        spec = ml_features.FEATURE_BY_ID.get(feature_id)
        if spec:
            sources.add(spec.requires)
    return sources


def _aux_signature() -> dict:
    try:
        from . import auxiliary as aux
        path = aux.aux_db_path()
        stat = path.stat()
        wal = path.with_name(path.name + "-wal")
        wal_stat = wal.stat() if wal.exists() else None
        return {"path": str(path), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns,
                "wal_size": wal_stat.st_size if wal_stat else 0,
                "wal_mtime_ns": wal_stat.st_mtime_ns if wal_stat else 0}
    except Exception:
        return {"path": "", "size": 0, "mtime_ns": 0}


def _cache_payload(config: dict, sources: set[str]) -> dict:
    dataset = config["dataset"]
    feats = config["features"]
    data_config = {
        "schema_version": SCHEMA_VERSION,
        "feature_version": FEATURE_VERSION,
        "calendar_version": ml_data.CALENDAR_VERSION,
        "start": dataset["start"],
        "end": dataset["end"],
        "universe": dataset["universe"],
        "lookback": dataset["lookback"],
        "horizon": dataset["horizon"],
        "target": dataset["target"],
        "target_spec": TargetSpec.from_config(dataset).to_dict(),
        "benchmark": dataset.get("benchmark","szzs"),
        "missing_policy": dataset["missing_policy"],
        "missing_flags": dataset["missing_flags"],
        "min_coverage": dataset["min_coverage"],
        "max_forward_fill": dataset["max_forward_fill"],
        "quarantine_bad_sessions": dataset["quarantine_bad_sessions"],
        "selected": feats["selected"],
        "periods": {name: ml_features.resolved_params(name, feats["periods"]) for name in feats["selected"]},
        "source": ml_data.source_signature(dataset),
        "registry_revision": list(ml_data._registry_revision()),
    }
    if contract := candle_contract(config):
        data_config["candle_contract"] = contract
    if sources & {"aux", "fundamentals"}:
        data_config["aux"] = _aux_signature()
    if "fundamentals" in sources:
        data_config["fundamentals_policy"] = "strict_observed_v1"
    return data_config


def dataset_fingerprint(config: dict, *, frozen_contract=None) -> tuple[str, dict, set[str]]:
    errors = ml_features.period_validation_errors(config["features"]["periods"])
    if errors:
        raise DatasetError(f"{errors[0]['path']}: {errors[0]['message']}")
    sources = _source_requirements(config)
    payload = _cache_payload(config, sources)
    if frozen_contract is not None:
        payload["frozen_contract"] = frozen_contract
        payload.pop("registry_revision", None)
    return _payload_digest(payload), payload, sources


def _payload_digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _align_panel(
    frames: dict[str, pd.DataFrame],
    symbols: list[dict],
    panel_dates: list[pd.Timestamp],
    max_forward_fill: int,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    """Align raw OHLCV to canonical dates and mark missing/non-tradable bars."""
    columns = [entry["key"] for entry in symbols]
    index = pd.DatetimeIndex(panel_dates, name="Date")
    data: dict[str, pd.DataFrame] = {}
    present_parts = []
    tradable_parts = []
    for column in columns:
        frame = frames.get(column, ml_data._empty_ohlcv())
        aligned = frame.reindex(index)
        raw_present = ml_data.valid_bar_mask(aligned)
        volume_ok = raw_present & (aligned["Volume"].to_numpy(dtype=float) > 0)
        present_parts.append(raw_present)
        tradable_parts.append(volume_ok)
        raw_values = aligned[["Open", "High", "Low", "Close"]].to_numpy(dtype=float)
        clean = pd.DataFrame(np.where(raw_present[:, None], raw_values, np.nan), index=index, columns=["Open", "High", "Low", "Close"])
        raw_volume = aligned["Volume"].to_numpy(dtype=float)
        volume = pd.Series(np.where(raw_present, np.nan_to_num(raw_volume, nan=0.0), 0.0), index=index, dtype=float).clip(lower=0)
        if max_forward_fill > 0:
            clean = clean.ffill(limit=max_forward_fill)
        # Keep invalid/negative prices as NaN; yfinance/Eastmoney caches are
        # validated upstream, but never let a malformed row silently seed a feature.
        clean = clean.where(clean > 0)
        clean["High"] = clean[["High", "Open", "Close"]].max(axis=1)
        clean["Low"] = clean[["Low", "Open", "Close"]].min(axis=1)
        data[column] = clean.assign(Volume=volume)
    open_ = pd.DataFrame({col: data[col]["Open"].to_numpy() for col in columns}, index=index)
    high = pd.DataFrame({col: data[col]["High"].to_numpy() for col in columns}, index=index)
    low = pd.DataFrame({col: data[col]["Low"].to_numpy() for col in columns}, index=index)
    close = pd.DataFrame({col: data[col]["Close"].to_numpy() for col in columns}, index=index)
    volume = pd.DataFrame({col: data[col]["Volume"].to_numpy() for col in columns}, index=index)
    present = pd.DataFrame(np.column_stack(present_parts), index=index, columns=columns)
    tradable = pd.DataFrame(np.column_stack(tradable_parts), index=index, columns=columns)
    return {"open": open_, "high": high, "low": low, "close": close, "volume": volume}, present, tradable


def _aux_panels(symbols: list[dict], panel_dates: list[pd.Timestamp], sources: set[str], max_forward_fill: int) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], list[str]]:
    """Load & align the PIT auxiliary panels required by selected features."""
    warnings: list[str] = []
    if not (sources & {"aux", "fundamentals"}):
        return {}, {}, warnings
    try:
        from . import auxiliary as aux
    except Exception as error:  # pragma: no cover - dependency import failure
        raise FeatureDataUnavailable(f"Auxiliary data module is unavailable: {error}") from error
    columns = [entry["key"] for entry in symbols]
    codes = [entry["code"] for entry in symbols]
    code_to_key = {entry["code"]: entry["key"] for entry in symbols}
    index = pd.DatetimeIndex(panel_dates, name="Date")
    daily_aux: dict[str, pd.DataFrame] = {}
    fundamental_panels: dict[str, pd.DataFrame] = {}
    if "aux" in sources:
        try:
            raw_daily = aux.load_daily(codes, panel_dates[0].strftime("%Y-%m-%d"), panel_dates[-1].strftime("%Y-%m-%d"))
        except Exception as error:
            raise FeatureDataUnavailable(f"Could not read the daily auxiliary cache: {error}") from error
        fields = ["turnover_rate", "pe_ttm", "pb_mrq", "ps_ttm", "total_mv", "float_mv", "board"]
        per_field: dict[str, dict[str, pd.Series]] = {name: {} for name in fields}
        any_daily = False
        for code, frame in (raw_daily or {}).items():
            key = code_to_key.get(code) or code_to_key.get(ml_data.canonical_code(code))
            if key is None or not isinstance(frame, pd.DataFrame) or frame.empty:
                continue
            any_daily = True
            frame = frame.copy()
            try:
                frame.index = pd.DatetimeIndex(pd.to_datetime(frame.index, format="mixed", errors="coerce")).normalize()
            except Exception:
                continue
            frame = frame[~frame.index.isna()].sort_index()
            frame = frame[~frame.index.duplicated(keep="last")]
            aligned = frame.reindex(index)
            for name in fields:
                if name not in aligned.columns:
                    continue
                series = aligned[name]
                if name == "board":
                    per_field[name][key] = series.ffill()
                else:
                    numeric = pd.to_numeric(series, errors="coerce")
                    per_field[name][key] = numeric.ffill(limit=max_forward_fill) if max_forward_fill > 0 else numeric
        if not any_daily:
            raise FeatureDataUnavailable("Daily valuation/turnover/board cache has no rows for the selected stocks. Run Refresh data first.")
        for name in fields:
            daily_aux[name] = pd.DataFrame({key: per_field[name].get(key, pd.Series(np.nan, index=index)) for key in columns}, index=index)
        warnings.append(f"Valuation and turnover carry forward for up to {max_forward_fill} sessions. Board labels persist from first observation until replaced.")
    if "fundamentals" in sources:
        try:
            raw_fund = aux.load_fundamentals(codes)
        except Exception as error:
            raise FeatureDataUnavailable(f"Could not read the point-in-time fundamentals cache: {error}") from error
        if raw_fund is None or raw_fund.empty:
            raise FeatureDataUnavailable("Point-in-time fundamentals cache is empty for the selected stocks. Run Refresh data first.")
        raw_fund = raw_fund.copy()
        raw_fund["symbol"] = raw_fund["symbol"].astype(str)
        raw_fund["available_date"] = pd.to_datetime(raw_fund["available_date"], format="mixed", errors="coerce").dt.normalize()
        raw_fund = raw_fund.dropna(subset=["symbol", "available_date"])
        metric_map = {
            "revenue_yoy": "revenue_yoy",
            "profit_yoy": "profit_yoy",
            "roe": "roe",
            "gross_margin": "gross_margin",
            "net_margin": "net_margin",
            "debt_ratio": "debt_ratio",
            "ocf_per_share": "ocf_per_share",
            "eps": "eps",
            "bps": "bps",
        }
        for metric in metric_map:
            fundamental_panels[metric] = pd.DataFrame(np.nan, index=index, columns=columns, dtype=float)
        covered = 0
        for code in codes:
            key = code_to_key.get(code)
            if key is None:
                continue
            subset = raw_fund[raw_fund["symbol"] == code].copy()
            if subset.empty:
                continue
            covered += 1
            # Sweep observed revisions in time order; select the newest eligible
            # fiscal period, not the most recently modified older report.
            subset = subset.sort_values(["available_date", "report_date", "fetched_at"],kind="stable")
            observations = iter(subset.to_dict("records"))
            upcoming = next(observations, None)
            latest = {}
            chosen = []
            for day in index:
                while upcoming is not None and upcoming["available_date"] <= day:
                    period = upcoming["report_date"]
                    latest[period] = upcoming
                    upcoming = next(observations, None)
                chosen.append(latest[max(latest)] if latest else {})
            merged = pd.DataFrame(chosen,index=index)
            for metric in metric_map:
                source_name = metric_map[metric]
                if source_name in merged.columns:
                    fundamental_panels[metric][key] = pd.to_numeric(merged[source_name], errors="coerce").to_numpy()
        if covered == 0:
            raise FeatureDataUnavailable("Point-in-time fundamentals cache has no rows for the selected stocks. Run Refresh data first.")
        warnings.append(f"PIT fundamentals aligned for {covered}/{len(codes)} stocks; strict observed-vintage rows become usable only after publication and first observation; legacy mutable rows excluded.")
    return daily_aux, fundamental_panels, warnings


def required_aux_fields(config):
    fields={"daily":set(),"fundamentals":set()}
    aliases={"turnover_5":"turnover_rate","turnover_ratio":"turnover_rate",
             "market_cap_log":"total_mv","float_cap_log":"float_mv","sector_rel_ret_20d":"board"}
    for feature in config["features"]["selected"]:
        spec=ml_features.FEATURE_BY_ID.get(feature)
        if spec and spec.requires=="aux":
            fields["daily"].add(aliases.get(feature,feature))
        elif spec and spec.requires=="fundamentals":
            fields["fundamentals"].add(feature)
    return fields


def aux_readiness(config, entries=None, dates=None, *, panels=None):
    """Per-field per-member usable session counts; no vendor calls or writes."""
    fields=required_aux_fields(config)
    if not any(fields.values()):
        return {"outcome":"not_required","daily":{"ready":0,"total":0},"fundamentals":{"ready":0,"total":0}}
    if entries is None or dates is None:
        plan=ml_data.plan_coverage(config)
        entries=plan["eligible"]
        dates=list(pd.to_datetime(plan["calendar"]["panel_dates"]))
    if not dates or not entries:
        return {"outcome":"failed","error":"No eligible sessions or symbols"}
    need=list(dates)
    threshold=float(config["dataset"]["min_coverage"])
    result={}
    for kind,required in fields.items():
        info={"total":len(entries),"ready":0,"failed":0,"fields":{},"required_fields":sorted(required)}
        if not required:
            info["state"]="not_required"
            result[kind]=info
            continue
        try:
            if panels is None:
                daily,fund,_=_aux_panels(entries,need,{"aux" if kind=="daily" else "fundamentals"},int(config["dataset"]["max_forward_fill"]))
            else:
                daily,fund=panels
            tables=daily if kind=="daily" else fund
        except FeatureDataUnavailable as error:
            info["error"]=str(error)
            tables={}
        for entry in entries:
            counts={}
            for field in sorted(required):
                table=tables.get(field)
                series=table[entry["key"]] if table is not None and entry["key"] in table else pd.Series(np.nan,index=need)
                if field=="board":
                    valid=series.notna() & series.astype(str).str.strip().ne("")
                else:
                    valid=pd.Series(np.isfinite(pd.to_numeric(series,errors="coerce")),index=series.index)
                available=series.index[valid]
                count=int(valid.sum())
                counts[field]={"usable":count,"sessions":len(need),"coverage":count/len(need),
                    "first_date":str(available[0].date()) if count else None,
                    "last_date":str(available[-1].date()) if count else None}
            info["fields"][entry["code"]]=counts
            if all(c["usable"] and c["coverage"]+1e-12>=threshold for c in counts.values()):
                info["ready"]+=1
            else:
                info["failed"]+=1
        info["state"]="ready" if info["ready"]==len(entries) else "partial" if info["ready"] else "failed"
        result[kind]=info
    result["outcome"]="ready" if all(info["state"] in {"ready","not_required"} for info in result.values()) else "failed"
    return result


def _market_returns(panel_dates, close_panel, dataset=None):
    """Frozen explicit benchmark; missing sessions preserve missingness."""
    cfg=dataset or {}
    dates=pd.DatetimeIndex(panel_dates)
    if cfg.get("benchmark","szzs")=="equal_weight":
        return close_panel.reindex(dates).pct_change(fill_method=None).mean(axis=1,skipna=True)
    try:
        index = (ml_data.load_config_ohlcv("szzs", cfg) if cfg.get("adjustment")=="tushare_causal_adjusted"
                 else ml_data.load_index("szzs"))
    except (FileNotFoundError, OSError, ValueError, pd.errors.DatabaseError):
        return pd.Series(np.nan,index=dates,dtype=float)
    if index.empty:
        return pd.Series(np.nan,index=dates,dtype=float)
    return index["Close"].where(index["Close"]>0).reindex(dates).pct_change(fill_method=None)


def prepare_dataset(
    config: dict,
    *,
    progress=None,
    checkpoint=None,
    force: bool = False,
    frozen_contract: dict | None = None,
    ephemeral: bool = False,
    opening_snapshot=None,
) -> dict:
    """Build (or return cached) feature panel and manifest. Runs in a worker process."""
    config = normalize_config(config)
    digest, cache_payload, sources = dataset_fingerprint(config, frozen_contract=frozen_contract)
    all_entries = (ml_data.resolve_universe(config["dataset"]["universe"]) if frozen_contract is None
                   else frozen_contract["calendar_members"])
    if frozen_contract is not None:
        if frozen_contract.get("version") != 1 or not all_entries or not frozen_contract.get("members"):
            raise DatasetError("Invalid frozen universe contract")
        config["dataset"]["_frozen_codes"] = {entry["key"]:entry["code"] for entry in all_entries}
        if len(config["dataset"]["_frozen_codes"]) != len(all_entries):
            raise DatasetError("Duplicate frozen calendar member")
    target_dir = datasets_root() / digest
    manifest_path = target_dir / "manifest.json"
    if not ephemeral and manifest_path.exists() and not force:
        try:
            return load_manifest(digest, expected=cache_payload)
        except DatasetError:
            # Explicit preparation can replace a broken cache after a successful build.
            pass
    try:
        session_end=pd.Timestamp(config["dataset"]["end"])
        frames={entry["key"]:ml_data.load_panel_ohlcv(entry["key"],config["dataset"]).loc[:session_end] for entry in all_entries}
        plan = ml_data.plan_coverage(config, entries_override=all_entries,frames_override=frames)
    except Exception as error:
        raise DatasetError(f"Coverage audit failed: {error}") from error
    if not plan["eligible"] and frozen_contract is None:
        raise DatasetError("No stocks are eligible for this span and feature configuration. Review the exclusion reasons in Dataset.")
    calendar = plan["calendar"]
    if not calendar["sessions"]:
        raise DatasetError("No trading sessions exist inside the effective span.")
    dataset = config["dataset"]
    start = pd.Timestamp(dataset["start"])
    end = pd.Timestamp(dataset["end"])
    target_spec=TargetSpec.from_config(dataset)
    opening=target_spec.decision_phase=="open"
    horizon = int(dataset["horizon"])
    lookback = int(dataset["lookback"])
    sequence_length = effective_lookback(config)
    warmup = int(plan["features"]["warmup_sessions"])
    required_pre = int(plan["features"]["required_prehistory_sessions"])
    eligible_entries = ([entry for entry in all_entries if any(item["key"] == entry["key"] for item in plan["eligible"])]
                        if frozen_contract is None else frozen_contract["members"])
    if checkpoint:
        checkpoint("Aligning calendar and eligible series")
    quarantine = {item["date"] for item in calendar.get("all_quarantined_sessions", calendar.get("quarantined_sessions", []))}
    canonical=list(pd.to_datetime(calendar["all_dates"]))
    if opening_snapshot is not None:
        if not ephemeral or not opening or frozen_contract is None:
            raise DatasetError("Opening snapshot is only accepted in a frozen read-only opening panel")
        if not canonical or canonical[-1]!=pd.Timestamp(opening_snapshot.previous_session):
            raise DatasetError("Opening snapshot previous session does not match completed history")
        end=pd.Timestamp(opening_snapshot.session)
        canonical.append(end)
        for key,price in opening_snapshot.prices.items():
            frame=frames[key].copy()
            frame.loc[end,["Open","High","Low","Close","Volume"]]=[price if price is not None else np.nan,np.nan,np.nan,np.nan,np.nan]
            frames[key]=frame
    canonical = [day for day in canonical if day.strftime("%Y-%m-%d") not in quarantine]
    span_positions = [idx for idx, day in enumerate(canonical) if start <= day <= end]
    if not span_positions:
        raise DatasetError("No trading sessions exist inside the effective span after calendar quality filtering.")
    span_start_idx, span_end_idx = span_positions[0], span_positions[-1]
    build_start = max(0, span_start_idx - (sequence_length - 1) - warmup - 2)
    missing_calibration = (span_start_idx - build_start)
    needed = (sequence_length - 1) + warmup
    if missing_calibration < needed:
        raise DatasetError(
            f"Not enough pre-span sessions in the calendar to warm up the lookback and features: {missing_calibration} of {needed} required. Start later or reduce windows."
        )
    panel_dates = canonical[build_start: span_end_idx + 1]
    span_start_pos = span_start_idx - build_start
    end_pos = len(panel_dates) - 1
    if span_start_pos < 0 or (not ephemeral and end_pos < span_start_pos + horizon):
        raise DatasetError("Effective span is too short for the selected horizon and warm-up.")
    if progress:
        progress("Aligning OHLCV panels", 0, 1)
    panels, present, tradable = _align_panel(frames, eligible_entries, panel_dates, int(dataset["max_forward_fill"]))
    close = panels["close"]
    open_ = panels["open"]
    high = panels["high"]
    low = panels["low"]
    volume = panels["volume"]
    if checkpoint:
        checkpoint("Loading point-in-time auxiliary data")
    daily_aux, fundamental_panels, aux_warnings = _aux_panels(eligible_entries, panel_dates, sources, int(dataset["max_forward_fill"]))
    readiness = aux_readiness(config, eligible_entries, panel_dates, panels=(daily_aux,fundamental_panels))
    if readiness["outcome"]=="failed" and frozen_contract is None:
        raise FeatureDataUnavailable("Required auxiliary field/session coverage is below configured minimum.")
    market_returns = _market_returns(panel_dates, close.where(tradable), dataset)
    benchmark_features={"mkt_ret_1d","mkt_ret_20d","mkt_vol_20","excess_ret_20d","beta_60","beta_60d"}
    if benchmark_features.intersection(config["features"]["selected"]) and not market_returns.notna().any():
        raise FeatureDataUnavailable("Selected market features require observations of the chosen benchmark.")
    if checkpoint:
        checkpoint("Computing features")
    feature_array = ml_features.compute_features(
        close, open_, high, low, volume, market_returns,
        selected=list(config["features"]["selected"]),
        period_overrides=config["features"]["periods"],
        daily_aux=daily_aux,
        fundamental_panels=fundamental_panels,
        present=present,
        candle_price_encoding=config["features"].get("candle_price_encoding", "previous_close_relative"),
        candle_volume_encoding=config["features"].get("candle_volume_encoding", "log1p"),
    )
    feature_array = np.asarray(feature_array, dtype=np.float32)
    feature_array[~np.isfinite(feature_array)] = np.nan
    reference=close.to_numpy(dtype=float)
    origin_tradable=tradable.to_numpy(dtype=bool)
    if opening:
        # Current opening quote is obtained directly, never from cleaned/fill
        # data, current-day high/low/close/volume or label eligibility.
        reference=np.column_stack([frames[e["key"]]["Open"].reindex(panel_dates).to_numpy(dtype=float) for e in eligible_entries])
        previous=np.full_like(reference,np.nan)
        previous[1:]=close.where(tradable).to_numpy(dtype=float)[:-1]
        origin_tradable=np.isfinite(reference)&(reference>0)&np.isfinite(previous)&(previous>0)
        with np.errstate(divide="ignore",invalid="ignore"):
            gap=np.where(origin_tradable,reference/previous-1,np.nan).astype(np.float32)
        shifted=np.full_like(feature_array,np.nan)
        shifted[1:]=feature_array[:-1]
        feature_array=np.concatenate([shifted,gap[:,:,None]],axis=2)
        if opening_snapshot is not None:
            # Today's incomplete row must not enter any label or completed
            # feature computation. Only prior features + current gap are used.
            assert not tradable.iloc[-1].any()
    channels: list[dict] = []
    selected = list(config["features"]["selected"])
    for idx, feature_id in enumerate(selected):
        spec = ml_features.FEATURE_BY_ID[feature_id]
        channels.append({"name": feature_id, "label": spec.name, "base": feature_id, "group": spec.category, "is_flag": False, "requires": spec.requires})
    if opening:
        channels.append({"name":"open_gap","label":"Opening gap","base":"open_gap","group":"market","is_flag":False,"requires":"market"})
        selected.append("open_gap")
    if dataset["missing_flags"] and dataset["missing_policy"] == "median_impute":
        flags = np.isnan(feature_array).astype(np.float32)
        feature_array = np.concatenate([feature_array, flags], axis=2)
        for ch in list(channels):
            channels.append({"name":f"__missing__{ch['name']}","label":f"Missing: {ch['label']}","base":ch["name"],"group":ch["group"],"is_flag":True,"requires":ch["requires"]})
    feature_array = np.ascontiguousarray(feature_array.astype(np.float32, copy=False))
    # Direct OHLC target on the fixed canonical session offset.
    tradable_np=tradable.to_numpy(dtype=bool)
    H=horizon
    target_panels={**panels,"open":reference} if opening else panels
    target=label_panel(target_spec,target_panels,tradable_np,origin_tradable,benchmark_returns=market_returns)
    close_np32 = np.ascontiguousarray(close.to_numpy(dtype=np.float32))
    tradable_out = np.ascontiguousarray(origin_tradable)
    present_np = np.ascontiguousarray(present.to_numpy(dtype=bool))
    candidate_positions = list(range(span_start_pos, end_pos - H + 1))
    valid_counts = np.isfinite(target[candidate_positions]).sum(axis=1) if candidate_positions else np.array([], dtype=int)
    total_valid = int(np.isfinite(target[candidate_positions]).sum()) if candidate_positions else 0
    missing_by_feature = {name: int(np.isnan(feature_array[:, :, idx]).sum()) for idx, name in enumerate(selected)}
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "feature_version": FEATURE_VERSION,
        "dataset_id": digest,
        "created_at": _now_iso(),
        "config": {
            "dataset": deepcopy(dataset),
            "features": deepcopy(config["features"]),
        },
        "cache_payload": cache_payload,
        "effective_periods": cache_payload["periods"],
        "frozen_contract": {"version": 1,
            "calendar_members": [{k: e.get(k) for k in ("key","code","name","sector")} for e in all_entries],
            "members": [{k: e.get(k) for k in ("key","code","name","sector")} for e in eligible_entries]},
        "symbols": [{"key": entry["key"], "code": entry["code"], "name": entry["name"], "sector": entry["sector"]} for entry in eligible_entries],
        "excluded": [{"key": item["key"], "code": item["code"], "name": item["name"], "reasons": item["reasons"]} for item in plan["excluded"]],
        "channels": channels,
        "feature_count": feature_array.shape[2],
        "selected_logical_features": selected,
        "missing_flags": bool(dataset["missing_flags"] and dataset["missing_policy"] == "median_impute"),
        "lookback": lookback,
        "horizon": horizon,
        "target_type": "excess_return" if target_spec.output=="excess_return" else dataset["target"],
        "target_spec":target_spec.to_dict(),
        "price_basis":dataset["adjustment"],
        "span_start": dataset["start"],
        "span_end": dataset["end"],
        "span_start_pos": span_start_pos,
        "end_pos": end_pos,
        "panel_start": panel_dates[0].strftime("%Y-%m-%d"),
        "panel_end": panel_dates[-1].strftime("%Y-%m-%d"),
        "dates": [day.strftime("%Y-%m-%d") for day in panel_dates],
        "candidate_positions": [int(x) for x in candidate_positions],
        "candidate_dates": [panel_dates[x].strftime("%Y-%m-%d") for x in candidate_positions],
        "counts": {
            "panel_sessions": len(panel_dates),
            "span_sessions": len([day for day in panel_dates if start <= day <= end]),
            "candidate_sample_dates": len(candidate_positions),
            "stocks": len(eligible_entries),
            "samples_with_valid_target": total_valid,
            "samples_per_candidate_date": {panel_dates[pos].strftime("%Y-%m-%d"): int(count) for pos, count in zip(candidate_positions, valid_counts) if count} if len(candidate_positions) <= 1500 else {},
            "valid_targets_per_date_min": int(valid_counts.min()) if len(valid_counts) else 0,
            "valid_targets_per_date_max": int(valid_counts.max()) if len(valid_counts) else 0,
            "zero_volume_rows": int((present_np & ~tradable_np).sum()),
            "missing_rows": int((~present_np).sum()),
            "missing_values_by_feature": missing_by_feature,
        },
        "warmup_sessions": warmup,
        "required_prehistory_sessions": required_pre,
        "calendar_warnings": plan["warnings"],
        "aux_warnings": aux_warnings,
        "aux_sources": sorted(sources),
        "aux_readiness": readiness,
        "benchmark": dataset.get("benchmark","szzs"),
        "benchmark_coverage": float(market_returns.notna().mean()),
        "quarantined_sessions": plan["calendar"]["quarantined_sessions"],
        "calendar_version": ml_data.CALENDAR_VERSION,
        "calendar_source": "observed_open_sessions" if opening else "observed_valid_bars",
        "arrays": {
            "features": "features.npy",
            "target": "target.npy",
            "close": "close.npy",
            "reference": "reference.npy",
            "tradable": "tradable.npy",
            "present": "present.npy",
        },
        "array_shapes": {
            "features": list(feature_array.shape),
            "target": list(target.shape),
            "close": list(close_np32.shape),
        },
    }
    if "candle_contract" in cache_payload:
        manifest["candle_contract"] = cache_payload["candle_contract"]
    reference_out=np.ascontiguousarray(reference.astype(np.float32))
    if ephemeral:
        return {"manifest":manifest,"arrays":{"features":feature_array,"target":target,"close":close_np32,
                "reference":reference_out,"tradable":tradable_out,"present":present_np}}
    if dataset_fingerprint(config,frozen_contract=frozen_contract)[0]!=digest:
        raise DatasetError("Source changed during preparation; retry against a stable snapshot.")
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = datasets_root() / f".tmp-{digest[:12]}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    staging.mkdir(parents=True, exist_ok=False)
    try:
        np.save(staging / "features.npy", feature_array, allow_pickle=False)
        np.save(staging / "target.npy", target, allow_pickle=False)
        np.save(staging / "close.npy", close_np32, allow_pickle=False)
        np.save(staging / "reference.npy",reference_out, allow_pickle=False)
        np.save(staging / "tradable.npy", tradable_out, allow_pickle=False)
        np.save(staging / "present.npy", present_np, allow_pickle=False)
        manifest["checksums_sha256"] = {name: artifacts.sha256_file(staging/name) for name in manifest["arrays"].values()}
        _write_json(staging / "manifest.json", manifest)
        if target_dir.exists():
            replaced=target_dir.with_name(f".replaced-{digest[:12]}-{uuid.uuid4().hex}")
            os.replace(target_dir,replaced)
            try:
                os.replace(staging,target_dir)
            except Exception:
                os.replace(replaced,target_dir)
                raise
        else:
            os.replace(staging,target_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
    return manifest


def load_manifest(dataset_id: str, *, expected: dict | None = None) -> dict:
    if not dataset_id or any(ch not in "0123456789abcdef" for ch in dataset_id):
        raise ValueError("Invalid dataset id.")
    path = datasets_root() / dataset_id / "manifest.json"
    if not path.exists():
        raise FileNotFoundError("Prepared dataset not found. Prepare it again.")
    try:
        manifest = _read_json(path)
        payload = manifest.get("cache_payload", {})
        if not isinstance(payload, dict):
            raise DatasetError("Invalid cached dataset payload. Prepare the dataset again.")
        if "candle_contract" in manifest or any(name in CANDLE_IDS for name in payload.get("selected", [])):
            contract = candle_contract(manifest["config"])
            names = list(payload["selected"])
            if payload["target_spec"]["decision_phase"] == "open":
                names.append("open_gap")
            if payload["missing_flags"] and payload["missing_policy"] == "median_impute":
                names += [f"__missing__{name}" for name in names]
            if (not contract or contract != manifest.get("candle_contract") or contract != payload.get("candle_contract")
                    or _payload_digest(payload) != dataset_id or manifest["target_spec"] != payload["target_spec"]
                    or [ch["name"] for ch in manifest["channels"]] != names
                    or manifest["config"]["features"]["selected"] != payload["selected"]
                    or manifest["lookback"] != payload["lookback"] or manifest["price_basis"] != contract["price_basis"]):
                raise DatasetError("Inconsistent candle contract. Prepare the dataset again.")
        if expected is not None:
            valid = (
                manifest["dataset_id"] == dataset_id
                and manifest["schema_version"] == SCHEMA_VERSION
                and manifest["feature_version"] == FEATURE_VERSION
                and manifest["cache_payload"] == expected
                and isinstance(manifest.get("checksums_sha256"),dict)
                and manifest["horizon"] == expected["horizon"]
                and isinstance(manifest["dates"], list)
                and 0 <= manifest["span_start_pos"] <= manifest["end_pos"] < len(manifest["dates"])
                and all(manifest["arrays"][key] == f"{key}.npy" and (path.parent / f"{key}.npy").is_file()
                        for key in ("features", "target", "close","reference", "present", "tradable"))
            )
            if not valid:
                raise DatasetError("Cached dataset is incomplete or inconsistent. Prepare the dataset again.")
        return manifest
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise DatasetError("Invalid cached dataset manifest. Prepare the dataset again.") from error


def load_dataset(dataset_id: str, *, expected: dict | None = None) -> dict:
    manifest = load_manifest(dataset_id, expected=expected)
    directory = datasets_root() / dataset_id
    arrays: dict[str, np.ndarray] = {}
    expected_names = {name:f"{name}.npy" for name in ("features","target","close","reference","tradable","present")}
    if manifest.get("arrays") != expected_names:
        raise DatasetError("Invalid dataset array paths")
    try:
        paths = artifacts.verify_files(directory, list(expected_names.values()), manifest.get("checksums_sha256"))
        dates=manifest["dates"]
        if not dates or dates!=sorted(set(dates)) or manifest["dataset_id"]!=dataset_id:
            raise DatasetError("Invalid dataset identity or session order")
        shape=(len(dates),len(manifest["symbols"]))
        for name, filename in expected_names.items():
            array=np.load(paths[filename],mmap_mode="r",allow_pickle=False)
            required_shape=(*shape,manifest["feature_count"]) if name=="features" else shape
            required_type=np.dtype(bool) if name in {"tradable","present"} else np.dtype(np.float32)
            if array.shape!=required_shape or array.dtype!=required_type:
                raise DatasetError(f"Invalid dataset array dimensions or dtype: {name}")
            arrays[name]=array
    except (artifacts.IntegrityError,OSError,KeyError,ValueError,TypeError) as error:
        raise DatasetError(f"Dataset integrity check failed: {error}") from error
    return {"manifest": manifest, "arrays": arrays, "directory": directory}


def latest_manifest() -> dict | None:
    root = datasets_root()
    if not root.exists():
        return None
    candidates = []
    for manifest_path in root.glob("*/manifest.json"):
        try:
            record = _read_json(manifest_path)
            candidates.append((record.get("created_at", ""), manifest_path.stat().st_mtime_ns, record))
        except Exception:
            continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[1], item[0]))
    return candidates[-1][2]


# ── splits ────────────────────────────────────────────────────────────────────

def split_plan(manifest: dict, validation: dict) -> dict:
    """Chronological/walk-forward split plan with horizon+embargo purging."""
    start_pos = int(manifest["span_start_pos"])
    end_pos = int(manifest["end_pos"])
    horizon = int(manifest["horizon"])
    embargo = int(validation.get("embargo_sessions", 0))
    purge = horizon + embargo
    candidate = list(range(start_pos, max(start_pos, end_pos - horizon + 1)))
    if len(candidate) < 10:
        raise DatasetError("Too few candidate sessions inside the effective span for training and evaluation.")
    train_ratio, val_ratio, test_ratio = (float(validation[k]) for k in ("train_ratio", "val_ratio", "test_ratio"))
    n = len(candidate)
    n_train = max(1, int(np.floor(n * train_ratio)))
    n_val = max(1, int(np.floor(n * val_ratio)))
    if n_train + n_val >= n:
        raise DatasetError("Split proportions leave no test sessions. Reduce training/validation proportions.")
    train_end = candidate[n_train - 1]
    val_start = candidate[n_train]
    val_end = candidate[min(n - 1, n_train + n_val - 1)]
    test_start = candidate[n_train + n_val]
    test_end = candidate[-1]
    # Purge every earlier split's labels before the next block begins.
    train_positions = list(range(start_pos, min(train_end, val_start - purge - 1) + 1))
    val_positions = list(range(val_start, min(val_end, test_start - purge - 1) + 1))
    test_positions = list(range(test_start, test_end + 1))
    if not train_positions or not val_positions or not test_positions:
        raise DatasetError("After purging horizon + embargo sessions, at least one split is empty. Shorten the span or adjust proportions.")
    # Preserve locked test dates. Partition the pre-test validation span into
    # selection and a later calibration block, purging the new boundary.
    original_val=val_positions
    fraction=float(validation.get("calibration_fraction",0))
    calibration_positions=[]
    n_cal=int(np.floor(len(original_val)*fraction))
    if n_cal>0:
        cal_start=original_val[-n_cal]
        selection_end=cal_start-purge-1
        proposed=[pos for pos in original_val if pos<=selection_end]
        wf_possible=(validation.get("method")!="walk_forward" or
            selection_end-int(validation.get("wf_val_sessions",40))+1
            -(int(validation.get("wf_folds",3))-1)*int(validation.get("wf_step_sessions",40))-purge-1>=start_pos)
        if proposed and wf_possible:
            val_positions=proposed
            calibration_positions=original_val[-n_cal:]
    plan = {
        "split_version": 3 if fraction>0 else 2,
        "calibration_positions":calibration_positions,
        "method": "chronological",
        "purge_sessions": purge,
        "horizon": horizon,
        "embargo_sessions": embargo,
        "candidate_positions": candidate,
        "train_positions": train_positions,
        "val_positions": val_positions,
        "test_positions": test_positions,
        "folds": [],
        "initial_boundaries": {"train_end": train_end, "val_start": val_start, "val_end": val_end, "test_start": test_start, "test_end": test_end},
    }
    if validation.get("method") == "walk_forward":
        folds_count = int(validation.get("wf_folds", 3))
        val_sessions = int(validation.get("wf_val_sessions", 40))
        step = int(validation.get("wf_step_sessions", 40))
        pretest_last = val_positions[-1]
        folds: list[dict] = []
        val_end_fold = pretest_last
        for _ in range(folds_count):
            val_start_fold = val_end_fold - val_sessions + 1
            train_last_fold = val_start_fold - purge - 1
            if val_start_fold <= start_pos or train_last_fold < start_pos:
                break
            folds.append({
                "fold": len(folds) + 1,
                "train_positions": list(range(start_pos, train_last_fold + 1)),
                "val_positions": list(range(val_start_fold, val_end_fold + 1)),
            })
            val_end_fold -= step
        if len(folds) != folds_count:
            raise DatasetError(f"History supports {len(folds)} of {folds_count} requested walk-forward folds. Reduce the window, step or fold count.")
        folds.reverse()
        for idx, fold in enumerate(folds, 1):
            fold["fold"] = idx
        plan["method"] = "walk_forward"
        plan["requested_folds"] = folds_count
        plan["folds"] = folds
        plan["published_fold"] = len(folds)
        # The final fold defines the published model's training/validation curves;
        # its test block is still the untouched final chronological block.
        plan["train_positions"] = folds[-1]["train_positions"]
        plan["val_positions"] = folds[-1]["val_positions"]
        plan["test_positions"] = test_positions
    return plan


def split_preview(manifest: dict, validation: dict) -> dict:
    try:
        plan = split_plan(manifest, validation)
    except DatasetError as error:
        return {"error": str(error)}
    dates = manifest["dates"]
    def range_info(positions: list[int]) -> dict:
        if not positions:
            return {"sessions": 0, "start": None, "end": None}
        return {"sessions": len(positions), "start": dates[positions[0]], "end": dates[positions[-1]]}
    return {
        "method": plan["method"],
        "split_version": plan["split_version"],
        "requested_folds": plan.get("requested_folds", 0),
        "realized_folds": len(plan["folds"]),
        "purge_sessions": plan["purge_sessions"],
        "train": range_info(plan["train_positions"]),
        "validation": range_info(plan["val_positions"]),
        "calibration": range_info(plan["calibration_positions"]),
        "test": range_info(plan["test_positions"]),
        "folds": [
            {
                "fold": fold["fold"],
                "train": range_info(fold["train_positions"]),
                "validation": range_info(fold["val_positions"]),
            }
            for fold in plan["folds"]
        ],
        "published_fold": plan.get("published_fold"),
        "test_locked": True,
    }


def sample_pairs(manifest: dict, positions: Iterable[int], arrays: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (time_positions, stock_indices) with finite targets."""
    positions = list(positions)
    if arrays is not None:
        target = np.asarray(arrays["target"])
    else:
        target_path = datasets_root() / manifest["dataset_id"] / manifest["arrays"]["target"]
        target = np.load(target_path, mmap_mode="r", allow_pickle=False)
    t_parts, i_parts = [], []
    for pos in positions:
        valid = np.isfinite(target[pos])
        stocks = np.flatnonzero(valid)
        if len(stocks):
            t_parts.append(np.full(len(stocks), pos, dtype=np.int64))
            i_parts.append(stocks.astype(np.int64))
    if not t_parts:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)
    return np.concatenate(t_parts), np.concatenate(i_parts)


def _candle_window(manifest: dict, arrays: dict, t: int, i: int, sample: int) -> dict:
    """One chronological sample before fold-specific preprocessing, bounded by L × 5."""
    channels = [ch["name"] for ch in manifest["channels"]]
    indices = [j for j, name in enumerate(channels) if name in CANDLE_IDS]
    opening = manifest["target_spec"]["decision_phase"] == "open"
    length = manifest["candle_contract"].get("lookback", manifest["lookback"])
    sequence_length = effective_lookback(manifest["config"])
    if not 1 <= length <= 252 or t < length - 1 + int(opening):
        raise DatasetError("Invalid candle window bounds")
    rows = []
    for pos in range(t - length + 1, t + 1):
        completed = pos - int(opening)
        values = arrays["features"][pos, i, indices]
        rows.append({
            "date": manifest["dates"][completed],
            "observed": bool(arrays["present"][completed, i]),
            "values": [float(v) if np.isfinite(v) else None for v in values],
        })
    return {
        "sample": sample, "shape": [sequence_length, manifest["feature_count"]],
        "candle_lookback": length,
        "channels": [channels[j] for j in indices], "rows": rows,
        "open_gap": float(arrays["features"][t, i, channels.index("open_gap")]) if opening else None,
        "candle_contract": manifest["candle_contract"],
    }


def preview_rows(dataset_id: str, limit: int = 40, sample: int = 0) -> dict:
    """Small prepared-sample preview for the Dataset area."""
    bundle = load_dataset(dataset_id)
    manifest, arrays = bundle["manifest"], bundle["arrays"]
    positions = manifest["candidate_positions"]
    if not positions:
        return {"columns": [], "rows": [], "total": 0}
    pairs = sample_pairs(manifest, positions, arrays)
    t_all, i_all = pairs
    total = len(t_all)
    take = min(total, max(1, limit))
    # Spread first rows chronologically while keeping the request bounded.
    indices = np.linspace(0, total - 1, take).astype(int) if total else np.array([], dtype=int)
    rows = []
    spec=TargetSpec.from_config({"target_spec":manifest["target_spec"]})
    for idx in indices:
        t, i = int(t_all[idx]), int(i_all[idx])
        reference=float(arrays["reference"][t,i])
        encoded=float(arrays["target"][t,i])
        row = {
            "date": manifest["dates"][t],
            "symbol": manifest["symbols"][i]["code"],
            "name": manifest["symbols"][i]["name"],
            "reference_close": reference if spec.reference_field=="close" else None,
            "target_return": float(spec.relative(encoded)) if spec.output in {"return","excess_return"} else None,
            "reference_value":reference,"reference_field":spec.reference_field,
            "target_field":spec.target_field,"target_value":float(spec.decode(reference,encoded)),
            "encoded_target":encoded,
            "predicted_target_date": manifest["dates"][t + manifest["horizon"]] if t + manifest["horizon"] < len(manifest["dates"]) else None,
            "features": {
                manifest["channels"][j]["name"]: (None if not np.isfinite(arrays["features"][t, i, j]) else round(float(arrays["features"][t, i, j]), 6))
                for j in range(manifest["feature_count"])
            },
        }
        rows.append(row)
    if sample < 0 or (sample and sample >= len(rows)):
        raise ValueError("Select a sample in the preview.")
    window = None
    if rows and manifest.get("candle_contract"):
        idx = indices[sample]
        window = _candle_window(manifest, arrays, int(t_all[idx]), int(i_all[idx]), sample)
    return {
        "window": window,
        "columns": ["date", "symbol", "name", "reference_close", "target_return", *[ch["name"] for ch in manifest["channels"]]],
        "rows": rows,
        "total": total,
        "preview_feature_columns": [ch["name"] for ch in manifest["channels"]],
    }


def dataset_summary(manifest: dict) -> dict:
    """Compact payload for bootstrap/UI (no arrays)."""
    keys = [
        "dataset_id", "created_at", "schema_version", "feature_version", "effective_periods", "config", "symbols", "channels",
        "feature_count", "selected_logical_features", "missing_flags", "lookback", "horizon", "target_type","target_spec","price_basis", "candle_contract",
        "span_start", "span_end", "span_start_pos", "end_pos", "panel_start", "panel_end", "counts",
        "warmup_sessions", "required_prehistory_sessions", "calendar_warnings", "aux_warnings", "aux_sources",
        "benchmark", "quarantined_sessions", "candidate_dates", "excluded", "dates", "array_shapes",
        "frozen_contract", "cache_payload", "calendar_version", "calendar_source", "checksums_sha256",
    ]
    return {key: manifest.get(key) for key in keys}
