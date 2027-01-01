"""Application service used by the ML HTTP API and the Studio workbench."""

from __future__ import annotations

import csv
from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from . import dataset as ml_dataset
from . import data as ml_data
from . import artifacts, registry
from . import jobs as ml_jobs
from . import schema as ml_schema
from . import inference as ml_inference
from . import models as ml_models
from .features import FEATURE_BY_ID


_RUNTIME: dict | None = None


def _has_errors(errors: list[dict]) -> str:
    if not errors:
        return ""
    parts = [f"{item['path']}: {item['message']}" for item in errors[:3]]
    return " ".join(parts)


def _require_valid(config: dict) -> dict:
    errors = ml_schema.validate_config(config)
    if errors:
        raise ValueError(_has_errors(errors))
    plan = ml_data.plan_coverage(config)
    if not plan["eligible"]:
        raise ValueError("No stocks are eligible for this span and feature set. Review the exclusion reasons in Dataset.")
    return plan


def _codes(config: dict) -> list[str]:
    return [entry["code"] for entry in ml_data.resolve_universe(config["dataset"].get("universe", "all"))]


def _aux_state(info: dict, total: int) -> dict:
    ready = int(info.get("ready") or 0)
    failed = int(info.get("failed") or 0)
    if total and ready >= total:
        state = "ready"
    elif ready > 0:
        state = "partial"
    elif failed > 0:
        state = "failed"
    else:
        state = "needs_sync"
    return {"state": state, "ready": ready, "total": total, "failed": failed, "missing": max(0, total - ready - failed), "rows": info.get("rows"), "latest_date": info.get("latest_date")}


def availability(config: dict) -> dict:
    total = len(_codes(config))
    empty = {"ready": 0, "failed": 0, "missing": total, "rows": 0, "latest_date": None}
    try:
        from . import auxiliary as aux
        status = ml_dataset.aux_readiness(config)
    except Exception as error:
        message = f"{type(error).__name__}: {error}"
        return {
            "daily": {**_aux_state(empty, total), "error": message},
            "fundamentals": {**_aux_state(empty, total), "error": message},
            "sources": {"market": "ready", "aux": "unavailable", "fundamentals": "unavailable"},
        }
    daily_info=status.get("daily") or {}
    fund_info=status.get("fundamentals") or {}
    daily={**_aux_state(daily_info, daily_info.get("total",total)), **daily_info}
    fundamentals={**_aux_state(fund_info, fund_info.get("total",total)), **fund_info}
    if status.get("outcome")=="not_required":
        daily["state"]=fundamentals["state"]="not_required"
    return {
        "daily": daily,
        "fundamentals": fundamentals,
        "sources": {"market": "ready", "aux": daily["state"], "fundamentals": fundamentals["state"]},
    }


def _split_for(manifest: dict, config: dict) -> dict | None:
    try:
        return ml_dataset.split_preview(manifest, config["validation"])
    except Exception:
        return None


def _training_job() -> dict | None:
    active = ml_jobs.active_ml_job()
    if active and active.get("kind") == "ml_train":
        return active
    return ml_jobs.latest_training_job()


def runtime_info() -> dict:
    global _RUNTIME
    if _RUNTIME is None:
        info: dict[str, Any] = {
            "gpu_available": False, "gpu_name": None, "torch": None, "lightgbm": None,
            "ml_root": str(ml_dataset.ml_root()), "max_concurrent_jobs": None,
        }
        try:
            import torch
            info["torch"] = torch.__version__
            info["gpu_available"] = bool(torch.cuda.is_available())
            if info["gpu_available"]:
                info["gpu_name"] = torch.cuda.get_device_name(0)
        except Exception:
            pass
        try:
            import lightgbm
            info["lightgbm"] = lightgbm.__version__
        except Exception:
            pass
        try:
            from studio import jobs as studio_jobs
            info["max_concurrent_jobs"] = studio_jobs.job_settings().get("max_concurrent_jobs")
        except Exception:
            pass
        _RUNTIME = info
    return deepcopy(_RUNTIME)


def latest_session() -> str | None:
    try:
        index = ml_data.load_index("szzs")
        if not index.empty:
            valid = index.dropna(subset=["Close"])
            return valid.index.max().strftime("%Y-%m-%d") if len(valid) else None
    except Exception:
        pass
    try:
        entries = ml_data.resolve_universe("all")
        latest = None
        for entry in entries:
            frame = ml_data.load_ohlcv(entry["key"])
            if not frame.empty:
                candidate = frame.index.max().strftime("%Y-%m-%d")
                latest = candidate if latest is None or candidate > latest else latest
        return latest
    except Exception:
        return None


