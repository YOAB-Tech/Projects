"""Persistent ML settings, presets, model library and prediction history."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
import shutil
import uuid
import zipfile
from typing import Any

from . import SCHEMA_VERSION
from .dataset import ml_root
from .input_design import design_summary
from .schema import LIGHTGBM_PRESET, default_config, normalize_config, validate_config


class RegistryError(RuntimeError):
    pass


ID_RE = re.compile(r"^[a-z0-9_-]{3,80}$")


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def models_root() -> Path:
    return ml_root() / "models"


def predictions_root() -> Path:
    return ml_root() / "predictions"


def settings_path() -> Path:
    return ml_root() / "settings.json"


def presets_path() -> Path:
    return ml_root() / "presets.json"


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return None


def _check_id(value: str, label: str) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise RegistryError(f"Invalid {label}.")
    return value


def _safe_name(value: str, fallback: str = "model") -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "").strip()).strip("-._")
    return text[:80] or fallback


# ── settings / presets ────────────────────────────────────────────────────────

def load_settings() -> dict:
    saved = _read_json(settings_path())
    config = normalize_config(saved.get("config") if isinstance(saved, dict) else None)
    return {"schema_version": SCHEMA_VERSION, "config": config, "updated_at": (saved or {}).get("updated_at") if isinstance(saved, dict) else None}


def save_settings(config: Any) -> dict:
    normalized = normalize_config(config)
    payload = {"schema_version": SCHEMA_VERSION, "config": normalized, "updated_at": _now_iso()}
    atomic_json(settings_path(), payload)
    return payload


def _builtin_presets() -> list[dict]:
    gru = default_config()
    light = default_config()
    model = light["model"]
    for key, value in LIGHTGBM_PRESET.items():
        if key in ("train_ratio", "val_ratio", "test_ratio"):
            light["validation"][key] = value
        elif key == "name":
            model["name"] = value
        else:
            model[key] = value
    items = []
    for preset_id, name, description, config in (
        ("builtin-gru", "GRU · balanced default", "Daily GRU sequence model with OHLCV features, 60-session lookback, 70/15/15 chronological holdout.", gru),
        ("builtin-lightgbm", "LightGBM · tabular benchmark", "Window-summary LightGBM baseline with 400-round cap and 0.03 learning rate.", light),
    ):
        items.append({"id": preset_id, "name": name, "description": description, "builtin": True, "config": normalize_config(config), "created_at": None})
    return items


def _user_presets() -> list[dict]:
    raw = _read_json(presets_path())
    if not isinstance(raw, list):
        return []
    items = []
    for entry in raw:
        if isinstance(entry, dict) and entry.get("id") and isinstance(entry.get("config"), dict):
            items.append({**entry, "builtin": False})
    return items


def list_presets() -> list[dict]:
    return [*_builtin_presets(), *_user_presets()]


def get_preset(preset_id: str) -> dict:
    for item in list_presets():
        if item["id"] == preset_id:
            return item
    raise RegistryError("Preset not found.")


def save_preset(name: str, config: Any, *, description: str = "") -> dict:
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 60):
        raise RegistryError("Preset name must contain 1–60 characters.")
    normalized = normalize_config(config)
    errors = validate_config(normalized)
    if errors:
        raise RegistryError(f"Cannot save an invalid preset: {errors[0]['message']}")
    items = _user_presets()
    existing = next((item for item in items if item["name"].strip().lower() == name.strip().lower()), None)
    if existing is not None:
        existing.update({"name": name.strip(), "description": str(description or "")[:200], "config": normalized, "updated_at": _now_iso()})
        saved = existing
    else:
        saved = {
            "id": f"preset-{uuid.uuid4().hex[:10]}", "name": name.strip(),
            "description": str(description or "")[:200], "config": normalized, "created_at": _now_iso(), "updated_at": _now_iso(),
        }
        items.append(saved)
    atomic_json(presets_path(), items)
    return {**saved, "builtin": False}


def delete_preset(preset_id: str) -> None:
    if str(preset_id).startswith("builtin-"):
        raise RegistryError("Built-in presets cannot be deleted.")
    items = _user_presets()
    remaining = [item for item in items if item.get("id") != preset_id]
    if len(remaining) == len(items):
        raise RegistryError("Preset not found.")
    atomic_json(presets_path(), remaining)


# ── models ────────────────────────────────────────────────────────────────────

def _model_dir(model_id: str) -> Path:
    return models_root() / _check_id(model_id, "model id")


def list_models() -> list[dict]:
    root = models_root()
    if not root.exists():
        return []
    models: list[dict] = []
    for path in root.glob("*/manifest.json"):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if manifest.get("status") != "completed" or not manifest.get("model_id"):
            continue
        metrics = manifest.get("metrics") or {}
        training = manifest.get("training") or {}
        models.append({
            "model_id": manifest["model_id"],
            "name": manifest.get("name", manifest["model_id"]),
            "description": manifest.get("description", ""),
            "architecture": manifest.get("architecture"),
            "input_design": design_summary(manifest),
            "created_at": manifest.get("created_at"),
            "updated_at": manifest.get("updated_at", manifest.get("created_at")),
            "horizon": manifest.get("horizon"),
            "target_spec":manifest.get("target_spec"),
            "lookback": manifest.get("lookback"),
            "dataset_id": manifest.get("dataset_id"),
            "train_samples": training.get("train_samples"),
            "validation_samples": training.get("validation_samples"),
            "test_samples": training.get("test_samples"),
            "metrics": metrics,
            "validation": manifest.get("validation"),
            "calibration": manifest.get("calibration"),
            "duration_seconds": training.get("duration_seconds"),
            "run_warnings": (manifest.get("dataset") or {}).get("calendar_warnings", []),
            "architecture_options": manifest.get("config", {}).get("model", {}),
        })
    models.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return models


def get_model(model_id: str) -> dict:
    directory = _model_dir(model_id)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        raise RegistryError("Model not found.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["model_dir"] = str(directory)
    return manifest


def model_dir(model_id: str) -> Path:
    return _model_dir(model_id)


def staging_root() -> Path:
    return models_root() / ".staging"


def new_staging_dir() -> Path:
    directory = staging_root() / f"m-{uuid.uuid4().hex[:12]}"
    directory.mkdir(parents=True, exist_ok=False)
    return directory


def new_model_id() -> str:
    return f"m-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"


def publish_model(staging_dir: Path, manifest: dict, model_id: str) -> dict:
    _check_id(model_id, "model id")
    target = models_root() / model_id
    if target.exists():
        raise RegistryError("A model with this id already exists.")
    from . import artifacts
    try:
        artifacts.verify_model(manifest, staging_dir)
    except (artifacts.IntegrityError, OSError) as error:
        raise RegistryError(str(error)) from error
    manifest = {**manifest, "model_id": model_id, "status": "completed", "created_at": manifest.get("created_at") or _now_iso()}
    atomic_json(staging_dir / "manifest.json", manifest)
    manifest["files"] = sorted([path.name for path in staging_dir.iterdir() if path.is_file()])
    atomic_json(staging_dir / "manifest.json", manifest)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staging_dir, target)
    return manifest


def rename_model(model_id: str, name: str) -> dict:
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 80):
        raise RegistryError("Model name must contain 1–80 characters.")
    directory = _model_dir(model_id)
    manifest = get_model(model_id)
    manifest.pop("model_dir", None)
    manifest["name"] = name.strip()
    manifest["updated_at"] = _now_iso()
    manifest["config"]["model"]["name"] = name.strip()
    atomic_json(directory / "manifest.json", manifest)
    return manifest


def delete_model(model_id: str) -> None:
    directory = _model_dir(model_id)
    if not directory.exists():
        raise RegistryError("Model not found.")
    trash = models_root() / ".trash"
    trash.mkdir(parents=True, exist_ok=True)
    target = trash / f"{model_id}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    os.replace(directory, target)


def export_model_bytes(model_id: str) -> tuple[bytes, str]:
    directory = _model_dir(model_id)
    manifest = get_model(model_id)
    if not directory.exists():
        raise RegistryError("Model not found.")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(directory.iterdir()):
            if path.is_file() and not path.name.endswith(".tmp"):
                archive.write(path, arcname=path.name)
    filename = f"{_safe_name(manifest.get('name', model_id))}-{model_id}.zip"
    return buffer.getvalue(), filename


# ── predictions ───────────────────────────────────────────────────────────────

def predictions_dir(prediction_id: str) -> Path:
    return predictions_root() / _check_id(prediction_id, "prediction id")


def _prediction_scope(record: dict) -> dict:
    return {
        "classification": record.get("classification", "unverified_legacy"),
        "eligible_for_research": record.get("eligible_for_research", False),
        "eligibility_reason": record.get("eligibility_reason", "Legacy prediction with unverified dates."),
        "model_ready_cutoff": record.get("model_ready_cutoff"),
        "model_created_at": record.get("model_created_at"),
    }


def _prediction_summary(record: dict) -> dict:
    return {
        **_prediction_scope(record),
        "prediction_id": record.get("prediction_id"),
        "created_at": record.get("created_at"),
        "model_id": record.get("model_id"),
        "model_name": record.get("model_name"),
        "architecture": record.get("architecture"),
        "prediction_date": record.get("prediction_date"),
        "target_spec": record.get("target_spec"),
        "target_date": record.get("target_date"),
        "price_basis": record.get("price_basis"),
        "opening_snapshot_id": record.get("opening_snapshot_id"),
        "verification_status": record.get("verification_status", "unverified"),
        "horizon": record.get("horizon"),
        "universe": record.get("universe"),
        "count": record.get("count"),
        "uncertainty": record.get("uncertainty"),
    }


def list_predictions(limit: int = 100) -> list[dict]:
    root = predictions_root()
    if not root.exists():
        return []
    items = []
    for path in root.glob("*/prediction.json"):
        record = _read_json(path)
        if isinstance(record, dict):
            items.append(_prediction_summary(record))
    items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return items[:limit]


def get_prediction(prediction_id: str) -> dict:
    path = predictions_dir(prediction_id) / "prediction.json"
    record = _read_json(path)
    if not isinstance(record, dict):
        raise RegistryError("Prediction not found.")
    if "classification" not in record:
        record.update(_prediction_scope(record))
        record["warnings"] = [record["eligibility_reason"]]
    return record


def save_prediction(record: dict) -> dict:
    prediction_id = f"p-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    directory = predictions_root() / prediction_id
    directory.mkdir(parents=True, exist_ok=False)
    record = {**record, "prediction_id": prediction_id, "created_at": record.get("created_at") or _now_iso()}
    atomic_json(directory / "prediction.json", record)
    rows = record.get("rows") or []
    fields = ["rank","code","name","sector","decision_phase","target_date","reference_field","reference_value","target_field","predicted_value","predicted_relative_move","encoded_prediction","unit","reference_close","predicted_close","predicted_return","direction","uncertainty_return","interval_low","interval_high"]
    with (directory / "predictions.csv").open("w", newline="", encoding="utf-8") as handle:
        import csv
        metadata = {"prediction_date": record["prediction_date"], **_prediction_scope(record),
                    "model_id": record.get("model_id"), "horizon": record.get("horizon"),
                    "output": (record.get("target_spec") or {}).get("output"),
                    "target_date_reason": record.get("target_date_reason"),
                    "price_basis": record.get("price_basis"), "strict_eligible": False,
                    "verification_status": record.get("verification_status", "unverified"),
                    "opening_snapshot_id": record.get("opening_snapshot_id"),
                    "opening_observed_at": record.get("opening_observed_at")}
        writer = csv.DictWriter(handle, fieldnames=fields + list(metadata), extrasaction="ignore")
        writer.writeheader()
        writer.writerows({**row, **metadata} for row in rows)
    return record


def prediction_csv_bytes(prediction_id: str) -> tuple[bytes, str]:
    directory = predictions_dir(prediction_id)
    path = directory / "predictions.csv"
    if not path.exists():
        raise RegistryError("Prediction export not found.")
    record = get_prediction(prediction_id)
    filename = f"quant-ml-predictions-{_safe_name(record.get('model_name', 'model'))}-{record.get('prediction_date', '')}.csv"
    if record["classification"] == "unverified_legacy":
        import csv
        reader = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")))
        if reader.fieldnames and "classification" not in reader.fieldnames:
            output = io.StringIO()
            scope = _prediction_scope(record)
            writer = csv.DictWriter(output, fieldnames=reader.fieldnames + list(scope))
            writer.writeheader()
            writer.writerows({**row, **scope} for row in reader)
            return output.getvalue().encode("utf-8"), filename
    return path.read_bytes(), filename
