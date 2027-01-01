"""Persistent experiment collections, lineage and research notebook."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re

from quant_trading import config
from studio.persistence import serialized_update


STORE_PATH = Path(config.RESULTS_ROOT) / "studio_research.json"
RUN_KEY = re.compile(r"^(search|replay|studio|legacy):[\w.-]+$", re.UNICODE)


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _default():
    return {
        "schema_version": 1,
        "collections": [],
        "notebook": [],
        "lineage": [],
    }


def _write(payload):
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STORE_PATH.with_name(
        f"{STORE_PATH.name}.{os.getpid()}.{datetime.now().timestamp():.6f}.tmp"
    )
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(STORE_PATH)


def load():
    try:
        payload = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            merged = _default()
            for key in ("collections", "notebook", "lineage"):
                if isinstance(payload.get(key), list):
                    merged[key] = payload[key]
            return merged
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        pass
    return _default()


def _validate_run_keys(values):
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError("run_keys must be a list")
    keys = []
    for value in values:
        key = str(value)
        if not RUN_KEY.fullmatch(key):
            raise ValueError(f"Invalid run key: {key}")
        keys.append(key)
    return list(dict.fromkeys(keys))


@serialized_update
def save_collection(values):
    if not isinstance(values, dict):
        raise ValueError("Collection must be an object")
    name = str(values.get("name") or "").strip()
    if not 1 <= len(name) <= 80:
        raise ValueError("Collection name must be 1–80 characters")
    payload = load()
    collection_id = str(values.get("id") or f"collection_{len(payload['collections']) + 1}_{int(datetime.now().timestamp())}")
    existing = next(
        (item for item in payload["collections"] if item["id"] == collection_id),
        None,
    )
    item = existing or {"id": collection_id, "created_at": _now()}
    item.update(
        {
            "name": name,
            "description": str(values.get("description") or "")[:2000],
            "tags": list(
                dict.fromkeys(
                    str(tag).strip()[:40]
                    for tag in values.get("tags", [])
                    if str(tag).strip()
                )
            )[:20],
            "run_keys": _validate_run_keys(values.get("run_keys", [])),
            "updated_at": _now(),
        }
    )
    if existing is None:
        payload["collections"].append(item)
    _write(payload)
    return item


@serialized_update
def delete_item(store, item_id):
    if store not in {"collections", "notebook", "lineage"}:
        raise ValueError("Unknown research store")
    payload = load()
    before = len(payload[store])
    payload[store] = [
        item for item in payload[store] if item.get("id") != str(item_id)
    ]
    if len(payload[store]) == before:
        raise KeyError(f"Research item not found: {item_id}")
    _write(payload)
    return {"deleted": str(item_id), "store": store}


@serialized_update
def save_notebook(values):
    if not isinstance(values, dict):
        raise ValueError("Notebook entry must be an object")
    title = str(values.get("title") or "").strip()
    if not 1 <= len(title) <= 120:
        raise ValueError("Notebook title must be 1–120 characters")
    payload = load()
    entry_id = str(values.get("id") or f"note_{len(payload['notebook']) + 1}_{int(datetime.now().timestamp())}")
    existing = next(
        (item for item in payload["notebook"] if item["id"] == entry_id),
        None,
    )
    entry = existing or {"id": entry_id, "created_at": _now()}
    for key, limit in (
        ("question", 4000),
        ("hypothesis", 4000),
        ("objective", 4000),
        ("observations", 12000),
        ("conclusion", 8000),
    ):
        entry[key] = str(values.get(key) or "")[:limit]
    entry.update(
        {
            "title": title,
            "run_keys": _validate_run_keys(values.get("run_keys", [])),
            "trade_refs": [
                str(item)[:100] for item in values.get("trade_refs", [])[:50]
            ],
            "updated_at": _now(),
        }
    )
    if existing is None:
        payload["notebook"].append(entry)
    _write(payload)
    return entry


@serialized_update
def save_lineage(values):
    if not isinstance(values, dict):
        raise ValueError("Lineage must be an object")
    parent = str(values.get("parent") or "")
    child = str(values.get("child") or "")
    for key in (parent, child):
        if not RUN_KEY.fullmatch(key):
            raise ValueError(f"Invalid lineage run key: {key}")
    if parent == child:
        raise ValueError("A run cannot be its own parent")
    payload = load()
    edge_id = str(values.get("id") or f"edge_{len(payload['lineage']) + 1}_{int(datetime.now().timestamp())}")
    edge = next(
        (item for item in payload["lineage"] if item["id"] == edge_id),
        None,
    ) or {"id": edge_id, "created_at": _now()}
    edge.update(
        {
            "parent": parent,
            "child": child,
            "relationship": str(values.get("relationship") or "derived_from")[:80],
            "rationale": str(values.get("rationale") or "")[:2000],
            "changed_parameters": [
                str(item)[:200] for item in values.get("changed_parameters", [])[:100]
            ],
            "updated_at": _now(),
        }
    )
    if not any(item["id"] == edge_id for item in payload["lineage"]):
        payload["lineage"].append(edge)
    _write(payload)
    return edge
