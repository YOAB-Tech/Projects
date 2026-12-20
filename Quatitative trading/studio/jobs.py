"""Persistent background jobs for the local Quant Trading Studio.

Workers are ordinary Python subprocesses. Each job has an atomic JSON record
and a plain-text log below ``backtest_results/studio_jobs``. This keeps slow
backtests independent of the browser and of the local HTTP server.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

from quant_trading import config


PROJECT_ROOT = Path(__file__).resolve().parent.parent
JOBS_ROOT = Path(config.RESULTS_ROOT) / "studio_jobs"
ALLOWED_JOB_KINDS = {"quick", "replay", "search"}
_CREATE_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(
        f"{path.name}.{os.getpid()}.{datetime.now().timestamp():.6f}.tmp"
    )
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    temporary.replace(path)


def _job_paths(job_id: str) -> tuple[Path, Path, Path]:
    if not job_id or any(char not in "0123456789abcdefghijklmnopqrstuvwxyz_-" for char in job_id):
        raise KeyError("Invalid job id")
    directory = JOBS_ROOT / job_id
    return directory / "job.json", directory / "request.json", directory / "output.log"


def _pid_is_running(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _read_job_file(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return None


def update_job(job_id: str, **changes):
    """Update a job record atomically; safe for calls from a worker."""
    job_path, _, _ = _job_paths(job_id)
    job = _read_job_file(job_path) or {"job_id": job_id}
    job.update(changes)
    job["updated_at"] = _now()
    _atomic_json(job_path, job)
    return job


def get_job(job_id: str):
    job_path, _, _ = _job_paths(job_id)
    job = _read_job_file(job_path)
    if not isinstance(job, dict):
        raise KeyError(f"Job not found: {job_id}")
    status = job.get("status")
    if status in {"queued", "running"} and job.get("pid") and not _pid_is_running(job["pid"]):
        # A normal worker writes its own terminal status. Reaching this branch
        # means it was terminated externally or crashed before recording that.
        if status == "running":
            job = update_job(
                job_id,
                status="failed",
                error="The worker process exited before writing a final status.",
                completed_at=_now(),
            )
    return job


def list_jobs(limit: int = 30):
    if not JOBS_ROOT.exists():
        return []
    items = []
    for directory in sorted(
        (item for item in JOBS_ROOT.iterdir() if item.is_dir()),
        key=lambda item: item.name,
        reverse=True,
    )[:limit]:
        try:
            items.append(get_job(directory.name))
        except KeyError:
            continue
    return items


def read_log(job_id: str, tail_bytes: int = 48_000) -> str:
    _, _, log_path = _job_paths(job_id)
    get_job(job_id)
    try:
        size = log_path.stat().st_size
        with log_path.open("rb") as handle:
            handle.seek(max(0, size - int(tail_bytes)))
            data = handle.read()
        return data.decode("utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def get_request(job_id: str):
    """Return the stored worker request without exposing arbitrary paths."""
    _, request_path, _ = _job_paths(job_id)
    request = _read_job_file(request_path)
    if not isinstance(request, dict):
        raise KeyError(f"Request not found: {job_id}")
    return request


def retry_job(job_id: str):
    request = get_request(job_id)
    options = request.get("options")
    if not isinstance(options, dict):
        raise ValueError("Stored job request has no valid options")
    return create_job(str(request.get("kind") or ""), options)


def _active_jobs():
    return [
        job
        for job in list_jobs(limit=200)
        if job.get("status") in {"queued", "running"}
    ]


def create_job(kind: str, options: dict):
    """Start one isolated worker and return its persistent job record."""
    with _CREATE_LOCK:
        if kind not in ALLOWED_JOB_KINDS:
            raise ValueError(f"Unsupported job kind: {kind}")

        active = _active_jobs()
        if active:
            current = active[0]
            raise RuntimeError(
                f"Job {current['job_id']} is already running. "
                "Finish it before starting another execution job."
            )

        now = datetime.now()
        base = now.strftime("%Y%m%d_%H%M%S_%f")
        for suffix in range(100):
            job_id = base if not suffix else f"{base}_{suffix:02d}"
            job_path, request_path, log_path = _job_paths(job_id)
            try:
                job_path.parent.mkdir(parents=True, exist_ok=False)
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError("Could not allocate a job directory")

        labels = {
            "quick": "Quick backtest",
            "replay": "Top-N replay",
            "search": "Full strategy search",
        }
        job = {
            "job_id": job_id,
            "kind": kind,
            "label": labels[kind],
            "status": "queued",
            "created_at": _now(),
            "started_at": None,
            "completed_at": None,
            "updated_at": _now(),
            "pid": None,
            "run_id": None,
            "error": None,
            "log_file": str(log_path.resolve()),
        }
        request = {
            "job_id": job_id,
            "kind": kind,
            "options": options,
            "project_root": str(PROJECT_ROOT),
        }
        _atomic_json(job_path, job)
        _atomic_json(request_path, request)

        creation_flags = 0
        if os.name == "nt":
            creation_flags = (
                getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
        environment = os.environ.copy()
        environment["PYTHONUNBUFFERED"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        try:
            with log_path.open("wb") as output, open(os.devnull, "rb") as input_stream:
                process = subprocess.Popen(
                    [sys.executable, "-u", "-m", "studio.worker", str(request_path)],
                    cwd=str(PROJECT_ROOT),
                    stdin=input_stream,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    env=environment,
                    creationflags=creation_flags,
                    close_fds=True,
                )
        except Exception as error:
            job = update_job(
                job_id,
                status="failed",
                completed_at=_now(),
                error=f"{type(error).__name__}: {error}",
            )
            raise RuntimeError(f"Could not start the background worker: {error}") from error

        current = _read_job_file(job_path) or job
        if current.get("status") == "queued":
            current.update(
                {
                    "status": "running",
                    "pid": process.pid,
                    "started_at": current.get("started_at") or _now(),
                    "updated_at": _now(),
                }
            )
            _atomic_json(job_path, current)
        return current
