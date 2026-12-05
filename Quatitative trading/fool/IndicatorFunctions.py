from __future__ import annotations

import pandas as pd


def _period(value: int, name: str = "period") -> int:
    value = int(value)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _safe_divide(numerator, denominator):
    return numerator.div(denominator.where(denominator.ne(0)))


def sma(series: pd.Series, period: int = 20) -> pd.Series:
    period = _period(period)
    return series.rolling(window=period, min_periods=period).mean()


def ema(series: pd.Series, period: int = 20) -> pd.Series:
    period = _period(period)
    return series.ewm(
        span=period,
        adjust=False,
        min_periods=period,
    ).mean()


def wma(series: pd.Series, period: int = 20) -> pd.Series:
    period = _period(period)
    weights = list(range(1, period + 1))
    denominator = sum(weights)
    return series.rolling(window=period, min_periods=period).apply(
        lambda values: sum(
            weight * value
            for weight, value in zip(weights, values)
        ) / denominator,
        raw=True,
    )


def true_range(data: pd.DataFrame) -> pd.Series:
    previous_close = data["Close"].shift(1)
    ranges = pd.concat(
        [
            data["High"] - data["Low"],
            (data["High"] - previous_close).abs(),
            (data["Low"] - previous_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(data: pd.DataFrame, period: int = 14) -> pd.Series:
    period = _period(period)
    return true_range(data).ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()


def natr(data: pd.DataFrame, period: int = 14) -> pd.Series:
    return 100 * _safe_divide(atr(data, period), data["Close"])


def macd(
        close: pd.Series,
        fast_period: int = 10,
        slow_period: int = 23,
        signal_period: int = 8,
) -> pd.DataFrame:
    fast = ema(close, fast_period)
    slow = ema(close, slow_period)
    dif = fast - slow
    dea = ema(dif, signal_period)

    result = pd.DataFrame(index=close.index)
    result["DIF"] = dif
    result["DEA"] = dea
    result["MACD"] = 2 * (dif - dea)
    result["goldencross"] = (
            (dif > dea) & (dif.shift(1) <= dea.shift(1))
    )
    result["deadcross"] = (
            (dif < dea) & (dif.shift(1) >= dea.shift(1))
    )
    result[["goldencross", "deadcross"]] = result[
        ["goldencross", "deadcross"]
    ].fillna(False).astype(bool)
    return result


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    period = _period(period)
    change = close.diff()
    gains = change.clip(lower=0)
    losses = -change.clip(upper=0)
    average_gain = gains.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()
    average_loss = losses.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()
    total_move = average_gain + average_loss
    return (100 * _safe_divide(average_gain, total_move)).where(
        total_move.ne(0),
        50.0,
    )


def bollinger(
        close: pd.Series,
        period: int = 20,
        deviations: float = 2.0,
) -> pd.DataFrame:
    period = _period(period)
    middle = sma(close, period)
    standard_deviation = close.rolling(
        window=period,
        min_periods=period,
    ).std(ddof=0)
    upper = middle + deviations * standard_deviation
    lower = middle - deviations * standard_deviation

    result = pd.DataFrame(index=close.index)
    result[f"BBM{period}"] = middle
    result[f"BBU{period}"] = upper
    result[f"BBL{period}"] = lower
    result[f"BBPB{period}"] = _safe_divide(
        close - lower,
        upper - lower,
    )
    result[f"BBW{period}"] = 100 * _safe_divide(
        upper - lower,
        middle,
    )
    return result


def donchian(data: pd.DataFrame, period: int = 20) -> pd.DataFrame:
    period = _period(period)
    upper = data["High"].rolling(
        window=period,
        min_periods=period,
    ).max()
    lower = data["Low"].rolling(
        window=period,
        min_periods=period,
    ).min()

    result = pd.DataFrame(index=data.index)
    result[f"DCU{period}"] = upper
    result[f"DCM{period}"] = (upper + lower) / 2
    result[f"DCL{period}"] = lower
    return result


def keltner(
        data: pd.DataFrame,
        period: int = 20,
        atr_period: int = 14,
        multiplier: float = 2.0,
) -> pd.DataFrame:
    period = _period(period)
    middle = ema(data["Close"], period)
    channel_atr = atr(data, atr_period)

    result = pd.DataFrame(index=data.index)
    result[f"KCM{period}"] = middle
    result[f"KCU{period}"] = middle + multiplier * channel_atr
    result[f"KCL{period}"] = middle - multiplier * channel_atr
    return result


def stochastic(
        data: pd.DataFrame,
        k_period: int = 9,
        d_period: int = 3,
        smooth_k: int = 3,
) -> pd.DataFrame:
    k_period = _period(k_period)
    d_period = _period(d_period)
    smooth_k = _period(smooth_k)
    lowest = data["Low"].rolling(
        window=k_period,
        min_periods=k_period,
    ).min()
    highest = data["High"].rolling(
        window=k_period,
        min_periods=k_period,
    ).max()
    fast_k = 100 * _safe_divide(
        data["Close"] - lowest,
        highest - lowest,
    )
    k = sma(fast_k, smooth_k)
    d = sma(k, d_period)

    result = pd.DataFrame(index=data.index)
    result[f"STOCHK{k_period}"] = k
    result[f"STOCHD{k_period}"] = d
    result[f"STOCHJ{k_period}"] = 3 * k - 2 * d
    return result


def stochastic_rsi(
        close: pd.Series,
        rsi_period: int = 14,
        stochastic_period: int = 14,
        k_period: int = 3,
        d_period: int = 3,
) -> pd.DataFrame:
    stochastic_period = _period(stochastic_period)
    rsi_values = rsi(close, rsi_period)
    lowest = rsi_values.rolling(
        window=stochastic_period,
        min_periods=stochastic_period,
    ).min()
    highest = rsi_values.rolling(
        window=stochastic_period,
        min_periods=stochastic_period,
    ).max()
    raw = 100 * _safe_divide(rsi_values - lowest, highest - lowest)
    k = sma(raw, k_period)
    d = sma(k, d_period)

    result = pd.DataFrame(index=close.index)
    result[f"STOCHRSIK{rsi_period}"] = k
    result[f"STOCHRSID{rsi_period}"] = d
    return result


def williams_r(data: pd.DataFrame, period: int = 14) -> pd.Series:
    period = _period(period)
    highest = data["High"].rolling(
        window=period,
        min_periods=period,
    ).max()
    lowest = data["Low"].rolling(
        window=period,
        min_periods=period,
    ).min()
    return -100 * _safe_divide(highest - data["Close"], highest - lowest)


def _mean_deviation(values) -> float:
    mean = sum(values) / len(values)
    return sum(abs(value - mean) for value in values) / len(values)


def cci(data: pd.DataFrame, period: int = 20) -> pd.Series:
    period = _period(period)
    typical_price = (data["High"] + data["Low"] + data["Close"]) / 3
    average = sma(typical_price, period)
    deviation = typical_price.rolling(
        window=period,
        min_periods=period,
    ).apply(_mean_deviation, raw=True)
    return _safe_divide(typical_price - average, 0.015 * deviation)


def roc(close: pd.Series, period: int = 12) -> pd.Series:
    period = _period(period)
    return 100 * close.pct_change(periods=period, fill_method=None)


def momentum(close: pd.Series, period: int = 10) -> pd.Series:
    return close.diff(_period(period))


def adx(data: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    period = _period(period)
    upward = data["High"].diff()
    downward = -data["Low"].diff()

    plus_dm = upward.where((upward > downward) & (upward > 0), 0.0)
    minus_dm = downward.where((downward > upward) & (downward > 0), 0.0)
    smoothed_atr = atr(data, period)

    plus_di = 100 * _safe_divide(ema(plus_dm, period), smoothed_atr)
    minus_di = 100 * _safe_divide(ema(minus_dm, period), smoothed_atr)
    dx = 100 * _safe_divide(
        (plus_di - minus_di).abs(),
        plus_di + minus_di,
    )

    result = pd.DataFrame(index=data.index)
    result[f"PLUS_DI{period}"] = plus_di
    result[f"MINUS_DI{period}"] = minus_di
    result[f"ADX{period}"] = ema(dx, period)
    return result


def aroon(data: pd.DataFrame, period: int = 25) -> pd.DataFrame:
    period = _period(period)

    def bars_since_max(values) -> float:
        return len(values) - 1 - max(
            index for index, value in enumerate(values) if value == max(values)
        )

    def bars_since_min(values) -> float:
        return len(values) - 1 - max(
            index for index, value in enumerate(values) if value == min(values)
        )

    since_high = data["High"].rolling(
        window=period + 1,
        min_periods=period + 1,
    ).apply(bars_since_max, raw=True)
    since_low = data["Low"].rolling(
        window=period + 1,
        min_periods=period + 1,
    ).apply(bars_since_min, raw=True)
    up = 100 * (period - since_high) / period
    down = 100 * (period - since_low) / period

    result = pd.DataFrame(index=data.index)
    result[f"AROONU{period}"] = up
    result[f"AROOND{period}"] = down
    result[f"AROONOSC{period}"] = up - down
    return result


def obv(data: pd.DataFrame) -> pd.Series:
    direction = data["Close"].diff().fillna(0).apply(
        lambda value: 1 if value > 0 else -1 if value < 0 else 0
    )
    return (direction * data["Volume"]).cumsum()


def ad(data: pd.DataFrame) -> pd.Series:
    spread = data["High"] - data["Low"]
    multiplier = _safe_divide(
        (data["Close"] - data["Low"]) - (data["High"] - data["Close"]),
        spread,
    ).fillna(0)
    return (multiplier * data["Volume"]).cumsum()


def adosc(data: pd.DataFrame, fast: int = 3, slow: int = 10) -> pd.Series:
    return ema(ad(data), fast) - ema(ad(data), slow)


def mfi(data: pd.DataFrame, period: int = 14) -> pd.Series:
    period = _period(period)
    typical_price = (data["High"] + data["Low"] + data["Close"]) / 3
    money_flow = typical_price * data["Volume"]
    price_change = typical_price.diff()
    positive = money_flow.where(price_change > 0, 0.0)
    negative = money_flow.where(price_change < 0, 0.0)
    positive_sum = positive.rolling(
        window=period,
        min_periods=period,
    ).sum()
    negative_sum = negative.rolling(
        window=period,
        min_periods=period,
    ).sum()
    money_ratio = _safe_divide(positive_sum, negative_sum)
    return (100 - 100 / (1 + money_ratio)).where(
        negative_sum.ne(0),
        100.0,
    )


def cmf(data: pd.DataFrame, period: int = 20) -> pd.Series:
    period = _period(period)
    spread = data["High"] - data["Low"]
    multiplier = _safe_divide(
        (data["Close"] - data["Low"]) - (data["High"] - data["Close"]),
        spread,
    ).fillna(0)
    money_flow_volume = multiplier * data["Volume"]
    return _safe_divide(
        money_flow_volume.rolling(
            window=period,
            min_periods=period,
        ).sum(),
        data["Volume"].rolling(
            window=period,
            min_periods=period,
        ).sum(),
    )


def vwap(data: pd.DataFrame) -> pd.Series:
    typical_price = (data["High"] + data["Low"] + data["Close"]) / 3
    return _safe_divide(
        (typical_price * data["Volume"]).cumsum(),
        data["Volume"].cumsum(),
    )


def trix(
        close: pd.Series,
        period: int = 15,
        signal_period: int = 9,
) -> pd.DataFrame:
    first = ema(close, period)
    second = ema(first, period)
    third = ema(second, period)
    trix_values = 100 * third.pct_change(fill_method=None)

    result = pd.DataFrame(index=close.index)
    result[f"TRIX{period}"] = trix_values
    result[f"TRIXSIGNAL{period}"] = ema(trix_values, signal_period)
    return result


def tsi(
        close: pd.Series,
        long_period: int = 25,
        short_period: int = 13,
        signal_period: int = 13,
) -> pd.DataFrame:
    change = close.diff()
    smoothed = ema(ema(change, long_period), short_period)
    smoothed_absolute = ema(ema(change.abs(), long_period), short_period)
    tsi_values = 100 * _safe_divide(smoothed, smoothed_absolute)

    result = pd.DataFrame(index=close.index)
    result[f"TSI{long_period}"] = tsi_values
    result[f"TSISIGNAL{long_period}"] = ema(
        tsi_values,
        signal_period,
    )
    return result


def awesome_oscillator(
        data: pd.DataFrame,
        fast_period: int = 5,
        slow_period: int = 34,
) -> pd.Series:
    median_price = (data["High"] + data["Low"]) / 2
    return sma(median_price, fast_period) - sma(median_price, slow_period)


def ultimate_oscillator(
        data: pd.DataFrame,
        first_period: int = 7,
        second_period: int = 14,
        third_period: int = 28,
) -> pd.Series:
    previous_close = data["Close"].shift(1)
    buying_pressure = data["Close"] - pd.concat(
        [data["Low"], previous_close],
        axis=1,
    ).min(axis=1)
    ranges = true_range(data)

    first_ratio = _safe_divide(
        buying_pressure.rolling(first_period).sum(),
        ranges.rolling(first_period).sum(),
    )
    second_ratio = _safe_divide(
        buying_pressure.rolling(second_period).sum(),
        ranges.rolling(second_period).sum(),
    )
    third_ratio = _safe_divide(
        buying_pressure.rolling(third_period).sum(),
        ranges.rolling(third_period).sum(),
    )
    return 100 * (
            4 * first_ratio + 2 * second_ratio + third_ratio
    ) / 7


def vortex(data: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    period = _period(period)
    plus_movement = (data["High"] - data["Low"].shift(1)).abs()
    minus_movement = (data["Low"] - data["High"].shift(1)).abs()
    range_sum = true_range(data).rolling(
        window=period,
        min_periods=period,
    ).sum()

    result = pd.DataFrame(index=data.index)
    result[f"VORTEXP{period}"] = _safe_divide(
        plus_movement.rolling(
            window=period,
            min_periods=period,
        ).sum(),
        range_sum,
    )
    result[f"VORTEXM{period}"] = _safe_divide(
        minus_movement.rolling(
            window=period,
            min_periods=period,
        ).sum(),
        range_sum,
    )
    return result


def bop(data: pd.DataFrame) -> pd.Series:
    return _safe_divide(
        data["Close"] - data["Open"],
        data["High"] - data["Low"],
    )


def linear_regression(series: pd.Series, period: int = 14) -> pd.DataFrame:
    period = _period(period)
    x_values = list(range(period))
    x_mean = sum(x_values) / period
    x_squares = sum((value - x_mean) ** 2 for value in x_values)

    def regression(values):
        y_mean = sum(values) / period
        slope = sum(
            (x - x_mean) * (y - y_mean)
            for x, y in zip(x_values, values)
        ) / x_squares
        intercept = y_mean - slope * x_mean
        current = intercept + slope * (period - 1)
        forecast = intercept + slope * period
        return current, slope, forecast

    rolling = series.rolling(
        window=period,
        min_periods=period,
    ).apply(
        lambda values: regression(values)[0],
        raw=True,
    )
    slope = series.rolling(
        window=period,
        min_periods=period,
    ).apply(
        lambda values: regression(values)[1],
        raw=True,
    )
    forecast = series.rolling(
        window=period,
        min_periods=period,
    ).apply(
        lambda values: regression(values)[2],
        raw=True,
    )

    result = pd.DataFrame(index=series.index)
    result[f"LINEARREG{period}"] = rolling
    result[f"LINEARREGSLOPE{period}"] = slope
    result[f"TSF{period}"] = forecast
    return result
