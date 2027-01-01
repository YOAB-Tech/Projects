"""Verified corporate-action snapshots and a deterministic gross cash-dividend ledger.

Prices used for execution must be unadjusted. Snapshots are captured separately
from bars; their through date describes retrieval coverage, not proof of vintage.
No network, filesystem writes, or vendor credentials are needed in trial loops.
"""
from __future__ import annotations

from collections import deque
from contextlib import closing, contextmanager
from bisect import bisect_left
import heapq
from dataclasses import asdict, dataclass, replace
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

import numpy as np
import pandas as pd

FIELDS = ("ts_code,div_proc,stk_div,cash_div_tax,record_date,ex_date,"
          "pay_date,div_listdate,imp_ann_date")
PRICE_COLUMNS = ["Open", "High", "Low", "Close"]
ZERO = Decimal("0")
SCHEMA_VERSION = 1
# Narrow, announcement-verified resolutions for ambiguous TuShare rows.
# Match the entire observed set; any new conflict fails closed.
# Retail gross entitlement, not a weighted exchange ex-price or tax amount.
VERIFIED_CASH_RESOLUTIONS = {
    # SSE implementation announcement 2024-040: minority shareholders 0.3158.
    "600989.SH:2024-07-23:2024-07-24": ({Decimal("0.265"), Decimal("0.3158")}, Decimal("0.3158")),
    # CNINFO 1221573964: 0.4 ordinary + 1.0 special = 1.4, not 2.8.
    "002352.SZ:2024-11-06:2024-11-07": ({Decimal("0.4"), Decimal("1"), Decimal("1.4")}, Decimal("1.4")),
    # CNINFO 1223543249: 0.98169 annual + 0.35 special = 1.33169.
    "603259.SH:2025-05-20:2025-05-21": ({Decimal("0.35"), Decimal("0.98169")}, Decimal("1.33169")),
}
COVERAGE_START = '2000-01-01'


class CoverageError(ValueError):
    pass


def today_china():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def canonical_symbol(value):
    code = str(value).strip().upper().replace(".SS", ".SH")
    if not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", code):
        raise ValueError("Invalid mainland equity symbol")
    return code


def iso(value, *, optional=False):
    if value is None or pd.isna(value) or str(value).strip() == "":
        if optional:
            return None
        raise ValueError("Missing corporate-action date")
    text = str(value).strip()
    if re.fullmatch(r"[0-9]{8}", text):
        return datetime.strptime(text, "%Y%m%d").date().isoformat()
    return date.fromisoformat(str(pd.Timestamp(value).date())).isoformat()


def decimal(value, *, optional=False):
    if value is None or pd.isna(value):
        if optional:
            return ZERO
        raise ValueError("Missing corporate-action quantity")
    result = Decimal(str(value))
    if not result.is_finite() or result < 0:
        raise ValueError("Invalid corporate-action quantity")
    return result


@dataclass(frozen=True)
class Action:
    code: str
    record_date: str
    ex_date: str
    pay_date: str | None
    listing_date: str | None
    announcement_date: str
    cash_per_share: str
    bonus_per_share: str

    @property
    def event_id(self):
        return f"{self.code}:{self.record_date}:{self.ex_date}"

    @property
    def cash(self):
        return decimal(self.cash_per_share)

    @property
    def bonus(self):
        return decimal(self.bonus_per_share)


