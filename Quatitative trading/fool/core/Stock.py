from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from functools import cache
import os
from pathlib import Path
import re
import sqlite3
import threading
import time

import yfinance as yf
import numpy as np
import pandas as pd
from numbers import Integral
from typing import Any, TYPE_CHECKING
from yfinance.exceptions import YFPricesMissingError, YFRateLimitError
from ..utils import Helper
from . import corporate_actions

if TYPE_CHECKING:
    from .Engine import Engine

OHLCV = ("Open", "High", "Low", "Close", "Volume")
TUSHARE_FIELDS = "ts_code,trade_date,open,high,low,close,vol"
TUSHARE_SDK_URL = "https://api.tushare.pro/dataapi"
DAILY_PAGE_SIZE = 6000
DAY = pd.Timedelta(days=1)
YAHOO_RETRY_SECONDS = 60
YAHOO_SESSION = ContextVar("yahoo_session", default=None)
_YAHOO_LOCK = threading.Lock()
_YAHOO_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "yfinance"


@cache
def _configure_yahoo_cache():
    # yfinance opens process-wide timezone and cookie databases on first use.
    # Studio workers may lack write access to the default Windows profile cache.
    _YAHOO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(_YAHOO_CACHE_DIR))


class ProviderUnavailable(RuntimeError):
    """Credentials or request limits prevent more downloads from this provider."""


class YahooRateLimited(ProviderUnavailable):
    """Yahoo asked the client to stop making requests for now."""


def _wait_for_yahoo_retry(checkpoint):
    deadline = time.monotonic() + YAHOO_RETRY_SECONDS
    while True:
        if checkpoint:
            checkpoint()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(1, remaining))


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


def cache_path(database, provider):
    """Keep adjusted Yahoo and raw Tushare bars in different databases."""
    path = Path(database)
    if provider == "yfinance":
        if path.stem.endswith(".tushare"):
            raise ValueError("Choose a Yahoo cache path for Yahoo Finance data")
        return path
    if provider == "tushare":
        return path if path.stem.endswith(".tushare") else path.with_name(f"{path.stem}.tushare{path.suffix}")
    raise ValueError(f"Unsupported price provider: {provider}")


def _daily_dates(index):
    dates = pd.to_datetime(index, errors="coerce", format="mixed")
    return pd.DatetimeIndex(dates).tz_localize(None).normalize().rename("Date")


def validate_ohlcv(frame: pd.DataFrame) -> ValidationResult:
    """Report bad daily bars and return only valid, unambiguous OHLCV rows."""
    empty = pd.DataFrame(columns=OHLCV, index=pd.DatetimeIndex([], name="Date"))
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return ValidationResult(empty, ["No market-data rows"], [], 0, 0, 0)
    if not frame.columns.is_unique or not set(OHLCV).issubset(frame.columns):
        return ValidationResult(empty, ["Missing or duplicate OHLCV columns"], [], 0, 0, len(frame))
    if pd.api.types.is_numeric_dtype(frame.index.dtype):
        return ValidationResult(empty, ["Daily OHLCV requires a date index"], [], 0, 0, len(frame))
    data = frame.loc[:, list(OHLCV)].apply(pd.to_numeric, errors="coerce").astype(float)
    try:
        data.index = _daily_dates(frame.index)
    except (TypeError, ValueError):
        return ValidationResult(empty, ["Invalid daily date index"], [], 0, 0, len(frame))
    bad_dates = data.index.isna()
    duplicate = data.index.duplicated(keep=False) & ~bad_dates
    finite = np.isfinite(data.to_numpy(dtype=float)).all(axis=1)
    # A small tolerance covers rounding in Yahoo's adjusted prices.
    bad_prices = finite & (
        (data[["Open", "High", "Low", "Close"]] <= 0).any(axis=1) | (data.Volume < 0)
        | (data.High + 1e-12 < data[["Open", "Close", "Low"]].max(axis=1))
        | (data.Low - 1e-12 > data[["Open", "Close"]].min(axis=1))
    )
    invalid = bad_dates | duplicate | ~finite | bad_prices
    errors = []
    if bad_dates.any():
        errors.append(f"{int(bad_dates.sum())} invalid market dates")
    if duplicate.any():
        errors.append(f"Duplicate market dates in {int(duplicate.sum())} rows")
    if not finite.all():
        errors.append(f"{int((~finite).sum())} rows with missing or non-finite OHLCV")
    if bad_prices.any():
        errors.append(f"{int(bad_prices.sum())} rows with invalid price ranges or volume")
    return ValidationResult(data.loc[~invalid].sort_index(), errors, [],
                            int(duplicate.sum()), int((~finite).sum()), int(invalid.sum()))


def tushare_symbol(symbol, *, is_index=False):
    symbol = symbol.strip().upper()
    if symbol.endswith(".SS"):
        symbol = symbol[:-2] + "SH"
    suffixes = "SH|SZ|BJ|CSI" if is_index else "SH|SZ|BJ"
    if not re.fullmatch(rf"[0-9]{{6}}\.({suffixes})", symbol):
        raise ValueError(f"Unsupported Tushare code: {symbol}")
    return symbol


def _tushare_token():
    token = os.getenv("TUSHARE_TOKEN", "").strip()
    key_path = Path(__file__).resolve().parents[2] / "data" / "tushare.key"
    if not token and key_path.is_file():
        token = key_path.read_text(encoding="utf-8-sig").strip()
    if not token:
        raise ValueError("Add your token to data/tushare.key or set TUSHARE_TOKEN")
    return token


