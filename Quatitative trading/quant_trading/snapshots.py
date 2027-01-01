"""Portable daily bars and provenance for a single research run."""

from hashlib import sha256
import inspect
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd


FILE = "market_inputs.npz"
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def implementation(settings, method=None):
    from .forward.execution import engine_fingerprint

    root = Path(__file__).resolve().parent
    digest = sha256(engine_fingerprint().encode())
    for source in ("strategies.py", "kline_patterns.py", "analyze.py", "execute.py", "snapshots.py", "publication.py",
                   "../fool/core/Engine.py", "../fool/core/corporate_actions.py", "../fool/utils/Helper.py", "universe.py"):
        digest.update((root / source).read_text(encoding="utf8").encode())
    if method in ("coordinate", "tpe"):
        digest.update((root / "optimizers.py").read_text(encoding="utf8").encode())
    if method == "tpe":
        from importlib.metadata import version
        digest.update(version("optuna").encode())
    scorer = getattr(settings, "SCORE_FUNCTION", None)
    if scorer:
        digest.update(inspect.getsource(scorer).encode())
    digest.update(f"{pd.__version__}/{np.__version__}".encode())
    return digest.hexdigest()


def _hash_config(payload, version=2):
    if version==2:
        # Explicitly retain execution-relevant order; ordinary metadata remains
        # order-insensitive. Replays use products whereas searches use stocks.
        ordered=dict(payload)
        for field in ("stocks","products","indexes","benchmark_index_weights"):
            if isinstance(ordered.get(field),dict):
                ordered[field]=list(ordered[field].items())
        payload=ordered
    elif version!=1:
        raise ValueError("Unsupported snapshot version")
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _verify_group_order(payload,groups):
    for index,field in enumerate(("stocks" if "stocks" in payload else "products","indexes")):
        if field in payload and list(payload[field])!=groups[index]:
            raise ValueError(f"Saved {field} order differs from frozen group identity")


def save(directory, settings, templates, payload):
    """Capture OHLCV including indicator history. Never deserialize Python objects."""
    arrays = {}
    groups = []
    action_snapshots = {}
    for group, frames in enumerate(templates):
        groups.append(list(frames))
        for i, frame in enumerate(frames.values()):
            key = f"g{group}_{i}"
            arrays[key + "d"] = frame.index.to_numpy(dtype="datetime64[ns]")
            if "RawOpen" in frame:
                raw = frame[["RawOpen", "RawHigh", "RawLow", "RawClose", "Volume", "AdjFactor"]].copy()
                raw.columns = [*COLUMNS, "AdjFactor"]
                arrays[key] = raw.to_records(index=False)
            else:
                arrays[key] = frame[COLUMNS].to_records(index=False)
            if "corporate_actions" in frame.attrs:
                action_snapshots[key] = frame.attrs["corporate_actions"]
    start, end = settings._research_sessions
    buffer = io.BytesIO()
    np.savez_compressed(buffer, **arrays)
    data = buffer.getvalue()
    path = Path(directory) / FILE
    with path.open("xb") as handle:
        handle.write(data)
    _verify_group_order(payload,groups)
    metadata = dict(version=2, identifier=FILE, sha256=sha256(data).hexdigest(),
                    bytes=len(data), start=start, end=end, groups=groups,
                    implementation=implementation(settings, payload.get("stage2_optimizer")))
    if action_snapshots:
        metadata["corporate_actions"] = action_snapshots
    payload["input_snapshot"] = metadata
    metadata["configuration_sha256"] = _hash_config(payload)


def load(directory, payload, settings=None, group=None):
    meta = dict(payload["input_snapshot"])
    checksum = meta.pop("configuration_sha256")
    if meta.get("version") not in (1,2) or checksum != _hash_config({**payload, "input_snapshot": meta},meta["version"]):
        raise ValueError("Saved input configuration failed verification")
    _verify_group_order(payload,meta["groups"])
    if settings is not None and meta["implementation"] != implementation(settings, payload.get("stage2_optimizer")):
        raise ValueError("Engine, scoring or data libraries differ from the saved search")
    data = (Path(directory) / FILE).read_bytes()
    if sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("Saved market data failed verification")
    result = []
    with np.load(io.BytesIO(data), allow_pickle=False) as archive:
        for g, names in enumerate(meta["groups"]):
            frames = {}
            if group is None or g == group:
                for i, name in enumerate(names):
                    key = f"g{g}_{i}"
                    frame = pd.DataFrame.from_records(archive[key])
                    frame.index = pd.DatetimeIndex(archive[key + "d"], name="Date")
                    if key in meta.get("corporate_actions", {}):
                        frame.attrs["corporate_actions"] = meta["corporate_actions"][key]
                    frames[name] = frame
            result.append(frames)
    if settings is not None:
        settings.ENGINE_SETTINGS.update(timespan=None, start_date=meta["start"],
                                        end_date=meta["end"], refresh=False)
    return tuple(result)

def checkpoint(directory, snapshot, record):
    """One checksummed line per finished trial. A torn final line can be retried."""
    payload = json.dumps(record, ensure_ascii=False, default=str)
    digest = sha256((snapshot["configuration_sha256"] + payload).encode()).hexdigest()
    with (directory / "candidates.jsonl").open("a", encoding="utf8") as file:
        file.write(digest + " " + payload + "\n")


def recovered(directory, snapshot):
    records = {}
    with (directory / "candidates.jsonl").open(encoding="utf8", errors="replace") as file:
        for line in file:
            if not line.endswith("\n"):
                break
            digest, _, payload = line.rstrip("\n").partition(" ")
            if digest != sha256((snapshot["configuration_sha256"] + payload).encode()).hexdigest():
                raise ValueError("Candidate checkpoint failed verification")
            record = json.loads(payload)
            if not record.get("error"):
                records[record["run"]] = record
    return records
