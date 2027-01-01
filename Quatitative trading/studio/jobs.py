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

from quant_trading import config, optimizers
from studio import instruments, storage


PROJECT_ROOT = Path(__file__).resolve().parent.parent
JOBS_ROOT = Path(config.RESULTS_ROOT) / "studio_jobs"
ALLOWED_JOB_KINDS = {"quick", "replay", "search", "refresh"}
ACTIVE_STATUSES = {"queued", "running", "cancellation_requested"}
_CREATE_LOCK = threading.Lock()
_PROCESSES = {}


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


def job_settings():
    """Studio overrides apply at submission time, independently of CLI defaults."""
    defaults = {
        "saved_equity_count": config.SAVED_EQUITY_COUNT,
        "max_concurrent_jobs": config.STUDIO_MAX_CONCURRENT_JOBS,
        "search_memory_diagnostics": config.SEARCH_MEMORY_DIAGNOSTICS,
    }
    overrides = _read_job_file(JOBS_ROOT / "settings.json")
    if not overrides:
        return defaults
    try:
        return _validate_job_settings(overrides)
    except ValueError:
        return defaults


def _validate_job_settings(values):
    if not isinstance(values, dict) or set(values) != {
        "saved_equity_count", "max_concurrent_jobs", "search_memory_diagnostics"
    }:
        raise ValueError("Expected all three job settings")
    curves = values["saved_equity_count"]
    limit = values["max_concurrent_jobs"]
    if type(curves) is not int or not 0 <= curves <= 100:
        raise ValueError("Saved equity curves must be an integer from 0 to 100")
    if type(limit) is not int or limit < 1:
        raise ValueError("Maximum concurrent jobs must be a positive integer")
    if type(values["search_memory_diagnostics"]) is not bool:
        raise ValueError("Search memory diagnostics must be true or false")
    return values


def save_job_settings(values):
    with _CREATE_LOCK:
        if isinstance(values, dict) and set(values) == {"reset"} and values["reset"] is True:
            (JOBS_ROOT / "settings.json").unlink(missing_ok=True)
        else:
            _atomic_json(JOBS_ROOT / "settings.json", _validate_job_settings(values))
        return job_settings()


