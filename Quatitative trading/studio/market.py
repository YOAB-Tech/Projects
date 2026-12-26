"""Read-only market snapshot and chart data from the local SQLite cache."""

from __future__ import annotations

import math
from pathlib import Path
import sqlite3
import threading

import numpy as np
import pandas as pd

from quant_trading import config
from fool.core.Stock import cache_path, validate_ohlcv
from studio import catalog, instruments


_LOCK = threading.RLock()
_OVERVIEW_CACHE: dict = {"signature": None, "payload": None}
_DATASET_CACHE: dict = {"signature": None, "payload": None}
RANGE_POINTS = {
    "1m": 22,
    "3m": 66,
    "6m": 132,
    "1y": 252,
    "2y": 504,
    "all": None,
}
REQUIRED_COLUMNS = ("Date", "Open", "High", "Low", "Close", "Volume")


def _number(value, digits=6):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _return(new, old):
    try:
        new = float(new)
        old = float(old)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(new) or not math.isfinite(old) or old == 0:
        return None
    return new / old - 1.0


def _read_table(connection, table):
    safe = str(table).replace('"', '""')
    columns = {
        row[1]
        for row in connection.execute(f'PRAGMA table_info("{safe}")')
    }
    if not set(REQUIRED_COLUMNS).issubset(columns):
        raise ValueError(f"Table {table} does not contain OHLCV columns")
    frame = pd.read_sql_query(
        f'SELECT Date, Open, High, Low, Close, Volume FROM "{safe}" ORDER BY Date',
        connection,
    )
    return validate_ohlcv(frame.set_index("Date")).frame


def _sparkline(closes, points=30):
    values = pd.Series(closes, dtype=float).dropna().tail(points)
    if values.empty:
        return []
    base = float(values.iloc[0])
    if base == 0:
        return [100.0 for _ in values]
    return [_number(value / base * 100.0, 3) for value in values]


def _item_stats(frame, meta):
    closes = frame["Close"].astype(float)
    volumes = frame["Volume"].astype(float)
    latest = closes.iloc[-1]
    previous = closes.iloc[-2] if len(closes) > 1 else np.nan
    returns = closes.pct_change(fill_method=None)
    window_120 = closes.tail(120)
    drawdown = window_120 / window_120.cummax() - 1.0
    window_252 = closes.tail(252)

    def trailing_return(periods):
        if len(closes) <= periods:
            return None
        return _return(closes.iloc[-1], closes.iloc[-periods - 1])

    def moving_average(periods):
        if len(closes) < periods:
            return None
        return float(closes.tail(periods).mean())

    volume_average = float(volumes.iloc[-21:-1].mean()) if len(volumes) >= 21 else np.nan
    volume_ratio = (
        float(volumes.iloc[-1]) / volume_average
        if volume_average and math.isfinite(volume_average)
        else None
    )
    low_52 = float(window_252.min()) if len(window_252) else np.nan
    high_52 = float(window_252.max()) if len(window_252) else np.nan
    range_position = (
        (float(latest) - low_52) / (high_52 - low_52)
        if high_52 > low_52
        else None
    )
    sma20 = moving_average(20)
    sma60 = moving_average(60)
    theme = str(meta.get("theme") or "Other")
    return {
        "key": meta["key"],
        "symbol": meta["symbol"],
        "ticker": meta["ticker"],
        "name": meta["name"],
        "theme": theme,
        "sector": theme.split("/", 1)[0],
        "date": frame.index[-1].strftime("%Y-%m-%d"),
        "open": _number(frame["Open"].iloc[-1]),
        "high": _number(frame["High"].iloc[-1]),
        "low": _number(frame["Low"].iloc[-1]),
        "close": _number(latest),
        "volume": _number(volumes.iloc[-1], 0),
        "change_1d": _number(_return(latest, previous), 8),
        "return_5d": _number(trailing_return(5), 8),
        "return_20d": _number(trailing_return(20), 8),
        "return_60d": _number(trailing_return(60), 8),
        "return_120d": _number(trailing_return(120), 8),
        "volatility_20d": _number(
            returns.tail(20).std() * math.sqrt(252),
            8,
        ),
        "max_drawdown_120d": _number(drawdown.min(), 8),
        "volume_ratio_20d": _number(volume_ratio, 4),
        "range_position_52w": _number(range_position, 4),
        "sma20": _number(sma20),
        "sma60": _number(sma60),
        "trend": (
            "up"
            if sma20 is not None and sma60 is not None and latest > sma20 > sma60
            else "down"
            if sma20 is not None and sma60 is not None and latest < sma20 < sma60
            else "mixed"
        ),
        "sparkline": _sparkline(closes.tail(30)),
    }