def _current_dataset(config: dict) -> tuple[dict | None, dict]:
    try:
        digest, payload, _ = ml_dataset.dataset_fingerprint(config)
        manifest = ml_dataset.load_manifest(digest, expected=payload)
    except FileNotFoundError:
        return None, {"status": "missing"}
    except (ml_dataset.DatasetError, OSError) as error:
        return None, {"status": "corrupt", "error": str(error)}
    return {
        "dataset": ml_dataset.dataset_summary(manifest),
        "matches_current": True,
        "split": _split_for(manifest, config),
    }, {"status": "current"}


def bootstrap() -> dict:
    saved = registry.load_settings()
    config = saved["config"]
    options = ml_data.universe_options()
    errors = ml_schema.validate_config(config)
    plan = None
    coverage_error = None
    if not any(item["path"] in {"dataset.start", "dataset.end", "dataset.universe"} for item in errors):
        try:
            plan = ml_data.plan_coverage(config)
        except Exception as error:
            coverage_error = f"{type(error).__name__}: {error}"
    prepared, cache = _current_dataset(config) if not errors and plan else (None, {"status": "unavailable"})
    try:
        avail = availability(config)
    except Exception as error:
        avail = {"sources": {"market": "ready", "aux": "unavailable", "fundamentals": "unavailable"}, "error": str(error)}
    active = ml_jobs.active_ml_job()
    return {
        "schema_version": ml_schema.SCHEMA_VERSION,
        "schema": ml_schema.schema_payload(universe_options=options),
        "config": config,
        "config_updated_at": saved.get("updated_at"),
        "presets": registry.list_presets(),
        "universe_options": options,
        "validation": {"valid": not errors, "errors": errors},
        "coverage": {"plan": plan, "error": coverage_error},
        "availability": avail,
        "prepared": prepared,
        "cache": cache,
        "jobs": {"active": active, "training": _training_job()},
        "models": registry.list_models(),
        "predictions": registry.list_predictions(40),
        "runtime": runtime_info(),
        "latest_session": latest_session(),
        "universe_warning": (
            "The selected universe is a saved 2026 screen rather than a historical index constituent list; this adds selection and survivorship bias."
            if config["dataset"].get("universe") != "all" else None
        ),
    }


def plan(config: Any) -> dict:
    config = ml_schema.normalize_config(config)
    errors = ml_schema.validate_config(config)
    result: dict[str, Any] = {"config": config, "validation": {"valid": not errors, "errors": errors}, "plan": None, "coverage_error": None, "availability": None, "prepared": None, "split": None, "cache": {"status": "unavailable"}}
    if errors:
        return result
    try:
        result["plan"] = ml_data.plan_coverage(config)
    except Exception as error:
        result["coverage_error"] = f"{type(error).__name__}: {error}"
        return result
    try:
        result["availability"] = availability(config)
    except Exception as error:
        result["availability"] = {"error": str(error)}
    result["prepared"], result["cache"] = _current_dataset(config)
    if result["prepared"]:
        result["split"] = result["prepared"]["split"]
    return result


def save_config(config: Any) -> dict:
    normalized = ml_schema.normalize_config(config)
    saved = registry.save_settings(normalized)
    errors = ml_schema.validate_config(saved["config"])
    return {"config": saved["config"], "validation": {"valid": not errors, "errors": errors}, "updated_at": saved["updated_at"]}


def reset_config() -> dict:
    return save_config(ml_schema.default_config())


def save_preset(name: str, config: Any, description: str = "") -> dict:
    saved = registry.save_preset(name, config, description=description)
    return {"preset": saved, "presets": registry.list_presets()}


def apply_preset(preset_id: str) -> dict:
    preset = registry.get_preset(preset_id)
    result = save_config(preset["config"])
    return {**result, "preset": preset}


def delete_preset(preset_id: str) -> dict:
    registry.delete_preset(preset_id)
    return {"presets": registry.list_presets()}


def config_from_model(model_id: str, duplicate: bool = False) -> dict:
    manifest = registry.get_model(model_id)
    config = ml_schema.normalize_config(manifest["config"])
    if duplicate:
        base = config["model"].get("name") or manifest.get("name") or "Model"
        config["model"]["name"] = f"Copy of {base}"[:80]
    saved = registry.save_settings(config)
    return {"config": saved["config"], "validation": {"valid": True, "errors": []}, "source_model": model_id}


