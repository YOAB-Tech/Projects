"""Market-data validation, calendars, freshness and existing-provider reuse."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import math
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from fool.core import Stock


REQUIRED_COLUMNS = ("Open", "High", "Low", "Close", "Volume")


@dataclass(frozen=True)
class MarketProfile:
    key: str
    timezone: str
    close_time: str
    weekdays: tuple[int, ...]
    holidays: tuple[str, ...] = ()
    benchmark_key: str | None = None
    provider: str = "yfinance"

    def as_dict(self):
        return {
            "key": self.key,
            "timezone": self.timezone,
            "close_time": self.close_time,
            "weekdays": list(self.weekdays),
            "holidays": list(self.holidays),
            "benchmark_key": self.benchmark_key,
            "provider": self.provider,
        }


MARKET_PROFILES = {
    "cn_a": MarketProfile(
        key="cn_a",
        timezone="Asia/Shanghai",
        close_time="15:00:00",
        weekdays=(0, 1, 2, 3, 4),
        benchmark_key="szzs",
        provider="yfinance",
    ),
    "us_equity": MarketProfile(
        key="us_equity",
        timezone="America/New_York",
        close_time="16:00:00",
        weekdays=(0, 1, 2, 3, 4),
        provider="yfinance",
    ),
    "custom": MarketProfile(
        key="custom",
        timezone="UTC",
        close_time="23:59:59",
        weekdays=(0, 1, 2, 3, 4, 5, 6),
        provider="cached",
    ),
}


def get_market_profile(
    key: str = "cn_a",
    overrides: dict | None = None,
) -> MarketProfile:
    base = MARKET_PROFILES.get(key)
    if base is None:
        if not overrides:
            raise ValueError(f"Unknown market profile: {key}")
        base = MarketProfile(
            key=key,
            timezone="UTC",
            close_time="23:59:59",
            weekdays=(0, 1, 2, 3, 4),
        )
    values = base.as_dict()
    if overrides:
        values.update(overrides)
    zone = str(values["timezone"])
    ZoneInfo(zone)
    close_time = time.fromisoformat(str(values["close_time"]))
    weekdays = tuple(sorted({int(item) for item in values["weekdays"]}))
    if not weekdays or any(item < 0 or item > 6 for item in weekdays):
        raise ValueError("weekdays must contain values from 0 to 6")
    holidays = tuple(str(item) for item in values.get("holidays", []))
    for item in holidays:
        date.fromisoformat(item)
    return MarketProfile(
        key=str(values["key"]),
        timezone=zone,
        close_time=close_time.isoformat(),
        weekdays=weekdays,
        holidays=holidays,
        benchmark_key=values.get("benchmark_key"),
        provider=str(values.get("provider") or "yfinance"),
    )


@dataclass
class ValidationResult:
    frame: pd.DataFrame
    errors: list[str]
    warnings: list[str]
    duplicate_dates: int
    missing_rows: int
    invalid_rows: int

    @property
    def valid(self) -> bool:
        return not self.errors


def _normalized_market_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    output = frame.copy()
    missing = [column for column in REQUIRED_COLUMNS if column not in output.columns]
    if missing:
        raise ValueError(f"Missing market-data columns: {missing}")
    index = pd.to_datetime(output.index, errors="coerce")
    output.index = index
    output = output.loc[~output.index.isna(), list(REQUIRED_COLUMNS)].copy()
    output.index = pd.DatetimeIndex(output.index).normalize()
    for column in REQUIRED_COLUMNS:
        output[column] = pd.to_numeric(output[column], errors="coerce")
    return output.sort_index()


def validate_ohlcv(frame: pd.DataFrame) -> ValidationResult:
    """Validate one symbol's daily OHLCV history without repairing values."""
    try:
        data = _normalized_market_frame(frame)
    except ValueError as error:
        return ValidationResult(
            frame=pd.DataFrame(columns=REQUIRED_COLUMNS),
            errors=[str(error)],
            warnings=[],
            duplicate_dates=0,
            missing_rows=0,
            invalid_rows=0,
        )

    errors: list[str] = []
    warnings: list[str] = []
    if data.empty:
        errors.append("No market-data rows")
        return ValidationResult(data, errors, warnings, 0, 0, 0)

    duplicate_dates = int(data.index.duplicated(keep=False).sum())
    if duplicate_dates:
        duplicates = [
            value.strftime("%Y-%m-%d")
            for value in data.index[data.index.duplicated()].unique()[:5]
        ]
        errors.append(f"Duplicate market dates: {duplicates}")

    values = data.to_numpy(dtype=float)
    finite_mask = np.isfinite(values)
    missing_rows = int((~finite_mask).any(axis=1).sum())
    if missing_rows:
        errors.append(f"{missing_rows} row(s) contain missing or non-finite OHLCV values")

    open_price = data["Open"].to_numpy(dtype=float)
    high = data["High"].to_numpy(dtype=float)
    low = data["Low"].to_numpy(dtype=float)
    close = data["Close"].to_numpy(dtype=float)
    volume = data["Volume"].to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        invalid = (
            (open_price <= 0)
            | (high <= 0)
            | (low <= 0)
            | (close <= 0)
            | (volume < 0)
            | (high + 1e-12 < np.maximum(open_price, close))
            | (low - 1e-12 > np.minimum(open_price, close))
            | (high + 1e-12 < low)
        )
    range_invalid = invalid & finite_mask.all(axis=1)
    mapping_invalid = ~finite_mask.all(axis=1)
    invalid = range_invalid | mapping_invalid
    invalid_rows = int(invalid.sum())
    if range_invalid.any():
        examples = [
            timestamp.strftime("%Y-%m-%d")
            for timestamp in data.index[range_invalid][:5]
        ]
        errors.append(
            "Invalid OHLC/volume relationships or non-positive prices on "
            f"{examples}"
        )
    return ValidationResult(
        frame=data.loc[~invalid].copy() if invalid_rows else data.copy(),
        errors=errors,
        warnings=warnings,
        duplicate_dates=duplicate_dates,
        missing_rows=missing_rows,
        invalid_rows=invalid_rows,
    )