def _pid_is_running(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 5
        try:
            return kernel.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT
        finally:
            kernel.CloseHandle(handle)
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


def _recover_result(job):
    """Read only the unique output reserved for this job, even without an index."""
    from quant_trading import publication

    kinds = {
        "quick": ("studio_runs/runs", ("equity_curve.csv", "operations.csv", "result.json",
                                       "run_config.json", "market_inputs.npz")),
        "search": (config.RUNS_SUBDIR, publication.SEARCH_REQUIRED),
        "replay": ("custom_replays/runs", ("replayed_leaderboard.csv", "replay_config.json")),
    }
    if job.get("kind") not in kinds or not job.get("output_directory"):
        return job
    root = Path(job["output_directory"]).resolve()
    if root.name != job["job_id"] or root.parent.name != "studio-output":
        return job
    folder, required = kinds[job["kind"]]
    runs = root / folder
    candidates = [p for p in runs.glob("*") if p.is_dir() and not p.name.startswith(".")]
    if len(candidates) != 1:
        return job
    directory = candidates[0]
    if directory.resolve() != directory or job.get("run_id") not in (None, directory.name):
        return job
    try:
        if publication.committed(directory, required):
            return {**job, "status": "completed", "stage": None, "error": None,
                    "run_id": directory.name, "recovered_directory": str(directory),
                    "cancellation_too_late": cancellation_requested(job["job_id"])}
    except (ValueError, OSError) as error:
        return {**job, "status": "failed", "error": f"Publication verification failed: {error}"}
    if job["kind"] == "search" and all((directory / name).is_file()
                                       for name in ("candidates.jsonl", "run_config.json")):
        return {**job, "run_id": directory.name, "recovered_directory": str(directory)}
    return job


def _valid_job_record(record, job_id):
    # Stage-only records (e.g. orphaned worker updates) are not submitted jobs.
    return (isinstance(record, dict) and record.get("job_id") == job_id
            and all(isinstance(record.get(key), str) and record[key].strip()
                    for key in ("kind", "status")))


def get_job(job_id: str):
    job_path, _, _ = _job_paths(job_id)
    job = _read_job_file(job_path)
    if not _valid_job_record(job, job_id):
        raise KeyError(f"Job not found or incomplete: {job_id}")
    if job.get("status") in ACTIVE_STATUSES:
        process = _PROCESSES.get(job_id)
        if process is not None:
            alive = process.poll() is None
        elif job.get("pid"):
            alive = _pid_is_running(job["pid"])
        else:
            created = datetime.fromisoformat(job["created_at"])
            alive = (datetime.now().astimezone() - created).total_seconds() < 30
        if not alive:
            # The worker may have committed its terminal record since our first read.
            job = _read_job_file(job_path) or job
            if job.get("status") in ACTIVE_STATUSES:
                job = {**job, "status": "interrupted",
                       "error": "The worker exited before writing a final status."}
        elif cancellation_requested(job_id):
            job["status"] = "cancellation_requested"
    if job.get("status") in {"interrupted", "failed", "cancelled"}:
        job = _recover_result(job)
    job["cancellable"] = bool(
        job.get("worker_protocol") == 1 and job.get("status") in {"queued", "running"}
    )
    return job


def cancellation_requested(job_id):
    job_path, _, _ = _job_paths(job_id)
    return job_path.with_name("cancel.requested").is_dir()


def cancel_job(job_id):
    job = get_job(job_id)
    if job["status"] in {"cancellation_requested", "cancelled"}:
        return job
    if not job["cancellable"]:
        raise RuntimeError("This job cannot be stopped in its current state")
    job_path, _, _ = _job_paths(job_id)
    # A separate marker leaves job.json with a single writer, even after a restart.
    job_path.with_name("cancel.requested").mkdir(exist_ok=True)
    return get_job(job_id)


def job_records():
    if JOBS_ROOT.exists():
        for path in JOBS_ROOT.glob("*/job.json"):
            record = _read_job_file(path)
            if _valid_job_record(record, path.parent.name):
                yield record


def job_order_key(job):
    """Active jobs first; compare creation instants, not opaque IDs."""
    instant = float("-inf")
    for field in ("created_at", "updated_at"):
        try:
            stamp = datetime.fromisoformat(str(job.get(field) or ""))
            # Legacy naive records were written in local time.
            instant = stamp.timestamp()
            break
        except (ValueError, TypeError, OverflowError, OSError):
            continue
    return (job.get("status") in ACTIVE_STATUSES, instant, str(job.get("job_id") or ""))


def list_jobs(limit: int = 30, *, kinds=None):
    items = []
    for record in job_records():
        if kinds is not None and record.get("kind") not in kinds:
            continue
        try:
            items.append(get_job(record["job_id"]))
        except (KeyError, ValueError):
            continue
    items.sort(key=job_order_key, reverse=True)
    return items[:max(0, int(limit))]


def read_log(job_id: str, tail_bytes: int = 48_000) -> str:
    return read_log_page(job_id, tail_bytes=tail_bytes)["log"]


def read_log_page(job_id: str, *, before: int | None = None, tail_bytes: int = 48_000) -> dict:
    """Read a bounded range ending at EOF or the previous page's byte offset."""
    if before is not None and before < 0:
        raise ValueError("Invalid log offset")
    _, _, log_path = _job_paths(job_id)
    job = get_job(job_id)
    if job.get("log_file"):
        stored = Path(job["log_file"])
        # Older job records can contain an absolute path from a previous checkout.
        if not log_path.is_file() or stored.parent.parent.name == "studio-logs":
            log_path = stored
    try:
        with log_path.open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            end = size if before is None else min(before, size)
            start = max(0, end - max(0, int(tail_bytes)))
            # Back up to a UTF-8 character boundary so Chinese symbols survive paging.
            offset = max(0, start - 3)
            handle.seek(offset)
            data = handle.read(end - offset)
        cut = start - offset
        while 0 < cut < len(data) and data[cut] & 0xC0 == 0x80:
            cut -= 1
        return {"log": data[cut:].decode("utf-8", errors="replace"), "log_start": offset + cut}
    except FileNotFoundError:
        return {"log": "", "log_start": 0}


def get_request(job_id: str):
    """Return the stored worker request without exposing arbitrary paths."""
    _, request_path, _ = _job_paths(job_id)
    request = _read_job_file(request_path)
    if not isinstance(request, dict):
        raise KeyError(f"Request not found: {job_id}")
    return request


def retry_job(job_id: str):
    if get_job(job_id)["status"] in ACTIVE_STATUSES:
        raise RuntimeError("Wait for the active job to finish before retrying")
    request = get_request(job_id)
    options = request.get("options")
    if not isinstance(options, dict):
        raise ValueError("Stored job request has no valid options")
    if str(request.get("kind") or "").startswith("ml_"):
        from studio.ml import jobs as ml_jobs
        return ml_jobs.retry_ml_job(job_id)
    if request.get("kind") == "refresh":
        # Jobs saved before benchmark support refreshed stocks only.
        options.setdefault("benchmarks", [])
    return create_job(str(request.get("kind") or ""), options)


def _active_jobs():
    return [
        job
        for job in list_jobs(limit=200)
        if job.get("status") in ACTIVE_STATUSES
    ]


def refresh_options(options):
    """Snapshot the selected stocks and configured benchmarks for this refresh."""
    if options.get("confirmed") is not True:
        raise ValueError("Confirm the full history refresh first")
    products = options.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("Select at least one stock")
    activate = options.get("activate") is True
    known = instruments.symbols(include_inactive=activate)
    if any(not isinstance(key, str) or key not in known for key in products):
        raise ValueError("Select only stocks in the configured universe")
    benchmarks = options.get("benchmarks", list(config.INDEX_DICTIONARY))
    if not isinstance(benchmarks, list) or any(
        not isinstance(key, str) or key not in config.INDEX_DICTIONARY for key in benchmarks
    ):
        raise ValueError("Select only configured benchmarks")
    if set(products).intersection(benchmarks):
        raise ValueError("Stocks and benchmarks must have separate cache tables")
    provider = options.get("data_provider")
    if provider not in ("yfinance", "tushare"):
        raise ValueError("Choose Yahoo Finance or Tushare")
    return {"confirmed": True, "products": list(dict.fromkeys(products)),
            **({"activate": True} if activate else {}),
            "benchmarks": list(dict.fromkeys(benchmarks)), "data_provider": provider}


def launch_worker(job_id,entrypoint,request_path,log_path,*,log_mode="xb"):
    """Shared subprocess/log/reaping lifecycle; caller holds the creation lock."""
    if entrypoint not in {"studio.worker","studio.ml.worker"}:
        raise ValueError("Unknown Studio worker entrypoint")
    creation_flags=0
    if os.name=="nt":
        creation_flags=getattr(subprocess,"CREATE_NEW_PROCESS_GROUP",0)|getattr(subprocess,"CREATE_NO_WINDOW",0)
    environment=os.environ.copy()
    environment.update(PYTHONUNBUFFERED="1",PYTHONIOENCODING="utf-8")
    try:
        with Path(log_path).open(log_mode) as output,open(os.devnull,"rb") as input_stream:
            process=subprocess.Popen([sys.executable,"-u","-m",entrypoint,str(Path(request_path).resolve())],
                cwd=str(PROJECT_ROOT),stdin=input_stream,stdout=output,stderr=subprocess.STDOUT,
                env=environment,creationflags=creation_flags,close_fds=True)
    except Exception as error:
        update_job(job_id,status="failed",completed_at=_now(),stage=None,error=f"{type(error).__name__}: {error}")
        raise RuntimeError(f"Could not start the background worker: {error}") from error
    _PROCESSES[job_id]=process
    def reap():
        process.wait()
        _PROCESSES.pop(job_id,None)
    threading.Thread(target=reap,daemon=True).start()
    return process


def create_job(kind: str, options: dict):
    """Start one isolated worker and return its persistent job record."""
    with _CREATE_LOCK:
        if kind not in ALLOWED_JOB_KINDS:
            raise ValueError(f"Unsupported job kind: {kind}")

        settings = job_settings()
        if kind == "search":
            options = {
                "saved_equities": settings["saved_equity_count"],
                **options, **optimizers.options(config, options),
                "search_memory_diagnostics": settings["search_memory_diagnostics"],
            }
        if kind == "refresh":
            options = refresh_options(options)
        else:
            engine = dict(options.get("engine") or {})
            refresh = engine.get("refresh", config.ENGINE_SETTINGS.get("refresh", False))
            if kind == "replay" and "cost_scenario" in options:
                refresh = False
            if not isinstance(refresh, bool):
                raise ValueError("Refresh must be true or false")
            options = {**options, "engine": {**engine, "refresh": refresh}}
        active = _active_jobs()
        refresh = kind == "refresh" or options["engine"]["refresh"]
        limit = settings["max_concurrent_jobs"]
        if type(limit) is not int or limit < 1:
            raise ValueError("STUDIO_MAX_CONCURRENT_JOBS must be a positive integer")
        if len(active) >= limit or (active and refresh) or any(job.get("refresh") for job in active):
            current = active[0]
            raise RuntimeError(
                f"Worker capacity is in use by {current['job_id']}. "
                f"Cached job limit is {limit}. Refresh jobs require exclusive access."
            )
        override = options.get("output_directory", "")
        if not isinstance(override, str):
            raise ValueError("Output directory must be a path string")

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
        try:
            defaults = storage.load()
            log_path = storage.allocate_log(job_id, log_path, defaults=defaults)
            output_directory = None if kind == "refresh" else storage.allocate(
                kind, override.strip(), job_id, defaults=defaults
            )
        except (ValueError, OSError):
            job_path.parent.rmdir()
            raise

        labels = {
            "quick": "Quick backtest",
            "replay": "Top-N replay",
            "search": "Full strategy search",
            "refresh": "Full history refresh",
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
            "output_directory": str(output_directory) if output_directory else None,
            "worker_protocol": 1,
            "refresh": bool(refresh),
        }
        if kind == "refresh":
            job["data_provider"] = options["data_provider"]
            job["product_count"] = len(options["products"])
            job["benchmark_count"] = len(options["benchmarks"])
        request = {
            "job_id": job_id,
            "kind": kind,
            "options": options,
            "project_root": str(PROJECT_ROOT),
            "output_directory": job["output_directory"],
        }
        _atomic_json(job_path, job)
        _atomic_json(request_path, request)

        launch_worker(job_id,"studio.worker",request_path,log_path,log_mode="xb")
        return get_job(job_id)
