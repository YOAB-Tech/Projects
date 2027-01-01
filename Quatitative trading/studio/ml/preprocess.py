"""Training-only feature preprocessing fitted strictly before validation/test."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


class FeaturePreprocessor:
    def __init__(self, channels: list[dict], config: dict):
        self.channels = channels
        self.normalization = str(config.get("normalization", "train_zscore"))
        self.winsorize = bool(config.get("winsorize", True))
        self.winsor_lower = float(config.get("winsor_lower", 0.01))
        self.winsor_upper = float(config.get("winsor_upper", 0.99))
        self.missing_policy = str(config.get("missing_policy", "median_impute"))
        count = len(channels)
        self.mean = np.zeros(count, dtype=np.float64)
        self.std = np.ones(count, dtype=np.float64)
        self.median = np.zeros(count, dtype=np.float64)
        self.q_low = np.full(count, -1e12, dtype=np.float64)
        self.q_high = np.full(count, 1e12, dtype=np.float64)
        self.q25 = np.zeros(count, dtype=np.float64)
        self.q75 = np.ones(count, dtype=np.float64)
        self.fitted = False

    @property
    def is_flag(self) -> np.ndarray:
        return np.array([bool(channel.get("is_flag")) for channel in self.channels], dtype=bool)

    def fit(self, features: np.ndarray, train_end_pos: int) -> "FeaturePreprocessor":
        """Fit only on panel rows 0..train_end_pos (training and causal warm-up)."""
        if train_end_pos < 0:
            raise ValueError("Training range is empty; cannot fit preprocessing.")
        flags = self.is_flag
        for j in range(features.shape[2]):
            if flags[j]:
                continue
            values = np.asarray(features[: train_end_pos + 1, :, j], dtype=np.float64).ravel()
            values = values[np.isfinite(values)]
            if values.size == 0:
                self.mean[j], self.std[j], self.median[j] = 0.0, 1.0, 0.0
                self.q_low[j], self.q_high[j], self.q25[j], self.q75[j] = -1e12, 1e12, 0.0, 1.0
                continue
            self.mean[j] = float(np.mean(values))
            std = float(np.std(values, ddof=0))
            self.std[j] = std if std > 1e-12 else 1.0
            self.median[j] = float(np.median(values))
            self.q25[j], self.q75[j] = (float(x) for x in np.quantile(values, [0.25, 0.75]))
            self.q_low[j] = float(np.quantile(values, self.winsor_lower))
            self.q_high[j] = float(np.quantile(values, self.winsor_upper))
        self.fitted = True
        return self

    def transform(self, features: np.ndarray) -> np.ndarray:
        if not self.fitted:
            raise RuntimeError("Feature preprocessor has not been fitted.")
        flags = self.is_flag
        out = np.array(features, dtype=np.float32, copy=True)
        for j in range(out.shape[2]):
            if flags[j]:
                continue
            x = out[:, :, j].astype(np.float64)
            finite = np.isfinite(x)
            # A non-finite input is missing, not an extreme observed value.
            # Preserve it before clipping and cross-sectional transforms.
            x[~finite] = np.nan
            if self.winsorize:
                x = np.clip(x, self.q_low[j], self.q_high[j])
            if self.missing_policy == "median_impute":
                x = np.where(finite, x, self.median[j])
            method = self.normalization
            if method == "train_zscore":
                x = (x - self.mean[j]) / self.std[j]
            elif method == "train_robust":
                scale = self.q75[j] - self.q25[j]
                if not np.isfinite(scale) or scale <= 1e-12:
                    scale = self.std[j]
                x = (x - self.median[j]) / scale
            elif method == "cs_zscore":
                row_mean = np.nanmean(x, axis=1, keepdims=True)
                row_std = np.nanstd(x, axis=1, ddof=0, keepdims=True)
                row_std = np.where(np.isfinite(row_std) & (row_std > 1e-12), row_std, 1.0)
                row_mean = np.where(np.isfinite(row_mean), row_mean, 0.0)
                x = (x - row_mean) / row_std
                x = np.where(np.isfinite(x), x, 0.0 if self.missing_policy == "median_impute" else np.nan)
            elif method == "cs_rank":
                ranked = pd.DataFrame(x).rank(axis=1, method="average", pct=True).to_numpy(dtype=np.float64)
                x = ranked
            elif method == "none":
                pass
            else:
                raise ValueError(f"Unsupported normalisation: {method}")
            x = np.where(np.isfinite(x), x, np.nan if self.missing_policy != "median_impute" else 0.0)
            out[:, :, j] = x.astype(np.float32)
        return np.ascontiguousarray(out)

    def to_dict(self) -> dict:
        return {
            "channels": self.channels,
            "normalization": self.normalization,
            "winsorize": self.winsorize,
            "winsor_lower": self.winsor_lower,
            "winsor_upper": self.winsor_upper,
            "missing_policy": self.missing_policy,
            "mean": [float(x) for x in self.mean],
            "std": [float(x) for x in self.std],
            "median": [float(x) for x in self.median],
            "q_low": [float(x) for x in self.q_low],
            "q_high": [float(x) for x in self.q_high],
            "q25": [float(x) for x in self.q25],
            "q75": [float(x) for x in self.q75],
            "fitted": self.fitted,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "FeaturePreprocessor":
        config = {
            "normalization": payload.get("normalization"),
            "winsorize": payload.get("winsorize"),
            "winsor_lower": payload.get("winsor_lower"),
            "winsor_upper": payload.get("winsor_upper"),
            "missing_policy": payload.get("missing_policy"),
        }
        instance = cls(payload.get("channels") or [], config)
        instance.mean = np.asarray(payload.get("mean", []), dtype=np.float64)
        instance.std = np.asarray(payload.get("std", []), dtype=np.float64)
        instance.median = np.asarray(payload.get("median", []), dtype=np.float64)
        instance.q_low = np.asarray(payload.get("q_low", []), dtype=np.float64)
        instance.q_high = np.asarray(payload.get("q_high", []), dtype=np.float64)
        instance.q25 = np.asarray(payload.get("q25", []), dtype=np.float64)
        instance.q75 = np.asarray(payload.get("q75", []), dtype=np.float64)
        instance.fitted = bool(payload.get("fitted", True))
        return instance