def _sector_summary(items):
    groups = {}
    for item in items:
        groups.setdefault(item["sector"], []).append(item)
    rows = []
    for sector, members in groups.items():
        average = lambda key: _mean(
            member.get(key) for member in members
        )
        sorted_members = sorted(
            members,
            key=lambda member: (
                member.get("return_20d")
                if member.get("return_20d") is not None
                else -float("inf")
            ),
            reverse=True,
        )
        leader = sorted_members[0]
        sparklines = [member["sparkline"] for member in members if member["sparkline"]]
        width = min((len(series) for series in sparklines), default=0)
        sector_spark = []
        if width:
            for index in range(width):
                sector_spark.append(
                    _number(
                        sum(series[index] for series in sparklines) / len(sparklines),
                        3,
                    )
                )
        rows.append(
            {
                "sector": sector,
                "count": len(members),
                "average_1d": _number(average("change_1d"), 8),
                "average_20d": _number(average("return_20d"), 8),
                "average_60d": _number(average("return_60d"), 8),
                "positive_1d": sum(
                    (member.get("change_1d") or 0.0) > 0 for member in members
                ),
                "positive_20d": sum(
                    (member.get("return_20d") or 0.0) > 0 for member in members
                ),
                "breadth_20d": _number(
                    sum(
                        (member.get("return_20d") or 0.0) > 0
                        for member in members
                    )
                    / len(members),
                    4,
                ),
                "leader_key": leader["key"],
                "leader_name": leader["name"],
                "leader_return_20d": leader["return_20d"],
                "sparkline": sector_spark,
            }
        )
    return sorted(
        rows,
        key=lambda row: (
            row["average_20d"]
            if row["average_20d"] is not None
            else -float("inf")
        ),
        reverse=True,
    )


def _mean(values):
    valid = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    return sum(valid) / len(valid) if valid else None


def overview(provider="yfinance"):
    database_path = cache_path(config.DATABASE_PATH, provider).resolve()
    try:
        stat = database_path.stat()
        signature = (str(database_path), stat.st_mtime_ns, stat.st_size, instruments.revision())
    except FileNotFoundError:
        raise FileNotFoundError(f"Market database not found: {database_path}")
    with _LOCK:
        if _OVERVIEW_CACHE["signature"] == signature:
            return _OVERVIEW_CACHE["payload"]

    product_meta = {
        item["key"]: {**item, "key": item["key"]}
        for item in catalog.products_catalog()
    }
    stocks = []
    benchmarks = []
    connection = sqlite3.connect(str(database_path))
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for meta in product_meta.values():
            if meta["key"] in tables:
                frame = _read_table(connection, meta["key"])
                if not frame.empty:
                    stocks.append(_item_stats(frame, meta))
        for key, symbol in config.INDEX_DICTIONARY.items():
            if key not in tables:
                continue
            meta = {
                "key": key,
                "symbol": symbol,
                "ticker": symbol.split(".", 1)[0],
                "name": "上证指数" if key == "szzs" else "深证成指",
                "theme": "Benchmark",
            }
            benchmarks.append(_item_stats(_read_table(connection, key), meta))
    finally:
        connection.close()

    dates = [item["date"] for item in stocks if item.get("date")]
    changes = [
        item["change_1d"]
        for item in stocks
        if item.get("change_1d") is not None
    ]
    advances = sum(value > 0 for value in changes)
    declines = sum(value < 0 for value in changes)
    flats = len(changes) - advances - declines
    sectors = _sector_summary(stocks)
    payload = {
        "source": "data/stocks.db",
        "snapshot_date": max(dates) if dates else None,
        "generated_at": pd.Timestamp.now().isoformat(timespec="seconds"),
        "stock_count": len(stocks),
        "breadth": {
            "advances": advances,
            "declines": declines,
            "unchanged": flats,
            "advance_ratio": advances / len(changes) if changes else None,
            "average_change": _number(_mean(changes), 8),
            "median_change": _number(np.median(changes), 8) if changes else None,
        },
        "stocks": sorted(
            stocks,
            key=lambda item: (
                item.get("return_20d")
                if item.get("return_20d") is not None
                else -float("inf")
            ),
            reverse=True,
        ),
        "benchmarks": benchmarks,
        "sectors": sectors,
        "strongest_sector": sectors[0]["sector"] if sectors else None,
        "weakest_sector": sectors[-1]["sector"] if sectors else None,
    }
    payload = catalog._json_safe(payload)
    with _LOCK:
        _OVERVIEW_CACHE["signature"] = signature
        _OVERVIEW_CACHE["payload"] = payload
    return payload