def normalize_events(frame, code, *, through=None):
    """Only implemented events. Same-record duplicates collapse, conflicts fail."""
    code = canonical_symbol(code)
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("Invalid TuShare dividend response")
    if frame.empty:
        return ()
    if not set(FIELDS.split(",")).issubset(frame.columns):
        raise ValueError("Incomplete TuShare dividend fields")
    cutoff = iso(through) if through is not None else None
    groups = {}
    for row in frame.to_dict("records"):
        if row["div_proc"] != "实施":
            continue
        if canonical_symbol(row["ts_code"]) != code:
            raise ValueError("Dividend response contains wrong symbol")
        record = iso(row["record_date"])
        if record < COVERAGE_START:
            continue
        announced = iso(row["imp_ann_date"])
        if cutoff and announced > cutoff:
            continue
        cash = decimal(row["cash_div_tax"], optional=True)
        bonus = decimal(row["stk_div"], optional=True)
        if cash == bonus == ZERO:
            continue
        ex = iso(row["ex_date"])
        pay = iso(row["pay_date"], optional=not cash)
        listing = iso(row["div_listdate"], optional=not bonus)
        if not announced <= record < ex or (cash and pay < ex) or (bonus and listing < ex):
            raise ValueError(f"Inconsistent corporate-action dates for {code} on {record}")
        item = Action(code, record, ex, pay, listing, announced,
                      str(cash.normalize()), str(bonus.normalize()))
        groups.setdefault(item.event_id, set()).add(item)
    events = []
    for event_id, candidates in groups.items():
        # Duplicate economics with corrected implementation timestamps are one
        # event; conservatively use the later verified announcement date.
        latest = max(candidates, key=lambda item: item.announcement_date)
        economics = {(e.cash, e.bonus, e.pay_date, e.listing_date) for e in candidates}
        if len(economics) > 1:
            amounts = {e.cash for e in candidates}
            other = {(e.bonus, e.pay_date, e.listing_date) for e in candidates}
            reviewed = VERIFIED_CASH_RESOLUTIONS.get(event_id)
            if reviewed is None or amounts != reviewed[0] or len(other) != 1 or latest.bonus:
                raise ValueError(f"Conflicting corporate actions: {event_id}")
            latest = replace(latest, cash_per_share=str(reviewed[1].normalize()))
        events.append(latest)
    return tuple(sorted(events, key=lambda item: (item.record_date, item.event_id)))


@dataclass(frozen=True)
class ActionSnapshot:
    code: str
    through: str
    events: tuple[Action, ...]
    observed_at: str | None = None

    def to_dict(self):
        return {"schema": SCHEMA_VERSION, "code": self.code, "through": self.through,
                "observed_at": self.observed_at,
                "events": [asdict(event) for event in self.events]}

    @classmethod
    def from_dict(cls, payload):
        if payload.get("schema") != SCHEMA_VERSION:
            raise ValueError("Unsupported corporate-action snapshot schema")
        result = cls(canonical_symbol(payload["code"]), iso(payload["through"]),
                     tuple(Action(**item) for item in payload["events"]),
                     payload.get("observed_at"))
        # Serialized records must pass the same semantic validation as vendor rows.
        records = pd.DataFrame([dict(ts_code=e.code, div_proc="实施", stk_div=e.bonus_per_share,
                              cash_div_tax=e.cash_per_share, record_date=e.record_date,
                              ex_date=e.ex_date, pay_date=e.pay_date, div_listdate=e.listing_date,
                              imp_ann_date=e.announcement_date) for e in result.events])
        if normalize_events(records, result.code, through=result.through) != result.events:
            raise ValueError("Noncanonical corporate-action snapshot")
        return result

    @property
    def digest(self):
        return sha256(_json(self.to_dict()).encode()).hexdigest()


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def cache_file(raw_database):
    raw = Path(raw_database)
    return raw.with_name(raw.stem + ".actions.sqlite")