def load_canonical_frame(database_path, table_name: str) -> pd.DataFrame:
    database_path = Path(database_path)
    if not database_path.exists():
        raise FileNotFoundError(f"Market database not found: {database_path}")
    safe_table = table_name.replace('"', '""')
    connection = sqlite3.connect(database_path)
    try:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        if exists is None:
            raise KeyError(f"Market table not found: {table_name}")
        frame = pd.read_sql_query(
            f"""
            SELECT Date, Open, High, Low, Close, Volume
            FROM "{safe_table}"
            ORDER BY Date
            """,
            connection,
            parse_dates=["Date"],
            index_col="Date",
        )
    finally:
        connection.close()
    return _normalized_market_frame(frame)


def bar_fingerprint(values: dict) -> str:
    payload = "|".join(
        f"{key}={float(values[key]):.12g}"
        for key in ("open", "high", "low", "close", "volume")
    )
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def canonical_rows(frame: pd.DataFrame, source: str = "canonical") -> list[tuple]:
    rows = []
    seen_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    for timestamp, row in frame.iterrows():
        values = {
            "open": float(row["Open"]),
            "high": float(row["High"]),
            "low": float(row["Low"]),
            "close": float(row["Close"]),
            "volume": float(row["Volume"]),
        }
        rows.append(
            (
                timestamp.strftime("%Y-%m-%d"),
                values["open"],
                values["high"],
                values["low"],
                values["close"],
                values["volume"],
                source,
                seen_at,
                bar_fingerprint(values),
            )
        )
    return rows


def bars_to_frame(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    frame = pd.DataFrame(rows)
    frame["Date"] = pd.to_datetime(frame["date"])
    frame = frame.set_index("Date")
    rename = {
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume",
    }
    return frame.rename(columns=rename)[list(REQUIRED_COLUMNS)].astype(float)


def parse_as_of(as_of=None, profile: MarketProfile | None = None) -> datetime:
    """Return an aware timestamp; a date-only value means the local day's end."""
    profile = profile or get_market_profile("custom")
    zone = ZoneInfo(profile.timezone)
    if as_of is None:
        return datetime.now(timezone.utc).astimezone(zone)
    if isinstance(as_of, datetime):
        value = as_of
    else:
        text = str(as_of).strip()
        if len(text) == 10:
            value = datetime.combine(date.fromisoformat(text), time(23, 59, 59))
        else:
            value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=zone)
    return value.astimezone(zone)


def completed_session_dates(
    available_dates,
    profile: MarketProfile,
    as_of=None,
) -> list[str]:
    local_now = parse_as_of(as_of, profile)
    close = time.fromisoformat(profile.close_time)
    holidays = set(profile.holidays)
    output = []
    for raw in sorted({str(item)[:10] for item in available_dates}):
        session_day = date.fromisoformat(raw)
        if session_day.weekday() not in profile.weekdays:
            continue
        if raw in holidays:
            continue
        if session_day > local_now.date():
            continue
        if session_day == local_now.date() and local_now.time() < close:
            continue
        output.append(raw)
    return output


def _previous_eligible_day(day: date, profile: MarketProfile) -> date:
    holidays = set(profile.holidays)
    candidate = day
    while (
        candidate.weekday() not in profile.weekdays
        or candidate.isoformat() in holidays
    ):
        candidate -= timedelta(days=1)
    return candidate


