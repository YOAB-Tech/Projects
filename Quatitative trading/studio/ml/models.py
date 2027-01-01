"""Model definitions, window summaries and safe tensor/model serialisation."""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd


SUMMARY_STATS = ("last", "mean", "std", "min", "max", "slope")


class DeviceError(RuntimeError):
    pass


def torch_modules():
    try:
        import torch
        from torch import nn
    except Exception as error:  # pragma: no cover
        raise DeviceError(f"PyTorch is not available: {error}") from error
    return torch, nn


def cuda_available() -> bool:
    try:
        torch, _ = torch_modules()
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def resolve_device(requested: str) -> str:
    torch, _ = torch_modules()
    if requested == "cpu":
        return "cpu"
    if requested in {"auto", "cuda"}:
        if torch.cuda.is_available():
            return "cuda"
        if requested == "cuda":
            raise DeviceError("GPU (CUDA) was requested but CUDA is not available. Choose Auto or CPU.")
        return "cpu"
    raise DeviceError(f"Unknown device: {requested}")


def seed_everything(seed: int) -> None:
    import random
    random.seed(seed)
    np.random.seed(seed % (2**32 - 1))
    try:
        torch, _ = torch_modules()
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    except DeviceError:
        pass


def build_gru(input_size: int, model_config: dict, device: str):
    torch, nn = torch_modules()
    seed = int(model_config.get("seed", 42))
    seed_everything(seed)

    class GRUNet(nn.Module):
        def __init__(self):
            super().__init__()
            hidden = int(model_config.get("hidden_size", 48))
            layers = int(model_config.get("num_layers", 1))
            dropout = float(model_config.get("dropout", 0.2))
            self.gru = nn.GRU(
                input_size=input_size,
                hidden_size=hidden,
                num_layers=layers,
                batch_first=True,
                dropout=dropout if layers > 1 else 0.0,
            )
            self.head_dropout = nn.Dropout(dropout)
            self.head = nn.Linear(hidden, 1)

        def forward(self, x):
            output, _ = self.gru(x)
            last = output[:, -1, :]
            return self.head(self.head_dropout(last)).squeeze(-1)

    model = GRUNet()
    return model.to(torch.device(device))


def state_dict_to_numpy(model) -> dict[str, np.ndarray]:
    return {key: value.detach().cpu().numpy().astype(np.float32, copy=True) for key, value in model.state_dict().items()}


def load_gru_weights(model, arrays: dict[str, np.ndarray]) -> None:
    torch, _ = torch_modules()
    state = model.state_dict()
    converted = {}
    for key, value in arrays.items():
        if key not in state:
            raise ValueError(f"Unexpected tensor key in model weights: {key}")
        tensor = torch.from_numpy(np.array(value, copy=True))
        if tuple(tensor.shape) != tuple(state[key].shape):
            raise ValueError(f"Shape mismatch for {key}: {tuple(tensor.shape)} vs {tuple(state[key].shape)}")
        converted[key] = tensor.to(device=state[key].device, dtype=state[key].dtype)
    model.load_state_dict(converted, strict=True)


def _windows(features: np.ndarray, t_idx: np.ndarray, i_idx: np.ndarray, lookback: int, *, lengths=None) -> np.ndarray:
    if len(t_idx) == 0:
        return np.empty((0, lookback, features.shape[2]), dtype=np.float32)
    offsets = np.arange(-(lookback - 1), 1, dtype=np.int64)
    positions = np.asarray(t_idx, dtype=np.int64)[:, None] + offsets[None, :]
    stocks = np.asarray(i_idx, dtype=np.int64)[:, None]
    if positions.min() < 0 or positions.max() >= features.shape[0]:
        raise ValueError("Window position outside the feature panel.")
    window = np.asarray(features[positions, stocks, :], dtype=np.float32)
    if lengths is not None:
        if len(lengths) != features.shape[2] or any(not 1 <= n <= lookback for n in lengths):
            raise ValueError("Invalid per-channel window lengths.")
        for j, n in enumerate(lengths):
            window[:, :lookback-n, j] = 0.
    return window


