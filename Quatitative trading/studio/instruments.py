"""Studio stock membership, independent of provider price tables and saved runs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from functools import lru_cache
import json
import re
import sqlite3
from types import SimpleNamespace

import requests

from fool.core.Stock import cache_path
from quant_trading import config, universe


def _path():
    return config.DATABASE_PATH.with_name("studio_universe.db")


def revision():
    try:
        return _path().stat().st_mtime_ns
    except FileNotFoundError:
        return None


def canonical(symbol):
    return re.sub(r"\.SS$", ".SH", symbol.strip().upper())


def _read(db):
    row = db.execute("SELECT payload FROM registry WHERE id=1").fetchone()
    return json.loads(row[0]) if row else {}


def snapshot():
    if not _path().exists():
        return {}
    with closing(sqlite3.connect(_path())) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='registry'").fetchone():
            return _read(db)
    return {}


@contextmanager
def _edit():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS registry(id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        state = _read(db)
        yield state, db
        db.execute("INSERT OR REPLACE INTO registry VALUES(1, ?)", (json.dumps(state, ensure_ascii=False),))


def symbols(state=None, *, include_inactive=False):
    state = snapshot() if state is None else state
    # Preserve a registered instrument's original table key even if later added to config.
    custom = state.get("custom", {})
    keys = {v["canonical"]: k for k, v in custom.items()}
    result = {}
    for key, value in config.STOCK_DICTIONARY.items():
        key = keys.setdefault(canonical(value), key)
        result[key] = value
    result.update({k: v["symbol"] for k, v in custom.items()})
    if not include_inactive:
        for key in state.get("inactive", []):
            result.pop(key, None)
    return result


def settings(state=None):
    state = snapshot() if state is None else state
    active = symbols(state)
    tags = {**getattr(config, "STOCK_TAGS", {}), **state.get("stock_tags", {})}
    values = {k: getattr(config, k) for k in dir(config) if k.isupper()}
    return SimpleNamespace(**{**values, "STOCK_DICTIONARY": active,
                              "STOCK_TAGS": {k: tags[k] for k in active if k in tags}})


def organization(state):
    active = symbols(state)
    tags = {**getattr(config, "STOCK_TAGS", {}), **state.get("stock_tags", {})}
    names = set(state.get("tags", []))
    for values in tags.values():
        names.update(universe.tag_list(values))
    return {
        "categories": sorted(state.get("categories", [])), "tags": sorted(names),
        "managed_tags": list(state.get("stock_tags", {})),
        "universes": [{"name": name, "keys": keys, "available": all(k in active for k in keys)}
                      for name, keys in state.get("universes", {}).items()],
    }


_EXCHANGES = {"沪A": "SH", "科创板": "SH", "深A": "SZ", "创业板": "SZ", "京A": "BJ"}


def _metadata(endpoint, params):
    try:
        response = requests.get(endpoint, params=params, timeout=7)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        raise ValueError("Eastmoney metadata unavailable. Check connectivity and retry.") from error


@lru_cache(maxsize=512)
def _lookup(query):
    data = _metadata("https://searchapi.eastmoney.com/api/suggest/get",
                     {"input": query, "type": 14, "count": 20})
    found = {}
    for row in (data.get("QuotationCodeTable") or {}).get("Data") or []:
        code = str(row.get("Code", ""))
        exchange = _EXCHANGES.get(row.get("SecurityTypeName"))
        if not exchange or not re.fullmatch(r"\d{6}", code) or not row.get("Name"):
            continue
        quote = ("1." if exchange == "SH" else "0.") + code
        if row.get("QuoteID") != quote:
            continue
        symbol = code + "." + exchange
        found[symbol] = {"canonical": symbol, "symbol": symbol.replace(".SH", ".SS"),
                         "name": row["Name"], "quote": quote}
    return found


def _matches(query):
    code = canonical(query)
    if re.fullmatch(r"\d{6}(?:\.(?:SH|SZ|BJ))?", code):
        return [item for k, item in _lookup(code[:6]).items() if k == code or k[:6] == code]
    return list(_lookup(query).values())


def _resolve(code):
    found = _matches(code)
    if len(found) != 1 or found[0]["canonical"] != code:
        raise ValueError(f"Unverified stock: {code}")
    item = dict(found[0])
    try:
        profile = _metadata("https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/PageAjax",
                            {"code": code[-2:] + code[:6]})
        for company in profile.get("jbzl") or []:
            if company.get("SECUCODE") == code and company.get("INDUSTRYCSRC1"):
                item["theme"] = company["INDUSTRYCSRC1"]
    except ValueError:
        pass  # Industry coverage is optional.
    return item


def search(query):
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 1800:
        raise ValueError("Enter a stock name or ticker")
    terms = list(dict.fromkeys(filter(None, re.split(r"[\s,，;；、]+", query.strip()))))
    if not 1 <= len(terms) <= 100:
        raise ValueError("Search up to 100 tickers at a time")
    active = {canonical(v) for v in symbols().values()}
    results, unmatched = {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for term, items in zip(terms, pool.map(_matches, terms)):
            if not items:
                unmatched.append(term)
            for item in items:
                code = item["canonical"]
                results[code] = {**item, "active": code in active}
    return {"items": list(results.values()), "unmatched": unmatched}


def _provider(body):
    provider = body.get("provider")
    if provider not in ("yfinance", "tushare"):
        raise ValueError("Choose Yahoo Finance or Tushare")
    return provider


def _add(body):
    from studio import jobs
    codes = body.get("codes")
    if not isinstance(codes, list) or not 1 <= len(codes) <= 100 or not all(
        isinstance(c, str) and re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", c) for c in codes
    ):
        raise ValueError("Select verified stocks")
    provider = _provider(body)
    with ThreadPoolExecutor(max_workers=4) as pool:
        verified = list(pool.map(_resolve, dict.fromkeys(codes)))
    keys = []
    with _edit() as (state, _):
        known = {canonical(v): k for k, v in symbols(state, include_inactive=True).items()}
        inactive = state.setdefault("inactive", [])
        for item in verified:
            code = item["canonical"]
            if code in known:
                key = known[code]
                if key not in inactive:
                    raise ValueError(f"{code} is already active")
            else:
                key = code
                if key in known.values() or key in config.INDEX_DICTIONARY:
                    raise ValueError(f"Cache key already in use: {key}")
                state.setdefault("custom", {})[key] = item
                inactive.append(key)
            keys.append(key)
    return {"job": jobs.create_job("refresh", {"products": keys, "data_provider": provider,
                                              "confirmed": True, "benchmarks": [], "activate": True})}


def activate(keys):
    with _edit() as (state, _):
        state["inactive"] = [k for k in state.get("inactive", []) if k not in keys]


def _text(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 64 or re.search(r"[,，;\n\r]", value):
        raise ValueError("Use 1–64 characters without commas or semicolons")
    return value.strip()


def _delete_prices(keys, provider, registry):
    from studio import forward_api
    for service in forward_api._database_services():
        for account in service.list_instances():
            if any(p["product_key"] in keys for p in service.store.get_products(account["instance_id"])):
                raise ValueError("A forward account uses this stock. Remove from the universe only.")
    path = cache_path(config.DATABASE_PATH, provider)
    if not path.exists():
        raise ValueError("No price cache for this provider")
    # Keep membership and all selected price drops in one SQLite transaction.
    registry.execute("ATTACH DATABASE ? AS prices", (str(path),))
    for key in keys:
        table = '"' + key.replace('"', '""') + '"'
        fields = {row[1] for row in registry.execute(f"PRAGMA prices.table_info({table})")}
        if not {"Date", "Open", "High", "Low", "Close", "Volume"} <= fields:
            raise ValueError(f"No price table for {key} in {provider}")
        registry.execute(f"DROP TABLE prices.{table}")


def _labels(state, body):
    kind, op = body.get("kind"), body.get("op")
    if kind not in ("categories", "tags") or op not in ("create", "rename", "delete"):
        raise ValueError("Invalid label action")
    labels = organization(state)[kind]
    old = _text(body.get("name"))
    new = "" if op == "delete" else _text(body.get("value") if op == "rename" else old)
    if new in labels:
        raise ValueError("This label already exists")
    if op != "create":
        if old not in labels:
            raise ValueError("Unknown label")
        labels.remove(old)
        if kind == "tags":
            overrides = state.setdefault("stock_tags", {})
            for key, values in {**config.STOCK_TAGS, **overrides}.items():
                tags = universe.tag_list(values)
                if old in tags:
                    overrides[key] = [new if tag == old else tag for tag in tags if tag != old or new]
        else:
            for key, value in state.get("category", {}).items():
                if value == old:
                    state["category"][key] = new
    state[kind] = labels + ([new] if new else [])


def change(body):
    from studio import jobs, forward_api
    if not isinstance(body, dict):
        raise ValueError("Expected stock management options")
    action = body.get("action")
    if action == "search":
        return search(body.get("query"))
    if action == "add":
        return _add(body)
    with jobs._CREATE_LOCK, forward_api._ACCOUNT_CREATION, _edit() as (state, db):
        if action == "label":
            _labels(state, body)
            return {"ok": True}
        if action == "forget":
            state.setdefault("universes", {}).pop(_text(body.get("name")), None)
            return {"ok": True}
        known = symbols(state, include_inactive=action in ("delete", "restore"))
        original = None
        if action == "edit_universe":
            saved = state.get("universes", {})
            original = _text(body.get("original"))
            if original not in saved or saved[original] != body.get("original_keys"):
                raise ValueError("This universe changed or was deleted. Reload Studio before editing it again.")
            # A rename may retain inactive members. Never activate them or add new inactive stocks.
            known = set(known).union(saved[original])
        keys = body.get("keys")
        if not isinstance(keys, list) or not keys or any(
            not isinstance(k, str) or k not in known or k in config.INDEX_DICTIONARY for k in keys
        ):
            raise ValueError("Select valid stocks")
        keys = list(dict.fromkeys(keys))
        if action in ("remove", "restore", "delete"):
            if jobs._active_jobs():
                raise ValueError("Wait for running jobs before changing membership")
            inactive = set(state.get("inactive", []))
            if action == "restore":
                inactive.difference_update(keys)
            else:
                if action == "delete":
                    if body.get("confirmed") is not True:
                        raise ValueError("Confirm permanent price deletion")
                    _delete_prices(keys, _provider(body), db)
                inactive.update(keys)
            state["inactive"] = sorted(inactive)
        elif action in ("save", "edit_universe"):
            name = _text(body.get("name"))
            saved = state.setdefault("universes", {})
            if name in saved and name != original:
                raise ValueError("This universe already exists")
            if original is None or original == name:
                saved[name] = keys
            else:
                state["universes"] = {
                    (name if key == original else key): (keys if key == original else members)
                    for key, members in saved.items()
                }
        elif action == "assign":
            if "category" in body:
                category = body["category"]
                if category and category not in state.get("categories", []):
                    raise ValueError("Unknown category")
                state.setdefault("category", {}).update(dict.fromkeys(keys, category))
            if "tags" in body:
                tags = [_text(tag) for tag in universe.tag_list(body["tags"])]
                state["tags"] = sorted(set(organization(state)["tags"]).union(tags))
                overrides = state.setdefault("stock_tags", {})
                for key in keys:
                    before = overrides.get(key, config.STOCK_TAGS.get(key, []))
                    overrides[key] = universe.tag_list((universe.tag_list(before) if body.get("append") else []) + tags)
        else:
            raise ValueError("Unknown stock action")
    return {"ok": True}