def tushare_pro():
    token = _tushare_token()
    try:
        import tushare as ts
    except ImportError:
        raise RuntimeError("Install the project's locked dependencies to use Tushare.") from None
    pro = ts.pro_api(token=token, timeout=25)
    # The pinned SDK appends the API name and sends the token as an Authorization
    # header. Set its per-client base URL because 1.4.30 defaults to plain HTTP.
    pro._DataApi__http_url = TUSHARE_SDK_URL
    return pro


def tushare_frame(method, endpoint, **params):
    target = params.get("ts_code") or params["trade_date"]
    try:
        frame = method(fields=TUSHARE_FIELDS, **params)
    except Exception as error:
        # The SDK raises upstream message strings. Report known failures without
        # copying an arbitrary message or a credential into Studio logs.
        message = str(error).lower()
        if "token" in message or "认证失败" in message:
            detail = "Tushare rejected the Pro token. Replace it in data/tushare.key or TUSHARE_TOKEN."
        elif any(word in message for word in ("权限", "积分", "频次", "permission", "rate limit")):
            detail = "Check your Tushare endpoint access and request limits."
        else:
            detail = f"SDK request failed ({type(error).__name__})."
        exception = ProviderUnavailable if (
            "token" in message or "认证失败" in message
            or any(word in message for word in ("频次", "rate limit"))
        ) else RuntimeError
        raise exception(f"Tushare {endpoint} for {target}: {detail}") from None
    if not isinstance(frame, pd.DataFrame) or (
        not frame.empty and (not frame.columns.is_unique or not set(TUSHARE_FIELDS.split(",")).issubset(frame.columns))
    ):
        raise ValueError(f"Tushare {endpoint} for {target}: missing or invalid daily bar columns")
    return frame


def _daily_snapshots(pro, needs_by_date, checkpoint):
    """Read each shared trade date once and keep only the requested symbols."""
    records = {}
    for date, codes in sorted(needs_by_date.items()):
        offset = 0
        seen = set()
        trade_date = date.strftime("%Y%m%d")
        while True:
            if checkpoint:
                checkpoint()
            page = tushare_frame(pro.daily, "daily", trade_date=trade_date,
                                 limit=DAILY_PAGE_SIZE, offset=offset)
            if page.empty:
                break
            if not page["trade_date"].astype(str).eq(trade_date).all():
                raise ValueError(f"Tushare daily returned bars outside {trade_date}")
            symbols = page["ts_code"]
            if not symbols.astype("string").str.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", na=False).all():
                raise ValueError(f"Tushare daily returned invalid stock codes for {trade_date}")
            if symbols.duplicated().any() or seen.intersection(symbols):
                raise ValueError(f"Tushare daily returned duplicate symbols for {trade_date}")
            seen.update(symbols)
            for code, rows in page.loc[symbols.isin(codes)].groupby("ts_code", sort=False):
                records.setdefault(code, []).append(rows)
            if len(page) < DAILY_PAGE_SIZE:
                break
            offset += len(page)
    return {code: pd.concat(frames, ignore_index=True) for code, frames in records.items()}


