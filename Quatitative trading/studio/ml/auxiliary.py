"""Local SQLite cache of public Eastmoney PIT auxiliary data for Studio ML.

The cache is deliberately separate from the market cache: ``data/stocks.db`` is
only ever opened read-only (for the trading calendar), while this module writes
to ``$STUDIO_ML_AUX_DB`` or ``<project_root>/data/ml_aux.db``.

Datasets
--------
* ``daily_aux`` -- daily valuation history (Eastmoney
  ``RPT_VALUEANALYSIS_DET``) merged with daily amount and turnover rate from
  Eastmoney's kline endpoint on ``(symbol, date)``.  Fields are merged with
  ``COALESCE(new, existing)`` so a failed/partial source never erases values
  already stored, and ``source`` is a comma-joined, de-duplicated provenance
  list (``eastmoney_valuation,eastmoney_kline``).
* ``fundamental_observations`` -- immutable dated observations, usable
  only on a session after both verified publication and first observation.
  The legacy mutable ``fundamentals`` table cannot establish historical vintage.
* ``sync_state`` -- last sync outcome per ``(symbol, dataset)``.
* ``meta`` -- small key/value store (currently ``schema_version``).

Public API: :data:`AUX_TABLES`, :func:`aux_db_path`, :func:`ensure_schema`,
:class:`SyncCancelled`, :func:`sync_symbols`, :func:`sync_status`,
:func:`load_daily`, :func:`load_fundamentals`.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any

import pandas as pd
import requests

ProgressCallback = Callable[[str, int, int], None]
CancelCallback = Callable[[], bool]

AUX_TABLES = ("daily_aux", "fundamentals")
DAILY_VALUE_COLUMNS = (
    "amount",
    "turnover_rate",
    "pe_ttm",
    "pb_mrq",
    "ps_ttm",
    "total_mv",
    "float_mv",
    "free_shares",
    "board",
)
DAILY_NUMERIC_COLUMNS = (
    "amount",
    "turnover_rate",
    "pe_ttm",
    "pb_mrq",
    "ps_ttm",
    "total_mv",
    "float_mv",
    "free_shares",
)
FUNDAMENTAL_COLUMNS = (
    "symbol",
    "report_date",
    "notice_date",
    "update_date",
    "available_date",
    "report_type",
    "revenue",
    "net_profit",
    "revenue_yoy",
    "profit_yoy",
    "roe",
    "gross_margin",
    "net_margin",
    "debt_ratio",
    "ocf_per_share",
    "eps",
    "bps",
    "total_shares",
    "source",
    "fetched_at",
)
FUNDAMENTAL_NUMERIC_COLUMNS = (
    "revenue",
    "net_profit",
    "revenue_yoy",
    "profit_yoy",
    "roe",
    "gross_margin",
    "net_margin",
    "debt_ratio",
    "ocf_per_share",
    "eps",
    "bps",
    "total_shares",
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STOCKS_DB_PATH = PROJECT_ROOT / "data" / "stocks.db"

_DATACENTER_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
_VALUATION_REPORT = "RPT_VALUEANALYSIS_DET"
_FUNDAMENTAL_REPORT = "RPT_F10_FINANCE_MAINFINADATA"
_VALUATION_PAGE_SIZE = 500
_FUNDAMENTAL_PAGE_SIZE = 500
# Eastmoney currently rejects RPT_F10_FINANCE_MAINFINADATA pageSize > 50 with
# code 9701 ("服务器繁忙"); the client falls back to 50 (discovered live) and
# remembers the working size for the rest of the process.
_FUNDAMENTAL_PAGE_SIZE_FALLBACK = 50
_PAGE_SIZE_HINTS: dict[str, int] = {}

_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://data.eastmoney.com/",
}
_TIMEOUT = 15
_MAX_RETRIES = 2
_RETRY_BACKOFF = (0.5, 1.0)
_THROTTLE_SECONDS = 0.08
_SQL_CHUNK = 400
_DB_TIMEOUT_SECONDS = 30.0
_BUSY_TIMEOUT_MS = 30000

_SOURCE_VALUATION = "eastmoney_valuation"
_SOURCE_KLINE = "eastmoney_kline"
_SOURCE_FUNDAMENTALS = "eastmoney_fundamentals"

_SYMBOL_RE = re.compile(r"^(\d{6})\.(SH|SZ|BJ)$")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_COMPACT_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS daily_aux (
    symbol TEXT NOT NULL,
    "date" TEXT NOT NULL,
    amount REAL,
    turnover_rate REAL,
    pe_ttm REAL,
    pb_mrq REAL,
    ps_ttm REAL,
    total_mv REAL,
    float_mv REAL,
    free_shares REAL,
    board TEXT,
    source TEXT,
    fetched_at TEXT,
    PRIMARY KEY (symbol, "date")
);

CREATE TABLE IF NOT EXISTS fundamentals (
    symbol TEXT NOT NULL,
    report_date TEXT NOT NULL,
    notice_date TEXT NOT NULL DEFAULT '',
    update_date TEXT NOT NULL DEFAULT '',
    available_date TEXT NOT NULL,
    report_type TEXT,
    revenue REAL,
    net_profit REAL,
    revenue_yoy REAL,
    profit_yoy REAL,
    roe REAL,
    gross_margin REAL,
    net_margin REAL,
    debt_ratio REAL,
    ocf_per_share REAL,
    eps REAL,
    bps REAL,
    total_shares REAL,
    source TEXT,
    fetched_at TEXT,
    PRIMARY KEY (symbol, report_date, notice_date, update_date)
);

CREATE TABLE IF NOT EXISTS sync_state (
    symbol TEXT NOT NULL,
    dataset TEXT NOT NULL,
    status TEXT NOT NULL,
    "rows" INTEGER NOT NULL DEFAULT 0,
    latest_date TEXT,
    error TEXT,
    fetched_at TEXT,
    PRIMARY KEY (symbol, dataset)
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE INDEX IF NOT EXISTS idx_daily_aux_date ON daily_aux("date");
CREATE INDEX IF NOT EXISTS idx_fundamentals_symbol_available ON fundamentals(symbol, available_date);
CREATE INDEX IF NOT EXISTS idx_fundamentals_available ON fundamentals(available_date);
CREATE INDEX IF NOT EXISTS idx_sync_state_dataset ON sync_state(dataset, status);
"""