def series(key: str, range_name: str = "6mo", provider="yfinance"):
    key = str(key or "")
    known_stocks = instruments.symbols(include_inactive=True)
    known_indexes = config.INDEX_DICTIONARY
    if key not in known_stocks and key not in known_indexes:
        raise KeyError(f"Unknown market symbol: {key}")
    range_name = str(range_name or "6mo").lower()
    if range_name == "6mo":
        range_name = "6m"
    if range_name not in RANGE_POINTS:
        raise ValueError(f"Unsupported range: {range_name}")

    database_path = cache_path(config.DATABASE_PATH, provider)
    if not database_path.is_file():
        raise ValueError(f"No {provider} data cache available")
    connection = sqlite3.connect(str(database_path))
    try:
        frame = _read_table(connection, key)
    finally:
        connection.close()
    if frame.empty:
        raise ValueError(f"No price rows saved for {key}")

    full_close = frame["Close"].astype(float)
    sma20_series = full_close.rolling(20, min_periods=20).mean()
    sma50_series = full_close.rolling(50, min_periods=50).mean()
    points = RANGE_POINTS[range_name]
    if points is not None:
        frame = frame.tail(points)
        sma20_series = sma20_series.tail(points)
        sma50_series = sma50_series.tail(points)
    candles = []
    volume = []
    sma20 = []
    sma50 = []
    for timestamp, row in frame.iterrows():
        date = timestamp.strftime("%Y-%m-%d")
        candles.append(
            {
                "time": date,
                "open": _number(row["Open"], 4),
                "high": _number(row["High"], 4),
                "low": _number(row["Low"], 4),
                "close": _number(row["Close"], 4),
            }
        )
        volume_value = _number(row["Volume"], 0)
        volume.append(
            {
                "time": date,
                "value": volume_value or 0,
                "up": row["Close"] >= row["Open"],
            }
        )
        value20 = _number(sma20_series.loc[timestamp], 4)
        if value20 is not None:
            sma20.append({"time": date, "value": value20})
        value50 = _number(sma50_series.loc[timestamp], 4)
        if value50 is not None:
            sma50.append({"time": date, "value": value50})

    closes = full_close
    latest = float(closes.iloc[-1])
    previous = float(closes.iloc[-2]) if len(closes) > 1 else np.nan
    products = {item["key"]: item for item in catalog.products_catalog(include_inactive=True)}
    if key in products:
        meta = products[key]
    else:
        symbol = known_indexes[key]
        meta = {
            "key": key,
            "symbol": symbol,
            "ticker": symbol.split(".", 1)[0],
            "name": "上证指数" if key == "szzs" else "深证成指",
            "theme": "Benchmark",
        }
    return catalog._json_safe(
        {
            "key": key,
            "symbol": meta["symbol"],
            "ticker": meta["ticker"],
            "name": meta["name"],
            "theme": meta["theme"],
            "range": range_name,
            "start_date": frame.index[0].strftime("%Y-%m-%d"),
            "end_date": frame.index[-1].strftime("%Y-%m-%d"),
            "latest": _number(latest, 4),
            "change_1d": _number(_return(latest, previous), 8),
            "return_range": _number(
                _return(latest, float(frame["Close"].iloc[0])),
                8,
            ),
            "candles": candles,
            "volume": volume,
            "sma20": sma20,
            "sma50": sma50,
            "last_volume": _number(frame["Volume"].iloc[-1], 0),
        }
    )


