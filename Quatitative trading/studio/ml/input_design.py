"""Column order shared by LightGBM fitting, evaluation and standalone scores."""
from dataclasses import dataclass
import re

import numpy as np

from . import models
from .candles import CANDLE_IDS, candle_contract, channel_lookbacks


@dataclass(frozen=True)
class TabularInputDesign:
    mode: str
    lookback: int
    channels: tuple[str, ...]
    lagged: tuple[bool, ...]
    columns: tuple[str, ...]
    lengths: tuple[int, ...]

    @property
    def width(self):
        return len(self.columns)

    def column_sources(self):
        for name, ordered, length in zip(self.channels, self.lagged, self.lengths):
            for stat in _stats(ordered, length):
                yield name, stat


def _stats(ordered, lookback):
    return (f"lag_{i:03d}" for i in reversed(range(lookback))) if ordered else models.SUMMARY_STATS


def build_input_design(channels, lookback, mode="auto", *, lengths=None):
    names = tuple(ch["name"] for ch in channels)
    if (not names or len(set(names)) != len(names) or not 1 <= lookback <= 252
            or any(not re.fullmatch(r"[a-zA-Z0-9_]+", name) for name in names)):
        raise ValueError("Invalid input channels or lookback.")
    candle = tuple(ch.get("base", ch["name"]) in CANDLE_IDS for ch in channels)
    if mode == "auto":
        mode = "candle_lags_plus_summaries_v1" if any(candle) else "summary_v1"
    if mode not in {"summary_v1", "candle_lags_plus_summaries_v1", "all_lags_v1"}:
        raise ValueError("Unsupported LightGBM input mode.")
    lagged = tuple(mode == "all_lags_v1" or (mode == "candle_lags_plus_summaries_v1" and c) for c in candle)
    lengths = tuple(lengths) if lengths is not None else (lookback,) * len(names)
    if len(lengths) != len(names) or any(not isinstance(n, (int, np.integer)) or not 1 <= n <= 252 for n in lengths):
        raise ValueError("Invalid per-channel window lengths.")
    columns = tuple(f"{name}__{stat}" for name, ordered, length in zip(names, lagged, lengths) for stat in _stats(ordered, length))
    return TabularInputDesign(mode, max(lengths), names, lagged, columns, lengths)


def model_input_contract(config, channels, design=None):
    names = [ch["name"] for ch in channels]
    lookback = int(config["dataset"]["lookback"])
    lengths = channel_lookbacks(config, channels)
    if design is None and config["model"]["architecture"] == "lightgbm":
        design = build_input_design(channels, lookback, config["model"]["lgbm_input_mode"], lengths=lengths)
    columns = list(design.columns) if design else names
    contract = {
        "version": 1, "mode": design.mode if design else "gru_sequence_v1",
        "lookback": lookback, "channels": names,
        "columns": columns, "width": len(columns), "candle_contract": candle_contract(config),
    }
    if any(n != lookback for n in lengths):
        contract.update(version=2, channel_lookbacks=list(lengths), sequence_length=max(lengths))
    return contract


def design_summary(manifest):
    design = manifest.get("input_design")
    if isinstance(design, dict):
        return {key: design.get(key) for key in ("version", "mode", "width", "lookback", "candle_contract", "sequence_length", "channel_lookbacks") if key in design}
    return None


def tabular_windows_at(features, t_idx, i_idx, design, *, checkpoint=None):
    """Gather only requested date/stock pairs into one contiguous float32 matrix."""
    t, i = np.asarray(t_idx, dtype=np.int64), np.asarray(i_idx, dtype=np.int64)
    length = design.lookback
    if t.ndim != 1 or t.shape != i.shape or features.shape[2] != len(design.channels):
        raise ValueError("Input panel or sample dimensions differ from design.")
    if len(t) and (t.min() < length - 1 or t.max() >= len(features) or i.min() < 0 or i.max() >= features.shape[1]):
        raise ValueError("Window outside the feature panel.")
    out = np.empty((len(t), design.width), dtype=np.float32)
    if not len(t):
        return out
    if design.mode == "summary_v1" and all(n == length for n in design.lengths):
        # Preserve pandas' exact legacy rolling arithmetic. Bound temporary
        # allocations to a single channel and a block of requested stocks.
        stocks = np.unique(i)
        block = max(1, 250_000 // len(features))
        for start in range(0, len(stocks), block):
            selected = stocks[start:start+block]
            rows = np.flatnonzero((i >= selected[0]) & (i <= selected[-1]))
            indices = np.searchsorted(selected, i[rows])
            for j in range(len(design.channels)):
                if checkpoint:
                    checkpoint()
                out[rows, j*6:j*6+6] = models.window_summaries_at(
                    features[:, selected, j:j+1], t[rows], indices, length)
        return out
    # This view is never materialized. Gather one channel per batch and
    # compute non-candle statistics solely from that window, as in scoring.
    windows = np.lib.stride_tricks.sliding_window_view(features, length, axis=0)
    for start in range(0, len(t), 4096):
        if checkpoint:
            checkpoint()
        batch = slice(start, start + 4096)
        starts = t[batch] - length + 1
        col = 0
        for j, ordered in enumerate(design.lagged):
            width = design.lengths[j]
            values = windows[starts, i[batch], j, -width:]
            if ordered:
                out[batch, col:col+width] = values
                col += width
            else:
                last = values[:, -1]
                out[batch, col:col+6] = np.column_stack((
                    last, values.mean(axis=1, dtype=np.float64), values.std(axis=1, dtype=np.float64),
                    values.min(axis=1), values.max(axis=1), (last - values[:, 0]) / max(1, width - 1),
                ))
                col += 6
    return out
