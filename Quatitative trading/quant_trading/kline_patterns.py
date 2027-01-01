"""Reusable candlestick and price-level pattern detection.

All detectors are pure functions over numeric arrays and use only information
available before the current day's open, avoiding lookahead.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import pandas as pd

import numpy as np


@dataclass(frozen=True)
class SwingLevelSignal:
    """Result of checking current open against prior confirmed swing levels."""

    direction: int = 0          # +1 resistance breakout, -1 support breakdown
    level: float | None = None
    level_index: int | None = None
    threshold: float | None = None
    open_price: float | None = None

    @property
    def is_breakout(self) -> bool:
        return self.direction > 0

    @property
    def is_breakdown(self) -> bool:
        return self.direction < 0

    def __bool__(self) -> bool:
        return self.direction != 0


@dataclass(frozen=True)
class SwingLevelSeries:
    """Precomputed swing-level breakout signals for every row of one stock."""

    open_prices: np.ndarray
    direction: np.ndarray
    level: np.ndarray
    level_index: np.ndarray
    threshold: np.ndarray

    def signal_at(self, current_index: int) -> SwingLevelSignal:
        if current_index < 0 or current_index >= len(self.direction):
            return SwingLevelSignal()
        direction = int(self.direction[current_index])
        if direction == 0:
            return SwingLevelSignal()
        return SwingLevelSignal(
            direction=direction,
            level=float(self.level[current_index]),
            level_index=int(self.level_index[current_index]),
            threshold=float(self.threshold[current_index]),
            open_price=float(self.open_prices[current_index]),
        )


def body_size(open_price: float, close_price: float) -> float:
    return abs(float(close_price) - float(open_price))


def candle_range(
    high: float,
    low: float,
) -> float:
    return max(float(high) - float(low), 0.0)


def upper_wick(open_price: float, high: float, close_price: float) -> float:
    return max(float(high) - max(float(open_price), float(close_price)), 0.0)


def lower_wick(open_price: float, low: float, close_price: float) -> float:
    return max(min(float(open_price), float(close_price)) - float(low), 0.0)


def body_ratio(open_price: float, high: float, low: float, close_price: float) -> float:
    span = candle_range(high, low)
    return body_size(open_price, close_price) / span if span > 0 else 0.0


def close_location(high: float, low: float, close_price: float) -> float:
    """Close position inside the candle range: 0=low, 1=high."""
    span = candle_range(high, low)
    return (float(close_price) - float(low)) / span if span > 0 else 0.5


def is_crossstar(
    open_price: float, close_price: float, high: float, low: float, min_wick_pct: float = 0.005
) -> bool:
    """Require a body under 0.5% and two wicks measured relative to the open."""
    min_wick = open_price * min_wick_pct
    max_body = open_price * 0.006
    return (
        open_price - max_body < close_price < open_price + max_body
        and high >= max(open_price, close_price) + min_wick
        and low <= min(open_price, close_price) - min_wick
    )


def is_trend(
    start_date: int, end_date: int, data: pd.DataFrame, direction: int, min_daily_pct: float
) -> bool:
    """Compare the fitted slope per bar to mean price, using inclusive row indices."""
    if direction not in (0, 1):
        return False
    window = data.iloc[start_date:end_date + 1]
    prices = (window["Open"].to_numpy(dtype=float) + window["Close"].to_numpy(dtype=float)) / 2
    bars = np.flatnonzero(np.isfinite(prices))
    if len(bars) < 2:
        return False
    prices = prices[bars]
    mean_price = prices.mean()
    if mean_price <= 0:
        return False
    # Least-squares slope with an intercept, keeping the original bar spacing.
    x = bars - bars.mean()
    slope = (x @ (prices - mean_price)) / (x @ x)
    if direction == 0:
        return bool(slope / mean_price < min_daily_pct < 0)
    return bool(slope / mean_price > min_daily_pct > 0)


def _clean(values) -> np.ndarray:
    array = np.asarray(values, dtype=float)
    if array.ndim != 1:
        raise ValueError("OHLC inputs must be one-dimensional")
    return array


def pivot_high_mask(
    highs,
    pivot_width: int = 2,
    tolerance: float = 1e-9,
) -> np.ndarray:
    """Boolean mask of confirmed pivot highs across the full array."""
    values = _clean(highs)
    width = max(int(pivot_width), 1)
    mask = np.zeros(len(values), dtype=bool)
    if len(values) < 2 * width + 1:
        return mask
    windows = np.lib.stride_tricks.sliding_window_view(
        values, 2 * width + 1
    )
    finite = np.isfinite(windows).all(axis=1)
    center = values[width : len(values) - width]
    maxima = np.max(windows, axis=1)
    mask[width : len(values) - width] = (
        finite
        & np.isfinite(center)
        & (center >= maxima - tolerance)
    )
    return mask


def pivot_low_mask(
    lows,
    pivot_width: int = 2,
    tolerance: float = 1e-9,
) -> np.ndarray:
    """Boolean mask of confirmed pivot lows across the full array."""
    values = _clean(lows)
    width = max(int(pivot_width), 1)
    mask = np.zeros(len(values), dtype=bool)
    if len(values) < 2 * width + 1:
        return mask
    windows = np.lib.stride_tricks.sliding_window_view(
        values, 2 * width + 1
    )
    finite = np.isfinite(windows).all(axis=1)
    center = values[width : len(values) - width]
    minima = np.min(windows, axis=1)
    mask[width : len(values) - width] = (
        finite
        & np.isfinite(center)
        & (center <= minima + tolerance)
    )
    return mask


def find_pivot_highs(
    highs,
    start: int,
    end: int,
    pivot_width: int = 2,
    tolerance: float = 1e-9,
) -> list[int]:
    """Return confirmed pivot-high indexes in ``[start, end)``.

    A pivot high at ``p`` must be at least as high as ``pivot_width`` bars on
    both sides. Bars after ``end`` are never touched, so only completed and
    confirmed pivots are returned.
    """
    values = _clean(highs)
    width = max(int(pivot_width), 1)
    left = max(int(start), width)
    right = min(int(end) - width, len(values) - width)
    if right <= left:
        return []
    mask = pivot_high_mask(values, width, tolerance)
    return [
        int(position)
        for position in np.flatnonzero(mask[left:right]) + left
    ]


def find_pivot_lows(
    lows,
    start: int,
    end: int,
    pivot_width: int = 2,
    tolerance: float = 1e-9,
) -> list[int]:
    """Return confirmed pivot-low indexes in ``[start, end)``."""
    values = _clean(lows)
    width = max(int(pivot_width), 1)
    left = max(int(start), width)
    right = min(int(end) - width, len(values) - width)
    if right <= left:
        return []
    mask = pivot_low_mask(values, width, tolerance)
    return [
        int(position)
        for position in np.flatnonzero(mask[left:right]) + left
    ]







def detect_swing_level_signals(
    open_prices,
    highs,
    lows,
    closes,
    current_index: int,
    effective_span: int = 100,
    breakout_gauge: float = 0.03,
    pivot_width: int = 2,
) -> SwingLevelSignal:
    """Detect a current-open break through a prior confirmed swing level.

    Only bars strictly before ``current_index`` establish levels and the
    previous close. The current bar contributes only its opening price.

    Breakout:
        previous close < swing_high * (1 + gauge) <= current open
    Breakdown:
        previous close > swing_low * (1 - gauge) >= current open

    If several levels are crossed, the nearest/highest qualified level is
    used because it is the most immediate obstacle that was cleared.
    """
    opens = _clean(open_prices)
    high_values = _clean(highs)
    low_values = _clean(lows)
    close_values = _clean(closes)
    if not (
        len(opens) == len(high_values) == len(low_values) == len(close_values)
    ):
        raise ValueError("Open, high, low and close arrays must have equal length")
    index = int(current_index)
    if index <= 0 or index >= len(opens):
        return SwingLevelSignal()
    span = max(int(effective_span), 1)
    gauge = max(float(breakout_gauge), 0.0)
    width = max(int(pivot_width), 1)
    history_start = max(0, index - span)
    history_end = index

    current_open = float(opens[index])
    previous_close = float(close_values[index - 1])
    if not (
        math.isfinite(current_open)
        and math.isfinite(previous_close)
        and current_open > 0
    ):
        return SwingLevelSignal()

    # Resistance breakout: the current open newly clears a confirmed high.
    breakout_candidates = []
    for position in find_pivot_highs(
        high_values, history_start, history_end, width
    ):
        level = float(high_values[position])
        threshold = level * (1.0 + gauge)
        if previous_close < threshold <= current_open:
            breakout_candidates.append((level, position, threshold))
    if breakout_candidates:
        level, position, threshold = max(
            breakout_candidates, key=lambda item: (item[0], item[1])
        )
        return SwingLevelSignal(
            direction=1,
            level=level,
            level_index=position,
            threshold=threshold,
            open_price=current_open,
        )

    # Support breakdown: the current open newly loses a confirmed low.
    breakdown_candidates = []
    for position in find_pivot_lows(
        low_values, history_start, history_end, width
    ):
        level = float(low_values[position])
        threshold = level * (1.0 - gauge)
        if previous_close > threshold >= current_open:
            breakdown_candidates.append((level, position, threshold))
    if breakdown_candidates:
        level, position, threshold = max(
            breakdown_candidates, key=lambda item: (item[0], item[1])
        )
        return SwingLevelSignal(
            direction=-1,
            level=level,
            level_index=position,
            threshold=threshold,
            open_price=current_open,
        )
    return SwingLevelSignal()


def precompute_swing_level_signals(
    open_prices,
    highs,
    lows,
    closes,
    effective_span: int = 100,
    breakout_gauge: float = 0.03,
    pivot_width: int = 2,
) -> SwingLevelSeries:
    """Precompute swing-level breakout signals for every row in one vectorized pass.

    This produces the same decisions as calling
    ``detect_swing_level_signals`` for
    each index, but repeated daily strategy calls become O(1) array lookups.
    Each confirmed pivot marks only the future opening days whose history
    window contains it and whose open newly crosses its threshold.
    """
    opens = _clean(open_prices)
    high_values = _clean(highs)
    low_values = _clean(lows)
    close_values = _clean(closes)
    if not (
        len(opens) == len(high_values) == len(low_values) == len(close_values)
    ):
        raise ValueError("Open, high, low and close arrays must have equal length")
    size = len(opens)
    span = max(int(effective_span), 1)
    gauge = max(float(breakout_gauge), 0.0)
    width = max(int(pivot_width), 1)

    directions = np.zeros(size, dtype=np.int8)
    levels = np.full(size, np.nan, dtype=float)
    level_indexes = np.full(size, -1, dtype=np.int64)
    thresholds = np.full(size, np.nan, dtype=float)
    if size < 2:
        return SwingLevelSeries(
            opens, directions, levels, level_indexes, thresholds
        )

    previous_closes = np.full(size, np.nan, dtype=float)
    previous_closes[1:] = close_values[:-1]

    def mark_candidates(
        pivot_mask: np.ndarray,
        price_values: np.ndarray,
        direction: int,
    ):
        best_levels = np.full(size, -np.inf, dtype=float)
        best_indexes = np.full(size, -1, dtype=np.int64)
        best_thresholds = np.full(size, np.nan, dtype=float)
        for pivot_position in np.flatnonzero(pivot_mask):
            position = int(pivot_position)
            level = float(price_values[position])
            if not math.isfinite(level):
                continue
            if direction > 0:
                threshold = level * (1.0 + gauge)
            else:
                threshold = level * (1.0 - gauge)
            # Mirrors find_pivot_* range [i-span, i): the pivot center must
            # lie inside the lookback window and needs width completed bars
            # on its right before its confirmation day.
            first_day = position + width + 1
            last_day = min(size - 1, position + span)
            if first_day > last_day:
                continue
            section = slice(first_day, last_day + 1)
            if direction > 0:
                crossed = (
                    (previous_closes[section] < threshold)
                    & (opens[section] >= threshold)
                )
            else:
                crossed = (
                    (previous_closes[section] > threshold)
                    & (opens[section] <= threshold)
                )
            # Ascending pivot positions: >= selects the later pivot on equal
            # price and the higher level otherwise, matching
            # detect_swing_level_signals.
            better = crossed & (level >= best_levels[section])
            if not np.any(better):
                continue
            best_levels[section][better] = level
            best_indexes[section][better] = position
            best_thresholds[section][better] = threshold
        return best_levels, best_indexes, best_thresholds

    breakout_level, breakout_index, breakout_threshold = mark_candidates(
        pivot_high_mask(high_values, width),
        high_values,
        direction=1,
    )
    is_breakout = np.isfinite(breakout_level)
    directions[is_breakout] = 1
    levels[is_breakout] = breakout_level[is_breakout]
    level_indexes[is_breakout] = breakout_index[is_breakout]
    thresholds[is_breakout] = breakout_threshold[is_breakout]

    breakdown_level, breakdown_index, breakdown_threshold = mark_candidates(
        pivot_low_mask(low_values, width),
        low_values,
        direction=-1,
    )
    is_breakdown = np.isfinite(breakdown_level) & (directions == 0)
    directions[is_breakdown] = -1
    levels[is_breakdown] = breakdown_level[is_breakdown]
    level_indexes[is_breakdown] = breakdown_index[is_breakdown]
    thresholds[is_breakdown] = breakdown_threshold[is_breakdown]

    return SwingLevelSeries(
        opens, directions, levels, level_indexes, thresholds
    )

def make_gap_info(
    data: pd.DataFrame,
    start_dateindex: int = 1,
) -> list[tuple[int, float, float]]:
    """Return completed downward gaps as ``(index, gap_open, prior_close)``.

    A downward gap occurs when the opening price is below the previous close.
    ``gap_open`` is the lower edge of the empty gap zone; ``prior_close`` is
    its upper edge. Index zero is excluded because it has no prior close.
    """
    if "Open" not in data.columns or "Close" not in data.columns:
        raise ValueError("Gap detection requires Open and Close columns")
    opens = data["Open"].to_numpy(dtype=float, copy=False)
    closes = data["Close"].to_numpy(dtype=float, copy=False)
    start = max(int(start_dateindex), 1)
    result: list[tuple[int, float, float]] = []
    for index in range(start, len(opens)):
        gap_open = float(opens[index])
        prior_close = float(closes[index - 1])
        if (
            math.isfinite(gap_open)
            and math.isfinite(prior_close)
            and gap_open < prior_close
        ):
            result.append((index, gap_open, prior_close))
    return result


def gap_buying_signal_at(
    gap_info: list,
    previous_close_price: float,
    open_price: float,
    gauge: float = 0.015,
    dateindex: int = 0,
    effective_span: int = 100,
) -> bool:
    """Return whether today's open breaks upward through a prior down gap.

    Requirements for one completed gap ``(gap_date, gap_open, prior_close)``:

    * ``dateindex - effective_span <= gap_date < dateindex``
    * yesterday's close is still below the gap's lower edge
    * today's open clears the gap's upper edge by at least ``gauge``

    Only completed gaps strictly before ``dateindex`` are considered, so the
    signal has no lookahead.
    """
    current_index = int(dateindex)
    span = max(int(effective_span), 1)
    buffer = max(float(gauge), 0.0)
    previous_close = float(previous_close_price)
    current_open = float(open_price)
    if not (
        math.isfinite(previous_close)
        and math.isfinite(current_open)
        and current_open > 0
        and current_index > 0
    ):
        return False
    earliest = current_index - span
    for position in range(len(gap_info) - 1, -1, -1):
        gap = gap_info[position]
        if len(gap) < 3:
            continue
        gap_date = int(gap[0])
        if gap_date >= current_index:
            continue
        if gap_date < earliest:
            break
        gap_open = float(gap[1])
        gap_upper = float(gap[2])
        if not (
            math.isfinite(gap_open)
            and math.isfinite(gap_upper)
            and gap_open < gap_upper
        ):
            continue
        threshold = gap_upper * (1.0 + buffer)
        if previous_close < gap_open and current_open >= threshold:
            return True
    return False



__all__ = [
    "SwingLevelSignal",
    "SwingLevelSeries",
    "body_ratio",
    "body_size",
    "candle_range",
    "close_location",
    "detect_swing_level_signals",
    "find_pivot_highs",
    "find_pivot_lows",
    "gap_buying_signal_at",
    "lower_wick",
    "make_gap_info",
    "pivot_high_mask",
    "pivot_low_mask",
    "precompute_swing_level_signals",
    "upper_wick",
]
