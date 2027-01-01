"""Persistent named backtest configuration presets."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re

from quant_trading import config
from studio.persistence import serialized_update


PRESETS_PATH = Path(config.RESULTS_ROOT) / "studio_presets.json"
NAME_PATTERN = re.compile(r"^[\w .()\-]{1,80}$", re.UNICODE)


def _atomic_write(payload):
    PRESETS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = PRESETS_PATH.with_name(
        f"{PRESETS_PATH.name}.{os.getpid()}.{datetime.now().timestamp():.6f}.tmp"
    )
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(PRESETS_PATH)


def load():
    try:
        payload = json.loads(PRESETS_PATH.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("presets"), list):
            return payload
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        pass
    return {"schema_version": 1, "presets": []}


@serialized_update
def save_preset(name, kind, options):
    name = str(name or "").strip()
    if not NAME_PATTERN.fullmatch(name):
        raise ValueError(
            "Preset name must be 1–80 letters, numbers, spaces or .()_- characters"
        )
    if kind not in {"quick", "replay", "search"}:
        raise ValueError("Preset kind must be quick, replay or search")
    if not isinstance(options, dict):
        raise ValueError("Preset options must be an object")
    encoded = json.dumps(options, ensure_ascii=False, allow_nan=False)
    if len(encoded.encode("utf-8")) > 300_000:
        raise ValueError("Preset is too large")
    payload = load()
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    existing = next(
        (
            item
            for item in payload["presets"]
            if item.get("name", "").casefold() == name.casefold()
            and item.get("kind") == kind
        ),
        None,
    )
    if existing is None:
        existing = {
            "id": f"{kind}_{len(payload['presets']) + 1}_{datetime.now().strftime('%H%M%S')}",
            "name": name,
            "kind": kind,
            "created_at": timestamp,
        }
        payload["presets"].append(existing)
    existing["options"] = options
    existing["updated_at"] = timestamp
    _atomic_write(payload)
    return existing


@serialized_update
def delete_preset(preset_id):
    payload = load()
    before = len(payload["presets"])
    payload["presets"] = [
        item
        for item in payload["presets"]
        if item.get("id") != str(preset_id)
    ]
    if len(payload["presets"]) == before:
        raise KeyError(f"Preset not found: {preset_id}")
    _atomic_write(payload)
    return {"deleted": str(preset_id)}