def start_job(action: str, config: Any) -> dict:
    normalized = ml_schema.normalize_config(config)
    _require_valid(normalized)
    job = ml_jobs.start_ml_job(action, normalized)
    return {"job": job}


def retrain(model_id: str) -> dict:
    manifest = registry.get_model(model_id)
    config = ml_schema.normalize_config(manifest["config"])
    _require_valid(config)
    return {"job": ml_jobs.start_ml_job("train", config, triggered_by=f"retrain:{model_id}")}


def training_state(job_id: str) -> dict:
    try:
        return ml_jobs.training_state(job_id)
    except KeyError as error:
        raise ValueError(str(error)) from error


def active_training() -> dict:
    job = _training_job()
    if not job:
        return {"job": None, "history": []}
    try:
        return ml_jobs.training_state(job["job_id"])
    except Exception:
        return {"job": job, "history": []}


def dataset_preview(dataset_id: str, limit: int = 40, sample: int = 0) -> dict:
    if not isinstance(dataset_id, str) or any(ch not in "0123456789abcdef" for ch in dataset_id):
        raise ValueError("Invalid dataset id.")
    return ml_dataset.preview_rows(dataset_id, max(1, min(int(limit or 40), 200)), sample)


def models() -> dict:
    return {"models": registry.list_models()}


def model_detail(model_id: str) -> dict:
    manifest = registry.get_model(model_id)
    manifest.pop("model_dir", None)
    return {"model": manifest}


def rename_model(model_id: str, name: str) -> dict:
    manifest = registry.rename_model(model_id, name)
    manifest.pop("model_dir", None)
    return {"model": manifest, "models": registry.list_models()}


def delete_model(model_id: str) -> dict:
    registry.delete_model(model_id)
    return {"models": registry.list_models()}


def _convert_prediction_row(row: dict) -> dict:
    numeric = {"reference_value","predicted_value","actual_value","predicted_relative_move","actual_relative_move","encoded_prediction","reference_close", "predicted_return", "actual_return", "predicted_close", "actual_close", "error", "abs_error", "uncertainty_return", "interval_low", "interval_high"}
    out: dict[str, Any] = {}
    for key, value in row.items():
        if key in numeric:
            out[key] = float(value) if value not in (None, "") else None
        elif key == "rank":
            out[key] = int(float(value)) if value not in (None, "") else None
        else:
            out[key] = value if value != "" else None
    return out


def evaluation(model_id: str) -> dict:
    directory = registry.model_dir(model_id)
    manifest = registry.get_model(model_id)
    manifest.pop("model_dir", None)
    artifacts.verify_model(manifest, directory)
    metrics = json.loads((directory / manifest["metrics_file"]).read_text(encoding="utf-8"))
    history = json.loads((directory / manifest["history_file"]).read_text(encoding="utf-8"))
    importance = json.loads((directory / manifest["importance_file"]).read_text(encoding="utf-8"))
    test_rows: list[dict] = []
    csv_path = directory / manifest["test_predictions_file"]
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            test_rows = [_convert_prediction_row(row) for row in csv.DictReader(handle)]
    return {
        "manifest": manifest,
        "metrics": metrics,
        "history": history,
        "importance": importance,
        "test_rows": test_rows,
        "test_meta": {
            "rows": len(test_rows),
            "test_start": manifest.get("split", {}).get("test_start"),
            "test_end": manifest.get("split", {}).get("test_end"),
            "evaluated_in": metrics.get("evaluated_in", "simple_return"),
        },
    }


def export_model(model_id: str) -> tuple[bytes, str]:
    return registry.export_model_bytes(model_id)


def predict(model_id: str, prediction_date: str, universe: str = "model", *, diagnostic: bool = False, opening_snapshot=None) -> dict:
    manifest = registry.get_model(model_id)
    directory = registry.model_dir(model_id)
    record = ml_inference.predict(manifest, directory, prediction_date, universe or "model", diagnostic=diagnostic, opening_snapshot=opening_snapshot)
    saved = registry.save_prediction(record)
    return {"prediction": saved, "predictions": registry.list_predictions(40)}


def predictions() -> dict:
    return {"predictions": registry.list_predictions(100)}


def prediction_detail(prediction_id: str) -> dict:
    return {"prediction": registry.get_prediction(prediction_id)}


def prediction_export(prediction_id: str) -> tuple[bytes, str]:
    return registry.prediction_csv_bytes(prediction_id)
