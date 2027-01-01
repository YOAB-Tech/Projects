"""ML job submission built on Studio's persistent job store.

ML jobs use their own worker entrypoint, so backtest runners are untouched,
but their records, logs, cancellation markers and retries live in the same
``studio_jobs`` directory and therefore appear in Activity and Home.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import uuid

from studio import jobs as studio_jobs
from studio import storage

from . import registry


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ML_KINDS = {"ml_sync", "ml_prepare", "ml_train"}
ACTION_KIND = {"sync": "ml_sync", "prepare": "ml_prepare", "train": "ml_train"}
LABELS = {"sync": "ML data sync", "prepare": "ML dataset preparation", "train": "ML training"}


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _job_dir(job_id: str) -> Path:
    return Path(studio_jobs.JOBS_ROOT) / job_id


def live_history_path(job_id: str) -> Path:
    return _job_dir(job_id) / "live_history.json"


def read_live_history(job_id: str) -> list[dict]:
    try:
        value = json.loads(live_history_path(job_id).read_text(encoding="utf-8"))
        return value if isinstance(value, list) else []
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return []


def _atomic_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def active_ml_job() -> dict | None:
    active = [job for job in studio_jobs.list_jobs(limit=1, kinds=ML_KINDS) if job.get("status") in studio_jobs.ACTIVE_STATUSES]
    return active[0] if active else None


def latest_training_job() -> dict | None:
    records = studio_jobs.list_jobs(limit=1, kinds={"ml_train"})
    return records[0] if records else None


def training_state(job_id: str) -> dict:
    job = studio_jobs.get_job(job_id)
    if job.get("kind") not in ML_KINDS:
        raise KeyError("Not an ML job")
    return {"job": job, "history": read_live_history(job_id)}


def start_ml_job(action: str, config: dict, *, model_id: str | None = None, triggered_by: str = "train_button") -> dict:
    if action not in ACTION_KIND:
        raise ValueError("Unsupported ML job action")
    kind = ACTION_KIND[action]
    normalized = config
    with studio_jobs._CREATE_LOCK:
        active = studio_jobs._active_jobs()
        running_ml = [job for job in active if str(job.get("kind", "")).startswith("ml_")]
        if running_ml:
            raise RuntimeError(f"ML job {running_ml[0].get('job_id')} is already running. Wait for it to finish or cancel it first.")
        refresh_running = [job for job in active if job.get("kind") == "refresh" or job.get("refresh")]
        if refresh_running:
            raise RuntimeError("A full market-data refresh is running. Wait for it to finish before starting ML data work.")
        limit = studio_jobs.job_settings()["max_concurrent_jobs"]
        if len(active) >= limit:
            raise RuntimeError(f"Worker capacity is in use by {active[0].get('job_id')}. The cached job limit is {limit}.")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        job_id = f"ml-{action}-{stamp}-{uuid.uuid4().hex[:5]}"
        directory = _job_dir(job_id)
        directory.mkdir(parents=True, exist_ok=False)
        log_path = directory / "output.log"
        log_path.touch()
        if action == "train":
            model_id = model_id or registry.new_model_id()
        label = LABELS[action] + (f" · {normalized.get('model', {}).get('name', '')}" if action == "train" else "")
        now = _now_iso()
        job = {
            "job_id": job_id,
            "kind": kind,
            "label": label[:120],
            "status": "queued",
            "created_at": now,
            "started_at": None,
            "completed_at": None,
            "updated_at": now,
            "pid": None,
            "run_id": None,
            "error": None,
            "log_file": str(log_path.resolve()),
            "output_directory": None,
            "worker_protocol": 1,
            "refresh": False,
            "stage": "Queued",
            "elapsed_seconds": None,
            "job_source": "ml",
            "model_id": model_id if action == "train" else None,
            "model_name": normalized.get("model", {}).get("name") if action == "train" else None,
            "progress": {},
        }
        request = {
            "job_id": job_id,
            "kind": kind,
            "action": action,
            "project_root": str(PROJECT_ROOT),
            "options": {"config": normalized, "model_id": model_id if action == "train" else None, "triggered_by": triggered_by},
        }
        _atomic_json(directory / "job.json", job)
        _atomic_json(directory / "request.json", request)
        studio_jobs.launch_worker(job_id,"studio.ml.worker",directory/"request.json",log_path,log_mode="ab")
        return studio_jobs.get_job(job_id)


def retry_ml_job(job_id: str) -> dict:
    job = studio_jobs.get_job(job_id)
    if job.get("status") in studio_jobs.ACTIVE_STATUSES:
        raise RuntimeError("Wait for the active job to finish before retrying")
    request = studio_jobs.get_request(job_id)
    options = request.get("options") or {}
    action = request.get("action")
    config = options.get("config")
    if action not in ACTION_KIND or not isinstance(config, dict):
        raise ValueError("Stored ML job request is incomplete")
    return start_ml_job(action, config, triggered_by=f"retry:{job_id}")