def market_freshness(
    latest_market_date: str | None,
    last_successful_ingestion: str | None,
    profile: MarketProfile,
    as_of=None,
) -> dict:
    local_now = parse_as_of(as_of, profile)
    close = time.fromisoformat(profile.close_time)
    expected_day = local_now.date()
    if local_now.time() < close:
        expected_day -= timedelta(days=1)
    expected_day = _previous_eligible_day(expected_day, profile)
    expected = expected_day.isoformat()
    stale = latest_market_date is None or latest_market_date < expected
    if latest_market_date is None:
        status = "no_market_data"
    elif stale:
        status = "waiting_for_market_data"
    else:
        status = "current"
    return {
        "status": status,
        "stale": stale,
        "latest_available_market_timestamp": latest_market_date,
        "last_successful_ingestion": last_successful_ingestion,
        "expected_calendar_date": expected,
        "market_timezone": profile.timezone,
        "local_market_time": local_now.isoformat(),
        "close_time": profile.close_time,
        "note": (
            "The expected date uses the configured weekday/holiday calendar. "
            "Provider session dates remain authoritative for processing."
        ),
    }


class MarketProvider:
    name = "base"

    def update(
        self,
        *,
        product_key: str,
        symbol: str,
        database_path,
        target_end: str,
    ) -> dict:
        raise NotImplementedError


class CachedProvider(MarketProvider):
    """Validate the existing SQLite cache without network access."""

    name = "cached"

    def update(
        self,
        *,
        product_key: str,
        symbol: str,
        database_path,
        target_end: str,
    ) -> dict:
        frame = load_canonical_frame(database_path, product_key)
        result = validate_ohlcv(frame)
        if not result.valid and result.frame.empty:
            raise ValueError("; ".join(result.errors))
        return {
            "updated": False,
            "rows_before": len(result.frame),
            "rows_after": len(result.frame),
            "rows_added": 0,
            "latest_date": (
                result.frame.index.max().strftime("%Y-%m-%d")
                if not result.frame.empty
                else None
            ),
            "warning": (
                "; ".join(result.errors) if result.errors else None
            ),
        }


class YFinanceProvider(MarketProvider):
    """Incremental refresh through the project's existing ``Stock`` wrapper."""

    name = "yfinance"

    def update(
        self,
        *,
        product_key: str,
        symbol: str,
        database_path,
        target_end: str,
    ) -> dict:
        stock = Stock.Stock(
            name=product_key,
            index=symbol,
            databasename=str(database_path),
            database_activation=True,
        )
        try:
            loaded = stock.loadfromdatabase()
            rows_before = 0
            prior_latest = None
            if not loaded:
                stock.download_range(
                    start_date=pd.Timestamp(target_end) - pd.Timedelta(days=365 * 10),
                    end_date=pd.Timestamp(target_end),
                )
            else:
                rows_before = len(stock.data)
                prior_latest = stock.data.index.max()
                stock.update(stock.data.index.min(), target_end)
            result = validate_ohlcv(stock.data)
            if prior_latest is None:
                if not result.valid:
                    raise ValueError("; ".join(result.errors))
            else:
                new_rows = stock.data.loc[stock.data.index > prior_latest]
                if not new_rows.empty:
                    new_validation = validate_ohlcv(new_rows)
                    if not new_validation.valid:
                        raise ValueError(
                            "New provider rows failed validation: "
                            + "; ".join(new_validation.errors)
                        )
                if result.frame.empty:
                    raise ValueError("; ".join(result.errors))
            rows_after = len(stock.data)
            updated = rows_after != rows_before
            if updated:
                # Keep previously cached rows untouched. Any old invalid row is
                # surfaced as a warning rather than silently repaired/deleted,
                # while only strictly validated new rows can trigger a commit.
                stock.committodatabase()
            return {
                "updated": updated,
                "rows_before": rows_before,
                "rows_after": rows_after,
                "rows_added": max(0, rows_after - rows_before),
                "latest_date": (
                    stock.data.index.max().strftime("%Y-%m-%d")
                    if not stock.data.empty
                    else None
                ),
                "warning": (
                    "; ".join(result.errors) if result.errors else None
                ),
            }
        finally:
            if stock.conn is not None:
                stock.conn.close()


def get_provider(name: str) -> MarketProvider:
    normalized = str(name or "").strip().lower()
    if normalized in {"cached", "cache", "offline"}:
        return CachedProvider()
    if normalized in {"yfinance", "yahoo"}:
        return YFinanceProvider()
    raise ValueError(f"Unsupported market-data provider: {name}")
