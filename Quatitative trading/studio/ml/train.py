"""Training, early stopping, walk-forward, evaluation and artifact creation."""

from __future__ import annotations

from datetime import datetime
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import time
import uuid
from typing import Any

import numpy as np
import psutil

from . import CODE_VERSION, FEATURE_VERSION, SCHEMA_VERSION
from . import dataset as ml_dataset
from . import evaluate as ml_evaluate
from . import models as ml_models
from .input_design import build_input_design, model_input_contract, tabular_windows_at
from .candles import channel_lookbacks
from .preprocess import FeaturePreprocessor
from .schema import normalize_config, validate_config
from .targets import TargetSpec


class TrainingError(RuntimeError):
    pass


class TrainingCancelled(Exception):
    pass


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def _to_simple(values: np.ndarray, target_type: str) -> np.ndarray:
    return TargetSpec("close","excess_return" if target_type=="excess_return" else "return",1,"log_ratio" if target_type=="log_return" else "simple_return").relative(values)


def _predictions_to_simple(predictions_target: np.ndarray, target_type: str) -> np.ndarray:
    return _to_simple(predictions_target,target_type)


def _window_ok(transformed: np.ndarray, lookback: int, *, lengths=None) -> np.ndarray:
    """Boolean [T, N] marking windows where every channel has L finite values."""
    T, N, _ = transformed.shape
    ok = np.zeros((T, N), dtype=bool)
    if T < lookback:
        return ok
    if lengths is None or all(n == lookback for n in lengths):
        groups = {lookback: tuple(range(transformed.shape[2]))}
    else:
        if len(lengths) != transformed.shape[2] or any(not 1 <= n <= lookback for n in lengths):
            raise ValueError("Invalid per-channel window lengths.")
        groups = {n: tuple(j for j, length in enumerate(lengths) if length == n) for n in set(lengths)}
    ok[lookback - 1:] = True
    cumulative = np.zeros((T + 1, N), dtype=np.int32)
    for n, indices in groups.items():
        finite = np.ones((T, N), dtype=bool)
        for j in indices:
            finite &= np.isfinite(transformed[:, :, j])
        np.cumsum(finite, axis=0, dtype=np.int32, out=cumulative[1:])
        ok[lookback - 1:] &= cumulative[lookback:] - cumulative[lookback-n:T+1-n] == n
    return ok


