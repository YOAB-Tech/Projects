"""Independent inference from saved model artifacts (no retraining)."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
import pandas as pd

from . import FEATURE_VERSION
from . import artifacts
from . import data as ml_data
from . import dataset as ml_dataset
from . import models as ml_models
from .input_design import build_input_design, design_summary, tabular_windows_at
from .preprocess import FeaturePreprocessor
from .targets import TargetSpec


class InferenceError(RuntimeError):
    code = "unavailable_data"


class NotReady(InferenceError):
    code = "not_ready"


class CorruptArtifact(InferenceError):
    code = "corrupt_artifact"


_score_lock = Lock()
_last_batch = None


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _verify_model(model_manifest, model_dir):
    try:
        return artifacts.verify_model(model_manifest, model_dir)
    except (artifacts.IntegrityError, OSError) as error:
        raise CorruptArtifact(str(error)) from error


def load_model_artifacts(model_manifest: dict, model_dir: Path) -> tuple[FeaturePreprocessor, dict, Any]:
    preprocessing = _verify_model(model_manifest, model_dir)
    preprocessor = FeaturePreprocessor.from_dict(preprocessing["preprocessor"])
    extra = {
        "target_mean": float(preprocessing["target_mean"]),
        "target_std": float(preprocessing["target_std"]),
        "target_type": preprocessing["target_type"],
        "lookback": int(preprocessing["lookback"]),
    }
    contract = preprocessing.get("input_design") or {}
    lengths = tuple(contract.get("channel_lookbacks", [extra["lookback"]] * len(preprocessing["channels"])))
    extra["lengths"] = lengths
    extra["sequence_length"] = max(lengths)
    architecture = model_manifest["architecture"]
    if architecture == "gru":
        from . import models as ml_models
        device = ml_models.resolve_device(model_manifest["config"]["model"].get("device", "auto"))
        model = ml_models.build_gru(int(model_manifest["feature_count"]), model_manifest["config"]["model"], device)
        weights_path = model_dir / model_manifest["weights_file"]
        with np.load(weights_path, allow_pickle=False) as archive:
            weights = {key: np.array(archive[key], copy=True) for key in archive.files}
        ml_models.load_gru_weights(model, weights)
        model.eval()
        model_obj = {"kind": "gru", "model": model, "device": device}
    else:
        import lightgbm as lgb
        mode = preprocessing["input_design"]["mode"] if "input_design" in preprocessing else "summary_v1"
        design = build_input_design(preprocessing["channels"], extra["lookback"], mode, lengths=lengths)
        text = (model_dir / model_manifest["model_text_file"]).read_text(encoding="utf-8")
        booster = lgb.Booster(model_str=text)
        if booster.num_feature() != design.width or booster.feature_name() != list(design.columns):
            raise CorruptArtifact("LightGBM columns differ from the saved input design.")
        model_obj = {"kind": "lightgbm", "booster": booster, "design": design,
                     "best_iteration": int(model_manifest.get("best_iteration") or 1)}
    return preprocessor, extra, model_obj


def _load_prediction_panel(model_manifest: dict, model_dir: Path, date: pd.Timestamp, *, opening_snapshot=None) -> tuple[dict, dict[str, np.ndarray], str]:
    """Use the training cache when possible; otherwise build the same causal feature spec through the date."""
    config = deepcopy(model_manifest["config"])
    dataset_cfg = config["dataset"]
    trained_end = pd.Timestamp(dataset_cfg["end"])
    candidate_id = model_manifest["dataset_id"]
    manifest = None
    arrays = None
    original_bundle = None
    try:
        bundle = ml_dataset.load_dataset(candidate_id)
        original_bundle = bundle
        checksums = model_manifest["dataset"].get("checksums_sha256")
        if not checksums or checksums != bundle["manifest"].get("checksums_sha256"):
            raise CorruptArtifact("Original dataset integrity is unverified or changed; retrain or restore verified data.")
        if (bundle["manifest"].get("dataset_id") != candidate_id
                or bundle["manifest"].get("feature_version") != model_manifest.get("feature_version")):
            raise CorruptArtifact("The saved dataset identity or feature version does not match this model.")
        saved_dates = model_manifest["dataset"].get("dates")
        if saved_dates is not None and saved_dates != bundle["manifest"]["dates"]:
            raise CorruptArtifact("Frozen session dates differ from the model calendar")
        if opening_snapshot is None and date.strftime("%Y-%m-%d") in bundle["manifest"]["dates"]:
            manifest, arrays = bundle["manifest"], bundle["arrays"]
            dataset_id = candidate_id
    except FileNotFoundError:
        pass
    except ml_dataset.DatasetError as error:
        raise CorruptArtifact(str(error)) from error
    if manifest is None:
        if opening_snapshot is None and date <= trained_end:
            raise InferenceError("The original dataset is missing or does not contain this session. Restore the saved dataset for historical predictions.")
        if model_manifest.get("feature_version") != FEATURE_VERSION:
            raise InferenceError("This model uses an older feature version. Retrain before forecasting new sessions.")
        contract = model_manifest["dataset"].get("frozen_contract")
        if not contract or original_bundle is None:
            raise InferenceError("Model lacks frozen universe or original reference dataset. Retrain or restore it before extending.")
        inference_config = deepcopy(config)
        inference_end = pd.Timestamp(opening_snapshot.previous_session) if opening_snapshot is not None else date.normalize()
        inference_config["dataset"]["end"] = inference_end.strftime("%Y-%m-%d")
        try:
            if opening_snapshot is not None:
                opening_snapshot.verify_members(contract,config["dataset"]["adjustment"])
            bundle=ml_dataset.prepare_dataset(inference_config, progress=None, checkpoint=None,
                    frozen_contract=contract,ephemeral=True,opening_snapshot=opening_snapshot)
        except Exception as error:
            raise InferenceError(f"Could not prepare the inference feature panel: {error}") from error
        manifest,arrays=bundle["manifest"],bundle["arrays"]
        dataset_id = manifest["dataset_id"]
        prior = original_bundle["manifest"]
        n = sum(d<date.strftime("%Y-%m-%d") for d in prior["dates"]) if opening_snapshot is not None else len(prior["dates"])
        if manifest["dates"][:n] != prior["dates"][:n]:
            raise InferenceError("Frozen calendar prefix changed; restore compatible source history.")
        for key in ("features","close","reference","present","tradable"):
            if not np.array_equal(arrays[key][:n], original_bundle["arrays"][key][:n], equal_nan=True):
                raise InferenceError(f"Frozen historical {key} changed; restore compatible source history.")
    trained = model_manifest.get("dataset", {})
    if manifest.get("candle_contract") != trained.get("candle_contract"):
        raise CorruptArtifact("Frozen candle encoding mismatch.")
    for key in ("symbols","channels"):
        if trained.get(key) is not None:
            project = (lambda rows: [(r["key"],r["code"]) for r in rows]) if key == "symbols" else (lambda rows: [r["name"] for r in rows])
            if project(manifest[key]) != project(trained[key]):
                raise InferenceError(f"Frozen {key} mismatch; restore the original dataset.")
    return manifest, arrays, dataset_id


def classify_prediction(model_manifest: dict, session: str) -> dict:
    """Classify a reference session against the published fold's realized labels."""
    split = model_manifest.get("split") or {}
    dates = model_manifest["dataset"].get("dates") or []
    cutoff = max((split.get(key) or "" for key in (
        "train_label_end", "selection_label_end", "calibration_label_end", "model_ready_cutoff"
    )))

    def result(kind, reason):
        return dict(classification=kind, eligible_for_research=kind in {"historical_oos", "forward"},
                    eligibility_reason=reason, model_ready_cutoff=cutoff or None,
                    model_created_at=model_manifest.get("created_at"))

    required = ("train_start", "train_end", "train_label_end", "validation_start", "validation_end",
                "selection_label_end", "test_start", "test_end", "model_ready_cutoff")
    if split.get("eligibility_version") != 1 or not all(split.get(k) in dates for k in required):
        return result("unverified_legacy", "Model lacks verified label dates. Diagnostics only.")
    if session <= dates[-1] and session not in dates:
        return result("purged_or_unavailable", "Choose a trading session in the saved panel.")
    if split["train_start"] <= session <= split["train_end"]:
        return result("in_sample_diagnostic", "This session was in the training period.")
    if split["validation_start"] <= session <= split["validation_end"]:
        return result("selection_diagnostic", "This session was in the model selection period.")
    if split.get("calibration_start") and split["calibration_start"]<=session<=split["calibration_end"]:
        return result("calibration_diagnostic","This session was reserved for interval calibration.")
    if session < split["test_start"] or session <= cutoff:
        return result("purged_or_unavailable", "Session is in a gap or precedes model readiness.")
    if session <= split["test_end"]:
        return result("historical_oos", "Held-out test session under simulated model availability.")
    return result("forward", "After the test window under simulated model availability.")


