"""Resolve and persist Studio's host-side storage directories."""

import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading

from quant_trading import config
from studio.preferences import _atomic_json

KINDS = ("quick", "replay", "search")
DIRECTORY_KEYS = ("default", *KINDS, "forward", "exports", "logs")
_LOCK = threading.Lock()


class MissingDirectories(ValueError):
    def __init__(self, paths):
        self.paths = sorted({str(path) for path in paths})
        super().__init__("Confirm directory creation for " + ", ".join(self.paths))


def _settings_path():
    return Path(config.RESULTS_ROOT) / "studio_storage.json"


def _read():
    try:
        return json.loads(_settings_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _candidate_directory(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Enter an absolute directory path on the Studio host")
    candidate = Path(value.strip())
    if not candidate.is_absolute() or (os.name == "nt" and str(candidate).startswith("\\\\")):
        raise ValueError("Enter an absolute local directory path on the Studio host")
    if os.name == "nt" and any(os.path.isreserved(part) for part in candidate.parts[1:]):
        raise ValueError("The path contains a name Windows reserves")
    try:
        path = candidate.resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Could not resolve directory {candidate}: {error}") from error
    if path == Path(path.anchor):
        raise ValueError("Choose a directory below the volume root")
    project = Path(config.PROJECT_ROOT).resolve()
    protected = (".git", ".venv", "data", "fool", "quant_trading", "studio", "tests")
    if path == project or any(path.is_relative_to(project / part) for part in protected):
        raise ValueError("Choose a separate output directory outside Studio's source and market data")
    system_folders = (
        [os.environ[name] for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)") if os.environ.get(name)]
        if os.name == "nt" else ["/etc", "/proc", "/sys", "/dev", "/usr"]
    )
    if any(path.is_relative_to(Path(folder).resolve()) for folder in system_folders):
        raise ValueError("Choose a user output directory outside system folders")
    return path


def _verify_directory(path, create=False):
    try:
        if create:
            path.mkdir(parents=True, exist_ok=True)
        with os.scandir(path):
            pass
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError as error:
        raise ValueError(f"Directory must be readable and writable: {path} ({error.strerror})") from error
    return path


def directory(value, *, create=False):
    path = _candidate_directory(value)
    if not path.exists() and not create:
        raise MissingDirectories([path])
    return _verify_directory(path, create)


def load():
    paths = _read()
    return {key: paths.get(key, "") for key in DIRECTORY_KEYS}


def default_forward_database():
    return Path(config.FORWARD_DATABASE_PATH).resolve()


def _defaults():
    root = Path(config.RESULTS_ROOT).resolve()
    return {
        **dict.fromkeys(("default", *KINDS), root),
        "forward": default_forward_database().parent,
        "exports": root / "studio_exports",
        "logs": root / "studio_jobs",
    }


def _resolved(paths, key):
    value = paths[key] or (paths["default"] if key in KINDS else "")
    return Path(value) if value else _defaults()[key]


def describe():
    paths = load()
    defaults = _defaults()
    return {
        "paths": paths,
        "builtin": str(defaults["default"]),
        "defaults": {key: str(path) for key, path in defaults.items()},
        "resolved": {key: str(_resolved(paths, key)) for key in DIRECTORY_KEYS},
        "capabilities": {
            "browse": os.name == "nt" and importlib.util.find_spec("tkinter") is not None,
            "open": os.name == "nt",
        },
    }


def save(changes, *, create_missing=False):
    if not isinstance(changes, dict) or set(changes) - set(DIRECTORY_KEYS):
        raise ValueError("Unsupported run storage settings")
    with _LOCK:
        record = _read()
        candidates = {
            key: None if value == "" else _candidate_directory(value)
            for key, value in changes.items()
        }
        missing = [path for path in candidates.values() if path is not None and not path.exists()]
        if missing and not create_missing:
            raise MissingDirectories(missing)
        # Check existing paths first. Creation happens only after explicit confirmation.
        for path in dict.fromkeys(candidates.values()):
            if path is not None and path not in missing:
                _verify_directory(path)
        for path in dict.fromkeys(missing):
            _verify_directory(path, create=True)
        databases = record.setdefault("forward_databases", [])
        for previous in (record.get("forward"), candidates.get("forward")):
            if previous:
                database = Path(previous) / default_forward_database().name
                if database.is_file() and str(database) not in databases:
                    databases.append(str(database))
        roots = record.setdefault("result_roots", [])
        for key in ("default", *KINDS):
            for value in (record.get(key), candidates.get(key)):
                if value and str(value) not in roots:
                    roots.append(str(value))
        for key, path in candidates.items():
            record[key] = str(path) if path is not None else ""
        _atomic_json(_settings_path(), record)
        return describe()


def result_roots():
    return [Path(value) for value in _read().get("result_roots", [])]


def new_forward_database(override=""):
    value = override or load()["forward"]
    if not value:
        return default_forward_database()
    base = directory(value)
    path = base / default_forward_database().name
    if path.resolve() != path:
        raise ValueError("The forward database cannot redirect to a different file")
    return path


def register_forward_database(path):
    if path == default_forward_database():
        return
    with _LOCK:
        record = _read()
        databases = record.setdefault("forward_databases", [])
        if str(path) not in databases:
            databases.append(str(path))
            _atomic_json(_settings_path(), record)


def forward_databases():
    record = _read()
    paths = [default_forward_database(), *(Path(value) for value in record.get("forward_databases", []))]
    if record.get("forward"):
        paths.append(Path(record["forward"]) / default_forward_database().name)
    return list(dict.fromkeys(paths))


def _base_directory(key, override="", *, defaults=None):
    paths = load() if defaults is None else defaults
    value = override or paths[key] or (paths["default"] if key in KINDS else "")
    if value:
        return directory(value)
    return _verify_directory(_defaults()[key], create=True)


def _managed_directory(base, name):
    namespace = base / name
    namespace.mkdir(exist_ok=True)
    if namespace.resolve() != namespace:
        raise ValueError(f"The Studio {name} folder cannot redirect to another directory")
    return namespace


def allocate(kind, override, job_id, *, defaults=None):
    base = _base_directory(kind, override, defaults=defaults)
    try:
        output = _managed_directory(base, "studio-output") / job_id
        output.mkdir(exist_ok=False)
        return output
    except OSError as error:
        raise ValueError(f"Could not reserve a unique run output beneath {base}: {error}") from error


def allocate_log(job_id, default_log, *, defaults):
    if not defaults["logs"]:
        return default_log
    base = _base_directory("logs", defaults=defaults)
    try:
        directory = _managed_directory(base, "studio-logs") / job_id
        directory.mkdir(exist_ok=False)
        return directory / "output.log"
    except OSError as error:
        raise ValueError(f"Could not reserve a log directory beneath {base}: {error}") from error


def allocate_export(override=""):
    if not isinstance(override, str):
        raise ValueError("Output directory must be a path string")
    try:
        return Path(tempfile.mkdtemp(prefix="export-", dir=_base_directory("exports", override.strip())))
    except OSError as error:
        raise ValueError(f"Could not create an export directory: {error}") from error


def save_export(payload):
    if not isinstance(payload, dict):
        raise ValueError("Export must be an object")
    filename = payload.get("filename")
    content = payload.get("content")
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,159}\.(?:csv|json|md)", filename):
        raise ValueError("Export names must be plain CSV, JSON or Markdown filenames")
    if os.name == "nt" and os.path.isreserved(filename):
        raise ValueError("Windows reserves this export filename")
    if not isinstance(content, str):
        raise ValueError("Export content must be text")
    path = allocate_export(payload.get("output_directory", "")) / filename
    with path.open("x", encoding="utf-8", newline="") as handle:
        handle.write(content)
    return {"path": str(path)}


def directory_action(action, payload):
    if not isinstance(payload, dict):
        raise ValueError("Directory action must be an object")
    value = payload.get("path", "")
    key = payload.get("key")
    if action == "ensure":
        return {"path": str(directory(value, create=payload.get("create_missing") is True))}
    if os.name != "nt":
        raise ValueError("Native folder controls are available when Studio runs on Windows")
    current = _resolved(load(), key) if key in DIRECTORY_KEYS else Path(config.PROJECT_ROOT)
    if value:
        try:
            path = _candidate_directory(value)
        except ValueError:
            if action != "browse":
                raise
            path = current
    else:
        path = current
    if action == "open":
        if not path.is_dir():
            raise ValueError("The folder does not exist. Save or create it first.")
        os.startfile(str(path), "explore")
        return {"path": str(path)}
    if action == "browse":
        if importlib.util.find_spec("tkinter") is None:
            raise ValueError("This Python installation has no native folder picker")
        while not path.is_dir() and path != path.parent:
            path = path.parent
        script = (
            "import json, sys, tkinter as tk; from tkinter import filedialog; "
            "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); "
            "print(json.dumps(filedialog.askdirectory(parent=root, title='Choose a Studio folder', "
            "initialdir=sys.argv[1], mustexist=True))); root.destroy()"
        )
        try:
            result = subprocess.run(
                [sys.executable, "-c", script, str(path)], capture_output=True, text=True,
                check=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (subprocess.SubprocessError, OSError) as error:
            raise ValueError("The native folder picker could not complete. Enter the path directly.") from error
        picked = json.loads(result.stdout)
        return {"path": str(_candidate_directory(picked)) if picked else None}
    raise ValueError("Unsupported directory action")
