"""Fail-closed local artifact validation. Digests detect damage, not authenticity."""
import hashlib
import json
import math
from pathlib import Path
import re
import numpy as np

from .candles import CANDLE_IDS, PRICE_ENCODINGS, VOLUME_ENCODINGS, candle_contract
from .input_design import model_input_contract

class IntegrityError(ValueError):
    pass

def sha256_file(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()

def safe_path(directory,name):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+",name) or name in {".",".."}:
        raise IntegrityError("Unsafe artifact path")
    directory=Path(directory).resolve()
    path=directory/name
    if path.resolve().parent != directory or not path.is_file():
        raise IntegrityError(f"Missing or unsafe artifact path: {name}")
    return path

def verify_files(directory, names, checksums):
    paths={name:safe_path(directory,name) for name in names}
    if not isinstance(checksums,dict):
        raise IntegrityError("Missing artifact checksums")
    for name in paths:
        expected=checksums.get(name)
        if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{64}",expected):
            raise IntegrityError(f"Missing or invalid checksum for {name}")
        if sha256_file(paths[name]) != expected:
            raise IntegrityError(f"Artifact checksum mismatch: {name}")
    return paths

def _verify_input_design(manifest, prep):
    channels, dataset, config = manifest["channels"], manifest["dataset"], manifest["config"]
    if "input_design" not in manifest and "input_design" not in prep:
        # A historical artifact cannot have candle channels or the new mode selector.
        if ("lgbm_input_mode" in config["model"] or dataset.get("candle_contract") is not None
                or any(ch.get("base", ch["name"]) in CANDLE_IDS for ch in channels)):
            raise IntegrityError("Missing model input design")
        return
    if (config["model"]["architecture"] != manifest["architecture"]
            or config["dataset"]["lookback"] != manifest["lookback"]
            or dataset["lookback"] != manifest["lookback"] or dataset["feature_count"] != len(channels)):
        raise IntegrityError("Model input dimensions mismatch")
    selected = list(config["features"]["selected"])
    if selected != dataset["config"]["features"]["selected"] or selected != dataset["cache_payload"]["selected"]:
        raise IntegrityError("Frozen feature order mismatch")
    if config["dataset"]["decision_phase"] == "open":
        selected.append("open_gap")
    flags = config["dataset"]["missing_flags"] and config["dataset"]["missing_policy"] == "median_impute"
    expected = [(name, name, False) for name in selected]
    if flags:
        expected.extend((f"__missing__{name}", name, True) for name in selected)
    if (dataset["selected_logical_features"] != selected or dataset["missing_flags"] != flags
            or [(ch["name"], ch["base"], ch["is_flag"]) for ch in channels] != expected):
        raise IntegrityError("Model input channels mismatch")
    design = model_input_contract(config, channels)
    if manifest.get("input_design") != design or prep.get("input_design") != design:
        raise IntegrityError("Model input design mismatch")
    candle = design["candle_contract"]
    if (candle != dataset.get("candle_contract") or candle != candle_contract(dataset["config"])
            or candle != dataset["cache_payload"].get("candle_contract")
            or candle and (candle["price_encoding"] not in PRICE_ENCODINGS
                           or candle["volume_encoding"] not in VOLUME_ENCODINGS
                           or candle["price_basis"] != dataset["price_basis"])):
        raise IntegrityError("Candle encoding mismatch")


def verify_model(manifest,directory):
    architecture=manifest.get("architecture")
    if architecture not in {"gru","lightgbm"}:
        raise IntegrityError("Unsupported model architecture")
    required={"preprocessing_file":"preprocessing.json"}
    required.update({"weights_file":"weights.npz"} if architecture=="gru" else {"model_text_file":"model.txt"})
    for field,name in (("metrics_file","metrics.json"),("importance_file","importance.json"),("history_file","history.json"),("test_predictions_file","test_predictions.csv")):
        if field in manifest:
            required[field]=name
    for field,name in required.items():
        if manifest.get(field)!=name:
            raise IntegrityError(f"Invalid artifact path: {field}")
    # Verify weights first (and every named file) before JSON/NPZ/model parsing.
    checksums=manifest.get("checksums_sha256")
    if not isinstance(checksums,dict):
        raise IntegrityError("Missing artifact checksums")
    paths=verify_files(directory, list(dict.fromkeys([*required.values(),*checksums])), checksums)
    try:
        prep=json.loads(paths["preprocessing.json"].read_text(encoding="utf-8"))
        from . import SCHEMA_VERSION,FEATURE_VERSION
        if manifest["schema_version"]!=SCHEMA_VERSION or not 1<=manifest["feature_version"]<=FEATURE_VERSION:
            raise IntegrityError("Unsupported model schema or feature version")
        channels=manifest["channels"]
        if not isinstance(channels,list) or len(channels)!=manifest["feature_count"] or not channels:
            raise IntegrityError("Invalid model channel dimensions")
        names=[ch["name"] for ch in channels]
        if len(set(names))!=len(names) or prep["channels"]!=channels or prep["preprocessor"]["channels"]!=channels:
            raise IntegrityError("Model/preprocessing channel order mismatch")
        for field in ("lookback","horizon","target_type"):
            if manifest[field]!=prep[field]:
                raise IntegrityError(f"Model/preprocessing {field} mismatch")
        if prep["target_type"] not in {"simple_return","log_return","excess_return"} or not isinstance(prep["horizon"],int) or not isinstance(prep["lookback"],int) or prep["lookback"]<1 or prep["horizon"]<0:
            raise IntegrityError("Invalid target or window contract")
        if not math.isfinite(float(prep["target_mean"])) or not math.isfinite(float(prep["target_std"])) or float(prep["target_std"])<=0:
            raise IntegrityError("Invalid target scale")
        pp=prep["preprocessor"]
        if not pp.get("fitted"):
            raise IntegrityError("Unfitted preprocessor")
        for key in ("mean","std","median","q_low","q_high","q25","q75"):
            vals=np.asarray(pp[key],dtype=float)
            if vals.shape!=(len(channels),) or not np.isfinite(vals).all() or (key=="std" and (vals<=0).any()):
                raise IntegrityError(f"Invalid preprocessing dimensions/scales: {key}")
        dataset=manifest["dataset"]
        if manifest.get("target_spec") is not None:
            from .targets import TargetSpec
            spec=TargetSpec.from_config({"target_spec":manifest["target_spec"]})
            if spec.horizon_sessions!=prep["horizon"]:
                raise IntegrityError("Target horizon mismatch")
        elif prep["horizon"]<1:
            raise IntegrityError("Legacy horizon must be positive")
        if manifest.get("target_spec") is not None and (manifest["target_spec"]!=prep.get("target_spec") or manifest["target_spec"]!=dataset.get("target_spec")):
            raise IntegrityError("Target specification mismatch")
        if dataset["dataset_id"]!=manifest["dataset_id"] or dataset["channels"]!=channels:
            raise IntegrityError("Dataset/model contract mismatch")
        _verify_input_design(manifest, prep)
        dates=dataset["dates"]
        if not dates or dates!=sorted(set(dates)):
            raise IntegrityError("Invalid frozen session order")
        members=[(e["key"],e["code"]) for e in dataset["symbols"]]
        if not members or len(set(members))!=len(members):
            raise IntegrityError("Invalid frozen member identity")
    except IntegrityError:
        raise
    except (KeyError,TypeError,ValueError,OverflowError,AttributeError) as error:
        raise IntegrityError(f"Invalid model artifact contract: {error}") from error
    return prep
