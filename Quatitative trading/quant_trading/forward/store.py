"""Transactional persistence for persistent forward-testing accounts.

The forward-testing database is deliberately separate from the historical
market cache. It stores account state, immutable per-instance market data
snapshots, processing checkpoints and every simulated event.
"""

from __future__ import annotations

from contextlib import closing, contextmanager
import uuid
from datetime import datetime, timedelta, timezone
import json
import hashlib
import math
from pathlib import Path
import sqlite3


FORWARD_SCHEMA_VERSION = "2"
STALE_PROCESSING_MINUTES = 30


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def canonical_json(value) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def _bar_fingerprint(values: dict) -> str:
    payload = "|".join(
        f"{key}={float(values[key]):.12g}"
        for key in ("open", "high", "low", "close", "volume")
    )
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _finite_number(value):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


SCHEMA = """
CREATE TABLE IF NOT EXISTS instances (
    instance_id TEXT PRIMARY KEY,
    strategy_id TEXT NOT NULL,
    strategy_name TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    strategy_specs_json TEXT NOT NULL,
    config_json TEXT NOT NULL,
    assumptions_json TEXT NOT NULL,
    market TEXT NOT NULL,
    symbols_json TEXT NOT NULL,
    benchmark_json TEXT,
    start_date TEXT NOT NULL,
    initial_capital REAL NOT NULL,
    status TEXT NOT NULL,
    processing_status TEXT NOT NULL,
    last_processed_session TEXT,
    last_successful_ingestion_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    engine_version TEXT NOT NULL,
    engine_fingerprint TEXT NOT NULL,
    dataset_version TEXT NOT NULL,
    cash REAL NOT NULL,
    reserved_cash REAL NOT NULL DEFAULT 0,
    realized_pnl REAL NOT NULL DEFAULT 0,
    unrealized_pnl REAL NOT NULL DEFAULT 0,
    commissions REAL NOT NULL DEFAULT 0,
    slippage_cost REAL NOT NULL DEFAULT 0,
    equity REAL NOT NULL,
    positions_json TEXT NOT NULL DEFAULT '[]',
    strategy_state_json TEXT NOT NULL DEFAULT '{}',
    next_signal_sequence INTEGER NOT NULL DEFAULT 1,
    next_order_sequence INTEGER NOT NULL DEFAULT 1,
    next_execution_sequence INTEGER NOT NULL DEFAULT 1,
    last_error TEXT
);

CREATE TABLE IF NOT EXISTS instance_engine_upgrades (
    instance_id TEXT NOT NULL REFERENCES instances(instance_id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    event_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    effective_after TEXT,
    details_json TEXT NOT NULL,
    PRIMARY KEY (instance_id, revision)
);

CREATE TABLE IF NOT EXISTS instance_symbols (
    instance_id TEXT NOT NULL,
    product_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    role TEXT NOT NULL,
    PRIMARY KEY (instance_id, product_key),
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS instance_market_bars (
    instance_id TEXT NOT NULL,
    product_key TEXT NOT NULL,
    date TEXT NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    source TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    PRIMARY KEY (instance_id, product_key, date),
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_instance_bars_product_date
    ON instance_market_bars(instance_id, product_key, date);

CREATE TABLE IF NOT EXISTS market_corrections (
    correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    instance_id TEXT NOT NULL,
    product_key TEXT NOT NULL,
    date TEXT NOT NULL,
    old_values_json TEXT NOT NULL,
    new_values_json TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    policy TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    UNIQUE(instance_id, product_key, date, new_values_json),
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sessions (
    instance_id TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    status TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    processing_owner TEXT,
    started_at TEXT,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    processing_ms REAL,
    data_timestamp TEXT,
    error TEXT,
    report_json TEXT,
    PRIMARY KEY (instance_id, trading_date),
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS signals (
    signal_id TEXT PRIMARY KEY,
    instance_id TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    strategy_name TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    order_phase TEXT,
    product_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    tag TEXT NOT NULL,
    reference_price REAL,
    requested_size REAL,
    requested_quantity INTEGER,
    payload_json TEXT NOT NULL,
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_signals_instance_date
    ON signals(instance_id, trading_date);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    signal_id TEXT NOT NULL,
    instance_id TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    submitted_at TEXT,
    finalized_at TEXT,
    strategy_id TEXT NOT NULL,
    strategy_name TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    order_phase TEXT,
    product_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    order_type TEXT NOT NULL,
    tag TEXT NOT NULL,
    reference_price REAL,
    requested_size REAL,
    requested_quantity INTEGER,
    approved_quantity INTEGER,
    filled_quantity INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    reason TEXT,
    fill_price REAL,
    execution_timing TEXT NOT NULL,
    risk_json TEXT NOT NULL,
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE,
    FOREIGN KEY (signal_id) REFERENCES signals(signal_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_orders_instance_date
    ON orders(instance_id, trading_date);

CREATE TABLE IF NOT EXISTS order_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    details_json TEXT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS executions (
    execution_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    signal_id TEXT NOT NULL,
    instance_id TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    executed_at TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    strategy_name TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    order_phase TEXT,
    product_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    quoted_price REAL NOT NULL,
    fill_price REAL NOT NULL,
    gross_value REAL NOT NULL,
    commission REAL NOT NULL,
    stamp_duty REAL NOT NULL,
    slippage_cost REAL NOT NULL,
    cash_flow REAL NOT NULL,
    realized_pnl_delta REAL NOT NULL,
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE,
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_executions_instance_date
    ON executions(instance_id, trading_date);

CREATE TABLE IF NOT EXISTS snapshots (
    instance_id TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    data_timestamp TEXT,
    start_equity REAL NOT NULL,
    ending_equity REAL NOT NULL,
    cash REAL NOT NULL,
    position_value REAL NOT NULL,
    daily_pnl REAL NOT NULL,
    daily_return REAL NOT NULL,
    realized_pnl REAL NOT NULL,
    unrealized_pnl REAL NOT NULL,
    cumulative_commissions REAL NOT NULL,
    cumulative_slippage REAL NOT NULL,
    open_positions INTEGER NOT NULL,
    trades INTEGER NOT NULL,
    exposure REAL NOT NULL,
    drawdown REAL NOT NULL,
    cumulative_return REAL NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (instance_id, trading_date),
    FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS position_snapshots (
    instance_id TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    product_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    average_entry_price REAL NOT NULL,
    valuation_price REAL NOT NULL,
    market_value REAL NOT NULL,
    unrealized_pnl REAL NOT NULL,
    realized_pnl REAL NOT NULL,
    attribution_json TEXT NOT NULL,
    PRIMARY KEY (instance_id, trading_date, product_key),
    FOREIGN KEY (instance_id, trading_date)
        REFERENCES snapshots(instance_id, trading_date) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    ingestion_run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    market TEXT NOT NULL,
    provider TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    symbols_total INTEGER NOT NULL DEFAULT 0,
    symbols_updated INTEGER NOT NULL DEFAULT 0,
    rows_added INTEGER NOT NULL DEFAULT 0,
    latest_market_timestamp TEXT,
    message TEXT
);

CREATE TABLE IF NOT EXISTS ingestion_products (
    market TEXT NOT NULL,
    product_key TEXT NOT NULL,
    symbol TEXT NOT NULL,
    provider TEXT NOT NULL,
    last_available_date TEXT,
    last_successful_ingestion TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (market, product_key)
);

CREATE TABLE IF NOT EXISTS schema_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class ForwardStore:
    def __init__(self, database_path, *, read_only=False):
        self.database_path = Path(database_path).resolve()
        self.read_only = read_only
        if read_only:
            if not self.database_path.is_file():
                raise FileNotFoundError("Forward database not found")
            with closing(self.connect()) as db:
                self._check_version(db)
            return
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @staticmethod
    def _check_version(db):
        row = db.execute("SELECT value FROM schema_metadata WHERE key='schema_version'").fetchone()
        if row and row[0] not in ("1", FORWARD_SCHEMA_VERSION):
            raise ValueError(f"Unsupported forward schema {row[0]}")

    def _initialize(self):
        connection = sqlite3.connect(self.database_path, timeout=30)
        try:
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name='schema_metadata'").fetchone():
                self._check_version(connection)
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            self._check_version(connection)
            for table, fields in (
                ("instances", {"engine_revision": "INTEGER NOT NULL DEFAULT 0",
                               "engine_identity_json": "TEXT NOT NULL DEFAULT '{}'"}),
                ("sessions", {"claim_revision": "INTEGER", "claim_fingerprint": "TEXT"}),
            ):
                columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
                for key, declaration in fields.items():
                    if key not in columns:
                        connection.execute(f"ALTER TABLE {table} ADD COLUMN {key} {declaration}")
            connection.execute(
                "INSERT INTO schema_metadata(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE value<>excluded.value",
                ("schema_version", FORWARD_SCHEMA_VERSION),
            )
            connection.commit()
        finally:
            connection.close()

    def connect(self):
        connection = sqlite3.connect(
            self.database_path.as_uri() + "?mode=ro" if self.read_only else self.database_path,
            uri=self.read_only, timeout=30,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    @contextmanager
    def transaction(self):
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _row_to_dict(row):
        if row is None:
            return None
        payload = dict(row)
        parsed_keys = (
            "engine_identity_json",
            "config_json",
            "assumptions_json",
            "strategy_specs_json",
            "symbols_json",
            "benchmark_json",
            "positions_json",
            "strategy_state_json",
            "payload_json",
            "risk_json",
            "report_json",
            "details_json",
            "attribution_json",
            "old_values_json",
            "new_values_json",
        )
        for key in parsed_keys:
            if key in payload and isinstance(payload[key], str) and payload[key]:
                raw = payload.pop(key)
                try:
                    payload[key.removesuffix("_json")] = json.loads(raw)
                except json.JSONDecodeError:
                    payload[key.removesuffix("_json")] = None
                    payload.setdefault("_json_errors", []).append(key)
            elif key in payload:
                payload.pop(key)
        return payload

    def insert_instance(
        self,
        instance: dict,
        products: list[dict],
        bars: dict[str, list[tuple]],
    ) -> None:
        columns = [
            "instance_id",
            "strategy_id",
            "strategy_name",
            "strategy_version",
            "strategy_specs_json",
            "config_json",
            "assumptions_json",
            "market",
            "symbols_json",
            "benchmark_json",
            "start_date",
            "initial_capital",
            "status",
            "processing_status",
            "last_processed_session",
            "last_successful_ingestion_at",
            "created_at",
            "updated_at",
            "engine_version",
            "engine_fingerprint",
            "engine_identity_json",
            "engine_revision",
            "dataset_version",
            "cash",
            "reserved_cash",
            "realized_pnl",
            "unrealized_pnl",
            "commissions",
            "slippage_cost",
            "equity",
            "positions_json",
            "strategy_state_json",
            "next_signal_sequence",
            "next_order_sequence",
            "next_execution_sequence",
            "last_error",
        ]
        values = [instance.get(column) for column in columns]
        placeholders = ",".join("?" for _ in columns)
        with self.transaction() as connection:
            connection.execute(
                f"INSERT INTO instances({','.join(columns)}) VALUES ({placeholders})",
                values,
            )
            connection.executemany(
                """
                INSERT INTO instance_symbols(instance_id, product_key, symbol, role)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        instance["instance_id"],
                        item["product_key"],
                        item["symbol"],
                        item["role"],
                    )
                    for item in products
                ],
            )
            rows = []
            for product_key, product_bars in bars.items():
                for row in product_bars:
                    rows.append(
                        (
                            instance["instance_id"],
                            product_key,
                            *row,
                        )
                    )
            connection.executemany(
                """
                INSERT INTO instance_market_bars(
                    instance_id, product_key, date,
                    open, high, low, close, volume,
                    source, first_seen_at, fingerprint
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def get_instance(self, instance_id: str):
        connection = self.connect()
        try:
            row = connection.execute(
                "SELECT * FROM instances WHERE instance_id = ?",
                (instance_id,),
            ).fetchone()
            return self._row_to_dict(row)
        finally:
            connection.close()

    def list_instances(self):
        connection = self.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM instances ORDER BY created_at DESC, instance_id DESC"
            ).fetchall()
            return [self._row_to_dict(row) for row in rows]
        finally:
            connection.close()

    def delete_archived_instances(self, instance_ids: list[str]):
        """Delete a batch and its dependent records in one transaction."""
        with self.transaction() as connection:
            for instance_id in instance_ids:
                result = connection.execute(
                    "DELETE FROM instances WHERE instance_id = ? AND status = 'archived'",
                    (instance_id,),
                )
                if result.rowcount != 1:
                    raise ValueError(f"Account {instance_id} is missing or not archived")

    def update_instance(self, instance_id: str, **changes):
        if not changes:
            return
        allowed = {
            "status",
            "processing_status",
            "last_processed_session",
            "last_successful_ingestion_at",
            "updated_at",
            "cash",
            "reserved_cash",
            "realized_pnl",
            "unrealized_pnl",
            "commissions",
            "slippage_cost",
            "equity",
            "positions_json",
            "strategy_state_json",
            "next_signal_sequence",
            "next_order_sequence",
            "next_execution_sequence",
            "last_error",
            "dataset_version",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"Unsupported instance fields: {sorted(unknown)}")
        assignments = ", ".join(f"{column} = ?" for column in changes)
        values = [
            canonical_json(value) if column.endswith("_json") and not isinstance(value, str) else value
            for column, value in changes.items()
        ]
        with self.transaction() as connection:
            connection.execute(
                f"UPDATE instances SET {assignments} WHERE instance_id = ?",
                [*values, instance_id],
            )

    def get_products(self, instance_id: str):
        connection = self.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM instance_symbols
                WHERE instance_id = ?
                ORDER BY role DESC, product_key
                """,
                (instance_id,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def load_market_bars(self, instance_id: str, through_date: str | None = None):
        connection = self.connect()
        try:
            if through_date is None:
                rows = connection.execute(
                    """
                    SELECT product_key, date, open, high, low, close, volume, source,
                           first_seen_at, fingerprint
                    FROM instance_market_bars
                    WHERE instance_id = ?
                    ORDER BY product_key, date
                    """,
                    (instance_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT product_key, date, open, high, low, close, volume, source,
                           first_seen_at, fingerprint
                    FROM instance_market_bars
                    WHERE instance_id = ? AND date <= ?
                    ORDER BY product_key, date
                    """,
                    (instance_id, through_date),
                ).fetchall()
            grouped: dict[str, list[dict]] = {}
            for row in rows:
                item = dict(row)
                grouped.setdefault(item.pop("product_key"), []).append(item)
            return grouped
        finally:
            connection.close()

    def product_latest_dates(self, instance_id: str):
        connection = self.connect()
        try:
            rows = connection.execute(
                """
                SELECT product_key, MAX(date) AS latest_date, COUNT(*) AS row_count
                FROM instance_market_bars
                WHERE instance_id = ?
                GROUP BY product_key
                """,
                (instance_id,),
            ).fetchall()
            return {row["product_key"]: dict(row) for row in rows}
        finally:
            connection.close()

    def session_dates(
        self,
        instance_id: str,
        *,
        benchmark_key: str | None = None,
        start_date: str = "",
        after_date: str | None = None,
    ):
        """Return unique ISO dates from start_date, strictly after any processed date."""
        # Give the index one lower bound, even when resuming far past the start.
        lower_bound = max(start_date, after_date or "")
        connection = self.connect()
        try:
            # Keep date deduplication independent of the host's temp directory.
            connection.execute("PRAGMA temp_store=MEMORY")
            rows = connection.execute(
                """
                SELECT DISTINCT b.date
                FROM instance_market_bars b
                WHERE b.instance_id=?
                  AND b.product_key IN (
                      SELECT product_key FROM instance_symbols
                      WHERE instance_id=? AND role='product'
                      UNION ALL SELECT ?
                  )
                  AND b.date >= ? AND b.date IS NOT ?
                """,
                (instance_id, instance_id, benchmark_key or None, lower_bound, after_date),
            )
            # Sort only the distinct dates, not every bar across all products.
            return sorted(row["date"] for row in rows)
        finally:
            connection.close()

    def products_with_bars_on_date(
        self,
        instance_id: str,
        trading_date: str,
    ):
        connection = self.connect()
        try:
            rows = connection.execute(
                """
                SELECT s.product_key
                FROM instance_symbols s
                JOIN instance_market_bars b
                  ON b.instance_id=s.instance_id
                 AND b.product_key=s.product_key
                 AND b.date=?
                WHERE s.instance_id=? AND s.role='product'
                """,
                (trading_date, instance_id),
            ).fetchall()
            return {row["product_key"] for row in rows}
        finally:
            connection.close()

    def sync_from_canonical(
        self,
        instance_id: str,
        canonical_database,
        products: list[dict],
        as_of_date: str | None = None,
        correction_lookback: int = 20,
    ):
        """Copy newly available canonical bars and audit revisions.

        Existing pinned rows are never overwritten. Rows not yet pinned are
        inserted, including holes that were missing on an earlier attempt.
        """
        canonical_database = Path(canonical_database).resolve()
        added = 0
        corrections = 0
        connection = self.connect()
        try:
            connection.execute(
                "ATTACH DATABASE ? AS market_source",
                (str(canonical_database),),
            )
            connection.execute("BEGIN IMMEDIATE")
            for product in products:
                product_key = product["product_key"]
                table = product["table_name"]
                quoted = table.replace('"', '""')
                exists = connection.execute(
                    "SELECT 1 FROM market_source.sqlite_master "
                    "WHERE type='table' AND name=?",
                    (table,),
                ).fetchone()
                if exists is None:
                    continue
                params: list = [instance_id, product_key, "canonical", utc_now()]
                where_parts = [
                    "Open IS NOT NULL",
                    "High IS NOT NULL",
                    "Low IS NOT NULL",
                    "Close IS NOT NULL",
                    "Volume IS NOT NULL",
                    "CAST(Open AS REAL) > 0",
                    "CAST(High AS REAL) > 0",
                    "CAST(Low AS REAL) > 0",
                    "CAST(Close AS REAL) > 0",
                    "CAST(Volume AS REAL) >= 0",
                    "CAST(High AS REAL) + 1e-12 >= CAST(Open AS REAL)",
                    "CAST(High AS REAL) + 1e-12 >= CAST(Close AS REAL)",
                    "CAST(Low AS REAL) - 1e-12 <= CAST(Open AS REAL)",
                    "CAST(Low AS REAL) - 1e-12 <= CAST(Close AS REAL)",
                    "CAST(High AS REAL) + 1e-12 >= CAST(Low AS REAL)",
                ]
                if as_of_date:
                    where_parts.append("date(substr(Date, 1, 10)) <= ?")
                    params.append(as_of_date)
                before = connection.total_changes
                connection.execute(
                    f"""
                    INSERT OR IGNORE INTO instance_market_bars(
                        instance_id, product_key, date,
                        open, high, low, close, volume,
                        source, first_seen_at, fingerprint
                    )
                    SELECT ?, ?, date(substr(Date, 1, 10)),
                           CAST(Open AS REAL), CAST(High AS REAL),
                           CAST(Low AS REAL), CAST(Close AS REAL),
                           CAST(Volume AS REAL), ?, ?, ''
                    FROM market_source."{quoted}"
                    WHERE {' AND '.join(where_parts)}
                    """,
                    params,
                )
                added += connection.total_changes - before
                missing_fingerprints = connection.execute(
                    """
                    SELECT date, open, high, low, close, volume
                    FROM instance_market_bars
                    WHERE instance_id=? AND product_key=? AND fingerprint=''
                    """,
                    (instance_id, product_key),
                ).fetchall()
                if missing_fingerprints:
                    connection.executemany(
                        """
                        UPDATE instance_market_bars
                        SET fingerprint=?
                        WHERE instance_id=? AND product_key=? AND date=?
                        """,
                        [
                            (
                                _bar_fingerprint(dict(row)),
                                instance_id,
                                product_key,
                                row["date"],
                            )
                            for row in missing_fingerprints
                        ],
                    )

                # Compare the most recent overlapping provider bars with the
                # immutable snapshot. Revisions are recorded but never applied
                # to an already-created forward-testing account.
                recent = connection.execute(
                    f"""
                    SELECT date(substr(Date, 1, 10)) AS date,
                           CAST(Open AS REAL) AS open,
                           CAST(High AS REAL) AS high,
                           CAST(Low AS REAL) AS low,
                           CAST(Close AS REAL) AS close,
                           CAST(Volume AS REAL) AS volume
                    FROM market_source."{quoted}"
                    ORDER BY Date DESC
                    LIMIT ?
                    """,
                    (int(correction_lookback),),
                ).fetchall()
                for provider_bar in recent:
                    pinned = connection.execute(
                        """
                        SELECT open, high, low, close, volume
                        FROM instance_market_bars
                        WHERE instance_id = ? AND product_key = ? AND date = ?
                        """,
                        (instance_id, product_key, provider_bar["date"]),
                    ).fetchone()
                    if pinned is None:
                        continue
                    old_values = {
                        key: float(pinned[key])
                        for key in ("open", "high", "low", "close", "volume")
                    }
                    new_values = {
                        key: float(provider_bar[key])
                        for key in ("open", "high", "low", "close", "volume")
                    }
                    if any(
                        abs(old_values[key] - new_values[key]) > 1e-8
                        for key in old_values
                    ):
                        cursor = connection.execute(
                            """
                            INSERT OR IGNORE INTO market_corrections(
                                instance_id, product_key, date,
                                old_values_json, new_values_json,
                                detected_at, policy, resolved
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                            """,
                            (
                                instance_id,
                                product_key,
                                provider_bar["date"],
                                canonical_json(old_values),
                                canonical_json(new_values),
                                utc_now(),
                                "preserve_original_processed_data",
                            ),
                        )
                        corrections += cursor.rowcount
            connection.commit()
            return {"rows_added": added, "corrections_detected": corrections}
        except Exception:
            connection.rollback()
            raise
        finally:
            try:
                connection.execute("DETACH DATABASE market_source")
            except sqlite3.Error:
                pass
            connection.close()

    def engine_upgrades(self, instance_id):
        with closing(self.connect()) as db:
            return [self._row_to_dict(row) for row in db.execute(
                "SELECT * FROM instance_engine_upgrades WHERE instance_id=? ORDER BY revision", (instance_id,))]

    def engine_boundary(self, instance_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT effective_after FROM instance_engine_upgrades "
                             "WHERE instance_id=? ORDER BY revision DESC LIMIT 1", (instance_id,)).fetchone()
            return row[0] if row else None

    def plan_engine_upgrade(self, instance_id):
        from .upgrade import plan
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            return plan(self, db, instance_id)

    def _backup(self, event_id):
        directory = self.database_path.parent / "backups" / "engine-upgrades"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{event_id}.db"
        path.touch(exist_ok=False)
        # The caller holds the writer reservation. A second connection sees the committed WAL.
        with closing(self.connect()) as source, closing(sqlite3.connect(path)) as destination:
            source.backup(destination)
            if destination.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Backup integrity check failed")
        with path.open("rb") as file:
            return dict(path=str(path), sha256=hashlib.file_digest(file, "sha256").hexdigest())

    def apply_engine_upgrade(self, instance_id, *, confirmed, reason, transition_id, expected_checkpoint,
                             expected_old_fingerprint, expected_new_fingerprint):
        from . import compatibility, upgrade
        if confirmed is not True or not isinstance(reason, str) or not reason.strip():
            raise ValueError("Explicit confirmation and reason are required")
        request = dict(transition_id=transition_id, old_fingerprint=expected_old_fingerprint,
                       new_fingerprint=expected_new_fingerprint, expected_checkpoint=expected_checkpoint)
        with self.transaction() as db:
            previous = db.execute("SELECT * FROM instance_engine_upgrades WHERE instance_id=? "
                                  "ORDER BY revision DESC LIMIT 1", (instance_id,)).fetchone()
            if previous:
                details = json.loads(previous["details_json"])
                if details["request"] == request and details["reason"] == reason:
                    return dict(instance_id=instance_id, applied=False, event_id=previous["event_id"])
            review = upgrade.plan(self, db, instance_id)
            if not review["can_upgrade"]:
                raise ValueError(review["reason"])
            if any(review[key] != value for key, value in request.items()):
                raise ValueError("Invalid or stale upgrade plan. Review the account again.")
            event_id = uuid.uuid4().hex
            backup = self._backup(event_id)
            identity = compatibility.current_identity()
            revision = db.execute("SELECT engine_revision FROM instances WHERE instance_id=?",
                                  (instance_id,)).fetchone()[0] + 1
            details = dict(request=request, reason=reason, actor="confirmed operator", confirmed=True,
                           review=review, target=identity, backup=backup,
                           old_components={**compatibility._COMPONENTS, compatibility.STOCK: compatibility.OLD_STOCK})
            db.execute("""UPDATE instances SET engine_version=?, engine_fingerprint=?,
                          engine_identity_json=?, engine_revision=? WHERE instance_id=?""",
                       (identity["version"], identity["fingerprint"], canonical_json(identity), revision, instance_id))
            db.execute("""INSERT INTO instance_engine_upgrades
                          (instance_id, revision, event_id, recorded_at, effective_after, details_json)
                          VALUES (?,?,?,?,?,?)""",
                       (instance_id, revision, event_id, utc_now(), review["effective_after"], canonical_json(details)))
            return dict(instance_id=instance_id, applied=True, event_id=event_id)

    def claim_session(
        self,
        instance_id: str,
        trading_date: str,
        owner: str,
        *,
        expected: dict | None = None,
    ):
        now = utc_now()
        stale_before = (
            datetime.now(timezone.utc)
            - timedelta(minutes=STALE_PROCESSING_MINUTES)
        ).isoformat(timespec="microseconds")
        with self.transaction() as connection:
            account = connection.execute("SELECT * FROM instances WHERE instance_id=?", (instance_id,)).fetchone()
            if account["engine_revision"] and expected is None:
                raise RuntimeError("Engine revision required for an upgraded account")
            if expected is not None and (account["status"] != "active" or any(
                account[k] != expected[k] for k in ("engine_fingerprint", "engine_version", "engine_revision",
                                                   "last_processed_session")
            ) or json.loads(account["strategy_specs_json"]) != expected["strategy_specs"]):
                raise RuntimeError("Account or engine changed before session claim")
            row = connection.execute(
                "SELECT * FROM sessions WHERE instance_id = ? AND trading_date = ?",
                (instance_id, trading_date),
            ).fetchone()
            if row is not None and row["status"] == "completed":
                return False, self._row_to_dict(row)
            if (
                row is not None
                and row["status"] == "processing"
                and row["updated_at"] > stale_before
                and row["processing_owner"] != owner
            ):
                raise RuntimeError(
                    f"Session {trading_date} is already being processed by "
                    f"{row['processing_owner']}"
                )
            attempt = 1 if row is None else int(row["attempt_count"]) + 1
            connection.execute(
                """
                INSERT INTO sessions(
                    instance_id, trading_date, status, attempt_count,
                    processing_owner, started_at, updated_at, claim_revision, claim_fingerprint
                ) VALUES (?, ?, 'processing', ?, ?, ?, ?, ?, ?)
                ON CONFLICT(instance_id, trading_date) DO UPDATE SET
                    status='processing',
                    attempt_count=excluded.attempt_count,
                    processing_owner=excluded.processing_owner,
                    claim_revision=excluded.claim_revision,
                    claim_fingerprint=excluded.claim_fingerprint,
                    started_at=excluded.started_at,
                    updated_at=excluded.updated_at,
                    error=NULL
                """,
                (instance_id, trading_date, attempt, owner, now, now, account["engine_revision"], account["engine_fingerprint"]),
            )
            connection.execute(
                """
                UPDATE instances
                SET processing_status='validating_data', updated_at=?, last_error=NULL
                WHERE instance_id=?
                """,
                (now, instance_id),
            )
            row = connection.execute(
                "SELECT * FROM sessions WHERE instance_id = ? AND trading_date = ?",
                (instance_id, trading_date),
            ).fetchone()
            return True, self._row_to_dict(row)

    @staticmethod
    def _require_owner(connection, instance_id, trading_date, owner):
        # Caller holds BEGIN IMMEDIATE through the entire subsequent write.
        claimed = connection.execute(
            """SELECT 1 FROM sessions s JOIN instances i USING(instance_id)
               WHERE instance_id=? AND trading_date=? AND s.status='processing' AND processing_owner=?
               AND s.claim_revision=i.engine_revision AND s.claim_fingerprint=i.engine_fingerprint""",
            (instance_id, trading_date, owner),
        ).fetchone()
        if not claimed:
            raise RuntimeError("Session claim expired or was replaced")

    def session_phase(self, instance_id, trading_date, owner, phase):
        with self.transaction() as connection:
            self._require_owner(connection, instance_id, trading_date, owner)
            now = utc_now()
            connection.execute("UPDATE sessions SET updated_at=? WHERE instance_id=? AND trading_date=?",
                               (now, instance_id, trading_date))
            connection.execute("UPDATE instances SET processing_status=?, updated_at=? WHERE instance_id=?",
                               (phase, now, instance_id))

    def mark_session(
        self,
        instance_id: str,
        trading_date: str,
        status: str,
        *,
        owner: str,
        error: str | None = None,
        processing_status: str | None = None,
    ):
        now = utc_now()
        with self.transaction() as connection:
            self._require_owner(connection, instance_id, trading_date, owner)
            connection.execute(
                """
                UPDATE sessions
                SET status=?, error=?, updated_at=?,
                    completed_at=CASE WHEN ?='completed' THEN ? ELSE completed_at END
                WHERE instance_id=? AND trading_date=?
                """,
                (status, error, now, status, now, instance_id, trading_date),
            )
            connection.execute(
                """
                UPDATE instances
                SET processing_status=?, updated_at=?, last_error=?
                WHERE instance_id=?
                """,
                (
                    processing_status or status,
                    now,
                    error,
                    instance_id,
                ),
            )

    def commit_session(
        self,
        instance_id: str,
        trading_date: str,
        *,
        owner: str,
        signals: list[dict],
        orders: list[dict],
        order_events: list[dict],
        executions: list[dict],
        snapshot: dict,
        positions: list[dict],
        report: dict,
        instance_updates: dict,
        processing_ms: float,
        data_timestamp: str | None,
    ):
        now = utc_now()
        with self.transaction() as connection:
            self._require_owner(connection, instance_id, trading_date, owner)
            for item in signals:
                connection.execute(
                    """
                    INSERT INTO signals(
                        signal_id, instance_id, trading_date, created_at,
                        strategy_id, strategy_name, strategy_version, order_phase,
                        product_key, symbol, side, tag, reference_price,
                        requested_size, requested_quantity, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["signal_id"],
                        instance_id,
                        trading_date,
                        item["created_at"],
                        item["strategy_id"],
                        item["strategy_name"],
                        item["strategy_version"],
                        item.get("order_phase"),
                        item["product_key"],
                        item["symbol"],
                        item["side"],
                        item["tag"],
                        _finite_number(item.get("reference_price")),
                        _finite_number(item.get("requested_size")),
                        item.get("requested_quantity"),
                        canonical_json(item.get("payload") or {}),
                    ),
                )

            for item in orders:
                connection.execute(
                    """
                    INSERT INTO orders(
                        order_id, signal_id, instance_id, trading_date,
                        created_at, submitted_at, finalized_at,
                        strategy_id, strategy_name, strategy_version, order_phase,
                        product_key, symbol, side, order_type, tag,
                        reference_price, requested_size, requested_quantity,
                        approved_quantity, filled_quantity, status, reason,
                        fill_price, execution_timing, risk_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["order_id"],
                        item["signal_id"],
                        instance_id,
                        trading_date,
                        item["created_at"],
                        item.get("submitted_at"),
                        item.get("finalized_at"),
                        item["strategy_id"],
                        item["strategy_name"],
                        item["strategy_version"],
                        item.get("order_phase"),
                        item["product_key"],
                        item["symbol"],
                        item["side"],
                        item["order_type"],
                        item["tag"],
                        _finite_number(item.get("reference_price")),
                        _finite_number(item.get("requested_size")),
                        item.get("requested_quantity"),
                        item.get("approved_quantity"),
                        int(item.get("filled_quantity") or 0),
                        item["status"],
                        item.get("reason"),
                        _finite_number(item.get("fill_price")),
                        item["execution_timing"],
                        canonical_json(item.get("risk") or {}),
                    ),
                )

            connection.executemany(
                """
                INSERT INTO order_events(order_id, event_type, occurred_at, details_json)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        item["order_id"],
                        item["event_type"],
                        item["occurred_at"],
                        canonical_json(item.get("details") or {}),
                    )
                    for item in order_events
                ],
            )

            for item in executions:
                connection.execute(
                    """
                    INSERT INTO executions(
                        execution_id, order_id, signal_id, instance_id, trading_date,
                        executed_at, strategy_id, strategy_name, strategy_version,
                        order_phase, product_key, symbol, side, quantity,
                        quoted_price, fill_price, gross_value, commission,
                        stamp_duty, slippage_cost, cash_flow, realized_pnl_delta
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["execution_id"],
                        item["order_id"],
                        item["signal_id"],
                        instance_id,
                        trading_date,
                        item["executed_at"],
                        item["strategy_id"],
                        item["strategy_name"],
                        item["strategy_version"],
                        item.get("order_phase"),
                        item["product_key"],
                        item["symbol"],
                        item["side"],
                        int(item["quantity"]),
                        float(item["quoted_price"]),
                        float(item["fill_price"]),
                        float(item["gross_value"]),
                        float(item["commission"]),
                        float(item["stamp_duty"]),
                        float(item["slippage_cost"]),
                        float(item["cash_flow"]),
                        float(item["realized_pnl_delta"]),
                    ),
                )

            connection.execute(
                """
                INSERT INTO snapshots(
                    instance_id, trading_date, data_timestamp,
                    start_equity, ending_equity, cash, position_value,
                    daily_pnl, daily_return, realized_pnl, unrealized_pnl,
                    cumulative_commissions, cumulative_slippage,
                    open_positions, trades, exposure, drawdown,
                    cumulative_return, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    instance_id,
                    trading_date,
                    data_timestamp,
                    float(snapshot["start_equity"]),
                    float(snapshot["ending_equity"]),
                    float(snapshot["cash"]),
                    float(snapshot["position_value"]),
                    float(snapshot["daily_pnl"]),
                    float(snapshot["daily_return"]),
                    float(snapshot["realized_pnl"]),
                    float(snapshot["unrealized_pnl"]),
                    float(snapshot["cumulative_commissions"]),
                    float(snapshot["cumulative_slippage"]),
                    int(snapshot["open_positions"]),
                    int(snapshot["trades"]),
                    float(snapshot["exposure"]),
                    float(snapshot["drawdown"]),
                    float(snapshot["cumulative_return"]),
                    canonical_json(snapshot.get("payload") or {}),
                ),
            )
            for item in positions:
                connection.execute(
                    """
                    INSERT INTO position_snapshots(
                        instance_id, trading_date, product_key, symbol,
                        quantity, average_entry_price, valuation_price,
                        market_value, unrealized_pnl, realized_pnl,
                        attribution_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        instance_id,
                        trading_date,
                        item["product_key"],
                        item["symbol"],
                        int(item["quantity"]),
                        float(item["average_entry_price"]),
                        float(item["valuation_price"]),
                        float(item["market_value"]),
                        float(item["unrealized_pnl"]),
                        float(item["realized_pnl"]),
                        canonical_json(item.get("attribution") or []),
                    ),
                )

            if any(key.startswith("engine_") for key in instance_updates):
                raise ValueError("Engine changes require a reviewed upgrade")
            updates = dict(instance_updates)
            updates["updated_at"] = now
            assignments = ", ".join(f"{key}=?" for key in updates)
            values = [
                canonical_json(value)
                if key.endswith("_json") and not isinstance(value, str)
                else value
                for key, value in updates.items()
            ]
            connection.execute(
                f"UPDATE instances SET {assignments} WHERE instance_id=?",
                [*values, instance_id],
            )
            connection.execute(
                """
                UPDATE sessions
                SET status='completed', completed_at=?, updated_at=?,
                    processing_ms=?, data_timestamp=?, error=NULL,
                    report_json=?, processing_owner=NULL
                WHERE instance_id=? AND trading_date=?
                """,
                (
                    now,
                    now,
                    float(processing_ms),
                    data_timestamp,
                    canonical_json(report),
                    instance_id,
                    trading_date,
                ),
            )
            return True

    def get_session(self, instance_id: str, trading_date: str):
        connection = self.connect()
        try:
            row = connection.execute(
                "SELECT * FROM sessions WHERE instance_id=? AND trading_date=?",
                (instance_id, trading_date),
            ).fetchone()
            return self._row_to_dict(row)
        finally:
            connection.close()

    def list_sessions(self, instance_id: str):
        connection = self.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM sessions
                WHERE instance_id=?
                ORDER BY trading_date
                """,
                (instance_id,),
            ).fetchall()
            return [self._row_to_dict(row) for row in rows]
        finally:
            connection.close()

    def list_signals(self, instance_id: str, trading_date: str | None = None):
        return self._list_records(
            "signals",
            instance_id,
            trading_date,
            "trading_date, signal_id",
        )

    def list_orders(
        self,
        instance_id: str,
        trading_date: str | None = None,
        status: str | None = None,
    ):
        rows = self._list_records(
            "orders",
            instance_id,
            trading_date,
            "trading_date, created_at, order_id",
        )
        if status:
            rows = [row for row in rows if row["status"] == status]
        return rows

    def list_order_events(self, instance_id: str):
        connection = self.connect()
        try:
            rows = connection.execute(
                """
                SELECT e.*
                FROM order_events e
                JOIN orders o ON o.order_id=e.order_id
                WHERE o.instance_id=?
                ORDER BY e.event_id
                """,
                (instance_id,),
            ).fetchall()
            return [self._row_to_dict(row) for row in rows]
        finally:
            connection.close()

    def list_executions(self, instance_id: str, trading_date: str | None = None):
        return self._list_records(
            "executions",
            instance_id,
            trading_date,
            "trading_date, executed_at, execution_id",
        )

    def list_snapshots(self, instance_id: str):
        return self._list_records(
            "snapshots",
            instance_id,
            None,
            "trading_date",
        )

    def list_position_snapshots(
        self,
        instance_id: str,
        trading_date: str | None = None,
    ):
        return self._list_records(
            "position_snapshots",
            instance_id,
            trading_date,
            "trading_date, product_key",
        )

    def _list_records(
        self,
        table: str,
        instance_id: str,
        trading_date: str | None,
        order_by: str,
    ):
        connection = self.connect()
        try:
            if trading_date is None:
                rows = connection.execute(
                    f"SELECT * FROM {table} WHERE instance_id=? ORDER BY {order_by}",
                    (instance_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    f"SELECT * FROM {table} WHERE instance_id=? AND trading_date=? "
                    f"ORDER BY {order_by}",
                    (instance_id, trading_date),
                ).fetchall()
            return [self._row_to_dict(row) for row in rows]
        finally:
            connection.close()

    def list_corrections(self, instance_id: str):
        connection = self.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM market_corrections
                WHERE instance_id=?
                ORDER BY detected_at DESC, correction_id DESC
                """,
                (instance_id,),
            ).fetchall()
            return [self._row_to_dict(row) for row in rows]
        finally:
            connection.close()

    def create_ingestion_run(self, market: str, provider: str):
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                INSERT INTO ingestion_runs(market, provider, started_at, status)
                VALUES (?, ?, ?, 'running')
                """,
                (market, provider, utc_now()),
            )
            return int(cursor.lastrowid)

    def finish_ingestion_run(
        self,
        ingestion_run_id: int,
        *,
        status: str,
        symbols_total: int,
        symbols_updated: int,
        rows_added: int,
        latest_market_timestamp: str | None,
        message: str | None,
    ):
        with self.transaction() as connection:
            connection.execute(
                """
                UPDATE ingestion_runs
                SET finished_at=?, status=?, symbols_total=?, symbols_updated=?,
                    rows_added=?, latest_market_timestamp=?, message=?
                WHERE ingestion_run_id=?
                """,
                (
                    utc_now(),
                    status,
                    int(symbols_total),
                    int(symbols_updated),
                    int(rows_added),
                    latest_market_timestamp,
                    message,
                    int(ingestion_run_id),
                ),
            )

    def upsert_ingestion_product(
        self,
        *,
        market: str,
        product_key: str,
        symbol: str,
        provider: str,
        last_available_date: str | None,
        last_successful_ingestion: str | None,
        row_count: int,
        error: str | None,
    ):
        now = utc_now()
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO ingestion_products(
                    market, product_key, symbol, provider,
                    last_available_date, last_successful_ingestion,
                    row_count, last_error, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(market, product_key) DO UPDATE SET
                    symbol=excluded.symbol,
                    provider=excluded.provider,
                    last_available_date=COALESCE(excluded.last_available_date,
                        ingestion_products.last_available_date),
                    last_successful_ingestion=COALESCE(
                        excluded.last_successful_ingestion,
                        ingestion_products.last_successful_ingestion
                    ),
                    row_count=CASE WHEN excluded.row_count > 0
                        THEN excluded.row_count ELSE ingestion_products.row_count END,
                    last_error=excluded.last_error,
                    updated_at=excluded.updated_at
                """,
                (
                    market,
                    product_key,
                    symbol,
                    provider,
                    last_available_date,
                    last_successful_ingestion,
                    int(row_count),
                    error,
                    now,
                ),
            )

    def list_ingestion_runs(self, limit: int = 50, market: str | None = None):
        connection = self.connect()
        try:
            if market:
                rows = connection.execute(
                    "SELECT * FROM ingestion_runs WHERE market=? ORDER BY ingestion_run_id DESC LIMIT ?",
                    (market, int(limit)),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM ingestion_runs ORDER BY ingestion_run_id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def list_ingestion_products(self, market: str | None = None):
        connection = self.connect()
        try:
            if market:
                rows = connection.execute(
                    "SELECT * FROM ingestion_products WHERE market=? ORDER BY product_key",
                    (market,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM ingestion_products ORDER BY market, product_key"
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def clone_instance(self, source_id: str, target_instance: dict):
        """Deep-copy one account and all of its records under a new ID."""
        source = self.get_instance(source_id)
        if source is None:
            raise KeyError(source_id)
        products = self.get_products(source_id)
        columns = [
            "instance_id",
            "strategy_id",
            "strategy_name",
            "strategy_version",
            "strategy_specs_json",
            "config_json",
            "assumptions_json",
            "market",
            "symbols_json",
            "benchmark_json",
            "start_date",
            "initial_capital",
            "status",
            "processing_status",
            "last_processed_session",
            "last_successful_ingestion_at",
            "created_at",
            "updated_at",
            "engine_version",
            "engine_fingerprint",
            "engine_identity_json",
            "engine_revision",
            "dataset_version",
            "cash",
            "reserved_cash",
            "realized_pnl",
            "unrealized_pnl",
            "commissions",
            "slippage_cost",
            "equity",
            "positions_json",
            "strategy_state_json",
            "next_signal_sequence",
            "next_order_sequence",
            "next_execution_sequence",
            "last_error",
        ]
        overrides = dict(target_instance)
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            source_row = connection.execute(
                "SELECT * FROM instances WHERE instance_id=?",
                (source_id,),
            ).fetchone()
            values = [
                overrides.get(column, source_row[column])
                for column in columns
            ]
            connection.execute(
                f"INSERT INTO instances({','.join(columns)}) "
                f"VALUES ({','.join('?' for _ in columns)})",
                values,
            )
            target_id = target_instance["instance_id"]
            connection.execute(
                """INSERT INTO instance_engine_upgrades
                   SELECT ?, revision, event_id, recorded_at, effective_after, details_json
                   FROM instance_engine_upgrades WHERE instance_id=?""", (target_id, source_id))
            connection.executemany(
                """
                INSERT INTO instance_symbols(instance_id, product_key, symbol, role)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (target_id, item["product_key"], item["symbol"], item["role"])
                    for item in products
                ],
            )

            connection.execute(
                """
                INSERT INTO instance_market_bars(
                    instance_id, product_key, date, open, high, low, close, volume,
                    source, first_seen_at, fingerprint
                )
                SELECT ?, product_key, date, open, high, low, close, volume,
                       source, first_seen_at, fingerprint
                FROM instance_market_bars WHERE instance_id=?
                """,
                (target_id, source_id),
            )

            def load(table):
                return connection.execute(
                    f"SELECT * FROM {table} WHERE instance_id=? "
                    + (
                        "ORDER BY trading_date, signal_id"
                        if table == "signals"
                        else "ORDER BY trading_date, created_at, order_id"
                        if table == "orders"
                        else "ORDER BY trading_date, execution_id"
                        if table == "executions"
                        else "ORDER BY trading_date, product_key"
                        if table == "position_snapshots"
                        else "ORDER BY trading_date"
                    ),
                    (source_id,),
                ).fetchall()

            signals = [dict(row) for row in load("signals")]
            orders = [dict(row) for row in load("orders")]
            executions = [dict(row) for row in load("executions")]
            snapshots = [dict(row) for row in load("snapshots")]
            positions = [dict(row) for row in load("position_snapshots")]
            sessions = load("sessions")
            events = connection.execute(
                """
                SELECT e.* FROM order_events e
                JOIN orders o ON o.order_id=e.order_id
                WHERE o.instance_id=?
                ORDER BY e.event_id
                """,
                (source_id,),
            ).fetchall()

            def remap(value):
                return (
                    value.replace(source_id, target_id)
                    if isinstance(value, str)
                    else value
                )

            for row in signals:
                row["instance_id"] = target_id
                row["signal_id"] = remap(row["signal_id"])
                connection.execute(
                    f"INSERT INTO signals({','.join(row)}) "
                    f"VALUES ({','.join('?' for _ in row)})",
                    list(row.values()),
                )
            for row in orders:
                row["instance_id"] = target_id
                row["signal_id"] = remap(row["signal_id"])
                row["order_id"] = remap(row["order_id"])
                connection.execute(
                    f"INSERT INTO orders({','.join(row)}) "
                    f"VALUES ({','.join('?' for _ in row)})",
                    list(row.values()),
                )
            for row in executions:
                row["instance_id"] = target_id
                row["signal_id"] = remap(row["signal_id"])
                row["order_id"] = remap(row["order_id"])
                row["execution_id"] = remap(row["execution_id"])
                connection.execute(
                    f"INSERT INTO executions({','.join(row)}) "
                    f"VALUES ({','.join('?' for _ in row)})",
                    list(row.values()),
                )
            for row in events:
                payload = dict(row)
                payload.pop("event_id", None)
                payload["order_id"] = remap(payload["order_id"])
                if isinstance(payload.get("details_json"), str):
                    payload["details_json"] = remap(payload["details_json"])
                connection.execute(
                    f"INSERT INTO order_events({','.join(payload)}) "
                    f"VALUES ({','.join('?' for _ in payload)})",
                    list(payload.values()),
                )
            for row in snapshots:
                row["instance_id"] = target_id
                connection.execute(
                    f"INSERT INTO snapshots({','.join(row)}) "
                    f"VALUES ({','.join('?' for _ in row)})",
                    list(row.values()),
                )
            for row in positions:
                row["instance_id"] = target_id
                connection.execute(
                    f"INSERT INTO position_snapshots({','.join(row)}) "
                    f"VALUES ({','.join('?' for _ in row)})",
                    list(row.values()),
                )
            for row in sessions:
                payload = dict(row)
                payload["instance_id"] = target_id
                if isinstance(payload.get("report_json"), str):
                    payload["report_json"] = remap(payload["report_json"])
                connection.execute(
                    f"INSERT INTO sessions({','.join(payload)}) "
                    f"VALUES ({','.join('?' for _ in payload)})",
                    list(payload.values()),
                )
            corrections = connection.execute(
                """
                SELECT product_key, date, old_values_json, new_values_json,
                       detected_at, policy, resolved
                FROM market_corrections
                WHERE instance_id=?
                ORDER BY correction_id
                """,
                (source_id,),
            ).fetchall()
            connection.executemany(
                """
                INSERT OR IGNORE INTO market_corrections(
                    instance_id, product_key, date, old_values_json,
                    new_values_json, detected_at, policy, resolved
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        target_id,
                        row["product_key"],
                        row["date"],
                        row["old_values_json"],
                        row["new_values_json"],
                        row["detected_at"],
                        row["policy"],
                        row["resolved"],
                    )
                    for row in corrections
                ],
            )
            connection.commit()
            return target_id
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