_DAILY_UPSERT_SQL = """
INSERT INTO daily_aux (
    symbol, "date", amount, turnover_rate, pe_ttm, pb_mrq, ps_ttm,
    total_mv, float_mv, free_shares, board, source, fetched_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(symbol, "date") DO UPDATE SET
    amount = COALESCE(excluded.amount, daily_aux.amount),
    turnover_rate = COALESCE(excluded.turnover_rate, daily_aux.turnover_rate),
    pe_ttm = COALESCE(excluded.pe_ttm, daily_aux.pe_ttm),
    pb_mrq = COALESCE(excluded.pb_mrq, daily_aux.pb_mrq),
    ps_ttm = COALESCE(excluded.ps_ttm, daily_aux.ps_ttm),
    total_mv = COALESCE(excluded.total_mv, daily_aux.total_mv),
    float_mv = COALESCE(excluded.float_mv, daily_aux.float_mv),
    free_shares = COALESCE(excluded.free_shares, daily_aux.free_shares),
    board = COALESCE(excluded.board, daily_aux.board),
    source = CASE
        WHEN daily_aux.source IS NULL OR daily_aux.source = '' THEN excluded.source
        WHEN excluded.source IS NULL OR excluded.source = '' THEN daily_aux.source
        WHEN instr(',' || daily_aux.source || ',', ',' || excluded.source || ',') > 0 THEN daily_aux.source
        ELSE daily_aux.source || ',' || excluded.source
    END,
    fetched_at = excluded.fetched_at
"""

# The old fundamentals table is retained unchanged as unverified legacy evidence.
_OBSERVATION_TABLE = "fundamental_observations"
_OBSERVATION_SQL = """
CREATE TABLE IF NOT EXISTS fundamental_observations (
    content_hash TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    report_date TEXT NOT NULL,
    notice_date TEXT NOT NULL,
    update_date TEXT NOT NULL,
    available_date TEXT NOT NULL,
    report_type TEXT,
    revenue REAL, net_profit REAL, revenue_yoy REAL, profit_yoy REAL,
    roe REAL, gross_margin REAL, net_margin REAL, debt_ratio REAL,
    ocf_per_share REAL, eps REAL, bps REAL, total_shares REAL,
    source TEXT NOT NULL, fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_observation_symbol_date
ON fundamental_observations(symbol, available_date, report_date);
"""