class Stock:
    def __init__(
            self,
            index: str,
            name: str,
            data: pd.DataFrame | None = None,
            databasename: str = 'stocks.db',
            engine: Engine | None = None,
            loaded: bool = False,
            table_name: str | None = None,
            database_activation: bool = True,
            provider: str = "yfinance",
            is_index: bool = False,
    ):
        self.data = data
        self.causal_signals = data is not None and "RawOpen" in data
        self.cash_quotes = False
        self._column_cache: dict[str, pd.Series] = {}
        self._array_cache: dict[str, np.ndarray] = {}
        self._date_position_cache: dict[pd.Timestamp, int] | None = None
        # Consecutive strategy calls reuse the same engine date for a stock.
        # Keep that lookup so every strategy does not convert and hash it again.
        self._last_lookup_date: pd.Timestamp | None = None
        self._last_lookup_position = -1
        self.symbol = index
        self.tags = frozenset()
        self.downloads = []
        self.name = name  ## use as repr
        self.provider = provider
        self.is_index = is_index
        self.database_path = cache_path(databasename, provider)
        self.conn = sqlite3.connect(self.database_path, timeout=15) if database_activation else None
        self.cache_warning = None
        self.refresh_warnings = []
        self.checkpoint = None
        self.related_index = []
        self.indexname = []
        self.timespan = None
        self.Engine = engine
        self.start_date = None
        self.end_date = None
        self.strategy = []
        self.loaded = False
        self.attributes: dict[str, Any] = {}
        self.held_volume = 0
        self.price = 0
        self.table_name = table_name or name or index
        self.database_activation = database_activation

    ##add related index stock name to self.related_index
    def addrelated(self, related: list[Stock]) -> None:
        self.related_index.extend(related)

    def setattribute(self, name: str, value: Any) -> None:
        self.attributes[name] = value

    def getattribute(self, name: str) -> Any:
        return self.attributes[name]

    def checkattribute(self, name:str) -> bool:
        return name in self.attributes.keys()

    def deleteattribute(self, name:str) -> None:
        self.attributes.pop(name)

    def _normalize_boolean_columns(self):
        if self.data is None:
            return

        for column in ("goldencross", "deadcross"):
            if column in self.data.columns:
                self.data[column] = (
                    self.data[column]
                    .fillna(False)
                    .astype(bool)
                )
        self._clear_data_caches()

    def _column(self, name: str) -> pd.Series:
        """Cache a column Series for fast scalar reads without changing data."""
        series = self._column_cache.get(name)
        if series is None:
            series = self.data[name]
            self._column_cache[name] = series
        return series

    def _array(self, name: str) -> np.ndarray:
        """Cache a column's underlying values for fast numeric scalar reads."""
        values = self._array_cache.get(name)
        if values is None:
            values = self.data[name].to_numpy(copy=False)
            self._array_cache[name] = values
        return values

    def _clear_data_caches(self) -> None:
        self._column_cache.clear()
        self._array_cache.clear()
        self._date_position_cache = None
        self._last_lookup_date = None
        self._last_lookup_position = -1

    def use_causal_signals(self):
        """Use one stable signal scale for scalar, array and DataFrame consumers."""
        if "RawOpen" not in self.data:
            raw = self.data
            if self.database_activation:
                factors = corporate_actions.load_factors(self.database_path, self.symbol, raw.index)
            elif "AdjFactor" in raw:
                factors = raw["AdjFactor"]
            else:
                raise ValueError("Missing frozen adjustment factors")
            research = corporate_actions.causal_adjusted_prices(raw, factors)
            research["AdjFactor"] = factors
            for field in corporate_actions.PRICE_COLUMNS:
                research["Raw" + field] = raw[field]
            self.adddata(research)

    def signal_scale(self, date):
        if not self.causal_signals:
            return 1.0
        factors = self._array("AdjFactor")
        return float(factors[self.getiindex(pd.Timestamp(date))] / factors[0])

    def execution_price(self, field, position):
        return float(self._scalar("Raw" + field if self.causal_signals else field, position))

    def order_quote(self, price, date):
        if not self.causal_signals or self.cash_quotes:
            return price
        pos = self.getiindex(pd.Timestamp(date))
        # Preserve exact exchange prints at lot/cash boundaries.
        if price == self._scalar("Open", pos):
            return self.execution_price("Open", pos)
        return price / self.signal_scale(date)

    def latest_price(self, column: str, date: pd.Timestamp) -> float:
        """Return the latest valuation price in execution units."""
        if self.causal_signals and column in ("Open", "High", "Low", "Close"):
            column = "Raw" + column
        if (
            date is self._last_lookup_date
            or (
                isinstance(date, pd.Timestamp)
                and self._last_lookup_date is not None
                and date == self._last_lookup_date
            )
        ) and self._last_lookup_position >= 0:
            return float(self._array(column)[self._last_lookup_position])
        series = self._column(column)
        position = series.index.searchsorted(pd.Timestamp(date), side="right") - 1
        if position < 0:
            return float("nan")
        return float(series.iat[position])

    def column_values(self, column: str) -> np.ndarray:
        """Return cached read-only numeric values for an indicator column."""
        return self._array(column)
    # refresh timespan
    def anewtimespan(self, newtimespan: str | None) -> None:
        self.timespan = newtimespan

    ##commit current data to database
    def committodatabase(self) -> None:
        if self.causal_signals:
            raise ValueError("Cannot persist research prices to the raw cache")
        if self.conn is None or self.data is None or self.data.empty:
            return
        self.data.to_sql(self.table_name, self.conn, if_exists='replace', index=True, index_label="Date")
        self.conn.commit()

    def _record_download(self, frame):
        self.downloads.append({
            "symbol": self.symbol, "name": self.name, "provider": self.provider, "rows": len(frame),
            "first": str(frame.index.min().date()), "last": str(frame.index.max().date()),
            "fetched_at": pd.Timestamp.now(tz="UTC").isoformat(),
        })

    def _yahoo_history(self, *, allow_empty=False, **window):
        try:
            # Propagate provider errors instead of allowing the batch downloader
            # to log a failure, return an empty frame and continue with stale prices.
            # yfinance shares its active session across tickers in a process.
            # Keep concurrent forward requests on their own selected route.
            with _YAHOO_LOCK:
                _configure_yahoo_cache()
                frame = yf.Ticker(self.symbol, session=YAHOO_SESSION.get()).history(
                    auto_adjust=True, actions=False, timeout=12, raise_errors=True, **window
                )
        except YFRateLimitError:
            raise YahooRateLimited(
                f"Yahoo Finance rate-limited the refresh at {self.symbol}. "
                "Retry later for fresh prices. Validated bars already saved are still available."
            ) from None
        except YFPricesMissingError as error:
            if allow_empty and "Yahoo status_code" not in error.debug_info and (
                error.yahoo_reason is None or "no data" in error.yahoo_reason.lower()
            ):
                return pd.DataFrame()
            raise RuntimeError(f"Yahoo Finance returned no usable prices for {self.symbol}: {error}") from None
        except Exception as error:
            raise RuntimeError(
                f"Yahoo Finance request failed for {self.symbol} ({type(error).__name__}): {error}"
            ) from None
        if not isinstance(frame, pd.DataFrame):
            raise ValueError(f"Yahoo Finance {self.symbol}: invalid daily price response")
        return frame

    def validate_bars(self, frame, *, first=None, last=None, allow_partial_yahoo=False):
        """Return verified bars, with optional filtering of incomplete Yahoo rows."""
        if self.provider == "tushare":
            code = tushare_symbol(self.symbol, is_index=self.is_index)
            if not isinstance(frame, pd.DataFrame) or not set(TUSHARE_FIELDS.split(",")).issubset(frame.columns):
                raise ValueError(f"Tushare {code}: missing daily bar fields")
            if not frame.columns.is_unique or not frame["ts_code"].eq(code).all():
                raise ValueError(f"Tushare {code}: ambiguous columns or unexpected symbol")
            bars = frame.loc[:, TUSHARE_FIELDS.split(",")].rename(columns={
                "open": "Open", "high": "High", "low": "Low", "close": "Close", "vol": "Volume"
            })
            bars.index = pd.to_datetime(frame["trade_date"].astype(str), format="%Y%m%d", errors="coerce")
            bars["Volume"] = pd.to_numeric(bars["Volume"], errors="coerce") * 100
        else:
            bars = frame
        result = validate_ohlcv(bars)
        prices = result.frame
        dates = prices.index
        if not result.valid:
            can_filter = (
                allow_partial_yahoo and self.provider == "yfinance"
                and bars.columns.is_unique and set(OHLCV).issubset(bars.columns)
                and not pd.api.types.is_numeric_dtype(bars.index.dtype)
                and not result.duplicate_dates
                and (not prices.empty or bars.loc[:, list(OHLCV[:4])].isna().all(axis=None))
            )
            if can_filter:
                dates = _daily_dates(bars.index)
                can_filter = not dates.hasnans
            if not can_filter:
                raise ValueError(f"{self.provider} {self.symbol}: " + "; ".join(result.errors))
        if (first is not None and dates.min() < first) or (last is not None and dates.max() > last):
            raise ValueError(f"{self.provider} {self.symbol} returned bars outside the requested dates")
        if not result.valid:
            skipped = dates.difference(prices.index)
            examples = ", ".join(date.strftime("%Y-%m-%d") for date in skipped[:5])
            more = " and others" if len(skipped) > 5 else ""
            warning = (
                f"Yahoo Finance {self.symbol}: skipped {len(skipped)} unusable daily bar(s) "
                f"for {examples}{more}. Kept {len(prices)} valid bar(s)."
            )
            self.refresh_warnings.append(warning)
            print(f"[Market data] {warning}", flush=True)
        return prices

    @property
    def _uses_china_sessions(self):
        return self.provider == "tushare" or self.symbol.upper().endswith((".SS", ".SZ", ".BJ", ".SH"))

    def _last_completed_date(self):
        if self._uses_china_sessions:
            now = pd.Timestamp.now(tz="Asia/Shanghai")
            today = now.tz_localize(None).normalize()
            close_hour = 18 if self.provider == "tushare" and self.is_index else 16
            return today if now.hour >= close_hour else today - DAY
        return pd.Timestamp.today().normalize()

    def _fetch_range(self, first, last, *, pro=None, allow_empty=False):
        if self.checkpoint:
            self.checkpoint()
        if self.provider == "tushare":
            return self.download_tushare(first, last, pro=pro)
        frame = self._yahoo_history(start=first, end=last + DAY, allow_empty=allow_empty)
        if not frame.empty:
            return self.validate_bars(frame, first=first, last=last, allow_partial_yahoo=True)
        return frame

    def download(self, timespan: str) -> None:
        if self.provider == "tushare":
            last = self._last_completed_date()
            self.download_range(Helper.period_start(timespan, end_date=last), last)
            return
        frame = self._yahoo_history(period=timespan)
        if not frame.empty:
            frame = self.validate_bars(frame, allow_partial_yahoo=True)
        if frame.empty:
            raise RuntimeError(f"Yahoo Finance returned no prices for {self.symbol} ({timespan})")
        self.adddata(frame)
        self._record_download(frame)

    def download_range(self, start_date, end_date):
        first, last = pd.Timestamp(start_date).normalize(), pd.Timestamp(end_date).normalize()
        if pd.isna(first) or pd.isna(last) or first > last:
            raise ValueError("Provide a valid daily price range")
        prices = self._fetch_range(first, last)
        if prices.empty:
            raise RuntimeError(f"{self.provider} returned no prices for {self.symbol} from {first.date()} to {last.date()}")
        self.adddata(prices)
        self._record_download(prices)

    def fetch_full_history(self, *, pro=None):
        """Read all available daily bars without consulting or writing the cache."""
        last = self._last_completed_date()
        if self.provider == "tushare":
            # A-share history, paged by download_tushare to stay within the API row limit.
            prices = self.download_tushare("1990-01-01", last, pro=pro)
        else:
            raw = self._yahoo_history(period="max", end=last + DAY)
            prices = self.validate_bars(raw, last=last, allow_partial_yahoo=True) if not raw.empty else raw
        if prices.empty:
            raise ValueError(f"{self.provider} returned no usable history for {self.symbol}")
        return prices

    def download_tushare(self, start_date, end_date, *, pro=None):
        """Fetch the configured Tushare stock or index with the official SDK."""
        if self.provider != "tushare":
            raise ValueError("Construct this stock with provider='tushare' to download Tushare data")
        first, last = pd.Timestamp(start_date).normalize(), pd.Timestamp(end_date).normalize()
        if pd.isna(first) or pd.isna(last) or first > last:
            raise ValueError("Provide a valid Tushare date range")
        code = tushare_symbol(self.symbol, is_index=self.is_index)
        if pro is None:
            pro = tushare_pro()
        method, endpoint = (pro.index_daily, "index_daily") if self.is_index else (pro.daily, "daily")
        frames = []
        while first <= last:
            if self.checkpoint:
                self.checkpoint()
            through = min(last, first + pd.DateOffset(years=4))
            frame = tushare_frame(method, endpoint, ts_code=code, start_date=first.strftime("%Y%m%d"),
                                  end_date=through.strftime("%Y%m%d"))
            if not frame.empty:
                frames.append(self.validate_bars(frame, first=first, last=through))
            first = through + DAY
        return pd.concat(frames, verify_integrity=True).sort_index() if frames else pd.DataFrame()

    def _missing_ranges(self, start_date, end_date):
        last_completed = self._last_completed_date()
        last = min(pd.Timestamp(end_date).normalize(), last_completed) if end_date is not None else last_completed
        first = pd.Timestamp(start_date).normalize() if start_date is not None else None
        if pd.isna(last) or (first is not None and pd.isna(first)):
            raise ValueError("Provide valid daily price dates")
        cached = self.data is not None and not self.data.empty
        if cached:
            ranges = [(self.data.index.max() + DAY, last)]
            if first is not None:
                ranges.insert(0, (first, min(last, self.data.index.min() - DAY)))
        elif first is not None:
            ranges = [(first, last)]
        else:
            raise ValueError("Provide a start date to populate a new price cache")
        return [(start, end) for start, end in ranges if start <= end and (
            not self._uses_china_sessions or np.busday_count(start.date(), (end + DAY).date())
        )]

    def getiindex(self, date: pd.Timestamp) -> int:
        if self.data is None:
            raise RuntimeError(f'Stock {self.symbol} not available')
        timestamp = date if isinstance(date, pd.Timestamp) else pd.Timestamp(date)
        if (
            timestamp is self._last_lookup_date
            or (
                self._last_lookup_date is not None
                and timestamp == self._last_lookup_date
            )
        ):
            if self._last_lookup_position < 0:
                raise KeyError(timestamp)
            return self._last_lookup_position
        if self.data.empty:
            raise RuntimeError(f'Stock {self.symbol} not available')
        positions = self._date_positions()
        if positions is not None:
            position = positions.get(timestamp, -1)
            self._last_lookup_date = timestamp
            self._last_lookup_position = position
            if position < 0:
                raise KeyError(timestamp)
            return int(position)
        location = self.data.index.get_loc(timestamp)
        if not isinstance(location, Integral):
            raise ValueError(f"Date {date} does not identify a unique row for {self.symbol}")
        position = int(location)
        self._last_lookup_date = timestamp
        self._last_lookup_position = position
        return position

    def _date_positions(self):
        """Cache unique trading-date row positions; fall back if non-unique."""
        if self.data is None or self.data.empty:
            return None
        if self._date_position_cache is None:
            if self.data.index.is_unique:
                self._date_position_cache = {
                    timestamp: position
                    for position, timestamp in enumerate(self.data.index)
                }
            else:
                return None
        return self._date_position_cache

    def hasdate(self, date: pd.Timestamp) -> bool:
        """Fast membership check equivalent to ``date in self.data.index``."""
        if self.data is None:
            return False
        timestamp = date if isinstance(date, pd.Timestamp) else pd.Timestamp(date)
        if (
            timestamp is self._last_lookup_date
            or (
                self._last_lookup_date is not None
                and timestamp == self._last_lookup_date
            )
        ):
            return self._last_lookup_position >= 0
        if self.data.empty:
            return False
        positions = self._date_positions()
        if positions is not None:
            position = positions.get(timestamp, -1)
            self._last_lookup_date = timestamp
            self._last_lookup_position = position
            return position >= 0
        return timestamp in self.data.index


    @property
    def _quoted_table(self):
        return '"' + self.table_name.replace('"', '""') + '"'

    def _read_price_cache(self, connection=None):
        connection = self.conn if connection is None else connection
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (self.table_name,)
        ).fetchone()
        if exists is None:
            return None
        return pd.read_sql_query(f"SELECT * FROM {self._quoted_table}", connection, index_col="Date")

    def loadfromdatabase(self, database_activation=None):
        enabled = self.database_activation if database_activation is None else database_activation
        if not enabled or self.conn is None:
            return False
        raw = self._read_price_cache()
        if raw is None or raw.empty:
            return False
        report = validate_ohlcv(raw)
        self.cache_warning = "; ".join(report.errors) or None
        if self.cache_warning:
            print(f"[{self.provider}] {self.symbol} cache: {self.cache_warning}", flush=True)
        self.adddata(report.frame)
        self.loaded = not self.data.empty
        return self.loaded

    def _insert_bars(self, connection, frame):
        connection.execute(
            f'CREATE TABLE IF NOT EXISTS {self._quoted_table} ("Date" TEXT PRIMARY KEY, '
            '"Open" REAL, "High" REAL, "Low" REAL, "Close" REAL, "Volume" REAL)'
        )
        rows = ((date.isoformat(sep=" "), *map(float, row))
                for date, row in zip(frame.index, frame[list(OHLCV)].to_numpy(), strict=True))
        connection.executemany(
            f'INSERT INTO {self._quoted_table} ("Date","Open","High","Low","Close","Volume") '
            'VALUES (?,?,?,?,?,?)', rows
        )

    def replace_history(self, connection, prices):
        """Write verified dates inside the caller's transaction, retaining any missing dates."""
        if not connection.in_transaction:
            raise RuntimeError("Historical replacement requires an active transaction")
        report = validate_ohlcv(prices)
        if not report.valid or report.frame.empty:
            raise ValueError(f"Invalid historical prices for {self.symbol}")
        prices = report.frame
        raw = self._read_price_cache(connection)
        retained = 0
        if raw is not None and not raw.empty:
            covered = _daily_dates(raw.index).isin(prices.index)
            retained = int((~covered).sum())
            if not retained:
                connection.execute(f"DELETE FROM {self._quoted_table}")
            else:
                # Legacy tables can use plain dates or timestamps without a unique index.
                dates = raw.index[covered].tolist()
                for offset in range(0, len(dates), 500):
                    batch = dates[offset:offset + 500]
                    placeholders = ",".join("?" for _ in batch)
                    connection.execute(
                        f'DELETE FROM {self._quoted_table} WHERE "Date" IN ({placeholders})', batch
                    )
        self._insert_bars(connection, prices)
        return retained

    def _save_downloads(self, downloaded, pro=None):
        """Merge new sessions under a write lock and preserve existing cache rows."""
        new = pd.concat(downloaded, verify_integrity=True).sort_index()
        current = self.data
        if self.conn is not None:
            staged = None
            if self.provider == "tushare" and not self.is_index:
                dates = new.index
                if current is not None and not current.empty:
                    try:
                        corporate_actions.load_factors(self.database_path, self.symbol, current.index)
                    except corporate_actions.CoverageError:
                        dates = current.index.union(dates)
                staged = corporate_actions.stage_metadata(self, pro or tushare_pro(), dates)
            with corporate_actions.price_transaction(self.conn, self.database_path, staged is not None):
                raw = self._read_price_cache()
                if raw is None:
                    current = None
                else:
                    current = validate_ohlcv(raw).frame
                    # Keep valid sessions committed by other workers. Only replace
                    # an unusable cached row when we have a verified bar for its date.
                    new = new.loc[~new.index.isin(current.index)]
                    replacements = raw.index[_daily_dates(raw.index).isin(new.index)]
                    if len(replacements):
                        self.conn.executemany(
                            f'DELETE FROM {self._quoted_table} WHERE "Date" = ?',
                            ((date,) for date in replacements),
                        )
                if not new.empty:
                    self._insert_bars(self.conn, new)
                if staged:
                    corporate_actions.publish_metadata(self.conn, self, staged)
        if current is None or current.empty:
            self.adddata(new)
        else:
            self.adddata(pd.concat([current, new], verify_integrity=True).sort_index())
        if not new.empty:
            self._record_download(new)
        return not new.empty

    def update(self, start_date, end_date=None, *, pro=None, snapshot=None):
        """Refresh missing sessions through the stock's configured provider."""
        if self.data is None:
            self.loadfromdatabase()
        if self.causal_signals:
            raise ValueError('Refresh raw bars before calculating signals')
        ranges = self._missing_ranges(start_date, end_date)
        if not ranges:
            return False
        if snapshot is not None:
            if snapshot.empty:
                return False
            bars = self.validate_bars(snapshot)
            allowed = pd.DatetimeIndex([date for first, last in ranges for date in pd.bdate_range(first, last)])
            if not bars.index.isin(allowed).all():
                raise ValueError(f"Tushare {self.symbol} returned bars outside the missing dates")
            downloaded = [bars]
        else:
            if self.provider == "tushare" and pro is None:
                pro = tushare_pro()
            has_cache = self.data is not None and not self.data.empty
            downloaded = [
                frame for first, last in ranges
                if not (frame := self._fetch_range(first, last, pro=pro, allow_empty=has_cache)).empty
            ]
        return self._save_downloads(downloaded, pro) if downloaded else False

    def adddata(self, data: pd.DataFrame) -> None:
        self.data = data
        self.causal_signals = data is not None and "RawOpen" in data
        self._clear_data_caches()

    def _history_window(self, timespan, start_date, end_date, warmup_days):
        end = pd.Timestamp(end_date).normalize() if end_date is not None else pd.Timestamp.today().normalize()
        if start_date is not None:
            start = pd.Timestamp(start_date).normalize()
        elif timespan:
            start = Helper.period_start(timespan, end_date=end)
        else:
            start = None
        if pd.isna(end) or (start is not None and (pd.isna(start) or start > end)):
            raise ValueError("Provide a valid backtest date range")
        first = start
        if start is not None and (start_date is not None or self.provider == "tushare"):
            first = start - pd.Timedelta(days=warmup_days)
        return start, first, end

    def initialize(self, timespan=None, start_date=None, end_date=None, refresh=True,
                   warmup_days=300, *, pro=None, snapshot=None):
        if self.checkpoint:
            self.checkpoint()
        self.timespan = timespan
        start, first, self.end_date = self._history_window(timespan, start_date, end_date, warmup_days)
        self.start_date = first
        if self.data is None or self.data.empty:
            if self.database_activation:
                self.loadfromdatabase()
            elif self.Engine is not None:
                self.adddata(self.loadfromdatabuffer())
        updated = refresh and self.update(first, self.end_date, pro=pro, snapshot=snapshot)
        if self.data is None or self.data.empty:
            raise ValueError(f"No usable {self.provider} bars for {self.symbol}. Enable Refresh market data and check the dates.")
        if self.database_activation and start is not None and self.data.loc[start:self.end_date].empty:
            raise ValueError(f"No {self.provider} bars for {self.symbol} in the requested window. Check the dates or refresh the cache.")
        if updated:
            self.committodatabuffer()

    @staticmethod
    def initialize_group(stocks, *, timespan=None, start_date=None, end_date=None, refresh=False):
        """Prepare a universe and share short Tushare refreshes by trading date."""
        needs_by_date = {}
        codes_by_stock = {}
        stock_requests = 0
        needs_sdk = False
        checkpoint = next((stock.checkpoint for stock in stocks if stock.checkpoint), None)
        if refresh:
            for stock in stocks:
                if stock.provider != "tushare":
                    continue
                if checkpoint:
                    checkpoint()
                if stock.data is None:
                    stock.loadfromdatabase()
                _, first, end = stock._history_window(timespan, start_date, end_date, 300)
                ranges = stock._missing_ranges(first, end)
                if not ranges:
                    continue
                needs_sdk = True
                if stock.is_index:
                    continue
                code = tushare_symbol(stock.symbol)
                codes_by_stock[stock] = code
                stock_requests += len(ranges)
                for first, last in ranges:
                    for date in pd.bdate_range(first, last):
                        needs_by_date.setdefault(date, set()).add(code)
        shared = (len(needs_by_date) <= stock_requests
                  and any(len(codes) > 1 for codes in needs_by_date.values()))
        pro = tushare_pro() if needs_sdk else None
        snapshots = _daily_snapshots(pro, needs_by_date, checkpoint) if shared else {}
        yahoo_retry_available = True
        for stock in stocks:
            snapshot = snapshots.get(codes_by_stock[stock], pd.DataFrame()) if shared and stock in codes_by_stock else None
            try:
                stock.initialize(timespan=timespan, start_date=start_date, end_date=end_date,
                                 refresh=refresh, pro=pro, snapshot=snapshot)
            except YahooRateLimited:
                if not yahoo_retry_available:
                    raise
                yahoo_retry_available = False
                print(f"[Market data] Yahoo rate-limited {stock.symbol}. Waiting "
                      f"{YAHOO_RETRY_SECONDS} seconds before one retry.", flush=True)
                _wait_for_yahoo_retry(checkpoint)
                if stock.database_activation:
                    stock.loadfromdatabase()
                stock.initialize(timespan=timespan, start_date=start_date, end_date=end_date,
                                 refresh=refresh, pro=pro, snapshot=snapshot)

    def committodatabuffer(self) -> None:
        if self.Engine is not None and self.data is not None:
            self.Engine.databuffer[self] = self.data.copy()

    def loadfromdatabuffer(self) -> pd.DataFrame:
        if self.Engine is None:
            raise ValueError(f"No available data for {self.symbol}")
        data = self.Engine.databuffer.get(self)
        if data is None:
            raise ValueError(f"No buffered data for {self.symbol}")
        return data

    ## add index data to self.data
    def addindex(self, name: str, indexdata: pd.Series) -> None:
        if self.data is None:
            return
        if name in self.data.columns:
            self.data[name] = indexdata.combine_first(self.data[name])
        else:
            self.data = pd.concat([self.data, indexdata], axis=1)
            self.indexname.append(name)
        self._clear_data_caches()

    def addstrategy(self, strategy) -> None:
        self.strategy.append(strategy)

    def addvolume(self, amount: int) -> None:
        new_volume = self.held_volume + int(amount)
        if new_volume < 0:
            raise ValueError("stock position cannot become negative")
        self.held_volume = new_volume

    def _get_row(self, date: int) -> pd.Series:
        if self.data is None or self.data.empty:
            raise RuntimeError(f"No data loaded for {self.symbol}")
        if not isinstance(date, Integral):
            raise TypeError("Date must be an integer row index")
        date = int(date)
        if date < 0:
            raise IndexError("Negative row indexes are not allowed")
        if date >= len(self.data):
            raise IndexError("Row index is outside the available data")
        return self.data.iloc[date]

    def _scalar(self, column: str, date: int):
        """Fast scalar lookup through a cached column Series."""
        values = self._array_cache.get(column)
        if values is not None and type(date) is int and 0 <= date < len(values):
            return values[date]
        data = self.data
        if data is None or len(data) == 0:
            raise RuntimeError(f"No data loaded for {self.symbol}")
        if not isinstance(date, Integral):
            raise TypeError("Date must be an integer row index")
        date = int(date)
        if date < 0 or date >= len(data):
            raise IndexError("Row index is outside the available data")
        return self._array(column)[date]

    ##==========================================get data section
    def closeprice(self, date: int) -> float:
        return float(self._scalar("Close", date))

    def openprice(self, date: int) -> float:
        if self.cash_quotes:
            return self.execution_price("Open", date)
        return float(self._scalar("Open", date))

    def highprice(self, date: int) -> float:
        return float(self._scalar("High", date))

    def lowprice(self, date: int) -> float:
        return float(self._scalar("Low", date))

    def volume(self, date: int) -> int:
        return int(self._scalar("Volume", date))

    def dif(self, date):
        return self._scalar("DIF", date)

    def dea(self, date):
        return self._scalar("DEA", date)

    def macd_value(self, date):
        return self._scalar("MACD", date)

    def goldencross(self, date) -> bool:
        return bool(self._scalar("goldencross", date))

    def deadcross(self, date) -> bool:
        return bool(self._scalar("deadcross", date))

    def ma(self, date, parameter):
        return self._scalar(f"MA{parameter}", date)

    def vma(self, date, parameter):
        return self._scalar(f"VMA{parameter}", date)

    def rsi(self, date, parameter=14):
        return self._scalar(f"RSI{parameter}", date)

    def indicator(self, date, column):
        return self._scalar(column, date)

    def ema(self, date, parameter=20):
        return self.indicator(date, f"EMA{parameter}")

    def wma(self, date, parameter=20):
        return self.indicator(date, f"WMA{parameter}")

    def bollinger_middle(self, date, parameter=20):
        return self.indicator(date, f"BBM{parameter}")

    def bollinger_upper(self, date, parameter=20):
        return self.indicator(date, f"BBU{parameter}")

    def bollinger_lower(self, date, parameter=20):
        return self.indicator(date, f"BBL{parameter}")

    def bollinger_percent_b(self, date, parameter=20):
        return self.indicator(date, f"BBPB{parameter}")

    def bollinger_bandwidth(self, date, parameter=20):
        return self.indicator(date, f"BBW{parameter}")

    def atr(self, date, parameter=14):
        return self.indicator(date, f"ATR{parameter}")

    def natr(self, date, parameter=14):
        return self.indicator(date, f"NATR{parameter}")

    def donchian_upper(self, date, parameter=20):
        return self.indicator(date, f"DCU{parameter}")

    def donchian_middle(self, date, parameter=20):
        return self.indicator(date, f"DCM{parameter}")

    def donchian_lower(self, date, parameter=20):
        return self.indicator(date, f"DCL{parameter}")

    def keltner_upper(self, date, parameter=20):
        return self.indicator(date, f"KCU{parameter}")

    def keltner_middle(self, date, parameter=20):
        return self.indicator(date, f"KCM{parameter}")

    def keltner_lower(self, date, parameter=20):
        return self.indicator(date, f"KCL{parameter}")

    def stochastic_k(self, date, parameter=9):
        return self.indicator(date, f"STOCHK{parameter}")

    def stochastic_d(self, date, parameter=9):
        return self.indicator(date, f"STOCHD{parameter}")

    def stochastic_j(self, date, parameter=9):
        return self.indicator(date, f"STOCHJ{parameter}")

    def stochastic_rsi_k(self, date, parameter=14):
        return self.indicator(date, f"STOCHRSIK{parameter}")

    def stochastic_rsi_d(self, date, parameter=14):
        return self.indicator(date, f"STOCHRSID{parameter}")

    def williams_r(self, date, parameter=14):
        return self.indicator(date, f"WILLR{parameter}")

    def cci(self, date, parameter=20):
        return self.indicator(date, f"CCI{parameter}")

    def roc(self, date, parameter=12):
        return self.indicator(date, f"ROC{parameter}")

    def momentum(self, date, parameter=10):
        return self.indicator(date, f"MOM{parameter}")

    def adx(self, date, parameter=14):
        return self.indicator(date, f"ADX{parameter}")

    def plus_di(self, date, parameter=14):
        return self.indicator(date, f"PLUS_DI{parameter}")

    def minus_di(self, date, parameter=14):
        return self.indicator(date, f"MINUS_DI{parameter}")

    def aroon_up(self, date, parameter=25):
        return self.indicator(date, f"AROONU{parameter}")

    def aroon_down(self, date, parameter=25):
        return self.indicator(date, f"AROOND{parameter}")

    def aroon_oscillator(self, date, parameter=25):
        return self.indicator(date, f"AROONOSC{parameter}")

    def obv(self, date):
        return self.indicator(date, "OBV")

    def ad_line(self, date):
        return self.indicator(date, "AD")

    def adosc(self, date):
        return self.indicator(date, "ADOSC")

    def mfi(self, date, parameter=14):
        return self.indicator(date, f"MFI{parameter}")

    def cmf(self, date, parameter=20):
        return self.indicator(date, f"CMF{parameter}")

    def vwap(self, date):
        return self.indicator(date, "VWAP")

    def trix(self, date, parameter=15):
        return self.indicator(date, f"TRIX{parameter}")

    def trix_signal(self, date, parameter=15):
        return self.indicator(date, f"TRIXSIGNAL{parameter}")

    def tsi(self, date, parameter=25):
        return self.indicator(date, f"TSI{parameter}")

    def tsi_signal(self, date, parameter=25):
        return self.indicator(date, f"TSISIGNAL{parameter}")

    def awesome_oscillator(self, date, fast=5, slow=34):
        return self.indicator(date, f"AO{fast}_{slow}")

    def ultimate_oscillator(self, date):
        return self.indicator(date, "ULTOSC")

    def vortex_plus(self, date, parameter=14):
        return self.indicator(date, f"VORTEXP{parameter}")

    def vortex_minus(self, date, parameter=14):
        return self.indicator(date, f"VORTEXM{parameter}")

    def bop(self, date):
        return self.indicator(date, "BOP")

    def linear_regression(self, date, parameter=14):
        return self.indicator(date, f"LINEARREG{parameter}")

    def linear_regression_slope(self, date, parameter=14):
        return self.indicator(date, f"LINEARREGSLOPE{parameter}")

    def time_series_forecast(self, date, parameter=14):
        return self.indicator(date, f"TSF{parameter}")

    def window_return(self, date: int, window_length: int) -> float:
        """Close-to-close decimal return over the preceding trading bars."""
        if isinstance(window_length, bool) or not isinstance(window_length, Integral):
            raise TypeError("Window length must be an integer")
        if window_length <= 0:
            raise ValueError("Window length must be positive")
        current = self.closeprice(date)
        previous = self.closeprice(int(date) - int(window_length))
        return current / previous - 1.0

    def daily_pct_change(self, date):
        return self._scalar("Daily_pct_change", date)

    def weekly_pct_change(self, date):
        return self._scalar("Weekly_pct_change", date)

    def monthly_pct_change(self, date):
        return self._scalar("Monthly_pct_change", date)

    def getheldvolume(self) -> int:
        return self.held_volume

    def getboughtprice(self) -> float:
        if self.Engine is None:
            raise RuntimeError(f"No engine attached to {self.symbol}")
        portfolio = self.Engine.portfolio
        cost = float(portfolio.getboughtprice(self))
        return cost * self.signal_scale(portfolio.session_date) if self.causal_signals else cost

    def getboughtdate(self) -> pd.Timestamp:
        if self.Engine is None:
            raise RuntimeError(f"No engine attached to {self.symbol}")
        return pd.Timestamp(self.Engine.portfolio.getboughtdate(self))

    def getprofitpct(self, date:int) -> float:
        if self.Engine is None:
            raise RuntimeError(f"No engine attached to {self.symbol}")
        closeprice = self.closeprice(date)
        boughtprice = self.getboughtprice()
        if boughtprice <=0:
            return 0
        return round((closeprice - boughtprice) / boughtprice,4)