def _filtered_pairs(target: np.ndarray, t_idx: np.ndarray, i_idx: np.ndarray, ok: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if len(t_idx) == 0:
        return t_idx, i_idx
    mask = ok[t_idx, i_idx] & np.isfinite(target[t_idx, i_idx])
    return t_idx[mask], i_idx[mask]


def _target_stats(y_target: np.ndarray, clip: float) -> tuple[np.ndarray, float, float]:
    clipped = np.clip(y_target, -clip, clip) if clip > 0 else y_target
    mean = float(np.mean(clipped))
    std = float(np.std(clipped, ddof=0))
    if not np.isfinite(std) or std <= 1e-8:
        std = 1.0
    return clipped, mean, std


class _Reporter:
    """Computes conservative ETA and forwards compact progress events."""
    def __init__(self, progress, planned_epochs: int):
        self.progress = progress
        self.planned_epochs = max(1, int(planned_epochs))
        self.started = time.monotonic()

    def __call__(self, **info: Any) -> None:
        if self.progress is None:
            return
        elapsed = time.monotonic() - self.started
        done = int(info.get("completed_units") or 0)
        avg = elapsed / done if done > 0 else None
        remaining = max(0, self.planned_epochs - done)
        eta = avg * remaining if avg is not None else None
        self.progress({**info, "elapsed_seconds": round(elapsed, 2), "eta_seconds": int(round(eta)) if eta is not None else None})


def _preprocess_config(config: dict) -> dict:
    return {
        **config["features"],
        "missing_policy": config["dataset"]["missing_policy"],
    }


def _sample_args(arrays: dict, positions: list[int]) -> tuple[np.ndarray, np.ndarray]:
    return ml_dataset.sample_pairs({"dataset_id": "", "arrays": arrays}, positions, arrays)


# ── GRU fitting ───────────────────────────────────────────────────────────────

def _prepare_fold_inputs(raw_features,target,train_positions,val_positions,config,channels,lookback):
    preprocessor = FeaturePreprocessor(channels, _preprocess_config(config))
    raw_target = np.asarray(target, dtype=np.float32)
    train_t_all, train_i_all = _sample_args({"target": target}, train_positions)
    if len(train_t_all) == 0:
        raise TrainingError("No target-valid samples exist in the training block.")
    preprocessor.fit(raw_features, int(train_t_all.max()))
    transformed = preprocessor.transform(raw_features)
    lengths = channel_lookbacks(config, channels)
    ok = _window_ok(transformed, max(lengths), lengths=lengths)
    train_t, train_i = _filtered_pairs(raw_target, train_t_all, train_i_all, ok)
    val_t_all, val_i_all = _sample_args({"target": target}, val_positions)
    val_t, val_i = _filtered_pairs(raw_target, val_t_all, val_i_all, ok)
    return preprocessor,raw_target,transformed,train_t,train_i,val_t,val_i


def _prepare_fold_targets(raw_target,train_t,train_i,val_t,val_i,target_type,dataset_cfg):
    y_train_target = np.asarray(raw_target[train_t, train_i], dtype=np.float64)
    y_val_target = np.asarray(raw_target[val_t, val_i], dtype=np.float64)
    y_train_simple = _to_simple(y_train_target, target_type)
    y_val_simple = _to_simple(y_val_target, target_type)
    clip = float(dataset_cfg.get("target_clip", 0.0))
    y_train_clipped, target_mean, target_std = _target_stats(y_train_target, clip)
    y_train_std = (y_train_clipped - target_mean) / target_std
    y_val_std = (y_val_target - target_mean) / target_std
    return y_train_target,y_val_target,y_train_simple,y_val_simple,clip,target_mean,target_std,y_train_std,y_val_std


def _fit_gru(
    *,
    raw_features: np.ndarray,
    target: np.ndarray,
    train_positions: list[int],
    val_positions: list[int],
    config: dict,
    channels: list[dict],
    target_type: str,
    fold_no: int,
    publish: bool,
    reporter: _Reporter,
    completed_before: int,
    checkpoint,
    staging_dir: Path | None,
    fold_count: int,
    seed_base: int,
) -> dict:
    torch, nn = ml_models.torch_modules()
    model_config = config["model"]
    validation = config["validation"]
    dataset_cfg = config["dataset"]
    lengths = channel_lookbacks(config, channels)
    lookback = max(lengths)
    seed = int(model_config.get("seed", 42)) + (fold_no - 1) * 1009
    ml_models.seed_everything(seed)
    rng = np.random.default_rng(seed)
    preprocessor,raw_target,transformed,train_t,train_i,val_t,val_i = _prepare_fold_inputs(
        raw_features,target,train_positions,val_positions,config,channels,lookback)
    if len(train_t) < 20:
        raise TrainingError(f"Only {len(train_t)} complete training windows are available. Use a later start, more stocks or fewer features/warm-up.")
    if len(val_t) < 5:
        raise TrainingError(f"Only {len(val_t)} complete validation windows are available. Increase the validation block or reduce warm-up.")
    y_train_target,y_val_target,y_train_simple,y_val_simple,clip,target_mean,target_std,y_train_std,y_val_std = _prepare_fold_targets(
        raw_target,train_t,train_i,val_t,val_i,target_type,dataset_cfg)
    device = ml_models.resolve_device(model_config.get("device", "auto"))
    model = ml_models.build_gru(int(raw_features.shape[2]), model_config, device)
    max_epochs = int(model_config["epochs"])
    batch_size = int(model_config["batch_size"])
    grad_clip = float(model_config.get("grad_clip", 0.0))
    optimizer_cls = torch.optim.AdamW if model_config.get("optimizer") == "adamw" else torch.optim.Adam
    lr = float(model_config["learning_rate"])
    optimizer = optimizer_cls(model.parameters(), lr=lr, weight_decay=float(model_config.get("weight_decay", 0.0)))
    scheduler_name = model_config.get("scheduler", "none")
    scheduler = None
    if scheduler_name == "cosine":
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, max_epochs), eta_min=lr * 0.01)
    elif scheduler_name == "plateau":
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=3)
    loss_fn = nn.HuberLoss(delta=1.0) if model_config.get("loss") == "huber" else nn.MSELoss()
    monitor = validation.get("monitor", "val_loss")
    early_stopping = bool(validation.get("early_stopping", True))
    patience = int(validation.get("patience", 8))
    min_delta = float(validation.get("min_delta", 0.0))
    history: list[dict] = []
    best_score: float | None = None
    best_state: dict[str, np.ndarray] | None = None
    best_epoch = 0
    best_val_loss = None
    best_val_metrics = None
    best_val_pred = None
    epochs_without = 0
    n_train = len(train_t)
    for epoch in range(1, max_epochs + 1):
        if checkpoint:
            checkpoint()
        model.train()
        order = rng.permutation(n_train)
        running, seen = 0.0, 0
        for batch_no, start in enumerate(range(0, n_train, batch_size)):
            if checkpoint and batch_no > 0 and batch_no % 25 == 0:
                checkpoint()
            selected = order[start:start + batch_size]
            windows = ml_models._windows(transformed, train_t[selected], train_i[selected], lookback, lengths=lengths)
            x = torch.from_numpy(np.ascontiguousarray(windows)).to(device)
            y = torch.from_numpy(np.asarray(y_train_std[selected], dtype=np.float32)).to(device)
            prediction = model(x)
            loss = loss_fn(prediction, y)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            if grad_clip > 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
            optimizer.step()
            running += float(loss.detach().cpu()) * len(selected)
            seen += len(selected)
        train_loss = running / max(1, seen)
        if not math.isfinite(train_loss):
            raise TrainingError("Training diverged to a non-finite loss. Lower the learning rate, enable gradient clipping or use Huber loss.")
        model.eval()
        val_pred_std = ml_models.predict_gru_standardized(model, transformed, val_t, val_i, lookback, device, batch_size=max(batch_size, 512), lengths=lengths)
        val_loss = float(np.mean((val_pred_std - y_val_std) ** 2))
        val_pred_target = val_pred_std * target_std + target_mean
        val_pred_simple = _predictions_to_simple(val_pred_target, target_type)
        val_metrics = ml_evaluate.regression_metrics(y_val_simple, val_pred_simple, dates=val_t)
        score = -val_loss
        note = None
        if monitor == "val_rank_ic":
            if val_metrics.get("rank_ic") is not None:
                score = float(val_metrics["rank_ic"])
            else:
                note = "Validation Rank IC unavailable; monitored validation loss instead."
        improved = best_score is None or score > best_score + min_delta
        if improved:
            best_score = score
            best_epoch = epoch
            best_val_loss = val_loss
            best_val_metrics = val_metrics
            best_val_pred = val_pred_simple
            epochs_without = 0
            if publish:
                best_val_std = val_pred_std.copy()
                best_state = ml_models.state_dict_to_numpy(model)
                if staging_dir is not None:
                    np.savez(staging_dir / "best_checkpoint.npz", **best_state)
        else:
            epochs_without += 1
        lr_now = float(optimizer.param_groups[0]["lr"])
        entry = {
            "epoch": epoch, "train_loss": round(train_loss, 8), "val_loss": round(val_loss, 8),
            "lr": lr_now, "val_ic": val_metrics.get("ic"), "val_rank_ic": val_metrics.get("rank_ic"),
            "val_mae": val_metrics.get("mae"), "val_rmse": val_metrics.get("rmse"),
            "val_directional_accuracy": val_metrics.get("directional_accuracy"),
            "best_epoch": best_epoch, "improved": bool(improved),
        }
        if note:
            entry["note"] = note
        history.append(entry)
        if scheduler is not None:
            if isinstance(scheduler, torch.optim.lr_scheduler.ReduceLROnPlateau):
                scheduler.step(val_loss)
            else:
                scheduler.step()
        completed = completed_before + epoch
        reporter(
            stage="Training", fold=fold_no, folds=fold_count, epoch=epoch, epochs=max_epochs,
            completed_units=completed, percent=round(100.0 * completed / reporter.planned_epochs, 1),
            train_loss=round(train_loss, 6), val_loss=round(val_loss, 6), best_epoch=best_epoch,
            monitor=monitor, device=device, phase="Training",
        )
        if early_stopping and epochs_without >= patience:
            history[-1]["early_stopped"] = True
            print(f"[ML] fold {fold_no} epoch {epoch}: early stop (no improvement for {patience})", flush=True)
            break
    if publish:
        if best_state is None:
            raise TrainingError("No GRU checkpoint was selected.")
        ml_models.load_gru_weights(model, best_state)
        model.eval()
        restored = ml_models.predict_gru_standardized(
            model, transformed, val_t, val_i, lookback, device, batch_size=max(batch_size, 512), lengths=lengths
        )
        if not np.isfinite(restored).all() or not np.allclose(restored, best_val_std, atol=1e-6, rtol=1e-6):
            raise TrainingError("Restored GRU checkpoint differs from the selected validation predictions.")
        best_val_loss = float(np.mean((restored - y_val_std) ** 2))
        best_val_pred = _predictions_to_simple(restored * target_std + target_mean, target_type)
        best_val_metrics = ml_evaluate.regression_metrics(y_val_simple, best_val_pred, dates=val_t)
    if best_val_metrics is None:
        raise TrainingError("Training produced no valid validation scores.")
    return {
        "kind": "gru",
        "lengths": lengths,
        "model": model if publish else None,
        "weights": best_state if publish else None,
        "preprocessor": preprocessor,
        "transformed": transformed if publish else None,
        "history": history,
        "epochs_run": len(history),
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "best_val_metrics": best_val_metrics,
        "best_val_simple_pred": best_val_pred,
        "y_val_simple": y_val_simple,
        "train_t": train_t, "train_i": train_i,
        "val_t": val_t, "val_i": val_i,
        "target_mean": target_mean, "target_std": target_std, "target_clip": clip,
        "target_type": target_type, "seed": seed, "device": device,
        "monitor": monitor,
    }