def store_fundamental_observations(connection, records, source, observed_at):
    """Append observations, never reinterpret contemporary restatements as vintage data.

    Only a dated publication is eligible. The local observation clock is an
    additional lower bound: a maintenance date is not proof of a revision.
    The panel maps the next calendar day to the next actual eligible session.
    """
    observed = datetime.fromisoformat(observed_at)
    if observed.tzinfo is None:
        raise ValueError("Fundamental observation requires a timezone")
    observed = observed.astimezone(timezone(timedelta(hours=8)))
    columns = ", ".join(FUNDAMENTAL_COLUMNS)
    placeholders = ", ".join("?" for _ in FUNDAMENTAL_COLUMNS)
    rows = []
    seen = {}
    for record in records:
        report = _iso_date(record.get("report_date"))
        notice = _iso_date(record.get("notice_date"))
        update = _iso_date(record.get("update_date")) or ""
        if not report or not notice or notice < report or notice > observed.date().isoformat():
            continue
        row = dict(record, report_date=report, notice_date=notice, update_date=update)
        row["available_date"] = (max(date.fromisoformat(notice), observed.date()) + timedelta(days=1)).isoformat()
        params = _fundamental_params(row, source, observed.isoformat())
        content = [value for i,value in enumerate(params) if FUNDAMENTAL_COLUMNS[i] not in {"available_date","fetched_at"}]
        digest = hashlib.sha256(json.dumps(content,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")).hexdigest()
        key = (row["symbol"], report, notice, update, row.get("report_type"))
        if key in seen and seen[key] != digest:
            raise AuxFetchError(f"Conflicting fundamental values in one observation: {key}")
        seen[key] = digest
        rows.append((digest,*params))
    connection.executemany(
        f"INSERT OR IGNORE INTO {_OBSERVATION_TABLE} (content_hash, {columns}) VALUES (?, {placeholders})", rows,
    )
    return len(set(row[0] for row in rows))


_SYNC_STATE_SQL = """
INSERT INTO sync_state (symbol, dataset, status, "rows", latest_date, error, fetched_at)
VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(symbol, dataset) DO UPDATE SET
    status = excluded.status,
    "rows" = excluded."rows",
    latest_date = excluded.latest_date,
    error = excluded.error,
    fetched_at = excluded.fetched_at
"""


class SyncCancelled(Exception):
    """Raised when the caller's ``cancel()`` callback truthy-requests a stop."""


class AuxFetchError(RuntimeError):
    """Raised when an Eastmoney request fails or returns unusable data."""


class _RetryableError(RuntimeError):
    """Internal: a transient transport failure that may be retried."""


class _ServerBusyError(Exception):
    """Internal: Eastmoney business-level "server busy" (code 9701)."""


# ---------------------------------------------------------------------------
# Small value helpers
# ---------------------------------------------------------------------------


def _canonical_symbol(value: Any) -> str:
    """Return a canonical ``600036.SH``-style symbol (bare codes get a suffix)."""
    text = str(value).strip().upper() if value is not None else ""
    if text.endswith(".SS"):
        text = text[:-3] + ".SH"
    if _SYMBOL_RE.match(text):
        return text
    if re.fullmatch(r"\d{6}", text):
        if text.startswith("92") or text.startswith(("4", "8")):
            return f"{text}.BJ"
        if text.startswith(("6", "9")):
            return f"{text}.SH"
        return f"{text}.SZ"
    raise ValueError(f"Invalid A-share symbol {value!r}; expected e.g. '600036.SH' or '000725.SZ'")


def _unique_symbols(symbols: Iterable[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for item in symbols:
        symbol = _canonical_symbol(item)
        if symbol not in seen:
            seen.add(symbol)
            unique.append(symbol)
    return unique


def _iso_date(value: Any) -> str | None:
    """Normalise an Eastmoney date/datetime value to ``YYYY-MM-DD``."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "nan", "-", "--"}:
        return None
    match = _ISO_DATE_RE.match(text) or _COMPACT_DATE_RE.match(text)
    if match is None:
        try:
            stamp = pd.Timestamp(text)
        except Exception:
            return None
        if pd.isna(stamp):
            return None
        return stamp.strftime("%Y-%m-%d")
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
    except ValueError:
        return None


def _to_float(value: Any) -> float | None:
    """Convert an Eastmoney numeric value; ``None`` when missing/non-finite."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(",", "")
        if not text or text.lower() in {"none", "null", "nan", "-", "--"}:
            return None
        if text.endswith("%"):
            text = text[:-1].strip()
        try:
            number = float(text)
        except ValueError:
            return None
    return number if math.isfinite(number) else None


def _to_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "nan", "-", "--"}:
        return None
    return text


def _describe_error(exc: Exception) -> str:
    text = str(exc).strip()
    if isinstance(exc, AuxFetchError):
        return text or "Eastmoney request failed"
    name = type(exc).__name__
    return f"{name}: {text}" if text else name


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _bound_date(value: Any, name: str) -> str | None:
    """Normalise an optional inclusive date bound; ``None``/empty means open."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    parsed = _iso_date(value)
    if parsed is None:
        raise ValueError(f"{name} must be an ISO date (YYYY-MM-DD), got {value!r}")
    return parsed


def _chunks(items: Sequence[str], size: int = _SQL_CHUNK) -> Iterator[Sequence[str]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


# ---------------------------------------------------------------------------
# Database plumbing (auxiliary DB only; stocks.db is never written)
# ---------------------------------------------------------------------------


def aux_db_path() -> Path:
    """Return the auxiliary DB path: ``$STUDIO_ML_AUX_DB`` or ``data/ml_aux.db``."""
    override = os.getenv("STUDIO_ML_AUX_DB")
    if override and override.strip():
        return Path(override.strip()).expanduser()
    return PROJECT_ROOT / "data" / "ml_aux.db"


def _connect() -> sqlite3.Connection:
    path = aux_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=_DB_TIMEOUT_SECONDS)
    connection.row_factory = sqlite3.Row
    connection.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def _existing_connection() -> sqlite3.Connection | None:
    """Open the auxiliary DB only when it exists; read paths never create it."""
    if not aux_db_path().exists():
        return None
    return _connect()


def ensure_schema(connection: sqlite3.Connection | None = None) -> None:
    """Create the auxiliary schema lazily (and WAL DB when opening it here).

    When ``connection`` is supplied the DDL and ``meta`` seed are committed on
    that connection; otherwise a short-lived connection to :func:`aux_db_path`
    is opened, configured for WAL + busy timeout, and closed.
    """
    own = connection is None
    conn = _connect() if own else connection
    assert conn is not None
    try:
        conn.executescript(_SCHEMA_SQL + _OBSERVATION_SQL)
        conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('schema_version', '1')")
        conn.commit()
    finally:
        if own:
            conn.close()


def _dataset_stats(connection: sqlite3.Connection, symbol: str, dataset: str) -> tuple[int, str | None]:
    if dataset == "daily":
        row = connection.execute(
            'SELECT COUNT(*), MAX("date") FROM daily_aux WHERE symbol = ?', (symbol,)
        ).fetchone()
    else:
        row = connection.execute(
            "SELECT COUNT(*), MAX(report_date) FROM fundamental_observations WHERE symbol = ?", (symbol,)
        ).fetchone()
    latest = row[1] if row is not None and row[1] is not None else None
    return int(row[0] or 0) if row is not None else 0, (str(latest) if latest is not None else None)


def _set_sync_state(
    connection: sqlite3.Connection,
    symbol: str,
    dataset: str,
    status: str,
    rows: int,
    latest_date: str | None,
    error: str | None,
    fetched_at: str,
) -> None:
    connection.execute(
        _SYNC_STATE_SQL, (symbol, dataset, status, int(rows), latest_date, error, fetched_at)
    )


# ---------------------------------------------------------------------------
# Local trading calendar (read-only access to data/stocks.db)
# ---------------------------------------------------------------------------


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _readonly_connection(path: Path, timeout: float = 5.0) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout)


def _table_date_column(connection: sqlite3.Connection, table: str) -> str | None:
    try:
        columns = [str(row[1]) for row in connection.execute(f"PRAGMA table_info({_quote_identifier(table)})")]
    except sqlite3.Error:
        return None
    for column in columns:
        if column.lower() == "date":
            return column
    return None


def _calendar_from_tables(connection: sqlite3.Connection, tables: Iterable[str]) -> list[str]:
    found: set[str] = set()
    for table in tables:
        column = _table_date_column(connection, table)
        if column is None:
            continue
        table_sql = _quote_identifier(table)
        column_sql = _quote_identifier(column)
        try:
            rows = connection.execute(f"SELECT DISTINCT {column_sql} FROM {table_sql} WHERE {column_sql} IS NOT NULL")
            for (value,) in rows:
                iso = _iso_date(value)
                if iso is not None:
                    found.add(iso)
        except sqlite3.Error:
            continue
    return sorted(found)


def _load_trading_calendar() -> list[str]:
    """Read ``szzs`` session dates from ``data/stocks.db`` (read-only).

    Falls back to every stock table's date column when ``szzs`` is missing or
    empty.  Any failure yields an empty calendar; callers then use
    ``anchor + 1 calendar day``, which is still conservative.
    """
    if not STOCKS_DB_PATH.exists():
        return []
    try:
        connection = _readonly_connection(STOCKS_DB_PATH)
    except sqlite3.Error:
        return []
    try:
        connection.execute("PRAGMA query_only = ON")
        dates = _calendar_from_tables(connection, ("szzs",))
        if dates:
            return dates
        names = [
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return _calendar_from_tables(connection, [name for name in names if name != "szzs"])
    except sqlite3.Error:
        return []
    finally:
        connection.close()


def _next_trading_date(anchor: str, calendar: Sequence[str]) -> str:
    """First known session strictly after ``anchor``; else ``anchor + 1 day``."""
    position = bisect_right(calendar, anchor)
    if position < len(calendar):
        return calendar[position]
    return (date.fromisoformat(anchor) + timedelta(days=1)).isoformat()


# ---------------------------------------------------------------------------
# Eastmoney HTTP access
# ---------------------------------------------------------------------------

_THROTTLE_LOCK = threading.Lock()
_LAST_REQUEST_AT = 0.0


def _throttle() -> None:
    """Keep at least 0.08 s between request starts (across threads)."""
    global _LAST_REQUEST_AT
    with _THROTTLE_LOCK:
        now = time.monotonic()
        wait = _THROTTLE_SECONDS - (now - _LAST_REQUEST_AT)
        if wait > 0:
            time.sleep(wait)
        _LAST_REQUEST_AT = time.monotonic()


def _check_cancel(cancel: CancelCallback | None) -> None:
    if cancel is not None and cancel():
        raise SyncCancelled("Auxiliary data sync cancelled")


def _emit(progress: ProgressCallback | None, stage: str, done: int, total: int) -> None:
    if progress is not None and total > 0:
        progress(stage, done, total)


def _get_json(url: str, params: dict[str, Any], cancel: CancelCallback | None) -> dict[str, Any]:
    """GET JSON with 15 s timeout, 2 retries (0.5 s, 1 s) and 4xx abort.

    HTTP 4xx other than 429 aborts immediately; 429, 5xx, transport errors and
    invalid JSON are retried.  Returns the decoded JSON object.
    """
    last_error: Exception | None = None
    for attempt in range(_MAX_RETRIES + 1):
        _check_cancel(cancel)
        _throttle()
        try:
            response = requests.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT)
            status = response.status_code
            if 400 <= status < 500 and status != 429:
                raise AuxFetchError(f"HTTP {status} from {url}")
            if status >= 400:
                raise _RetryableError(f"HTTP {status} from {url}")
            payload = response.json()
            if not isinstance(payload, dict):
                raise _RetryableError(f"Unexpected non-object JSON from {url}")
            return payload
        except AuxFetchError:
            raise
        except (_RetryableError, requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_BACKOFF[attempt])
    if last_error is None:
        raise AuxFetchError(f"No response from {url}")
    detail = str(last_error).strip() or type(last_error).__name__
    if isinstance(last_error, _RetryableError):
        raise AuxFetchError(detail) from last_error
    raise AuxFetchError(f"{type(last_error).__name__}: {detail}") from last_error


def _dc_page(
    report_name: str,
    filter_expr: str,
    page: int,
    page_size: int,
    sort_columns: str,
    sort_types: str,
    cancel: CancelCallback | None,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch one datacenter-web page; raise on business errors."""
    payload = _get_json(
        _DATACENTER_URL,
        {
            "reportName": report_name,
            "columns": "ALL",
            "filter": filter_expr,
            "pageNumber": page,
            "pageSize": page_size,
            "sortColumns": sort_columns,
            "sortTypes": sort_types,
        },
        cancel,
    )
    success = payload.get("success")
    code = payload.get("code")
    if success is False or (success is None and code not in (0, None)):
        message = _to_text(payload.get("message")) or "request rejected"
        if str(code) == "9701" or "繁忙" in message:
            raise _ServerBusyError(f"{message} (code {code})")
        raise AuxFetchError(f"{report_name}: {message} (code {code})")
    result = payload.get("result")
    if result is None:
        return [], 0
    if not isinstance(result, dict):
        raise AuxFetchError(f"{report_name}: unexpected result payload")
    rows = result.get("data") or []
    if not isinstance(rows, list):
        raise AuxFetchError(f"{report_name}: unexpected data payload")
    try:
        pages = int(result.get("pages") or 0)
    except (TypeError, ValueError):
        pages = 0
    return [row for row in rows if isinstance(row, dict)], pages


def _iter_dc_pages(
    report_name: str,
    filter_expr: str,
    sort_columns: str,
    sort_types: str,
    page_size: int,
    *,
    fallback_page_size: int | None = None,
    cancel: CancelCallback | None = None,
) -> Iterator[list[dict[str, Any]]]:
    """Yield raw rows page by page, adapting to page sizes the server rejects.

    Starts with the preferred size (500).  For reports with a known lower cap
    the first "server busy" response downgrades to ``fallback_page_size`` and
    caches the working size for subsequent symbols.  Busy responses on later
    pages are retried twice with the standard backoff before failing.
    """
    hint = _PAGE_SIZE_HINTS.get(report_name, page_size)
    candidates = [hint]
    if fallback_page_size is not None and hint > fallback_page_size:
        candidates.append(fallback_page_size)
    candidate_index = 0
    chosen: int | None = None
    page = 1
    while True:
        _check_cancel(cancel)
        busy_attempt = 0
        while True:
            size = candidates[candidate_index]
            try:
                rows, pages = _dc_page(report_name, filter_expr, page, size, sort_columns, sort_types, cancel)
                break
            except _ServerBusyError as exc:
                if chosen is None and candidate_index + 1 < len(candidates):
                    candidate_index += 1
                    busy_attempt = 0
                    _check_cancel(cancel)
                    continue
                if busy_attempt >= _MAX_RETRIES:
                    raise AuxFetchError(
                        f"Eastmoney server busy for {report_name} page {page} (pageSize={size}): {exc}"
                    ) from exc
                time.sleep(_RETRY_BACKOFF[busy_attempt])
                busy_attempt += 1
                _check_cancel(cancel)
        if chosen is None:
            chosen = size
            _PAGE_SIZE_HINTS[report_name] = size
        if not rows:
            return
        yield rows
        if pages > 0:
            if page >= pages:
                return
        elif len(rows) < size:
            return
        page += 1


# ---------------------------------------------------------------------------
# Dataset fetchers / parsers
# ---------------------------------------------------------------------------


def _fetch_valuation(
    symbol: str,
    start: str | None,
    end: str | None,
    cancel: CancelCallback | None,
) -> list[dict[str, Any]]:
    """Fetch daily valuation rows in [start, end], keyed and sorted by date."""
    code = symbol.split(".", 1)[0]
    records: dict[str, dict[str, Any]] = {}
    ascending = True
    first_page = True
    for page_rows in _iter_dc_pages(
        _VALUATION_REPORT, f'(SECURITY_CODE="{code}")', "TRADE_DATE", "1", _VALUATION_PAGE_SIZE, cancel=cancel
    ):
        page_dates: list[str] = []
        for row in page_rows:
            trade_date = _iso_date(row.get("TRADE_DATE"))
            if trade_date is None:
                continue
            page_dates.append(trade_date)
            if (start is not None and trade_date < start) or (end is not None and trade_date > end):
                continue
            records[trade_date] = {
                "symbol": symbol,
                "date": trade_date,
                "pe_ttm": _to_float(row.get("PE_TTM")),
                "pb_mrq": _to_float(row.get("PB_MRQ")),
                "ps_ttm": _to_float(row.get("PS_TTM")),
                "total_mv": _to_float(row.get("TOTAL_MARKET_CAP")),
                "float_mv": _to_float(row.get("NOTLIMITED_MARKETCAP_A")),
                "free_shares": _to_float(row.get("FREE_SHARES_A")),
                "board": _to_text(row.get("BOARD_NAME")),
            }
        if first_page:
            # sortTypes=1 is ascending TRADE_DATE (verified live); verify once
            # before using the end-bound early exit.
            ascending = len(page_dates) < 2 or page_dates[0] <= page_dates[-1]
            first_page = False
        if end is not None and ascending and page_dates and min(page_dates) > end:
            break
    return [records[day] for day in sorted(records)]


def _fetch_kline(
    symbol: str,
    start: str | None,
    end: str | None,
    cancel: CancelCallback | None,
) -> list[dict[str, Any]]:
    """Fetch daily amount and turnover rate from the kline endpoint."""
    code, _, market = symbol.partition(".")
    secid = f"{1 if market == 'SH' else 0}.{code}"
    payload = _get_json(
        _KLINE_URL,
        {
            "secid": secid,
            "klt": 101,
            "fqt": 1,
            "lmt": 10000,
            "end": "20500101",
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        },
        cancel,
    )
    rc = payload.get("rc")
    if rc not in (0, None):
        message = _to_text(payload.get("msg")) or ""
        raise AuxFetchError(f"kline for {symbol}: rc={rc} {message}".strip())
    data = payload.get("data")
    klines = data.get("klines") if isinstance(data, dict) else None
    if not klines:
        return []
    if not isinstance(klines, list):
        raise AuxFetchError(f"kline for {symbol}: unexpected klines payload")
    records: dict[str, dict[str, Any]] = {}
    for item in klines:
        parts = str(item).split(",")
        # f51..f61: date, open, close, high, low, volume, amount, amplitude,
        # pct_chg, change, turnover_rate.
        if len(parts) < 11:
            continue
        trade_date = _iso_date(parts[0])
        if trade_date is None:
            continue
        if (start is not None and trade_date < start) or (end is not None and trade_date > end):
            continue
        records[trade_date] = {
            "symbol": symbol,
            "date": trade_date,
            "amount": _to_float(parts[6]),
            "turnover_rate": _to_float(parts[10]),
        }
    return [records[day] for day in sorted(records)]


def _fetch_fundamentals(
    symbol: str,
    calendar: Sequence[str],
    cancel: CancelCallback | None,
) -> list[dict[str, Any]]:
    """Fetch the current vendor report history without inventing vintage dates."""
    records: list[dict[str, Any]] = []
    raw_rows = 0
    for page_rows in _iter_dc_pages(
        _FUNDAMENTAL_REPORT,
        f'(SECUCODE="{symbol}")',
        "REPORT_DATE",
        "-1",
        _FUNDAMENTAL_PAGE_SIZE,
        fallback_page_size=_FUNDAMENTAL_PAGE_SIZE_FALLBACK,
        cancel=cancel,
    ):
        for row in page_rows:
            raw_rows += 1
            report_date = _iso_date(row.get("REPORT_DATE"))
            if report_date is None:
                continue
            notice_date = _iso_date(row.get("NOTICE_DATE")) or ""
            update_date = _iso_date(row.get("UPDATE_DATE")) or ""
            available_date = ""  # Assigned on ingestion from the actual observation clock.
            records.append({
                "symbol": symbol,
                "report_date": report_date,
                "notice_date": notice_date,
                "update_date": update_date,
                "available_date": available_date,
                "report_type": _to_text(row.get("REPORT_TYPE")),
                "revenue": _to_float(row.get("TOTALOPERATEREVE")),
                "net_profit": _to_float(row.get("PARENTNETPROFIT")),
                "revenue_yoy": _to_float(row.get("TOTALOPERATEREVETZ")),
                "profit_yoy": _to_float(row.get("PARENTNETPROFITTZ")),
                "roe": _to_float(row.get("ROEJQ")),
                "gross_margin": _to_float(row.get("XSMLL")),
                "net_margin": _to_float(row.get("XSJLL")),
                "debt_ratio": _to_float(row.get("ZCFZL")),
                "ocf_per_share": _to_float(row.get("MGJYXJJE")),
                "eps": _to_float(row.get("EPSJB")),
                "bps": _to_float(row.get("BPS")),
                "total_shares": _to_float(row.get("TOTAL_SHARE")),
            })
    if raw_rows and not records:
        raise AuxFetchError(f"{symbol}: {raw_rows} fundamental rows returned without REPORT_DATE")
    return records


def _daily_params(record: dict[str, Any], source: str, fetched_at: str) -> tuple[Any, ...]:
    return (
        record["symbol"],
        record["date"],
        record.get("amount"),
        record.get("turnover_rate"),
        record.get("pe_ttm"),
        record.get("pb_mrq"),
        record.get("ps_ttm"),
        record.get("total_mv"),
        record.get("float_mv"),
        record.get("free_shares"),
        record.get("board"),
        source,
        fetched_at,
    )


def _fundamental_params(record: dict[str, Any], source: str, fetched_at: str) -> tuple[Any, ...]:
    return (
        record["symbol"],
        record["report_date"],
        record.get("notice_date") or "",
        record.get("update_date") or "",
        record["available_date"],
        record.get("report_type"),
        record.get("revenue"),
        record.get("net_profit"),
        record.get("revenue_yoy"),
        record.get("profit_yoy"),
        record.get("roe"),
        record.get("gross_margin"),
        record.get("net_margin"),
        record.get("debt_ratio"),
        record.get("ocf_per_share"),
        record.get("eps"),
        record.get("bps"),
        record.get("total_shares"),
        source,
        fetched_at,
    )


# ---------------------------------------------------------------------------
# Public API: sync
# ---------------------------------------------------------------------------


def sync_symbols(
    symbols: list[str],
    start: str | None = None,
    end: str | None = None,
    *,
    progress: ProgressCallback | None = None,
    cancel: CancelCallback | None = None,
    datasets: set[str] | None = None,
) -> dict[str, Any]:
    """Sync daily valuation/kline and PIT fundamentals for ``symbols``.

    ``start``/``end`` (inclusive ``YYYY-MM-DD``) filter ``daily_aux`` only;
    fundamentals always sync the full report history so as-of joins can look
    back before ``start``.  Failures are isolated per symbol and per source:
    a failed/empty valuation is recorded and kline + fundamentals are still
    attempted.  Sources returning zero rows also add an error entry and make
    the dataset status ``partial`` (the other source contributed) or
    ``failed``.

    ``progress(stage, done, total)`` is called with human-readable stages
    ``Valuation``, ``K-line``, ``Fundamentals`` and ``Complete`` (suitable for
    direct display).  ``done`` is the number of unique valid symbols completed
    for that stage (1-based) and ``total`` is the number of unique valid
    symbols; callbacks are skipped when ``total`` is 0.  ``cancel()`` is
    polled before symbols, requests, pages and retry sleeps and raises
    :class:`SyncCancelled` when truthy.

    Returns ``{"symbols", "daily_rows", "fundamental_rows", "errors",
    "started_at", "finished_at"}``.  ``daily_rows`` is the number of distinct
    ``(symbol, date)`` rows written this run; ``fundamental_rows`` is the
    number of fundamental rows written this run.  ``errors`` entries are
    ``{"symbol", "source", "error"}`` with source ``valuation``, ``kline``,
    ``fundamentals`` or ``symbol`` (invalid code).  ``sync_state`` status per
    dataset is ``completed``, ``partial`` or ``failed`` and its ``rows`` /
    ``latest_date`` reflect the whole stored symbol, not just this run.
    """
    datasets={"daily","fundamentals"} if datasets is None else set(datasets)
    if not datasets <= {"daily","fundamentals"}:
        raise ValueError("Unknown auxiliary dataset")
    started_at = _now_iso()
    start_date = _bound_date(start, "start")
    end_date = _bound_date(end, "end")
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError(f"start ({start_date}) must be on or before end ({end_date})")

    raw_symbols: list[str] = []
    seen_raw: set[str] = set()
    for item in symbols:
        text = "" if item is None else str(item).strip()
        if text not in seen_raw:
            seen_raw.add(text)
            raw_symbols.append(text)

    errors: list[dict[str, str]] = []
    valid: list[str] = []
    seen_valid: set[str] = set()
    for raw in raw_symbols:
        try:
            symbol = _canonical_symbol(raw)
        except ValueError as exc:
            errors.append({"symbol": raw, "source": "symbol", "error": str(exc)})
            continue
        if symbol not in seen_valid:
            seen_valid.add(symbol)
            valid.append(symbol)

    total = len(valid)
    daily_rows = 0
    fundamental_rows = 0
    connection = _connect()
    try:
        ensure_schema(connection)
        calendar = _load_trading_calendar()
        for position, symbol in enumerate(valid):
            _check_cancel(cancel)
            number = position + 1
            fetched_at = _now_iso()

            if "daily" in datasets:
                # ----- daily: valuation + kline are independent best-effort sources
                valuation: list[dict[str, Any]] = []
                klines: list[dict[str, Any]] = []
                valuation_error: str | None = None
                kline_error: str | None = None
                try:
                    valuation = _fetch_valuation(symbol, start_date, end_date, cancel)
                except SyncCancelled:
                    raise
                except Exception as exc:  # noqa: BLE001 - isolate per-source failures
                    valuation_error = _describe_error(exc)
                _emit(progress, "Valuation", number, total)
                if valuation_error is None and not valuation:
                    valuation_error = "no rows returned for the requested date range"

                try:
                    klines = _fetch_kline(symbol, start_date, end_date, cancel)
                except SyncCancelled:
                    raise
                except Exception as exc:  # noqa: BLE001
                    kline_error = _describe_error(exc)
                _emit(progress, "K-line", number, total)
                if kline_error is None and not klines:
                    kline_error = "no rows returned for the requested date range"

                for source, message in (("valuation", valuation_error), ("kline", kline_error)):
                    if message is not None:
                        errors.append({"symbol": symbol, "source": source, "error": message})

                contributing = int(bool(valuation)) + int(bool(klines))
                daily_status = "completed" if contributing == 2 else "partial" if contributing == 1 else "failed"
                daily_error = "; ".join(m for m in (valuation_error, kline_error) if m) or None
                written_dates = {record["date"] for record in valuation} | {record["date"] for record in klines}
                with connection:
                    if valuation:
                        connection.executemany(
                            _DAILY_UPSERT_SQL, [_daily_params(record, _SOURCE_VALUATION, fetched_at) for record in valuation]
                        )
                    if klines:
                        connection.executemany(
                            _DAILY_UPSERT_SQL, [_daily_params(record, _SOURCE_KLINE, fetched_at) for record in klines]
                        )
                    stored_rows, latest_date = _dataset_stats(connection, symbol, "daily")
                    _set_sync_state(connection, symbol, "daily", daily_status, stored_rows, latest_date, daily_error, _now_iso())
                daily_rows += len(written_dates)

            if "fundamentals" in datasets:
                # ----- PIT fundamentals (full history)
                fundamentals: list[dict[str, Any]] = []
                fundamentals_error: str | None = None
                try:
                    fundamentals = _fetch_fundamentals(symbol, calendar, cancel)
                except SyncCancelled:
                    raise
                except Exception as exc:  # noqa: BLE001
                    fundamentals_error = _describe_error(exc)
                _emit(progress, "Fundamentals", number, total)
                if fundamentals_error is None and not fundamentals:
                    fundamentals_error = "no rows returned"
                if fundamentals_error is not None:
                    errors.append({"symbol": symbol, "source": "fundamentals", "error": fundamentals_error})

                fundamentals_status = "completed" if fundamentals else "failed"
                with connection:
                    if fundamentals:
                        accepted = store_fundamental_observations(connection, fundamentals, _SOURCE_FUNDAMENTALS, _now_iso())
                        if not accepted:
                            fundamentals_status = "failed"
                            fundamentals_error = "No dated observations eligible for strict PIT"
                            errors.append({"symbol": symbol, "source": "fundamentals", "error": fundamentals_error})
                    stored_rows, latest_date = _dataset_stats(connection, symbol, "fundamentals")
                    _set_sync_state(
                        connection, symbol, "fundamentals", fundamentals_status, stored_rows, latest_date, fundamentals_error, _now_iso()
                    )
                fundamental_rows += len(fundamentals)
        _emit(progress, "Complete", total, total)
    finally:
        connection.close()

    return {
        "symbols": total,
        "daily_rows": daily_rows,
        "fundamental_rows": fundamental_rows,
        "errors": errors,
        "started_at": started_at,
        "finished_at": _now_iso(),
    }


def sync_status(symbols: list[str]) -> dict[str, dict[str, Any]]:
    """Return availability counts for ``symbols`` without any freshness rule.

    Result: ``{"daily": {...}, "fundamentals": {...}}``; each entry has
    ``ready``, ``failed``, ``missing``, ``rows`` and ``latest_date``.  A symbol
    is ``ready`` when its ``sync_state.status`` is ``completed``/``partial``
    and its stored ``rows`` count is positive (no end-date freshness check);
    it is ``failed`` when a state exists but is not ready, otherwise
    ``missing``.  ``rows`` and ``latest_date`` are aggregated from the data
    tables for the given symbols (``MAX(date)`` for daily and
    ``MAX(report_date)`` for fundamentals).
    """
    unique = _unique_symbols(symbols)
    summary: dict[str, dict[str, Any]] = {
        "daily": {"ready": 0, "failed": 0, "missing": 0, "rows": 0, "latest_date": None},
        "fundamentals": {"ready": 0, "failed": 0, "missing": 0, "rows": 0, "latest_date": None},
    }
    if not unique:
        return summary

    connection = _existing_connection()
    if connection is None:
        for item in summary.values():
            item["missing"] = len(unique)
        return summary
    try:
        ensure_schema(connection)
        for dataset, table, date_column in (
            ("daily", "daily_aux", "date"),
            ("fundamentals", "fundamental_observations", "report_date"),
        ):
            item = summary[dataset]
            states: dict[str, tuple[str, int]] = {}
            for chunk in _chunks(unique):
                placeholders = ",".join("?" for _ in chunk)
                for row in connection.execute(
                    f'SELECT symbol, status, "rows" FROM sync_state WHERE dataset = ? AND symbol IN ({placeholders})',
                    (dataset, *chunk),
                ):
                    states[str(row["symbol"])] = (str(row["status"] or ""), int(row["rows"] or 0))
                count_row = connection.execute(
                    f'SELECT COUNT(*), MAX("{date_column}") FROM {table} WHERE symbol IN ({placeholders})',
                    tuple(chunk),
                ).fetchone()
                item["rows"] += int(count_row[0] or 0)
                latest = count_row[1]
                if latest is not None and (item["latest_date"] is None or str(latest) > item["latest_date"]):
                    item["latest_date"] = str(latest)
            for symbol in unique:
                state = states.get(symbol)
                if state is None:
                    item["missing"] += 1
                elif state[0] in ("completed", "partial") and state[1] > 0:
                    item["ready"] += 1
                else:
                    item["failed"] += 1
    finally:
        connection.close()
    return summary


# ---------------------------------------------------------------------------
# Public API: loaders
# ---------------------------------------------------------------------------


def _empty_daily_frame() -> pd.DataFrame:
    data = {
        column: pd.Series(dtype="float64" if column in DAILY_NUMERIC_COLUMNS else "object")
        for column in DAILY_VALUE_COLUMNS
    }
    return pd.DataFrame(data, index=pd.DatetimeIndex([], name="Date"))


def _daily_frame(rows: Sequence[sqlite3.Row]) -> pd.DataFrame:
    if not rows:
        return _empty_daily_frame()
    index = pd.DatetimeIndex(pd.to_datetime([row["date"] for row in rows], format="%Y-%m-%d"), name="Date")
    frame = pd.DataFrame({column: [row[column] for row in rows] for column in DAILY_VALUE_COLUMNS}, index=index)
    for column in DAILY_NUMERIC_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    return frame


def _empty_fundamentals_frame() -> pd.DataFrame:
    data = {
        column: pd.Series(dtype="float64" if column in FUNDAMENTAL_NUMERIC_COLUMNS else "object")
        for column in FUNDAMENTAL_COLUMNS
    }
    return pd.DataFrame(data)


def load_daily(symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
    """Load stored daily auxiliary rows for ``symbols`` within [start, end].

    Returns ``{symbol: DataFrame}`` for every requested unique symbol,
    including empty frames.  Frames are sorted by date, indexed by a
    ``DatetimeIndex`` named ``Date``, and expose the columns ``amount``,
    ``turnover_rate``, ``pe_ttm``, ``pb_mrq``, ``ps_ttm``, ``total_mv``,
    ``float_mv``, ``free_shares`` and ``board`` (missing values are NaN/None).
    Bounds are inclusive ISO dates; ``None`` or an empty string means unbounded.
    """
    unique = _unique_symbols(symbols)
    start_date = _bound_date(start, "start")
    end_date = _bound_date(end, "end")
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError(f"start ({start_date}) must be on or before end ({end_date})")
    lower = start_date or "0001-01-01"
    upper = end_date or "9999-12-31"
    frames = {symbol: _empty_daily_frame() for symbol in unique}
    if not unique:
        return frames

    grouped: dict[str, list[sqlite3.Row]] = {}
    path=aux_db_path()
    if not path.is_file():
        return frames
    connection=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    connection.row_factory=sqlite3.Row
    try:
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_aux'").fetchone():
            return frames
        for chunk in _chunks(unique):
            placeholders = ",".join("?" for _ in chunk)
            cursor = connection.execute(
                f'SELECT symbol, "date", {", ".join(DAILY_VALUE_COLUMNS)} FROM daily_aux '
                f'WHERE symbol IN ({placeholders}) AND "date" >= ? AND "date" <= ? ORDER BY symbol, "date"',
                (*chunk, lower, upper),
            )
            for row in cursor:
                grouped.setdefault(str(row["symbol"]), []).append(row)
    finally:
        connection.close()
    for symbol, rows in grouped.items():
        if symbol in frames:
            frames[symbol] = _daily_frame(rows)
    return frames


def load_fundamentals(symbols: list[str]) -> pd.DataFrame:
    """Read immutable observations only; legacy mutable rows are unverified."""
    unique = _unique_symbols(symbols)
    path = aux_db_path()
    if not unique or not path.is_file():
        return _empty_fundamentals_frame()
    connection = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)
    try:
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_OBSERVATION_TABLE,)).fetchone():
            return _empty_fundamentals_frame()
        rows = []
        for chunk in _chunks(unique):
            placeholders = ",".join("?" for _ in chunk)
            rows.extend(connection.execute(
                f"SELECT {', '.join(FUNDAMENTAL_COLUMNS)} FROM {_OBSERVATION_TABLE} "
                f"WHERE symbol IN ({placeholders}) ORDER BY symbol, available_date, report_date, fetched_at, content_hash",
                tuple(chunk),
            ).fetchall())
    finally:
        connection.close()
    frame = pd.DataFrame(rows, columns=list(FUNDAMENTAL_COLUMNS))
    for column in FUNDAMENTAL_NUMERIC_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    return frame