def datasets(provider="yfinance"):
    """Describe the existing SQLite cache without modifying it."""
    database_path = cache_path(config.DATABASE_PATH, provider).resolve()
    try:
        stat = database_path.stat()
    except FileNotFoundError:
        stat = None
    signature = (str(database_path), stat and stat.st_mtime_ns, stat and stat.st_size, instruments.revision())
    with _LOCK:
        if _DATASET_CACHE["signature"] == signature:
            return _DATASET_CACHE["payload"]

    product_meta = {
        item["key"]: item for item in catalog.products_catalog(include_inactive=True)
    }
    connection = sqlite3.connect(str(database_path) if stat else ":memory:")
    frames = {}
    raw_rows = []
    try:
        tables = sorted(
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            if not str(row[0]).startswith("sqlite_")
        )
        for table in tables:
            safe = table.replace('"', '""')
            columns = [
                row[1]
                for row in connection.execute(f'PRAGMA table_info("{safe}")')
            ]
            if not set(REQUIRED_COLUMNS).issubset(columns):
                continue
            query = (
                f'SELECT Date, Open, High, Low, Close, Volume '
                f'FROM "{safe}" ORDER BY Date'
            )
            frame = pd.read_sql_query(query, connection)
            frame["Date"] = pd.to_datetime(frame["Date"], format="mixed", errors="coerce").dt.normalize()
            frames[table] = frame
            raw_rows.append((table, columns))
    finally:
        connection.close()

    for key in (*product_meta, *config.INDEX_DICTIONARY):
        if key not in frames:
            frames[key] = pd.DataFrame(columns=REQUIRED_COLUMNS)
            frames[key]["Date"] = pd.to_datetime(frames[key]["Date"])
    valid_frames = []
    for table in list(frames):
        if table not in config.INDEX_DICTIONARY:
            valid_frames.append(frames[table])
    expected_dates = sorted(
        {
            date
            for frame in valid_frames
            for date in frame["Date"].dropna()
        }
    )
    expected_sessions = len(expected_dates)
    items = []
    column_map = dict(raw_rows)
    for table, frame in frames.items():
        dates = frame["Date"]
        ohlcv = frame[["Open", "High", "Low", "Close", "Volume"]].apply(
            pd.to_numeric, errors="coerce"
        )
        finite = np.isfinite(ohlcv.to_numpy(dtype=float)).all(axis=1)
        missing_ohlcv = int((~finite).sum())
        # Match validate_ohlcv's tolerance for adjusted-price rounding.
        invalid_price = int(
            (finite & (
                (ohlcv["High"] + 1e-12 < ohlcv[["Low", "Open", "Close"]].max(axis=1))
                | (ohlcv["Low"] - 1e-12 > ohlcv[["Open", "Close"]].min(axis=1))
                | (ohlcv["Volume"] < 0)
                | (ohlcv[["Open", "High", "Low", "Close"]] <= 0).any(axis=1)
            )).sum()
        )
        duplicate_dates = int(dates.duplicated().sum())
        row_count = int(len(frame))
        sessions = dates.nunique()
        if table in product_meta:
            meta = product_meta[table]
            kind = "stock"
        elif table in config.INDEX_DICTIONARY:
            kind = "benchmark"
            meta = {
                "key": table,
                "name": "上证指数" if table == "szzs" else "深证成指",
                "ticker": config.INDEX_DICTIONARY[table].split(".")[0],
                "canonical": instruments.canonical(config.INDEX_DICTIONARY[table]),
                "theme": "Benchmark",
            }
        else:
            kind = "other"
            meta = {
                "key": table,
                "name": table,
                "ticker": "",
                "theme": "Unclassified",
            }
        items.append(
            {
                **meta,
                "symbol": meta.get("canonical"),
                "kind": kind,
                "row_count": row_count,
                "start_date": dates.min().strftime("%Y-%m-%d") if dates.notna().any() else None,
                "end_date": dates.max().strftime("%Y-%m-%d") if dates.notna().any() else None,
                "expected_sessions": expected_sessions if kind == "stock" else row_count,
                "missing_sessions": max(expected_sessions - sessions, 0) if kind == "stock" else 0,
                "missing_ohlcv_rows": missing_ohlcv,
                "duplicate_dates": duplicate_dates,
                "invalid_price_rows": invalid_price,
                "coverage": _number(
                    sessions / expected_sessions if expected_sessions and kind == "stock" else float(bool(sessions)),
                    6,
                ),
                "columns": column_map.get(table, []),
                "timeframe": "1d",
                "source": f"{provider} SQLite cache",
                "quality": (
                    "ok"
                    if sessions and not dates.isna().any() and not missing_ohlcv and not duplicate_dates and not invalid_price
                    else "review"
                ),
            }
        )
    payload = {
        "name": database_path.name,
        "path": str(database_path),
        "file_size_bytes": stat.st_size if stat else 0,
        "stock_count": sum(bool(item.get("active")) for item in items),
        "benchmark_count": sum(item["kind"] == "benchmark" for item in items),
        "timeframe": "1d",
        "source": f"{provider} SQLite cache",
        "items": items,
    }
    payload = catalog._json_safe(payload)
    with _LOCK:
        _DATASET_CACHE["signature"] = signature
        _DATASET_CACHE["payload"] = payload
    return payload