# ── LightGBM fitting ──────────────────────────────────────────────────────────

def _check_lgbm_memory(samples, width, num_leaves):
    # Conservative allowance for dense matrices, native bin construction and
    # histogram cache (255 bins, gradient + Hessian). Leave half of free RAM.
    matrix = samples * width * 4
    peak = matrix * (5 if num_leaves else 2) + width * num_leaves * 255 * 16 + 32 * 2**20
    available = psutil.virtual_memory().available
    if peak > available // 2:
        raise TrainingError(
            f"LightGBM {samples:,} × {width:,} needs an estimated {peak / 2**20:,.0f} MiB "
            f"({available / 2**20:,.0f} MiB free). Reduce lookback, selected features or training span.")


def _finite_inputs(transformed, t, i, design, checkpoint):
    x = tabular_windows_at(transformed, t, i, design, checkpoint=checkpoint)
    finite = np.isfinite(x).all(axis=1)
    if finite.all():
        return x, t, i
    return x[finite], t[finite], i[finite]


def _fit_lgbm(
    *,
    raw_features: np.ndarray,
    target: np.ndarray,
    train_positions: list[int],
    val_positions: list[int],
    config: dict,
    channels: list[dict],
    target_type: str,
    fold_no: int,
    publish: bool,
    reporter: _Reporter,
    completed_before: int,
    checkpoint,
    fold_count: int,
    seed_base: int,
) -> dict:
    try:
        import lightgbm as lgb
    except Exception as error:
        raise TrainingError(f"LightGBM is not available: {error}") from error
    model_config = config["model"]
    validation = config["validation"]
    dataset_cfg = config["dataset"]
    lookback = int(dataset_cfg["lookback"])
    seed = int(model_config.get("seed", 42)) + (fold_no - 1) * 1009 + 17
    preprocessor,raw_target,transformed,train_t,train_i,val_t,val_i = _prepare_fold_inputs(
        raw_features,target,train_positions,val_positions,config,channels,lookback)
    design = build_input_design(channels, lookback, model_config.get("lgbm_input_mode", "auto"), lengths=channel_lookbacks(config, channels))
    _check_lgbm_memory(len(train_t) + len(val_t), design.width, int(model_config["num_leaves"]))
    X_train, train_t, train_i = _finite_inputs(transformed, train_t, train_i, design, checkpoint)
    X_val, val_t, val_i = _finite_inputs(transformed, val_t, val_i, design, checkpoint)
    if len(X_train) < 20:
        raise TrainingError(f"Only {len(X_train)} complete training windows are available. Use a later start, more stocks or fewer features/warm-up.")
    if len(X_val) < 5:
        raise TrainingError(f"Only {len(X_val)} complete validation windows are available.")
    y_train_target,y_val_target,y_train_simple,y_val_simple,clip,target_mean,target_std,y_train_std,y_val_std = _prepare_fold_targets(
        raw_target,train_t,train_i,val_t,val_i,target_type,dataset_cfg)
    max_rounds = int(model_config["epochs"])
    early_stopping = bool(validation.get("early_stopping", True))
    patience = int(validation.get("patience", 8))
    min_delta = float(validation.get("min_delta", 0.0))
    params = {
        "objective": "huber" if model_config.get("loss") == "huber" else "regression",
        "metric": "l2",
        "boosting_type": "gbdt",
        "learning_rate": float(model_config["learning_rate"]),
        "num_leaves": int(model_config["num_leaves"]),
        "max_depth": int(model_config["max_depth"]),
        "min_data_in_leaf": int(model_config["min_child_samples"]),
        "feature_fraction": float(model_config["feature_fraction"]),
        "bagging_fraction": float(model_config["bagging_fraction"]),
        "bagging_freq": int(model_config["bagging_freq"]),
        "lambda_l1": float(model_config["lambda_l1"]),
        "lambda_l2": float(model_config["lambda_l2"]),
        "seed": seed,
        "bagging_seed": seed + 1,
        "feature_fraction_seed": seed + 2,
        "data_random_seed": seed + 3,
        "deterministic": True,
        "force_col_wise": True,
        "num_threads": max(1, min(8, os.cpu_count() or 1)),
        "verbosity": -1,
    }
    train_set = lgb.Dataset(X_train, label=y_train_std, feature_name=list(design.columns))
    valid_set = lgb.Dataset(X_val, label=y_val_std, feature_name=list(design.columns), reference=train_set)
    del X_train
    history: list[dict] = []
    state = {"best_loss": None, "best_iteration": 0, "no_improve": 0}
    started = time.monotonic()

    class _Tracker:
        order = 30
        before_iteration = False

        def __call__(self, env):
            if checkpoint:
                checkpoint()
            iteration = int(env.iteration) + 1
            train_l2, val_l2 = None, None
            try:
                for item in env.evaluation_result_list or []:
                    name = str(getattr(item, "dataset_name", item[0])).lower()
                    metric_name = str(getattr(item, "metric_name", item[1])).lower()
                    value = float(getattr(item, "metric_value", item[2]))
                    if metric_name not in {"l2", "rmse", "huber", "mse"}:
                        continue
                    if "train" in name:
                        train_l2 = value
                    elif val_l2 is None:
                        val_l2 = value
            except Exception:
                pass
            if val_l2 is None or not math.isfinite(val_l2):
                raise TrainingError("LightGBM produced a non-finite validation loss.")
            if train_l2 is None or not math.isfinite(train_l2):
                train_l2 = val_l2
            improved = state["best_loss"] is None or val_l2 < state["best_loss"] - min_delta
            if improved:
                state["best_loss"] = val_l2
                state["best_iteration"] = iteration
                state["no_improve"] = 0
            else:
                state["no_improve"] += 1
            history.append({
                "epoch": iteration, "train_loss": round(train_l2, 8), "val_loss": round(val_l2, 8),
                "lr": float(model_config["learning_rate"]), "best_epoch": state["best_iteration"], "improved": bool(improved),
            })
            completed = completed_before + iteration
            reporter(
                stage="Training", fold=fold_no, folds=fold_count, epoch=iteration, epochs=max_rounds,
                completed_units=completed, percent=round(100.0 * completed / reporter.planned_epochs, 1),
                train_loss=round(train_l2, 6), val_loss=round(val_l2, 6), best_epoch=state["best_iteration"],
                monitor="val_loss", phase="Boosting",
            )
            if early_stopping and state["no_improve"] >= patience:
                raise lgb.callback.EarlyStopException(
                    best_iteration=max(0, int(state["best_iteration"]) - 1),
                    best_score=env.evaluation_result_list,
                )

    booster = lgb.train(
        params,
        train_set,
        num_boost_round=max_rounds,
        valid_sets=[train_set, valid_set],
        callbacks=[_Tracker()],
    )
    best_iteration = int(state["best_iteration"] or 1)
    best_val_loss = float(state["best_loss"]) if state["best_loss"] is not None else None
    val_pred_std = np.asarray(booster.predict(X_val, num_iteration=best_iteration), dtype=np.float64)
    val_pred_target = val_pred_std * target_std + target_mean
    val_pred_simple = _predictions_to_simple(val_pred_target, target_type)
    val_metrics = ml_evaluate.regression_metrics(y_val_simple, val_pred_simple, dates=val_t)
    if early_stopping and state["no_improve"] >= patience:
        print(f"[ML] fold {fold_no}: early stop at iteration {len(history)} (best {best_iteration})", flush=True)
    return {
        "kind": "lightgbm",
        "booster": booster if publish else None,
        "best_iteration": best_iteration,
        "preprocessor": preprocessor,
        "transformed": transformed if publish else None,
        "design": design,
        "history": history,
        "epochs_run": len(history),
        "best_epoch": best_iteration,
        "best_val_loss": best_val_loss,
        "best_val_metrics": val_metrics,
        "best_val_simple_pred": val_pred_simple,
        "y_val_simple": y_val_simple,
        "train_t": train_t, "train_i": train_i,
        "val_t": val_t, "val_i": val_i,
        "target_mean": target_mean, "target_std": target_std, "target_clip": clip,
        "target_type": target_type, "seed": seed, "device": "cpu", "monitor": "val_loss",
    }


