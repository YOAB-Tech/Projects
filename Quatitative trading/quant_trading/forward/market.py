"""Market-data validation, calendars, freshness and existing-provider reuse."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import math
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

import pandas as pd

from fool.core import Stock


from fool.core.Stock import OHLCV as REQUIRED_COLUMNS
from fool.core.Stock import validate_ohlcv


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
            index_col="Date",
        )
    finally:
        connection.close()
    return frame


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


class HistoricalProvider(MarketProvider):
    """Adapt the Stock refresh result to the forward ingestion receipt."""

    def __init__(self, name, index_keys):
        self.name = name
        self.index_keys = set(index_keys)

    def update(self, *, product_key, symbol, database_path, target_end):
        stock = Stock.Stock(name=product_key, index=symbol, databasename=database_path,
                            provider=self.name, is_index=product_key in self.index_keys)
        try:
            loaded = stock.loadfromdatabase()
            before = len(stock.data) if loaded else 0
            end = pd.Timestamp(target_end)
            start = stock.data.index.min() if loaded else end - pd.DateOffset(years=10)
            if self.name == "tushare":
                from fool.core import corporate_actions
                pro = Stock.tushare_pro()
                updated = stock.update(start, end, pro=pro)
                if not stock.is_index and stock.data is not None and not stock.data.empty:
                    corporate_actions.sync_metadata(stock, pro, end)
            else:
                updated = stock.update(start, end)
            if stock.data is None or stock.data.empty:
                raise ValueError(f"No usable {self.name} daily bars for {product_key} in the requested range")
            after = len(stock.data)
            return {"updated": updated, "rows_before": before, "rows_after": after,
                    "rows_added": sum(item["rows"] for item in stock.downloads),
                    "latest_date": str(stock.data.index.max().date()), "warning": stock.cache_warning}
        finally:
            stock.conn.close()


def get_provider(name: str, *, index_keys=()) -> MarketProvider:
    normalized = str(name or "").strip().lower()
    if normalized in {"cached", "cache", "offline"}:
        return CachedProvider()
    if normalized == "yahoo":
        normalized = "yfinance"
    if normalized in {"tushare", "yfinance"}:
        return HistoricalProvider(normalized, index_keys)
    raise ValueError(f"Unsupported market-data provider: {name}")
