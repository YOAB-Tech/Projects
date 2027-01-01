"""Verified terminal result marker; partial files do not certify a run."""
import hashlib
import json
import os
from pathlib import Path
import uuid

MARKER="publication.json"
SEARCH_REQUIRED=("leaderboard.csv","subset_ranking.csv","exhaustive_summary.csv",
                 "best_strategy.json","best_equity_curve.csv","best_operations.csv",
                 "run_config.json","market_inputs.npz")

def _hash(path):
    hash=hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda:file.read(1024*1024),b""):
            hash.update(block)
    return hash.hexdigest()

def _path(directory,name):
    path=directory/name
    if Path(name).is_absolute() or not path.resolve().is_relative_to(directory.resolve()) or not path.is_file():
        raise ValueError(f"Missing or unsafe publication artifact: {name}")
    return path

def atomic_csv(frame,path,**kwargs):
    path=Path(path)
    temp=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    try:
        frame.to_csv(temp,**kwargs)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def seal(directory,required,*,checkpoint=None):
    directory=Path(directory)
    if (directory/MARKER).exists():
        if committed(directory):
            raise ValueError("Run already committed")
    for name in required:
        _path(directory,name)
    files={path.relative_to(directory).as_posix():_hash(path) for path in directory.rglob("*")
           if path.is_file() and path.name!=MARKER and not path.name.endswith(".tmp")}
    payload={"version":1,"required":list(required),"checksums":files}
    if checkpoint:
        checkpoint()
    temp=directory/(MARKER+"."+uuid.uuid4().hex+".tmp")
    try:
        with temp.open("x",encoding="utf-8") as handle:
            json.dump(payload,handle,indent=2,sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp,directory/MARKER)
    finally:
        temp.unlink(missing_ok=True)
    return payload

def committed(directory, required=()):
    directory=Path(directory)
    marker=directory/MARKER
    if not marker.is_file():
        return False
    payload=json.loads(marker.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Invalid publication marker")
    files = payload.get("checksums")
    listed = payload.get("required")
    if (payload.get("version") != 1 or not isinstance(files, dict) or not files
            or not isinstance(listed, list) or not listed or not all(isinstance(n, str) for n in listed)
            or not set(required) <= set(listed) <= set(files)):
        raise ValueError("Invalid publication marker")
    for name,digest in files.items():
        if _hash(_path(directory,name))!=digest:
            raise ValueError(f"Publication checksum mismatch: {name}")
    return True

class CommittedRun(str):
    """String-compatible run identifier with a verified commit location."""
    def __new__(cls,run_id,directory):
        instance=super().__new__(cls,run_id)
        instance.directory=Path(directory)
        return instance