# ── validation, test and importance ──────────────────────────────────────────

def _validation_summary(fold_no: int, result: dict, train_positions: list[int], val_positions: list[int], duration: float) -> dict:
    return {
        "fold": fold_no,
        "train_sessions": len(train_positions),
        "validation_sessions": len(val_positions),
        "epochs_run": result["epochs_run"],
        "best_epoch": result["best_epoch"],
        "best_validation_loss": result["best_val_loss"],
        "validation_metrics": ml_evaluate.round_metrics(result["best_val_metrics"]),
        "duration_seconds": round(duration, 3),
    }


def _test_predictions(
    *,
    result: dict,
    transformed: np.ndarray,
    test_t: np.ndarray,
    test_i: np.ndarray,
    target: np.ndarray,
    target_type: str,
    lookback: int,
    architecture: str,
    y_mean: float,
    y_std: float,
    checkpoint=None,
) -> dict:
    """Predict test samples in simple-return units."""
    if architecture == "lightgbm":
        design = result["design"]
        _check_lgbm_memory(len(test_t), design.width, 0)
        X, test_t, test_i = _finite_inputs(transformed, test_t, test_i, design, checkpoint)
    y_test_target = np.asarray(target[test_t, test_i], dtype=np.float64)
    if len(test_t) == 0:
        return {"pred_std": np.empty(0), "pred_simple": np.empty(0), "actual_simple": np.empty(0), "t": test_t, "i": test_i}
    if architecture == "gru":
        pred_std = ml_models.predict_gru_standardized(result["model"], transformed, test_t, test_i, lookback, result["device"], batch_size=max(512, int(result.get("batch_size", 512))), lengths=result.get("lengths"))
    else:
        booster = result["booster"]
        pred_std = np.asarray(booster.predict(X, num_iteration=int(result["best_iteration"])), dtype=np.float64)
    pred_target = pred_std * y_std + y_mean
    return {
        "pred_std": pred_std,
        "pred_simple": _predictions_to_simple(pred_target, target_type),
        "actual_simple": _to_simple(y_test_target, target_type),
        "t": test_t, "i": test_i,
    }