def predict(model_manifest: dict, model_dir: Path, prediction_date: str, universe: str = "model",
            *, diagnostic: bool = False, opening_snapshot=None) -> dict:
    """Predict next-horizon returns/closes for a saved model and as-of date."""
    try:
        date = pd.Timestamp(prediction_date).normalize()
    except Exception as error:
        raise InferenceError("Choose a valid prediction date.") from error
    if pd.isna(date) or date.tzinfo is not None or date.strftime("%Y-%m-%d") != prediction_date:
        raise InferenceError("Choose a valid session date (YYYY-MM-DD).")
    if date > pd.Timestamp.today().normalize():
        raise InferenceError("Prediction date cannot be in the future.")
    trained_start = pd.Timestamp(model_manifest["dataset"]["span_start"])
    if date < trained_start:
        raise InferenceError(f"Prediction date must be on or after {trained_start.strftime('%Y-%m-%d')} (the model's effective span start).")
    eligibility = classify_prediction(model_manifest, prediction_date)
    if eligibility["classification"] == "purged_or_unavailable":
        raise NotReady(eligibility["eligibility_reason"])
    if not eligibility["eligible_for_research"] and diagnostic is not True:
        raise NotReady(eligibility["eligibility_reason"] + " Enable diagnostics to inspect.")
    raw_spec=model_manifest.get("target_spec") or {"decision_phase":"close","output":"return","horizon_sessions":int(model_manifest["horizon"]),"encoding":"simple_return"}
    phase=raw_spec["decision_phase"]
    if opening_snapshot is not None and (phase!="open" or opening_snapshot.session!=prediction_date):
        raise InferenceError("Opening snapshot incompatible with model phase or session")
    if phase=="open" and opening_snapshot is None and not diagnostic:
        raise InferenceError("Opening-time prediction requires a timestamped opening snapshot; cached daily bar replay is diagnostic only.")
    if phase=="open":
        # Manual snapshots and end-of-day vendor archives cannot prove historical
        # vintage or actual model publication at the stated opening.
        eligibility={**eligibility,"eligible_for_research":False,
                     "classification":"opening_snapshot_diagnostic" if opening_snapshot else "opening_archive_diagnostic",
                     "eligibility_reason":"Opening quote provenance is caller supplied or reconstructed; no verified live opening feed."}
        if not diagnostic:
            raise InferenceError(eligibility["eligibility_reason"]+" Enable diagnostics for manual snapshots.")
    # Only reuse a frozen full cohort. Extended panels, manual quotes and mutable
    # universe selections require fresh source reads and fresh predictions.
    global _last_batch
    with _score_lock:
        panel = _load_prediction_panel(model_manifest, model_dir, date, opening_snapshot=opening_snapshot)
        manifest, arrays, dataset_id = panel
        key = None
        if (universe == "model" and opening_snapshot is None and manifest.get("checksums_sha256")
                and dataset_id == model_manifest["dataset_id"]):
            identity = json.dumps([model_manifest, manifest], sort_keys=True, separators=(",", ":"))
            key = (model_dir.resolve(), prediction_date, hashlib.sha256(identity.encode()).digest())
            if _last_batch is not None and key == _last_batch[0]:
                _verify_model(model_manifest, model_dir)
                return {**deepcopy(_last_batch[1]), "created_at": _now_iso()}
        record = _predict_panel(model_manifest, model_dir, prediction_date, universe, eligibility,
                                opening_snapshot, manifest, arrays, dataset_id)
        if key is not None:
            _last_batch = key, deepcopy(record)
        return record