def save_snapshot(raw_database, snapshot):
    """One atomic transaction; preserve immutable prior snapshots."""
    snapshot = ActionSnapshot.from_dict(snapshot.to_dict())
    path = cache_file(raw_database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con, con:
        _write_snapshot(con, snapshot)
    return snapshot


def _write_snapshot(con, snapshot, schema='main'):
    con.execute(f"CREATE TABLE IF NOT EXISTS {schema}.snapshots (digest TEXT PRIMARY KEY, "
                "code TEXT NOT NULL, through_date TEXT NOT NULL, payload TEXT NOT NULL)")
    con.execute(f"CREATE TABLE IF NOT EXISTS {schema}.latest (code TEXT PRIMARY KEY, digest TEXT NOT NULL)")
    con.execute(f"INSERT OR IGNORE INTO {schema}.snapshots VALUES (?,?,?,?)",
                (snapshot.digest, snapshot.code, snapshot.through, _json(snapshot.to_dict())))
    con.execute(f"INSERT INTO {schema}.latest VALUES (?,?) ON CONFLICT(code) "
                "DO UPDATE SET digest=excluded.digest WHERE "
                f"(SELECT through_date FROM {schema}.snapshots WHERE digest=latest.digest) <= "
                f"(SELECT through_date FROM {schema}.snapshots WHERE digest=excluded.digest)",
                (snapshot.code, snapshot.digest))


def load_snapshot(raw_database, code, through, *, digest=None):
    path = cache_file(raw_database)
    code = canonical_symbol(code)
    if not path.is_file():
        raise FileNotFoundError(f"No corporate-action cache for {code}; sync first")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        tables = {name for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"snapshots", "latest"} <= tables:
            raise FileNotFoundError(f"No corporate-action snapshot for {code}; sync first")
        row = (con.execute("SELECT digest,payload FROM snapshots WHERE digest=? AND code=?",
                           (digest, code)).fetchone() if digest else
               con.execute("SELECT s.digest,s.payload FROM snapshots s JOIN latest l "
                           "ON s.digest=l.digest WHERE l.code=?", (code,)).fetchone())
    if row is None:
        raise FileNotFoundError(f"No corporate-action snapshot for {code}; sync first")
    snapshot = ActionSnapshot.from_dict(json.loads(row[1]))
    if snapshot.code != code or snapshot.digest != row[0]:
        raise ValueError(f"Corporate-action snapshot integrity failure for {code}")
    if snapshot.through < iso(through):
        raise CoverageError(f"Corporate-action coverage for {code} ends {snapshot.through}; sync first")
    return snapshot


def fetch_snapshot(pro, code, through):
    """Read full implemented history once per symbol. Refuse a potentially truncated page."""
    code, through = canonical_symbol(code), iso(through)
    if through > today_china():
        raise ValueError('Cannot claim future corporate-action coverage')
    try:
        frame = pro.dividend(ts_code=code, div_proc="实施", fields=FIELDS)
    except Exception as error:
        raise RuntimeError(f"TuShare dividend request failed for {code} ({type(error).__name__})") from None
    if len(frame) >= 2000:
        raise ValueError(f"Potentially truncated dividend history for {code}")
    events = normalize_events(frame, code, through=through)
    return ActionSnapshot(code, through, events, datetime.now(timezone.utc).isoformat())


def validate_tax_policy(policy, raw):
    if policy not in ("gross", "cn_individual"):
        raise ValueError("Unknown dividend tax policy")
    if policy == "cn_individual" and not raw:
        raise ValueError("Individual dividend tax requires raw TuShare equities")
    return policy


def _validate_individual_tax_regime(event):
    if event.record_date < "2015-09-08" or not event.code.endswith((".SH", ".SZ")):
        raise ValueError(f"Unsupported individual tax regime: {event.event_id}")


def _taxable_per_share(event):
    _validate_individual_tax_regime(event)
    if not event.bonus:
        return event.cash
    # Exact issuer-reviewed economics only. TuShare stk_div alone combines
    # stock dividends and capital transfers. See docs/CORPORATE_ACTION_TAX_EVIDENCE.md.
    reviewed = {
        # CNINFO 1220213405, exempt capital transfer
        "300308.SZ:2024-06-05:2024-06-06": ("0.45", "0.4", "0"),
        # CNINFO 1214442287, taxable bonus, CNY 1 par
        "603288.SH:2022-04-28:2022-04-29": ("0.76", "0.1", "1"),
        # Issuer implementation notices: precise event economics and per-share tax
        # amounts, not a blanket assumption about all capital transfers.
        "300750.SZ:2023-04-25:2023-04-26": ("2.52", "0.8", "0"),  # 2023-037
        "300502.SZ:2023-06-07:2023-06-08": ("0.126", "0.4", "0"),  # CNINFO 1216958603
        "300502.SZ:2025-05-27:2025-05-28": ("0.45", "0.4", "0"),  # CNINFO 1223608850
        "300502.SZ:2026-06-10:2026-06-11": ("1", "0.4", "0"),  # SZSE 2026-025
        "300059.SZ:2023-04-17:2023-04-18": ("0.07", "0.2", "0"),  # CNINFO 1216371154
        "300790.SZ:2026-06-01:2026-06-02": ("0.1", "0.4", "0"),  # SZSE 2026-039
        "601128.SH:2025-06-04:2025-06-05": ("0.25", "0.1", "0"),  # 2025-021
        "601128.SH:2026-06-08:2026-06-09": ("0.12", "0.1", "0"),  # CNINFO 1225346607
        "603288.SH:2023-05-31:2023-06-01": ("0.7", "0.2", "1"),  # 2023-019
        "603596.SH:2026-05-08:2026-05-11": ("0.38", "0.48", "0"),  # 2026-039
        "603596.SH:2026-11-09:2026-11-10": ("0", "0.42", "0"),  # 2026-104
        "603236.SH:2026-05-29:2026-06-01": ("0.38", "0.4", "0"),  # 2026-024
        "603296.SH:2024-06-07:2024-06-11": ("1.2", "0.4", "0"),  # 2024-040 (issuer notice in China Securities Journal)
        "603296.SH:2026-06-16:2026-06-17": ("1.2", "0.4", "0"),  # CNINFO 1225361092
        "605020.SH:2023-06-15:2023-06-16": ("0.25", "0.4", "0"),  # 2022 annual issuer notice; corroborated later filing
        "605117.SH:2022-05-25:2022-05-26": ("1.2", "0.4", "0"),  # 2021 annual issuer notice
        "605117.SH:2023-05-22:2023-05-23": ("2.26", "0.8", "0"),  # 2023-040
        "605117.SH:2024-05-28:2024-05-29": ("2.1", "0.4", "0"),  # 2024-027
        "605117.SH:2025-06-12:2025-06-13": ("2.6", "0.4", "0"),  # CNINFO 1223766206
        "605117.SH:2026-05-21:2026-05-22": ("1.8", "0.4", "0"),  # CNINFO 1225311877
        "603236.SH:2022-06-29:2022-06-30": ("0.74", "0.3", "0"),  # 2021 annual issuer notice
        "603039.SH:2026-05-20:2026-05-21": ("0.075", "0.2", "0"),  # 2026-019
        "601128.SH:2024-05-28:2024-05-29": ("0.25", "0.1", "0"),  # 2024-020
        "605111.SH:2022-04-26:2022-04-27": ("0.575", "0.4", "0"),  # 2022-030
        "605111.SH:2023-04-21:2023-04-24": ("0.409", "0.4", "0"),  # 2023-021
        "605111.SH:2024-06-13:2024-06-14": ("0.21864", "0.4", "0"),  # CNINFO 1220289716
        "603799.SH:2022-06-07:2022-06-08": ("0.3", "0.3", "0"),  # 2021 annual issuer notice
        "000880.SZ:2025-09-18:2025-09-19": ("0.09", "0.4", "0"),  # 2025-047
        "300059.SZ:2022-04-19:2022-04-20": ("0.08", "0.2", "0"),  # 2022 audited financial statements, share premium note
        "002001.SZ:2022-05-24:2022-05-25": ("0.7", "0.2", "0"),  # 2022 annual report note 33, share premium reduction
        "300790.SZ:2022-05-26:2022-05-27": ("0.2", "0.5", "0"),  # 2022 half-year and annual report capital premium notes
        "603236.SH:2023-06-14:2023-06-15": ("1", "0.4", "0"),  # 2023 annual report notes 53/55
        "603596.SH:2024-05-17:2024-05-20": ("0.34", "0.4", "0"),  # 2024 half-year report note 55
    }.get(event.event_id)
    if not reviewed or (event.cash, event.bonus) != tuple(map(Decimal, reviewed[:2])):
        raise ValueError(f"Unverified stock distribution tax basis: {event.event_id}")
    return event.cash + event.bonus * Decimal(reviewed[2])


class IndividualTax:
    """Tax lots track daily net balances independently of trading cost basis."""

    def __init__(self, names):
        self.lots = {name: deque() for name in names}
        self.balances = dict.fromkeys(names, 0)
        self.withheld = ZERO

    def settle(self, day, holdings, records):
        debit = ZERO
        for name, lots in self.lots.items():
            held = int(holdings.get(name, 0))
            delta = held - self.balances[name]
            self.balances[name] = held
            if delta > 0:
                lots.append((day, delta, []))
            while delta < 0:
                acquired, quantity, dividends = lots.popleft()
                sold = min(quantity, -delta)
                delta += sold
                if sold < quantity:
                    lots.appendleft((acquired, quantity - sold, dividends))
                if not dividends:
                    continue
                start = pd.Timestamp(acquired)
                sale = pd.Timestamp(day)
                if sale > start + pd.DateOffset(years=1):
                    continue
                rate = Decimal("0.20" if sale <= start + pd.DateOffset(months=1) else "0.10")
                for event_id, basis in dividends:
                    amount = (sold * basis * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    debit += amount
                    records.append(dict(kind="dividend_withholding", stock=name, date=day,
                                        event_id=event_id, acquired=acquired, quantity=sold,
                                        taxable_per_share=str(basis), rate=float(rate), amount=float(amount)))
        self.withheld += debit
        return debit


class DividendLedger:
    """Gross, chronological corporate-action ledger.

    The record-date map and due-event heap avoid scanning all historical events
    on every trial day. Bonus-share accounting is delegated to the portfolio
    (which owns positions, cost basis and sellable lots).
    """
    def __init__(self, snapshots, policy='gross'):
        self.policy = validate_tax_policy(policy, snapshots)
        self.tax = IndividualTax(snapshots) if policy == 'cn_individual' else None
        self._records_by_day = {}
        for name, snapshot in snapshots.items():
            for event in snapshot.events:
                self._records_by_day.setdefault(event.record_date, []).append((name,event))
        self._record_dates = sorted(self._records_by_day)
        self._next_record = None
        self._due = []
        self.entitlements = {}
        self.receivable = ZERO
        self.income = ZERO
        self.records = []
        self._last_open = None
        self._last_close = None

    def has_record(self, session):
        return iso(session) in self._records_by_day

    def before_session(self, session, share_handler=None):
        day = iso(session)
        if self._last_open and day < self._last_open:
            raise ValueError("Corporate-action sessions must be chronological")
        if self._next_record is None:
            self._next_record = bisect_left(self._record_dates, day)
        elif self._next_record < len(self._record_dates) and self._record_dates[self._next_record] < day:
            raise ValueError(f"Missing record session {self._record_dates[self._next_record]}")
        self._last_open = day
        paid = ZERO
        while self._due and self._due[0][0] <= day:
            effective, phase, name, _, event, quantity = heapq.heappop(self._due)
            amount = (event.cash * quantity).quantize(Decimal("0.01"), rounding=ROUND_DOWN if event.code.endswith(".SZ") else ROUND_HALF_UP)
            if phase == 0:  # Ex day: recognize cash and equity entitlement.
                if quantity and event.bonus:
                    if share_handler is None:
                        raise ValueError(f"Stock distribution requires share-allotment support: {event.event_id}")
                    shares = share_handler("entitlement", name, event, quantity)
                    self.records.append({"event_id":event.event_id,"stock":name,"date":effective,
                                         "kind":"bonus_entitlement","quantity":shares,
                                         "record_quantity":quantity,
                                         "fractional_unallocated":str(event.bonus*quantity-shares),
                                         "allocation_policy":"conservative_floor"})
                self.receivable += amount
                self.income += amount
                if amount:
                    self.records.append({"event_id":event.event_id,"stock":name,"date":effective,
                                         "kind":"dividend_receivable","quantity":quantity,"amount":float(amount)})
            elif phase == 1:  # Payment day.
                self.receivable -= amount
                paid += amount
                if amount:
                    self.records.append({"event_id":event.event_id,"stock":name,"date":effective,
                                         "kind":"dividend_payment","quantity":quantity,"amount":float(amount)})
            else:  # Actual bonus listing date, not the ex date unless identical.
                if share_handler is None:
                    raise ValueError("Stock distribution requires share-allotment support")
                shares = share_handler("listing", name, event, quantity)
                self.records.append({"event_id":event.event_id,"stock":name,"date":effective,
                                     "kind":"bonus_listing","quantity":shares,"record_quantity":quantity})
        return paid

    def after_session(self, session, holdings):
        day = iso(session)
        if self._last_close and day < self._last_close:
            raise ValueError("Corporate-action sessions must be chronological")
        debit = self.tax.settle(day, holdings, self.records) if self.tax else ZERO
        self._last_close = day
        for name, event in self._records_by_day.get(day, ()):
            key = (name, event.event_id)
            if key in self.entitlements:
                continue
            quantity = int(holdings.get(name, 0))
            self.entitlements[key] = quantity
            if quantity <= 0:
                continue
            if self.tax:
                _validate_individual_tax_regime(event)
                # No future disposal of a lot already held for a natural year
                # at record close can fall within the non-exempt tax window.
                record_day = pd.Timestamp(day)
                taxable_lots = [dividends for acquired, _, dividends in self.tax.lots[name]
                                if record_day < pd.Timestamp(acquired) + pd.DateOffset(years=1)]
                if taxable_lots:
                    basis = _taxable_per_share(event)
                    if basis:
                        for dividends in taxable_lots:
                            dividends.append((event.event_id, basis))
            heapq.heappush(self._due, (event.ex_date,0,name,event.event_id,event,quantity))
            if event.cash:
                heapq.heappush(self._due, (event.pay_date,1,name,event.event_id,event,quantity))
            if event.bonus:
                heapq.heappush(self._due, (event.listing_date,2,name,event.event_id,event,quantity))
        if self._next_record is not None and self._next_record < len(self._record_dates):
            if self._record_dates[self._next_record] == day:
                self._next_record += 1
        return debit


def causal_adjusted_prices(raw, factors):
    """Use observed cumulative factors, anchored at the first input session.

    Extending the series does not rebase older features. This is NOT a cash
    execution price, nor a claim that today's vendor history is as-of-vintage.
    """
    if raw.empty:
        return raw.copy()
    aligned = pd.to_numeric(factors.reindex(raw.index), errors="coerce")
    array = aligned.to_numpy(dtype=float)
    if not np.isfinite(array).all() or (array <= 0).any():
        raise ValueError("Missing/invalid adjustment factors for raw price dates")
    result = raw.copy()
    result[PRICE_COLUMNS] = raw[PRICE_COLUMNS].multiply(aligned / aligned.iloc[0], axis=0)
    return result

def _factor_rows(factors):
    if not isinstance(factors, pd.Series) or factors.empty:
        raise ValueError("Empty adjustment factors")
    if factors.index.has_duplicates:
        raise ValueError("Duplicate adjustment factor dates")
    values = pd.to_numeric(factors, errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Invalid adjustment factors")
    return [(iso(day), float(value)) for day, value in zip(factors.index, values)]


def save_factors(raw_database, code, factors):
    """Append factors; conflicting vendor revisions require an explicit new cache."""
    code = canonical_symbol(code)
    rows = _factor_rows(factors)
    path = cache_file(raw_database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con, con:
        _write_factors(con, code, rows)

def _write_factors(con, code, rows, schema='main'):
    con.execute(f"CREATE TABLE IF NOT EXISTS {schema}.factors (code TEXT NOT NULL, day TEXT NOT NULL, "
                "factor REAL NOT NULL, PRIMARY KEY(code, day))")
    existing = dict(con.execute(f"SELECT day,factor FROM {schema}.factors WHERE code=? AND day BETWEEN ? AND ?",
                                (code, min(d for d,_ in rows), max(d for d,_ in rows))))
    for day, value in rows:
        if day in existing and not np.isclose(existing[day], value, rtol=1e-12, atol=0):
            raise ValueError(f"Adjustment factor revision for {code} on {day}; keep prior cache")
    con.executemany(f"INSERT OR IGNORE INTO {schema}.factors VALUES (?,?,?)",
                    [(code, day, value) for day, value in rows])


def load_factors(raw_database, code, dates):
    code = canonical_symbol(code)
    path = cache_file(raw_database)
    requested = pd.DatetimeIndex(dates)
    if requested.empty:
        return pd.Series(dtype=float, index=requested)
    if not path.is_file():
        raise CoverageError(f"Adjustment factors unavailable for {code}; sync first")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        try:
            rows = con.execute("SELECT day,factor FROM factors WHERE code=? AND day BETWEEN ? AND ?",
                               (code, iso(requested.min()), iso(requested.max()))).fetchall()
        except sqlite3.OperationalError:
            raise CoverageError(f"Adjustment factors unavailable for {code}; sync first") from None
    series = pd.Series([r[1] for r in rows], index=pd.to_datetime([r[0] for r in rows]), dtype=float)
    series = series.reindex(requested)
    if series.isna().any():
        raise CoverageError(f"Adjustment factors incomplete for {code}; sync first")
    _factor_rows(series)
    return series


def fetch_factors(pro, code, start, end):
    code = canonical_symbol(code)
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    if first > last:
        raise ValueError("Invalid adjustment factor range")
    parts = []
    while first <= last:
        through = min(last, first + pd.DateOffset(years=4))
        try:
            frame = pro.adj_factor(ts_code=code, start_date=first.strftime("%Y%m%d"),
                                   end_date=through.strftime("%Y%m%d"), fields="ts_code,trade_date,adj_factor")
        except Exception as error:
            raise RuntimeError(f"TuShare adjustment factor request failed for {code} ({type(error).__name__})") from None
        if not frame.empty:
            if not {"ts_code","trade_date","adj_factor"}.issubset(frame) or not frame.ts_code.eq(code).all():
                raise ValueError(f"Invalid factor response for {code}")
            d = pd.to_datetime(frame.trade_date.astype(str), format="%Y%m%d")
            if (d < first).any() or (d > through).any():
                raise ValueError("Adjustment factor date outside request")
            parts.append(pd.Series(frame.adj_factor.to_numpy(), index=pd.DatetimeIndex(d), dtype=float))
        first = through + pd.Timedelta(days=1)
    result = pd.concat(parts, verify_integrity=True).sort_index() if parts else pd.Series(dtype=float)
    _factor_rows(result)
    return result


def stage_metadata(stock, pro, dates):
    """Complete vendor reads before acquiring the price write lock."""
    code = canonical_symbol(stock.symbol)
    factors = fetch_factors(pro, code, dates.min(), dates.max())
    if not dates.isin(factors.index).all():
        raise CoverageError(f"Missing adjustment factors for {code}")
    through = min(iso(stock._last_completed_date()), today_china())
    snapshot = fetch_snapshot(pro, code, through)
    return snapshot, _factor_rows(factors)


@contextmanager
def price_transaction(con, raw_database, with_actions):
    """SQLite super-journals require on-disk rollback journals for both files."""
    if with_actions:
        con.execute("ATTACH DATABASE ? AS actions", (str(cache_file(raw_database)),))
    try:
        if with_actions:
            for schema in ("main", "actions"):
                mode = con.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0]
                if mode not in ("delete", "persist", "truncate") or not con.execute(
                        f"PRAGMA {schema}.synchronous").fetchone()[0]:
                    raise ValueError("Atomic refresh requires durable SQLite rollback journals")
        with con:
            con.execute("BEGIN IMMEDIATE")
            yield
    finally:
        if with_actions:
            con.execute("DETACH DATABASE actions")


def publish_metadata(con, stock, staged):
    snapshot, rows = staged
    if not con.in_transaction or snapshot.code != canonical_symbol(stock.symbol):
        raise ValueError("Invalid corporate-action transaction")
    if con.execute("SELECT 1 FROM actions.sqlite_master WHERE name='latest'").fetchone():
        previous = con.execute("SELECT s.payload FROM actions.latest l JOIN actions.snapshots s "
                               "ON l.digest=s.digest WHERE l.code=?", (snapshot.code,)).fetchone()
        if previous:
            old = ActionSnapshot.from_dict(json.loads(previous[0]))
            if snapshot.through < old.through or not set(old.events).issubset(snapshot.events):
                raise CoverageError(f"Corporate-action history regressed or changed for {snapshot.code}")
    _write_snapshot(con, snapshot, "actions")
    _write_factors(con, snapshot.code, rows, "actions")
    missing = con.execute(
        f'SELECT Date FROM main.{stock._quoted_table} p WHERE NOT EXISTS '
        '(SELECT 1 FROM actions.factors f WHERE f.code=? AND f.day=substr(p.Date,1,10)) LIMIT 1',
        (snapshot.code,),
    ).fetchone()
    if missing:
        raise CoverageError(f"Missing adjustment factor for retained bar {snapshot.code} {missing[0]}")


def sync_metadata(stock, pro, end):
    """Refresh factors and dividends for an existing raw stock cache."""
    if stock.provider != "tushare" or stock.is_index:
        return None
    actual = stock.data
    if actual.loc[:pd.Timestamp(end)].empty:
        raise CoverageError(f"No raw bars through requested date for {stock.symbol}")
    code = canonical_symbol(stock.symbol)
    through = min(iso(stock._last_completed_date()), today_china())
    try:
        load_factors(stock.database_path, code, actual.index)
        return load_snapshot(stock.database_path, code, through)
    except (FileNotFoundError, CoverageError):
        staged = stage_metadata(stock, pro, actual.index)
        with price_transaction(stock.conn, stock.database_path, True):
            publish_metadata(stock.conn, stock, staged)
        return staged[0]