def _gru_importance(
    *,
    model,
    transformed: np.ndarray,
    val_t: np.ndarray,
    val_i: np.ndarray,
    target: np.ndarray,
    channels: list[dict],
    lookback: int,
    device: str,
    target_mean: float,
    target_std: float,
    seed: int,
    max_samples: int = 2400,
    lengths=None,
) -> dict:
    """Permutation importance on validation windows only."""
    if len(val_t) == 0:
        return {"method": "permutation_validation", "features": [], "detail": []}
    rng = np.random.default_rng(seed)
    take = min(len(val_t), int(max_samples))
    selected = rng.choice(len(val_t), size=take, replace=False) if len(val_t) > take else np.arange(len(val_t))
    t_sel, i_sel = val_t[selected], val_i[selected]
    windows = ml_models._windows(transformed, t_sel, i_sel, lookback, lengths=lengths)
    import torch
    y_true = (np.asarray(target[t_sel, i_sel], dtype=np.float64) - target_mean) / target_std
    model.eval()
    def mse_for(subset: np.ndarray) -> float:
        total, count = 0.0, 0
        with torch.no_grad():
            for start in range(0, len(subset), 512):
                batch = torch.from_numpy(np.ascontiguousarray(subset[start:start + 512])).to(device)
                pred = model(batch).detach().cpu().numpy().astype(np.float64)
                total += float(np.sum((pred - y_true[start:start + len(pred)]) ** 2))
                count += len(pred)
        return total / max(1, count)
    base_mse = mse_for(windows)
    values = []
    for j, channel in enumerate(channels):
        permuted = windows.copy()
        permuted[:, :, j] = permuted[rng.permutation(len(permuted)), :, j]
        mse = mse_for(permuted)
        values.append((mse - base_mse) / max(base_mse, 1e-12))
        del permuted
    aggregated, detail = ml_models.aggregate_importance([channel["name"] for channel in channels], values, channels)
    return {"method": "permutation_validation_mse", "features": aggregated, "detail": detail[:200], "n": int(take)}


def _lgbm_importance(booster, design, channels: list[dict], best_iteration: int) -> dict:
    try:
        values = booster.feature_importance(importance_type="gain", iteration=best_iteration)
    except Exception:
        values = booster.feature_importance(importance_type="gain")
    aggregated, detail = ml_models.aggregate_importance(design.columns, values, channels, sources=design.column_sources())
    return {"method": "lightgbm_gain", "features": aggregated, "detail": detail}


def _version_info() -> dict:
    info = {"python": sys.version.split()[0], "platform": sys.platform}
    try:
        import torch
        info["torch"] = torch.__version__
    except Exception:
        info["torch"] = None
    try:
        import lightgbm
        info["lightgbm"] = lightgbm.__version__
    except Exception:
        info["lightgbm"] = None
    return info


def _walk_forward_metrics(actual, predicted, dates, stocks, folds):
    # Results arrive in fold order. Keep the newest eligible fold for each pair.
    keys = np.column_stack((dates, stocks))
    _, reverse_indices = np.unique(keys[::-1], axis=0, return_index=True)
    keep = len(dates) - 1 - reverse_indices
    metrics = ml_evaluate.regression_metrics(actual[keep], predicted[keep], dates=dates[keep])
    return {
        "metrics": ml_evaluate.round_metrics(metrics), "folds": folds,
        "samples": len(keep), "aggregation": "latest_fold_per_date_symbol",
    }


