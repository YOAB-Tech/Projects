"""Daily candle channels on the canonical session calendar."""

import numpy as np
import pandas as pd


CANDLE_IDS = ("ohlcv_open", "ohlcv_high", "ohlcv_low", "ohlcv_close", "ohlcv_volume")
PRICE_ENCODINGS = ("previous_close_relative", "raw_level")
VOLUME_ENCODINGS = ("log1p", "raw_volume")


def resolved_candle_lookback(config):
    """Zero inherits the general lookback; otherwise use a whole session count."""
    value = config["features"].get("candle_lookback", 0)
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not np.isfinite(value) or not 0 <= value <= 252 or int(value) != value):
        raise ValueError("Candle lookback must be a whole number from 0 to 252.")
    return int(value) or int(config["dataset"]["lookback"])


def channel_lookbacks(config, channels):
    """Per-channel observed length, including matching missingness flags."""
    base = int(config["dataset"]["lookback"])
    candle = resolved_candle_lookback(config)
    return tuple(candle if ch.get("base", ch["name"]) in CANDLE_IDS else base for ch in channels)


def effective_lookback(config):
    channels = [{"name": name} for name in config["features"]["selected"]]
    if config["dataset"].get("decision_phase") == "open":
        channels.append({"name": "open_gap"})
    return max(channel_lookbacks(config, channels), default=int(config["dataset"]["lookback"]))


def candle_contract(config: dict) -> dict | None:
    features = config["features"]
    if not any(name in CANDLE_IDS for name in features["selected"]):
        return None
    contract = {
        "version": 1,
        "price_encoding": features.get("candle_price_encoding", "previous_close_relative"),
        "volume_encoding": features.get("candle_volume_encoding", "log1p"),
        "price_basis": config["dataset"]["adjustment"],
        "observation_policy": "valid_bar_before_fill_v1",
    }
    length = resolved_candle_lookback(config)
    if length != int(config["dataset"]["lookback"]):
        contract["lookback"] = length
    return contract


def encode_candle_panels(panels: dict[str, pd.DataFrame], present: pd.DataFrame | None, *,
                         selected: list[str], price_encoding: str, volume_encoding: str) -> dict[str, pd.DataFrame]:
    """Mask filled rows before shifting, including the denominator of each price ratio."""
    if price_encoding not in PRICE_ENCODINGS or volume_encoding not in VOLUME_ENCODINGS:
        raise ValueError("Unknown candle encoding")

    def observed(field: str) -> pd.DataFrame:
        values = panels[field]
        valid = np.isfinite(values) & ((values >= 0) if field == "volume" else (values > 0))
        return values.where(valid if present is None else valid & present)

    previous = None
    encoded = {}
    for name in selected:
        if name not in CANDLE_IDS:
            continue
        field = name.removeprefix("ohlcv_")
        values = observed(field)
        if field == "volume":
            if volume_encoding == "log1p":
                values = np.log1p(values)
        elif price_encoding == "previous_close_relative":
            if previous is None:
                previous = observed("close").shift(1)
            values = values / previous - 1
        encoded[name] = values
    return encoded
