"""Causal feature registry and vectorised feature computation.

Every feature is computed from a wide ``date x symbol`` panel.  Rows only use
information available at or before their own date.  Fundamental features are
expected as already point-in-time-aligned panels (available from the session
following publication).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from .candles import CANDLE_IDS, encode_candle_panels


REQUIRES_LABELS = {
    "market": "OHLCV cache",
    "aux": "Daily valuation / turnover cache",
    "fundamentals": "Point-in-time fundamentals cache",
}


@dataclass(frozen=True)
class Param:
    default: float | int
    minimum: float | int
    maximum: float | int
    step: float | int = 1
    label: str = ""
    help: str = ""

    def schema(self) -> dict:
        return {
            "default": self.default,
            "min": self.minimum,
            "max": self.maximum,
            "step": self.step,
            "label": self.label or "Period",
            "help": self.help,
        }


@dataclass(frozen=True)
class FeatureSpec:
    id: str
    name: str
    category: str
    description: str
    requires: str = "market"
    params: Mapping[str, Param] | None = None
    extra: int = 2
    default: bool = False

    def schema(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "requires": self.requires,
            "requires_label": REQUIRES_LABELS[self.requires],
            "params": {k: v.schema() for k, v in (self.params or {}).items()},
            "default_selected": self.default,
        }


CATEGORIES = [
    {"id": "candles", "name": "Daily OHLCV", "note": "Observed candles in session order. Opening forecasts use completed candles through the prior session."},
    {"id": "returns", "name": "Returns & momentum", "note": "Direction, multi-horizon momentum, gaps and drawdown."},
    {"id": "trend", "name": "Trend & technical", "note": "Moving averages, MACD, RSI, Bollinger, ATR and stochastic position."},
    {"id": "volatility", "name": "Volatility & risk", "note": "Realised, downside and range volatility, skew, ratio and market beta."},
    {"id": "volume", "name": "Volume & liquidity", "note": "Volume pressure, Amihud illiquidity and traded-value proxy; true turnover needs the daily cache."},
    {"id": "fundamentals", "name": "Fundamentals", "note": "Point-in-time revenue, earnings, profitability, leverage, cash flow, EPS/BPS."},
    {"id": "valuation", "name": "Valuation & size", "note": "Daily vendor valuation multiples and market value."},
    {"id": "market", "name": "Market, sector & cross-section", "note": "Benchmark/cross-sectional regime, relative strength, breadth, dispersion and ranks."},
]


def _p(default: float | int, minimum: float | int, maximum: float | int, label: str, *, step: float | int = 1, help: str = "") -> Param:
    return Param(default, minimum, maximum, step, label, help)


SPECS: list[FeatureSpec] = [
    FeatureSpec("ohlcv_open", "Open", "candles", "Opening price of each completed session."),
    FeatureSpec("ohlcv_high", "High", "candles", "Highest price of each completed session."),
    FeatureSpec("ohlcv_low", "Low", "candles", "Lowest price of each completed session."),
    FeatureSpec("ohlcv_close", "Close", "candles", "Closing price of each completed session."),
    FeatureSpec("ohlcv_volume", "Volume", "candles", "Observed daily volume, including true zeros."),
    # Returns & momentum
    FeatureSpec("ret_1d", "1-session return", "returns", "Close-to-close simple return over one session.", default=True, extra=2),
    FeatureSpec("ret_5d", "5-session return", "returns", "Close-to-close return over the configured window.", params={"window": _p(5, 2, 120, "Window")}, default=True),
    FeatureSpec("ret_20d", "20-session return", "returns", "Medium-term price momentum.", params={"window": _p(20, 3, 250, "Window")}, default=True),
    FeatureSpec("ret_60d", "60-session return", "returns", "Quarter-length price momentum.", params={"window": _p(60, 5, 252, "Window")}, default=True),
    FeatureSpec("mom_60_5", "Momentum (skip recent)", "returns", "Return from t-lookback to t-skip, excluding the most recent sessions.", params={"lookback": _p(60, 10, 252, "Lookback"), "skip": _p(5, 0, 60, "Skip")}, default=True, extra=2),
    FeatureSpec("gap_open", "Overnight gap", "returns", "Open today versus the previous close.", default=True, extra=2),
    FeatureSpec("intraday_ret", "Intraday return", "returns", "Close versus open on the same session."),
    FeatureSpec("drawdown_60", "Drawdown from high", "returns", "Current close versus the rolling high over the window.", params={"window": _p(60, 5, 252, "Window")}, extra=2),
    # Trend & technical
    FeatureSpec("sma_short", "Price vs short SMA", "trend", "Close divided by the short simple moving average minus one.", params={"window": _p(20, 2, 120, "Window")}, default=True, extra=2),
    FeatureSpec("sma_long", "Price vs long SMA", "trend", "Close divided by the long simple moving average minus one.", params={"window": _p(60, 5, 252, "Window")}, default=True, extra=2),
    FeatureSpec("ema_ratio", "EMA spread", "trend", "Fast EMA divided by slow EMA minus one.", params={"fast": _p(12, 2, 60, "Fast"), "slow": _p(26, 5, 252, "Slow")}, extra=2),
    FeatureSpec("macd_hist", "MACD histogram", "trend", "MACD histogram divided by close.", params={"fast": _p(12, 2, 60, "Fast"), "slow": _p(26, 5, 252, "Slow"), "signal": _p(9, 2, 60, "Signal")}, default=True, extra=2),
    FeatureSpec("rsi_norm", "RSI (centred)", "trend", "Wilder RSI divided by 100, centred at zero.", params={"window": _p(14, 2, 60, "Window")}, default=True, extra=2),
    FeatureSpec("bollinger_pos", "Bollinger position", "trend", "Close minus SMA divided by k rolling standard deviations.", params={"window": _p(20, 5, 120, "Window"), "k": _p(2.0, 0.5, 5.0, "Std multiplier", step=0.1)}, default=True, extra=2),
    FeatureSpec("atr_pct", "ATR / close", "trend", "Average true range divided by close.", params={"window": _p(14, 2, 60, "Window")}, default=True, extra=2),
    FeatureSpec("stoch_k", "Stochastic %K", "trend", "Close position within the rolling high-low range.", params={"window": _p(14, 2, 60, "Window")}, extra=2),
    # Volatility & risk
    FeatureSpec("vol_short", "Short realised volatility", "volatility", "Rolling standard deviation of daily returns.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=2),
    FeatureSpec("vol_long", "Long realised volatility", "volatility", "Rolling standard deviation of daily returns.", params={"window": _p(60, 10, 252, "Window")}, default=True, extra=2),
    FeatureSpec("downside_vol", "Downside volatility", "volatility", "Root mean squared negative daily return.", params={"window": _p(20, 5, 120, "Window")}, extra=2),
    FeatureSpec("range_vol", "High-low range volatility", "volatility", "Mean (high - low) / close.", params={"window": _p(20, 5, 120, "Window")}, extra=2),
    FeatureSpec("skew_60", "Return skewness", "volatility", "Rolling skewness of daily returns.", params={"window": _p(60, 10, 252, "Window")}, extra=2),
    FeatureSpec("vol_ratio", "Volatility ratio", "volatility", "Short volatility divided by long volatility.", params={"short": _p(20, 5, 120, "Short"), "long": _p(60, 10, 252, "Long")}, default=True, extra=2),
    FeatureSpec("beta_60", "Market beta", "volatility", "Rolling covariance of stock and market returns divided by market variance.", params={"window": _p(60, 10, 252, "Window")}, default=True, extra=2),
    # Volume & liquidity
    FeatureSpec("volume_ratio", "Volume ratio", "volume", "Short mean volume divided by long mean volume.", params={"short": _p(5, 2, 60, "Short"), "long": _p(20, 5, 120, "Long")}, default=True, extra=2),
    FeatureSpec("volume_z", "Volume z-score", "volume", "Log volume deviation from its rolling mean, scaled by rolling standard deviation.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=2),
    FeatureSpec("amihud", "Amihud illiquidity", "volume", "log1p(1e8 * mean(|return| / (close * volume))) over the window.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=3),
    FeatureSpec("amount_log", "Traded value proxy", "volume", "log1p(mean(close * volume)) over the window. Uses the stored close; not true turnover.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=2),
    FeatureSpec("volume_trend", "Volume trend", "volume", "Recent mean log-volume divided by the prior window's mean minus one.", params={"window": _p(20, 5, 120, "Window")}, extra=3),
    FeatureSpec("turnover_5", "Turnover rate (5d)", "volume", "Mean daily turnover rate from the auxiliary cache.", requires="aux", params={"window": _p(5, 2, 60, "Window")}, extra=2),
    FeatureSpec("turnover_ratio", "Turnover ratio", "volume", "Short mean turnover divided by long mean turnover.", requires="aux", params={"short": _p(5, 2, 60, "Short"), "long": _p(20, 5, 120, "Long")}, extra=2),
    # Fundamentals (PIT cache)
    FeatureSpec("revenue_yoy", "Revenue growth YoY", "fundamentals", "Reported operating revenue growth year over year (%).", requires="fundamentals", extra=1),
    FeatureSpec("profit_yoy", "Net profit growth YoY", "fundamentals", "Reported parent net profit growth year over year (%).", requires="fundamentals", extra=1),
    FeatureSpec("roe", "ROE (weighted)", "fundamentals", "Reported weighted return on equity (%).", requires="fundamentals", extra=1),
    FeatureSpec("gross_margin", "Gross margin", "fundamentals", "Reported gross profit margin (%).", requires="fundamentals", extra=1),
    FeatureSpec("net_margin", "Net margin", "fundamentals", "Reported net profit margin (%).", requires="fundamentals", extra=1),
    FeatureSpec("debt_ratio", "Debt ratio", "fundamentals", "Reported total liabilities / total assets (%).", requires="fundamentals", extra=1),
    FeatureSpec("ocf_per_share", "Operating cash flow / share", "fundamentals", "Reported operating cash flow per share.", requires="fundamentals", extra=1),
    FeatureSpec("eps", "Basic EPS", "fundamentals", "Reported basic earnings per share.", requires="fundamentals", extra=1),
    FeatureSpec("bps", "Book value / share", "fundamentals", "Reported net asset value per share.", requires="fundamentals", extra=1),
    # Valuation & size (aux)
    FeatureSpec("pe_ttm", "PE (TTM)", "valuation", "Daily vendor trailing price-to-earnings ratio; negative values are retained and winsorised at training time.", requires="aux", extra=1),
    FeatureSpec("pb_mrq", "PB (MRQ)", "valuation", "Daily vendor price-to-book ratio using the latest reported quarter.", requires="aux", extra=1),
    FeatureSpec("ps_ttm", "PS (TTM)", "valuation", "Daily vendor trailing price-to-sales ratio.", requires="aux", extra=1),
    FeatureSpec("market_cap_log", "log market cap", "valuation", "log1p(total market value) from the daily cache.", requires="aux", extra=1),
    FeatureSpec("float_cap_log", "log float market cap", "valuation", "log1p(non-restricted market value) from the daily cache.", requires="aux", extra=1),
    # Market, sector & cross-section
    FeatureSpec("mkt_ret_1d", "Market return 1d", "market", "Return of the selected benchmark; missing observations remain missing.", extra=2),
    FeatureSpec("mkt_ret_20d", "Market return 20d", "market", "Compounded market return over the configured window.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=2),
    FeatureSpec("mkt_vol_20", "Market volatility 20d", "market", "Rolling standard deviation of market returns.", params={"window": _p(20, 5, 120, "Window")}, extra=2),
    FeatureSpec("excess_ret_20d", "Excess return 20d", "market", "Stock return minus market return over the configured window.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=2),
    FeatureSpec("breadth_20d", "Market breadth 20d", "market", "Fraction of eligible stocks with positive return over the window.", params={"window": _p(20, 5, 120, "Window")}, extra=3),
    FeatureSpec("dispersion_20d", "Cross-sectional dispersion", "market", "Cross-sectional standard deviation of stock returns over the window.", params={"window": _p(20, 5, 120, "Window")}, extra=3),
    FeatureSpec("cs_rank_ret_20d", "Cross-sectional momentum rank", "market", "Per-date percentile rank of stock return across eligible stocks.", params={"window": _p(20, 5, 120, "Window")}, default=True, extra=3),
    FeatureSpec("sector_rel_ret_20d", "Sector-relative return 20d", "market", "Stock return minus the same-day mean of its board peers (daily board cache).", requires="aux", params={"window": _p(20, 5, 120, "Window")}, extra=3),
]

FEATURE_BY_ID = {spec.id: spec for spec in SPECS}
CATEGORY_BY_ID = {category["id"]: category for category in CATEGORIES}
DEFAULT_SELECTED = [spec.id for spec in SPECS if spec.default]


def feature_schema() -> dict:
    return {
        "categories": CATEGORIES,
        "features": [spec.schema() for spec in SPECS],
        "default_selected": DEFAULT_SELECTED,
        "requires_labels": REQUIRES_LABELS,
    }


def resolved_params(feature_id: str, overrides: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, float | int]:
    spec = FEATURE_BY_ID[feature_id]
    values = {name: param.default for name, param in (spec.params or {}).items()}
    for name, value in ((overrides or {}).get(feature_id) or {}).items():
        if name in values:
            values[name] = type(values[name])(value)
    return values


def period_validation_errors(overrides: Mapping[str, Mapping[str, Any]] | None) -> list[dict]:
    if not isinstance(overrides, Mapping):
        return [{"path": "features.periods", "message": "Expected a map of feature periods."}]
    errors: list[dict] = []
    for feature_id, values in overrides.items():
        spec = FEATURE_BY_ID.get(feature_id)
        if spec is None:
            errors.append({"path": f"features.periods.{feature_id}", "message": "Unknown feature in period overrides."})
            continue
        if not isinstance(values, Mapping):
            errors.append({"path": f"features.periods.{feature_id}", "message": "Expected a map of parameters."})
            continue
        prior_errors = len(errors)
        for name, value in values.items():
            param = (spec.params or {}).get(name)
            if param is None:
                errors.append({"path": f"features.periods.{feature_id}.{name}", "message": "Unknown period parameter."})
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                errors.append({"path": f"features.periods.{feature_id}.{name}", "message": f"Enter a number between {param.minimum} and {param.maximum}."})
            elif not (param.minimum <= value <= param.maximum):
                errors.append({"path": f"features.periods.{feature_id}.{name}", "message": f"Must be between {param.minimum} and {param.maximum}."})
            elif param.step == 1 and isinstance(value, float) and not value.is_integer():
                errors.append({"path": f"features.periods.{feature_id}.{name}", "message": "Enter a whole number."})
        if len(errors) != prior_errors:
            continue
        resolved = resolved_params(feature_id, overrides)
        for lower, upper in (("skip", "lookback"), ("fast", "slow"), ("short", "long")):
            if lower in resolved and upper in resolved and resolved[lower] >= resolved[upper]:
                errors.append({"path": f"features.periods.{feature_id}.{lower}",
                               "message": f"{lower.capitalize()} must be smaller than {upper}."})
    return errors


def required_warmup(selected: list[str], overrides: Mapping[str, Mapping[str, Any]] | None = None,
                    *, candle_price_encoding: str = "previous_close_relative") -> int:
    """Conservative prior-session history required for every selected feature."""
    warmup = 0
    for feature_id in selected:
        spec = FEATURE_BY_ID.get(feature_id)
        if spec is None:
            continue
        params = resolved_params(feature_id, overrides)
        if feature_id in CANDLE_IDS:
            needed = int(feature_id != "ohlcv_volume" and candle_price_encoding == "previous_close_relative")
        elif feature_id == "macd_hist":
            needed = int(params["slow"] + params["signal"]) - 2
        elif feature_id == "volume_trend":
            needed = 2 * int(params["window"]) - 1
        else:
            periods = (int(value) for key, value in params.items() if key != "k")
            needed = max(periods, default=1) + spec.extra
        warmup = max(warmup, needed)
    return warmup


def _broadcast(series: pd.Series, columns: pd.Index) -> pd.DataFrame:
    values = np.repeat(series.to_numpy(dtype=float)[:, None], len(columns), axis=1)
    return pd.DataFrame(values, index=series.index, columns=columns)


def _frame(values: np.ndarray, template: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(values, index=template.index, columns=template.columns)


def _ratio(numerator: pd.DataFrame, denominator: pd.DataFrame) -> pd.DataFrame:
    cleaned = denominator.replace(0, np.nan)
    return (numerator / cleaned).replace([np.inf, -np.inf], np.nan)


def compute_features(
    close: pd.DataFrame,
    open_: pd.DataFrame,
    high: pd.DataFrame,
    low: pd.DataFrame,
    volume: pd.DataFrame,
    market_returns: pd.Series | None,
    *,
    selected: list[str],
    period_overrides: Mapping[str, Mapping[str, Any]] | None = None,
    daily_aux: Mapping[str, pd.DataFrame] | None = None,
    fundamental_panels: Mapping[str, pd.DataFrame] | None = None,
    present: pd.DataFrame | None = None,
    candle_price_encoding: str = "previous_close_relative",
    candle_volume_encoding: str = "log1p",
) -> np.ndarray:
    """Return ``[time, symbol, feature]`` float32 array for ``selected`` order."""
    daily_aux = daily_aux or {}
    fundamental_panels = fundamental_panels or {}
    columns = close.columns
    index = close.index
    returns = close.pct_change(fill_method=None)
    if market_returns is None:
        market_returns = returns.mean(axis=1, skipna=True)
    market_returns = market_returns.reindex(index)
    mret = market_returns
    dollar = close * volume
    log_volume = np.log1p(volume.clip(lower=0))
    candles = encode_candle_panels(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        present, selected=selected, price_encoding=candle_price_encoding, volume_encoding=candle_volume_encoding,
    )

    def params(feature_id: str) -> dict[str, float | int]:
        return resolved_params(feature_id, period_overrides)

    def simple_return(window: int) -> pd.DataFrame:
        return close / close.shift(window) - 1

    def rolling_mean(window: int, frame: pd.DataFrame = close) -> pd.DataFrame:
        return frame.rolling(window, min_periods=window).mean()

    def rolling_std(window: int, frame: pd.DataFrame = close) -> pd.DataFrame:
        return frame.rolling(window, min_periods=window).std(ddof=0)

    def ema(window: int, frame: pd.DataFrame) -> pd.DataFrame:
        return frame.ewm(span=window, adjust=False, min_periods=window).mean()

    # Cache common components once.
    cache: dict[str, Any] = {}

    def ret(window: int) -> pd.DataFrame:
        key = f"ret_{window}"
        if key not in cache:
            cache[key] = simple_return(window)
        return cache[key]

    def market_ret(window: int) -> pd.Series:
        key = f"mret_{window}"
        if key not in cache:
            log_market = np.log1p(mret.where(mret > -1.0))
            cache[key] = np.expm1(log_market.rolling(window,min_periods=window).sum())
        return cache[key]

    def compute(feature_id: str) -> pd.DataFrame:
        if feature_id in candles:
            return candles[feature_id]
        p = params(feature_id)
        spec = FEATURE_BY_ID[feature_id]
        if feature_id == "ret_1d":
            return ret(1)
        if feature_id == "ret_5d":
            return ret(int(p["window"]))
        if feature_id == "ret_20d":
            return ret(int(p["window"]))
        if feature_id == "ret_60d":
            return ret(int(p["window"]))
        if feature_id == "mom_60_5":
            lookback, skip = int(p["lookback"]), int(p["skip"])
            return close.shift(skip) / close.shift(lookback) - 1
        if feature_id == "gap_open":
            return open_ / close.shift(1) - 1
        if feature_id == "intraday_ret":
            return close / open_ - 1
        if feature_id == "drawdown_60":
            w = int(p["window"])
            return close / close.rolling(w, min_periods=w).max() - 1
        if feature_id == "sma_short":
            w = int(p["window"])
            return close / rolling_mean(w) - 1
        if feature_id == "sma_long":
            w = int(p["window"])
            return close / rolling_mean(w) - 1
        if feature_id == "ema_ratio":
            fast, slow = int(p["fast"]), int(p["slow"])
            return ema(fast, close) / ema(slow, close) - 1
        if feature_id == "macd_hist":
            fast, slow, signal = int(p["fast"]), int(p["slow"]), int(p["signal"])
            line = ema(fast, close) - ema(slow, close)
            return (line - line.ewm(span=signal, adjust=False, min_periods=signal).mean()) / close
        if feature_id == "rsi_norm":
            w = int(p["window"])
            delta = close.diff()
            gain = delta.clip(lower=0).ewm(alpha=1.0 / w, adjust=False, min_periods=w).mean()
            loss = (-delta.clip(upper=0)).ewm(alpha=1.0 / w, adjust=False, min_periods=w).mean()
            rs = gain / loss.replace(0, np.nan)
            out = (rs / (1.0 + rs) - 0.5).replace([np.inf, -np.inf], np.nan)
            out = out.mask((loss == 0) & (gain > 0), 0.5)
            out = out.mask((loss == 0) & (gain == 0), 0.0)
            return out
        if feature_id == "bollinger_pos":
            w, k = int(p["window"]), float(p["k"])
            return _ratio(close - rolling_mean(w), rolling_std(w) * k)
        if feature_id == "atr_pct":
            w = int(p["window"])
            prev = close.shift(1)
            true_range = np.maximum(np.maximum(high - low, (high - prev).abs()), (low - prev).abs())
            true_range = pd.DataFrame(true_range, index=index, columns=columns)
            atr = true_range.ewm(alpha=1.0 / w, adjust=False, min_periods=w).mean()
            return atr / close
        if feature_id == "stoch_k":
            w = int(p["window"])
            lows = low.rolling(w, min_periods=w).min()
            highs = high.rolling(w, min_periods=w).max()
            return _ratio(close - lows, highs - lows)
        if feature_id == "vol_short":
            return returns.rolling(int(p["window"]), min_periods=int(p["window"])).std(ddof=0)
        if feature_id == "vol_long":
            return returns.rolling(int(p["window"]), min_periods=int(p["window"])).std(ddof=0)
        if feature_id == "downside_vol":
            w = int(p["window"])
            return returns.clip(upper=0).pow(2).rolling(w, min_periods=w).mean().pow(0.5)
        if feature_id == "range_vol":
            w = int(p["window"])
            return ((high - low) / close).rolling(w, min_periods=w).mean()
        if feature_id == "skew_60":
            return returns.rolling(int(p["window"]), min_periods=int(p["window"])).skew()
        if feature_id == "vol_ratio":
            short, long = int(p["short"]), int(p["long"])
            return _ratio(
                returns.rolling(short, min_periods=short).std(ddof=0),
                returns.rolling(long, min_periods=long).std(ddof=0),
            )
        if feature_id == "beta_60":
            w = int(p["window"])
            cov = returns.rolling(w, min_periods=w).cov(market_returns, ddof=0)
            var = market_returns.rolling(w, min_periods=w).var(ddof=0)
            return _ratio(cov, _broadcast(var, columns))
        if feature_id == "volume_ratio":
            short, long = int(p["short"]), int(p["long"])
            return _ratio(rolling_mean(short, volume), rolling_mean(long, volume))
        if feature_id == "volume_z":
            w = int(p["window"])
            return _ratio(log_volume - log_volume.rolling(w, min_periods=w).mean(), log_volume.rolling(w, min_periods=w).std(ddof=0))
        if feature_id == "amihud":
            w = int(p["window"])
            illiq = returns.abs() / dollar.replace(0, np.nan)
            return np.log1p(1e8 * illiq.rolling(w, min_periods=w).mean().clip(lower=0))
        if feature_id == "amount_log":
            return np.log1p(rolling_mean(int(p["window"]), dollar).clip(lower=0))
        if feature_id == "volume_trend":
            w = int(p["window"])
            recent = log_volume.rolling(w, min_periods=w).mean()
            prior = log_volume.shift(w).rolling(w, min_periods=w).mean()
            return _ratio(recent, prior) - 1
        if feature_id == "turnover_5":
            turnover = daily_aux.get("turnover_rate")
            if turnover is None:
                return _empty(index, columns)
            return turnover.rolling(int(p["window"]), min_periods=int(p["window"])).mean()
        if feature_id == "turnover_ratio":
            turnover = daily_aux.get("turnover_rate")
            if turnover is None:
                return _empty(index, columns)
            short, long = int(p["short"]), int(p["long"])
            return _ratio(
                turnover.rolling(short, min_periods=short).mean(),
                turnover.rolling(long, min_periods=long).mean(),
            )
        if spec.category == "fundamentals":
            panel = fundamental_panels.get(feature_id)
            return panel.reindex(index=index, columns=columns) if isinstance(panel, pd.DataFrame) else _empty(index, columns)
        if feature_id == "pe_ttm":
            return _aux_panel(daily_aux, "pe_ttm", index, columns)
        if feature_id == "pb_mrq":
            return _aux_panel(daily_aux, "pb_mrq", index, columns)
        if feature_id == "ps_ttm":
            return _aux_panel(daily_aux, "ps_ttm", index, columns)
        if feature_id == "market_cap_log":
            return np.log1p(_aux_panel(daily_aux, "total_mv", index, columns).clip(lower=0))
        if feature_id == "float_cap_log":
            return np.log1p(_aux_panel(daily_aux, "float_mv", index, columns).clip(lower=0))
        if feature_id == "mkt_ret_1d":
            return _broadcast(mret, columns)
        if feature_id == "mkt_ret_20d":
            return _broadcast(market_ret(int(p["window"])), columns)
        if feature_id == "mkt_vol_20":
            w = int(p["window"])
            return _broadcast(mret.rolling(w, min_periods=w).std(ddof=0), columns)
        if feature_id == "excess_ret_20d":
            w = int(p["window"])
            return simple_return(w).sub(market_ret(w), axis=0)
        if feature_id == "breadth_20d":
            w = int(p["window"])
            frame = simple_return(w)
            return _broadcast((frame > 0).mean(axis=1), columns)
        if feature_id == "dispersion_20d":
            w = int(p["window"])
            return _broadcast(simple_return(w).std(axis=1, ddof=0), columns)
        if feature_id == "cs_rank_ret_20d":
            return simple_return(int(p["window"])).rank(axis=1, pct=True)
        if feature_id == "sector_rel_ret_20d":
            boards = daily_aux.get("board")
            returns_20 = simple_return(int(p["window"]))
            if not isinstance(boards, pd.DataFrame):
                return _empty(index, columns)
            out = pd.DataFrame(np.nan, index=index, columns=columns, dtype=np.float64)
            board_aligned = boards.reindex(index=index, columns=columns)
            for date in index:
                row = returns_20.loc[date]
                labels = board_aligned.loc[date]
                valid = row.notna() & labels.notna()
                if valid.sum() < 2:
                    continue
                groups = labels[valid]
                group_mean = row[valid].groupby(groups).transform("mean").reindex(row.index)
                group_size = groups.groupby(groups).transform("size").reindex(row.index)
                out.loc[date] = (row - group_mean).where(group_size >= 2)
            return out
        raise KeyError(f"Unhandled feature: {feature_id}")

    frames: list[pd.DataFrame] = []
    for feature_id in selected:
        if feature_id not in FEATURE_BY_ID:
            raise ValueError(f"Unknown feature: {feature_id}")
        frame = compute(feature_id)
        frame = frame.reindex(index=index, columns=columns)
        frames.append(frame.astype(np.float32, copy=False))
    if not frames:
        return np.empty((len(index), len(columns), 0), dtype=np.float32)
    array = np.stack([frame.to_numpy(dtype=np.float32, copy=False) for frame in frames], axis=2)
    return np.ascontiguousarray(array)


def _empty(index: pd.Index, columns: pd.Index) -> pd.DataFrame:
    return pd.DataFrame(np.full((len(index), len(columns)), np.nan, dtype=np.float32), index=index, columns=columns)


def _aux_panel(daily_aux: Mapping[str, pd.DataFrame], name: str, index: pd.Index, columns: pd.Index) -> pd.DataFrame:
    frame = daily_aux.get(name)
    if isinstance(frame, pd.DataFrame):
        return frame.reindex(index=index, columns=columns).astype(float)
    return _empty(index, columns)