def train_and_save(
    config: dict,
    dataset_id: str,
    model_id: str,
    staging_dir: Path,
    *,
    progress=None,
    checkpoint=None,
) -> dict:
    """Train the configured model, evaluate once on test, and write model artifacts."""
    started = time.monotonic()
    config = normalize_config(config)
    errors = validate_config(config)
    if errors:
        raise TrainingError(errors[0]["message"])
    digest, payload, _ = ml_dataset.dataset_fingerprint(config)
    if digest != dataset_id:
        raise TrainingError("The prepared dataset does not match this configuration. Prepare the dataset again before training.")
    bundle = ml_dataset.load_dataset(dataset_id, expected=payload)
    manifest = bundle["manifest"]
    arrays = bundle["arrays"]
    architecture = config["model"]["architecture"]
    validation = config["validation"]
    dataset_cfg = config["dataset"]
    channels = manifest["channels"]
    target_type = manifest["target_type"]
    spec=TargetSpec.from_config({"target_spec":manifest["target_spec"]})
    lookback = int(dataset_cfg["lookback"])
    lengths = channel_lookbacks(config, channels)
    window_length = max(lengths)
    horizon = int(dataset_cfg["horizon"])
    plan = ml_dataset.split_plan(manifest, validation)
    folds = plan["folds"] or [{"fold": 1, "train_positions": plan["train_positions"], "val_positions": plan["val_positions"]}]
    planned_units = len(folds) * int(config["model"]["epochs"])
    reporter = _Reporter(progress, planned_units)
    raw_features = np.asarray(arrays["features"])
    target = np.asarray(arrays["target"])
    close = np.asarray(arrays["reference"])
    if checkpoint:
        checkpoint()
    reporter(stage="Training", phase="Starting", fold=0, folds=len(folds), epoch=0, epochs=0, completed_units=0, percent=0.0)
    fold_summaries: list[dict] = []
    fold_results: list[dict] = []
    fold_histories: list[dict] = []
    oos_actual: list[np.ndarray] = []
    oos_pred: list[np.ndarray] = []
    oos_dates: list[np.ndarray] = []
    oos_stocks: list[np.ndarray] = []
    completed_before = 0
    published: dict | None = None
    published_fold: dict | None = None
    for idx, fold in enumerate(folds):
        fold_no = int(fold.get("fold", idx + 1))
        publish = idx == len(folds) - 1
        if checkpoint:
            checkpoint()
        print(f"[ML] {architecture} fold {fold_no}/{len(folds)}: train {len(fold['train_positions'])} / val {len(fold['val_positions'])} candidate sessions", flush=True)
        fold_started = time.monotonic()
        if architecture == "gru":
            result = _fit_gru(
                raw_features=raw_features, target=target,
                train_positions=fold["train_positions"], val_positions=fold["val_positions"],
                config=config, channels=channels, target_type=target_type, fold_no=fold_no,
                publish=publish, reporter=reporter, completed_before=completed_before, checkpoint=checkpoint,
                staging_dir=staging_dir if publish else None, fold_count=len(folds), seed_base=int(config["model"]["seed"]),
            )
        else:
            result = _fit_lgbm(
                raw_features=raw_features, target=target,
                train_positions=fold["train_positions"], val_positions=fold["val_positions"],
                config=config, channels=channels, target_type=target_type, fold_no=fold_no,
                publish=publish, reporter=reporter, completed_before=completed_before, checkpoint=checkpoint,
                fold_count=len(folds), seed_base=int(config["model"]["seed"]),
            )
        duration = time.monotonic() - fold_started
        completed_before += int(result["epochs_run"])
        summary = _validation_summary(fold_no, result, fold["train_positions"], fold["val_positions"], duration)
        fold_summaries.append(summary)
        fold_histories.append({"fold": fold_no, "history": result["history"]})
        oos_actual.append(np.asarray(result["y_val_simple"], dtype=np.float64))
        oos_pred.append(np.asarray(result["best_val_simple_pred"], dtype=np.float64))
        oos_dates.append(np.asarray(result["val_t"], dtype=np.int64))
        oos_stocks.append(np.asarray(result["val_i"], dtype=np.int64))
        print(
            f"[ML] fold {fold_no}: best epoch {result['best_epoch']} / val loss {result['best_val_loss']} "
            f"/ Rank IC {result['best_val_metrics'].get('rank_ic')} / {duration:.2f}s",
            flush=True,
        )
        if publish:
            published = result
            published_fold = fold
        fold_results.append(summary)
    if published is None or published_fold is None:
        raise TrainingError("No published fold was produced.")
    # Test block is isolated: evaluated once with the published fold's model/preprocessing.
    if checkpoint:
        checkpoint()
    reporter(stage="Evaluating", phase="Test", fold=len(folds), folds=len(folds), epoch=int(config["model"]["epochs"]), epochs=int(config["model"]["epochs"]), completed_units=completed_before, percent=99.0)
    published_preprocessor = published["preprocessor"]
    published_transformed = published["transformed"]
    test_t_all, test_i_all = _sample_args(arrays, plan["test_positions"])
    ok = _window_ok(published_transformed, window_length, lengths=lengths)
    test_t, test_i = _filtered_pairs(target, test_t_all, test_i_all, ok)
    cal_t_all,cal_i_all=_sample_args(arrays,plan["calibration_positions"])
    cal_t,cal_i=_filtered_pairs(target,cal_t_all,cal_i_all,ok)
    if len(cal_t):
        cal=_test_predictions(result=published,transformed=published_transformed,test_t=cal_t,test_i=cal_i,
            target=target,target_type=target_type,lookback=window_length,architecture=architecture,
            y_mean=published["target_mean"],y_std=published["target_std"],checkpoint=checkpoint)
        cal_t=cal["t"]
        calibration=ml_evaluate.conformal_half_width(cal["actual_simple"],cal["pred_simple"])
    else:
        calibration=ml_evaluate.conformal_half_width([],[])
    if len(test_t) < 5:
        raise TrainingError(f"Only {len(test_t)} complete test windows remain after purging. Adjust the span or splits.")
    test = _test_predictions(
        result=published, transformed=published_transformed, test_t=test_t, test_i=test_i,
        target=target, target_type=target_type, lookback=window_length, architecture=architecture,
        y_mean=published["target_mean"], y_std=published["target_std"], checkpoint=checkpoint,
    )
    test_t, test_i = test["t"], test["i"]
    pred_simple, actual_simple = test["pred_simple"], test["actual_simple"]
    test_metrics = ml_evaluate.regression_metrics(actual_simple, pred_simple, dates=test_t)
    refs=close[test_t,test_i]
    if spec.output not in {"return","excess_return"}:
        price_error=refs*(pred_simple-actual_simple)
        valid=np.isfinite(price_error)
        test_metrics.update(price_mae=float(np.mean(np.abs(price_error[valid]))) if valid.any() else None,
                            price_rmse=float(np.sqrt(np.mean(price_error[valid]**2))) if valid.any() else None)
    test_metrics["valid_decoded_predictions"]=int(np.isfinite(pred_simple).sum())
    test_metrics["requested_predictions"]=int(len(pred_simple))
    test_metrics["ranking"]=ml_evaluate.ranking_metrics(actual_simple,pred_simple,
        [manifest["dates"][int(t)] for t in test_t],
        [manifest["symbols"][int(i)]["code"] for i in test_i])
    # Evaluate the interval on locked test data; never tune its width here.
    if calibration["supported"]:
        width=calibration["half_width"]
        calibration["test_coverage"]=float(np.mean(np.abs(actual_simple-pred_simple)<=width))
        calibration["test_width"]=2*width
        calibration["test_n"]=int(len(actual_simple))
    train_y_simple = _to_simple(target[published["train_t"], published["train_i"]], target_type)
    try:
        baselines = ml_evaluate.compute_baselines(
            arrays, test_t, test_i, actual_simple, test_t,
            train_y=np.asarray(train_y_simple, dtype=np.float64),
            transformed_features=published_transformed,
            t_train=published["train_t"], i_train=published["train_i"],
            horizon=horizon,decision_phase=spec.decision_phase,target_type=target_type,model_predictions=pred_simple,
        )
    except Exception as error:
        baselines = {"error": f"Baselines unavailable: {type(error).__name__}: {error}"}
    if architecture == "gru":
        try:
            importance = _gru_importance(
                model=published["model"], transformed=published_transformed,
                val_t=published["val_t"], val_i=published["val_i"], target=target,
                channels=channels, lookback=window_length, device=published["device"], lengths=lengths,
                target_mean=published["target_mean"], target_std=published["target_std"],
                seed=int(config["model"]["seed"]) + 31,
            )
        except Exception as error:
            importance = {"method": "permutation_validation_mse", "features": [], "detail": [], "error": str(error)}
    else:
        try:
            importance = _lgbm_importance(published["booster"], published["design"], channels, int(published["best_iteration"]))
        except Exception as error:
            importance = {"method": "lightgbm_gain", "features": [], "detail": [], "error": str(error)}
    walk_forward_validation = None
    if validation.get("method") == "walk_forward" and len(folds) > 1:
        walk_forward_validation = _walk_forward_metrics(
            np.concatenate(oos_actual), np.concatenate(oos_pred),
            np.concatenate(oos_dates), np.concatenate(oos_stocks), len(folds),
        )
    # Build test prediction artifact (in simple return units).
    half_width = calibration.get("half_width")
    test_rows = []
    symbols = manifest["symbols"]
    dates = manifest["dates"]
    for k in range(len(test_t)):
        t, i = int(test_t[k]), int(test_i[k])
        reference_close = float(close[t, i])
        predicted_return = float(pred_simple[k])
        actual_return = float(actual_simple[k])
        predicted_price = reference_close * (1.0 + predicted_return)
        actual_price = reference_close * (1.0 + actual_return)
        valid_prediction=np.isfinite(predicted_return) and (spec.output=="excess_return" or predicted_price>0)
        predicted_value=(predicted_return if spec.output in {"return","excess_return"} else predicted_price) if valid_prediction else None
        actual_value=actual_return if spec.output in {"return","excess_return"} else actual_price
        predicted_close=predicted_price if spec.target_field=="close" and valid_prediction else None
        actual_close=actual_price if spec.target_field=="close" else None
        interval_low = interval_high = None
        if half_width is not None and valid_prediction:
            if spec.output=="excess_return":
                interval_low,interval_high=predicted_return-half_width,predicted_return+half_width
            else:
                interval_low = max(0.0, reference_close * (1.0 + predicted_return - half_width))
                interval_high = reference_close * (1.0 + predicted_return + half_width)
        test_rows.append({
            "date": dates[t],
            "target_date": dates[t + horizon] if t + horizon < len(dates) else None,
            "symbol": symbols[i]["code"],
            "name": symbols[i]["name"],
            "reference_close": round(reference_close, 6) if spec.reference_field=="close" else None,
            "predicted_return": round(predicted_return, 8) if spec.target_field=="close" and valid_prediction else None,
            "actual_return": round(actual_return, 8) if spec.target_field=="close" else None,
            "predicted_close": round(predicted_close, 6) if predicted_close is not None else None,
            "actual_close": round(actual_close, 6) if actual_close is not None else None,
            "reference_field":spec.reference_field,"reference_value":reference_close,"target_field":spec.target_field,
            "decision_phase":spec.decision_phase,"predicted_value":predicted_value,"actual_value":actual_value,
            "predicted_relative_move":predicted_return if valid_prediction else None,"actual_relative_move":actual_return,
            "unit":spec.metric_units,
            "error": round(predicted_return - actual_return, 8) if valid_prediction else None,
            "abs_error": round(abs(predicted_return - actual_return), 8) if valid_prediction else None,
            "uncertainty_return": round(float(half_width), 8) if half_width is not None else None,
            "interval_low": round(interval_low, 6) if interval_low is not None else None,
            "interval_high": round(interval_high, 6) if interval_high is not None else None,
        })
    staging_dir.mkdir(parents=True, exist_ok=True)
    input_design = model_input_contract(config, channels, published.get("design"))
    preprocessing = {
        "preprocessor": published_preprocessor.to_dict(),
        "channels": channels,
        "input_design": input_design,
        "target_type": target_type,
        "target_spec":spec.to_dict(),
        "target_mean": published["target_mean"],
        "target_std": published["target_std"],
        "target_clip": published["target_clip"],
        "lookback": lookback,
        "horizon": horizon,
    }
    _write_json(staging_dir / "preprocessing.json", preprocessing)
    metrics = {
        "test": ml_evaluate.round_metrics(test_metrics),
        "validation": ml_evaluate.round_metrics(published["best_val_metrics"]),
        "walk_forward_validation": walk_forward_validation,
        "folds": fold_summaries,
        "baselines": baselines,
        "calibration": calibration,
        "evaluated_in": "relative_move", "target_spec":spec.to_dict(),
        "target_type": target_type,
        "counts": {
            "train_samples": int(len(published["train_t"])),
            "validation_samples": int(len(published["val_t"])),
            "test_samples": int(len(test_t)),
            "train_dates": int(fold_summaries[-1]["train_sessions"]),
            "validation_dates": int(fold_summaries[-1]["validation_sessions"]),
        },
    }
    _write_json(staging_dir / "metrics.json", metrics)
    _write_json(staging_dir / "importance.json", importance)
    _write_json(staging_dir / "history.json", {"published_fold": int(fold_summaries[-1]["fold"]), "epochs": published["history"], "folds": fold_histories})
    with (staging_dir / "test_predictions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(test_rows[0].keys()) if test_rows else ["date", "symbol"])
        writer.writeheader()
        writer.writerows(test_rows)
    weights_file = None
    model_text_file = None
    if architecture == "gru":
        weights_file = "weights.npz"
        np.savez(staging_dir / weights_file, **published["weights"])
    else:
        model_text_file = "model.txt"
        (staging_dir / model_text_file).write_text(published["booster"].model_to_string(), encoding="utf-8")
    checksums = {
        path.name: ml_dataset.artifacts.sha256_file(path)
        for path in sorted(staging_dir.iterdir())
        if path.is_file() and path.name != "manifest.json"
    }
    train_label_end = dates[int(published["train_t"].max()) + horizon]
    selection_label_end = dates[int(published["val_t"].max()) + horizon]
    calibration_label_end=dates[int(cal_t.max())+horizon] if len(cal_t) else None
    model_manifest = {
        "schema_version": SCHEMA_VERSION,
        "code_version": CODE_VERSION,
        "feature_version": FEATURE_VERSION,
        "model_id": model_id,
        "name": config["model"]["name"],
        "description": config["model"].get("description", ""),
        "created_at": _now_iso(),
        "status": "completed",
        "architecture": architecture,
        "config": config,
        "dataset_id": dataset_id,
        "dataset": ml_dataset.dataset_summary(manifest),
        "channels": channels,
        "input_design": input_design,
        "feature_count": int(published_transformed.shape[2]),
        "lookback": lookback,
        "horizon": horizon,
        "target_type": target_type,
        "target_spec":spec.to_dict(),
        "target_mean": published["target_mean"],
        "target_std": published["target_std"],
        "target_clip": published["target_clip"],
        "best_iteration": int(published["best_iteration"]) if architecture == "lightgbm" else None,
        "weights_file": weights_file,
        "model_text_file": model_text_file,
        "preprocessing_file": "preprocessing.json",
        "metrics_file": "metrics.json",
        "importance_file": "importance.json",
        "history_file": "history.json",
        "test_predictions_file": "test_predictions.csv",
        "metrics": metrics["test"],
        "validation": metrics["validation"],
        "walk_forward_validation": walk_forward_validation,
        "baselines": baselines,
        "calibration": calibration,
        "folds": fold_summaries,
        "importance_method": importance.get("method"),
        "training": {
            "duration_seconds": round(time.monotonic() - started, 3),
            "epochs_run": int(published["epochs_run"]),
            "best_epoch": int(published["best_epoch"]),
            "best_validation_loss": published["best_val_loss"],
            "monitor": published["monitor"],
            "early_stopping": bool(validation.get("early_stopping")),
            "patience": int(validation.get("patience", 8)),
            "min_delta": float(validation.get("min_delta", 0.0)),
            "train_samples": int(len(published["train_t"])),
            "validation_samples": int(len(published["val_t"])),
            "test_samples": int(len(test_t)),
            "device": published["device"],
            "seed": int(config["model"]["seed"]),
            "internal_seed": int(published["seed"]),
        },
        "split": {
            "split_version": plan["split_version"],
            "requested_folds": plan.get("requested_folds", 0),
            "realized_folds": len(plan["folds"]),
            "eligibility_version": 1,
            "train_label_end": train_label_end,
            "selection_label_end": selection_label_end,
            "calibration_label_end":calibration_label_end,
            "calibration_start":dates[plan["calibration_positions"][0]] if plan["calibration_positions"] else None,
            "calibration_end":dates[plan["calibration_positions"][-1]] if plan["calibration_positions"] else None,
            "model_ready_cutoff": max(train_label_end, selection_label_end, calibration_label_end or ""),
            "availability_basis": "simulated_session_close",
            "method": plan["method"],
            "purge_sessions": plan["purge_sessions"],
            "horizon": horizon,
            "test_locked": True,
            "folds": fold_summaries,
            "train_start": dates[published_fold["train_positions"][0]],
            "train_end": dates[published_fold["train_positions"][-1]],
            "validation_start": dates[published_fold["val_positions"][0]],
            "validation_end": dates[published_fold["val_positions"][-1]],
            "test_start": dates[plan["test_positions"][0]],
            "test_end": dates[plan["test_positions"][-1]],
        },
        "framework": _version_info(),
        "files": sorted([path.name for path in staging_dir.iterdir() if path.is_file()]),
        "checksums_sha256": checksums,
    }
    _write_json(staging_dir / "manifest.json", model_manifest)
    reporter(stage="Completed", phase="Completed", fold=len(folds), folds=len(folds), epoch=int(config["model"]["epochs"]), epochs=int(config["model"]["epochs"]), completed_units=planned_units, percent=100.0, best_epoch=int(published["best_epoch"]), test_rank_ic=metrics["test"].get("rank_ic"), test_rmse=metrics["test"].get("rmse"))
    print(f"[ML] test: MAE {test_metrics.get('mae')} RMSE {test_metrics.get('rmse')} R2 {test_metrics.get('r2')} dir {test_metrics.get('directional_accuracy')} IC {test_metrics.get('ic')} RankIC {test_metrics.get('rank_ic')}", flush=True)
    return model_manifest
