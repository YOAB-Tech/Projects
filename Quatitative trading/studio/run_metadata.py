"""Non-destructive user metadata layered over immutable saved runs."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re

from quant_trading import config
from studio.persistence import serialized_update


METADATA_PATH = Path(config.RESULTS_ROOT) / "studio_run_metadata.json"
KEY_PATTERN = re.compile(r"^[\w.-]+$", re.UNICODE)


def _key(source, run_id):
    source = str(source or "")
    run_id = str(run_id or "")
    if source not in {"search", "replay", "studio", "legacy"}:
        raise ValueError("Unknown run source")
    if not KEY_PATTERN.fullmatch(run_id) or run_id.startswith("."):
        raise ValueError("Invalid run id")
    return f"{source}:{run_id}"


def _atomic_write(payload):
    METADATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = METADATA_PATH.with_name(
        f"{METADATA_PATH.name}.{os.getpid()}.{datetime.now().timestamp():.6f}.tmp"
    )
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(METADATA_PATH)


def load_all():
    try:
        payload = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("runs"), dict):
            return payload
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        pass
    return {"schema_version": 1, "runs": {}}


def get(source, run_id):
    return load_all()["runs"].get(_key(source, run_id), empty())


def empty():
    return {"favorite": False, "archived": False, "tags": [], "notes": ""}


@serialized_update
def update(source, run_id, changes):
    identity = _key(source, run_id)
    payload = load_all()
    current = {**empty(), **payload["runs"].get(identity, {})}
    if not isinstance(changes, dict):
        raise ValueError("Run metadata changes must be an object")
    if "favorite" in changes:
        if not isinstance(changes["favorite"], bool):
            raise ValueError("favorite must be true or false")
        current["favorite"] = changes["favorite"]
    if "archived" in changes:
        if not isinstance(changes["archived"], bool):
            raise ValueError("archived must be true or false")
        current["archived"] = changes["archived"]
    if "tags" in changes:
        tags = changes["tags"]
        if not isinstance(tags, list):
            raise ValueError("tags must be a list")
        current["tags"] = list(
            dict.fromkeys(
                str(tag).strip()[:40]
                for tag in tags
                if str(tag).strip()
            )
        )[:12]
    if "notes" in changes:
        notes = str(changes["notes"])
        if len(notes) > 5000:
            raise ValueError("notes must be at most 5000 characters")
        current["notes"] = notes
    current["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    payload["runs"][identity] = current
    _atomic_write(payload)
    return current