def _predict_panel(model_manifest, model_dir, date_key, universe, eligibility,
                   opening_snapshot, manifest, arrays, dataset_id):
    preprocessor, extra, model_obj = load_model_artifacts(model_manifest, model_dir)
    lookback = int(extra["sequence_length"])
    lengths = extra["lengths"]
    horizon = int(model_manifest["horizon"])
    dates = manifest["dates"]
    if date_key not in dates:
        available = [item for item in dates if item <= date_key]
        latest = available[-1] if available else None
        raise InferenceError(
            f"{date_key} is not an available session for this model's panel." + (f" Latest session on or before that date: {latest}." if latest else "")
        )
    t_pos = dates.index(date_key)
    # A manual opening panel stops at the quote. Only consult the frozen
    # calendar for the display date, never future bars or targets.
    calendar = dates
    frozen = model_manifest["dataset"].get("dates", [])
    if opening_snapshot is not None and date_key in frozen:
        if dates != frozen[:t_pos+1]:
            raise InferenceError("Opening session differs from the frozen calendar")
        calendar = frozen
    target_date = calendar[t_pos+horizon] if t_pos+horizon < len(calendar) else None
    if t_pos < lookback - 1:
        raise InferenceError("Not enough panel history for the model's lookback window on this date.")
    # Fitted transforms operate independently per session across the frozen peers.
    transformed = preprocessor.transform(arrays["features"][t_pos-lookback+1:t_pos+1])
    ok = np.ones(transformed.shape[1], dtype=bool)
    for j, length in enumerate(lengths):
        ok &= np.isfinite(transformed[-length:, :, j]).all(axis=0)
    close = np.asarray(arrays.get("reference",arrays["close"]))
    tradable = np.asarray(arrays["tradable"])
    keys = [item["key"] for item in manifest["symbols"]]
    key_to_index = {key: idx for idx, key in enumerate(keys)}
    # Resolve requested universe against the model's trained panel keys.
    if universe in {None, "", "model", "all"}:
        chosen_keys = list(keys)
    else:
        entries = ml_data.resolve_universe(universe)
        chosen_keys = [entry["key"] for entry in entries if entry["key"] in key_to_index
                       and ml_data.canonical_code(entry["code"]) == ml_data.canonical_code(manifest["symbols"][key_to_index[entry["key"]]]["code"])]
    if not chosen_keys:
        raise InferenceError("The selected universe has no stocks supported by this model.")
    rows: list[dict] = []
    excluded = {"outside_model_universe": 0, "non_tradable": 0, "incomplete_window": 0}
    if universe not in {None, "", "model", "all"}:
        entries = ml_data.resolve_universe(universe)
        excluded["outside_model_universe"] = len(entries) - len(chosen_keys)
    indices: list[int] = []
    for key in chosen_keys:
        idx = key_to_index[key]
        if not bool(tradable[t_pos, idx]) or not np.isfinite(close[t_pos, idx]) or close[t_pos, idx] <= 0:
            excluded["non_tradable"] += 1
            continue
        if not bool(ok[idx]):
            excluded["incomplete_window"] += 1
            continue
        indices.append(idx)
    if not indices:
        raise InferenceError("No stocks have a complete feature window and a tradable bar on this date.")
    stock_array = np.asarray(indices, dtype=np.int64)
    if model_obj["kind"] == "gru":
        out = ml_models.predict_gru_standardized(
            model_obj["model"], transformed,
            np.full(len(indices), lookback-1, dtype=np.int64), stock_array,
            lookback, model_obj["device"], batch_size=512, lengths=lengths,
        )
    else:
        inputs = tabular_windows_at(transformed, np.full(len(indices), lookback-1), stock_array, model_obj["design"])
        finite_mask = np.isfinite(inputs).all(axis=1)
        if not finite_mask.all():
            indices = [idx for idx, keep in zip(indices, finite_mask) if keep]
            excluded["incomplete_window"] += int((~finite_mask).sum())
            if not indices:
                raise InferenceError("No stocks have complete LightGBM inputs on this date.")
            inputs = inputs[finite_mask]
        out = np.asarray(model_obj["booster"].predict(inputs, num_iteration=model_obj["best_iteration"]), dtype=np.float64)
    pred_target = out * float(extra["target_std"]) + float(extra["target_mean"])
    spec=TargetSpec.from_config({"target_spec":model_manifest["target_spec"]}) if model_manifest.get("target_spec") else TargetSpec("close","return",horizon,"log_ratio" if extra["target_type"]=="log_return" else "simple_return")
    pred_simple=spec.relative(pred_target)
    calibration = model_manifest.get("calibration") or {}
    half_width = calibration.get("half_width") if calibration.get("supported") and (model_manifest.get("split") or {}).get("split_version",0)>=3 else None
    symbols = manifest["symbols"]
    for k, idx in enumerate(indices):
        reference_close = float(close[t_pos, idx])
        predicted_return = float(pred_simple[k])
        predicted_price=reference_close*(1+predicted_return)
        if not np.isfinite(predicted_return) or (spec.output!="excess_return" and (not np.isfinite(predicted_price) or predicted_price<=0)):
            excluded["invalid_inverse_prediction"]=excluded.get("invalid_inverse_prediction",0)+1
            continue
        predicted_value=predicted_return if spec.output in {"return","excess_return"} else predicted_price
        low = high = None
        if half_width is not None:
            if spec.output=="excess_return":
                low,high=predicted_return-float(half_width),predicted_return+float(half_width)
            else:
                low = max(0.0, reference_close * (1.0 + predicted_return - float(half_width)))
                high = reference_close * (1.0 + predicted_return + float(half_width))
        rows.append({
            "code": symbols[idx]["code"],
            "name": symbols[idx]["name"],
            "sector": symbols[idx].get("sector"),
            "reference_close": round(reference_close, 6) if spec.reference_field=="close" else None,
            "predicted_close": round(predicted_price, 6) if spec.target_field=="close" else None,
            "predicted_return": round(predicted_return, 8) if spec.target_field=="close" else None,
            "reference_field":spec.reference_field,"reference_value":reference_close,
            "target_field":spec.target_field,"predicted_value":predicted_value,
            "predicted_relative_move":predicted_return,"encoded_prediction":float(pred_target[k]),
            "target_date":target_date,
            "unit":spec.metric_units,"decision_phase":spec.decision_phase,
            "direction": "Up" if predicted_return > 0 else ("Down" if predicted_return < 0 else "Flat"),
            "uncertainty_return": round(float(half_width), 8) if half_width is not None else None,
            "interval_low": round(low, 6) if low is not None else None,
            "interval_high": round(high, 6) if high is not None else None,
        })
    rows.sort(key=lambda row: row["predicted_relative_move"], reverse=True)
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
    record = {
        **eligibility,
        "schema_version": 1,
        "prediction_id": None,
        "created_at": _now_iso(),
        "model_id": model_manifest["model_id"],
        "model_name": model_manifest["name"],
        "architecture": model_manifest["architecture"],
        "input_design": design_summary(model_manifest),
        "prediction_date": date_key,
        "target_date": target_date,
        "target_date_reason": None if target_date else "Target session beyond the available calendar",
        "reference_date": date_key,
        "horizon": horizon,
        "target_type": extra["target_type"],
        "target_spec":spec.to_dict(),
        "price_basis": model_manifest["dataset"].get("price_basis"),
        "strict_eligible": False,
        "verification_status": "simulated_historical_source" if eligibility["eligible_for_research"] else "diagnostic",
        "opening_snapshot_id":opening_snapshot.snapshot_id if opening_snapshot else None,
        "opening_observed_at":opening_snapshot.observed_at if opening_snapshot else None,
        "opening_source": opening_snapshot.source if opening_snapshot else None,
        "universe": universe or "model",
        "dataset_id": dataset_id,
        "uncertainty": {
            "level": calibration.get("level"),
            "half_width": half_width,
            "supported": half_width is not None,
            "method": calibration.get("method"),
            "n_validation_residuals": calibration.get("n"),
        },
        "excluded": excluded,
        "count": len(rows),
        "rows": rows,
        "warnings": [
            "Reference and predicted prices are in the model adjusted price basis, not raw execution prices.",
            eligibility["eligibility_reason"],
        ],
    }
    return record