def predict_gru_standardized(model, features: np.ndarray, t_idx: np.ndarray, i_idx: np.ndarray, lookback: int, device: str, batch_size: int = 512, *, lengths=None) -> np.ndarray:
    """Predict standardised target for each (t, stock) window."""
    torch, _ = torch_modules()
    model.eval()
    out_parts: list[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(t_idx), batch_size):
            stop = min(len(t_idx), start + batch_size)
            batch = _windows(features, t_idx[start:stop], i_idx[start:stop], lookback, lengths=lengths)
            tensor = torch.from_numpy(np.ascontiguousarray(batch)).to(device)
            prediction = model(tensor)
            out_parts.append(prediction.detach().cpu().numpy().astype(np.float64))
    return np.concatenate(out_parts) if out_parts else np.empty(0, dtype=np.float64)


def summary_names(channels: list[dict]) -> list[str]:
    names = []
    for channel in channels:
        for stat in SUMMARY_STATS:
            names.append(f"{channel['name']}__{stat}")
    return names


def make_summaries(features: np.ndarray, lookback: int) -> np.ndarray:
    """Window summaries without materialising [samples x lookback x features].

    Output shape: ``[T - L + 1, N, F * 6]``; for a sample at panel position t use
    row ``t - (L - 1)``. Columns are channel-major
    ``last, mean, std, min, max, slope``. ``slope`` is net change per step
    (last - first) / (L - 1).
    """
    T, N, F = features.shape
    L = int(lookback)
    if T < L:
        return np.empty((0, N, F * len(SUMMARY_STATS)), dtype=np.float32)
    out_t = T - L + 1
    out = np.empty((out_t, N, F * len(SUMMARY_STATS)), dtype=np.float32)
    for j in range(F):
        frame = pd.DataFrame(np.asarray(features[:, :, j], dtype=np.float32))
        rolling = frame.rolling(L, min_periods=L)
        last = frame.iloc[L - 1:]
        mean = rolling.mean().iloc[L - 1:]
        std = rolling.std(ddof=0).iloc[L - 1:]
        first = frame.shift(L - 1).iloc[L - 1:]
        minimum = rolling.min().iloc[L - 1:]
        maximum = rolling.max().iloc[L - 1:]
        slope = (last - first) / float(L - 1) if L > 1 else pd.DataFrame(np.zeros_like(last.to_numpy()), index=last.index, columns=last.columns)
        for s, value in enumerate((last, mean, std, minimum, maximum, slope)):
            out[:, :, j * 6 + s] = value.to_numpy(dtype=np.float32, copy=False)
    out[~np.isfinite(out)] = np.nan
    return out


def window_summaries_at(features: np.ndarray, t_positions: np.ndarray, stock_indices: np.ndarray, lookback: int) -> np.ndarray:
    """Summaries for explicit windows ending at t_positions (used by inference)."""
    indices = np.asarray(t_positions, dtype=np.int64) - (int(lookback) - 1)
    summaries = make_summaries(features, int(lookback))
    if len(indices) and (indices.min() < 0 or indices.max() >= summaries.shape[0]):
        raise ValueError("Prediction window is outside the feature panel.")
    return np.asarray(summaries[indices, np.asarray(stock_indices, dtype=np.int64), :], dtype=np.float32)


def aggregate_importance(names, values, channels: list[dict], *, sources=None) -> tuple[list[dict], list[dict]]:
    """Aggregate summary/channel importances to base logical features."""
    channel_map = {channel["name"]: channel for channel in channels}
    base: dict[str, float] = {}
    detail: list[dict] = []
    for name, value in zip(names, np.asarray(values, dtype=np.float64)):
        raw = float(value) if np.isfinite(value) else 0.0
        if sources is not None:
            channel_name, stat = next(sources)
        elif name in channel_map:
            channel_name, stat = name, ""
        elif "__" in name:
            channel_name, stat = name.rsplit("__", 1)
        else:
            channel_name, stat = name, ""
        channel = channel_map.get(channel_name)
        base_name = channel.get("base", channel_name) if channel else channel_name
        label = channel.get("label", base_name) if channel else base_name
        if channel and channel.get("is_flag"):
            label = f"Missing · {base_name}"
            base_name = f"__missing__{base_name}"
        base[base_name] = base.get(base_name, 0.0) + max(raw, 0.0)
        detail.append({"name": name, "base": base_name, "label": label, "stat": stat, "importance": raw})
    ordered = [{"feature": key, "label": channel_map.get(key, {}).get("label", key if not key.startswith("__missing__") else "Missing · " + key.removeprefix("__missing__")), "importance": value} for key, value in sorted(base.items(), key=lambda item: item[1], reverse=True) if value > 0]
    return ordered, detail
