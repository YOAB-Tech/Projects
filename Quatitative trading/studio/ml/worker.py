"""Background worker for ML data sync, dataset preparation and training."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

import pandas as pd

from studio import jobs as studio_jobs

from . import auxiliary as aux, data as ml_data, dataset as ml_dataset, features as ml_features, registry
from .schema import normalize_config, validate_config
from .train import TrainingCancelled, train_and_save


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ML_KINDS = {"ml_sync", "ml_prepare", "ml_train"}


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _job_dir(job_id: str) -> Path:
    return Path(studio_jobs.JOBS_ROOT) / job_id


def _write_live(job_id: str, history: list[dict]) -> None:
    path = _job_dir(job_id) / "live_history.json"
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(history[-2000:], ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


class _Runner:
    def __init__(self, request: dict):
        self.request = request
        self.job_id = str(request["job_id"])
        self.action = str(request["action"])
        self.options = request.get("options") or {}
        self.config = normalize_config(self.options.get("config") or {})
        self.last_write = 0.0
        self.live_epoch_seen: set[tuple[int, int]] = set()

    def cancelled(self) -> bool:
        return studio_jobs.cancellation_requested(self.job_id)

    def checkpoint(self, stage: str | None = None):
        if self.cancelled():
            raise TrainingCancelled("Cancellation requested")
        if stage is not None:
            self.update(stage=stage)

    def update(self, **fields) -> None:
        studio_jobs.update_job(self.job_id, **fields, updated_at=_now_iso())

    def throttled(self, **fields) -> None:
        now = time.monotonic()
        if now - self.last_write >= 0.55:
            self.last_write = now
            self.update(**fields)

    def aux_start(self) -> str:
        dataset = self.config["dataset"]
        start = pd.Timestamp(dataset["start"])
        lookback = int(dataset["lookback"])
        warmup = ml_features.required_warmup(list(self.config["features"]["selected"]), self.config["features"].get("periods") or {})
        # Calendar-day buffer covering the causal warm-up window.
        days = max(120, int((warmup + lookback + 40) * 1.7))
        return (start - pd.Timedelta(days=days)).strftime("%Y-%m-%d")

    def codes(self) -> list[str]:
        entries = ml_data.resolve_universe(self.config["dataset"].get("universe", "all"))
        return [entry["code"] for entry in entries]

    def ensure_aux(self, *, force: bool = False) -> dict | None:
        needed={kind for kind,fields in ml_dataset.required_aux_fields(self.config).items() if fields}
        if not needed:
            return {"outcome":"not_required"}
        status=ml_dataset.aux_readiness(self.config)
        if not force and status["outcome"]=="ready":
            return status
        codes=self.codes()
        self.checkpoint("Syncing PIT auxiliary data")
        total = len(codes)
        start = self.aux_start()
        end = self.config["dataset"]["end"]
        def progress(stage: str, done: int, total_count: int):
            self.throttled(stage=f"{stage} · {done}/{total_count}", progress={"phase": "aux_sync", "done": done, "total": total_count, "percent": round(100.0 * done / max(1, total_count), 1)})
        try:
            summary = aux.sync_symbols(codes, start=start, end=end, progress=progress, cancel=self.cancelled, datasets=needed)
        except Exception as error:
            name = type(error).__name__
            if name == "SyncCancelled" or "Cancelled" in name:
                raise TrainingCancelled("Cancellation requested") from error
            raise
        print(f"[ML] aux sync: {summary.get('daily_rows')} daily rows, {summary.get('fundamental_rows')} fundamental rows, {len(summary.get('errors') or [])} errors", flush=True)
        status=ml_dataset.aux_readiness(self.config)
        status["sync"]=summary
        if status["outcome"]=="failed":
            self.update(result={"aux":status})
            raise ValueError("Required auxiliary field/session coverage is unavailable. Inspect sync results.")
        if summary.get("errors"):
            status["outcome"]="partial_cached_coverage"
        return status

    def run(self) -> None:
        self.update(status="running", pid=os.getpid(), started_at=_now_iso(), stage="Preparing", error=None)
        started = time.monotonic()
        staging_dir: Path | None = None
        try:
            self.checkpoint()
            if self.action == "sync":
                summary = self.ensure_aux(force=True)
                print("[ML] data sync finished", flush=True)
                self.update(status="completed", completed_at=_now_iso(), stage=None, elapsed_seconds=round(time.monotonic() - started, 3), result={"aux": summary})
                return
            errors = validate_config(self.config)
            if errors:
                raise ValueError(errors[0]["message"])
            self.checkpoint()
            if self.action == "prepare":
                status = self.ensure_aux()
                self.update(stage="Preparing dataset")
                manifest = ml_dataset.prepare_dataset(
                    self.config,
                    progress=lambda message, done, total: self.throttled(stage=message, progress={"phase": "prepare", "done": done, "total": total}),
                    checkpoint=self.checkpoint,
                )
                self.update(status="completed", completed_at=_now_iso(), stage=None, dataset_id=manifest["dataset_id"], elapsed_seconds=round(time.monotonic() - started, 3), progress={"phase": "complete", "percent": 100.0}, result={"dataset_id": manifest["dataset_id"], "counts": manifest["counts"], "aux": status})
                print(f"[ML] dataset prepared: {manifest['dataset_id']} ({manifest['counts'].get('samples_with_valid_target')} valid target rows)", flush=True)
                return
            if self.action == "train":
                aux_status=self.ensure_aux()
                self.checkpoint()
                fingerprint, _, _ = ml_dataset.dataset_fingerprint(self.config)
                manifest_path = ml_dataset.datasets_root() / fingerprint / "manifest.json"
                if not manifest_path.exists():
                    self.update(stage="Preparing dataset")
                    ml_dataset.prepare_dataset(self.config, progress=lambda message, done, total: self.throttled(stage=message), checkpoint=self.checkpoint)
                model_id = str(self.options.get("model_id") or self.request.get("model_id") or registry.new_model_id())
                staging_dir = registry.new_staging_dir()
                self.update(stage="Training", model_id=model_id)
                history: list[dict] = []
                last_stage = {"text": ""}

                def progress(info: dict):
                    current_fold = int(info.get("fold") or 0)
                    epoch = int(info.get("epoch") or 0)
                    key = (current_fold, epoch)
                    if "train_loss" in info and epoch > 0 and key not in self.live_epoch_seen:
                        self.live_epoch_seen.add(key)
                        history.append({
                            "fold": current_fold, "epoch": epoch,
                            "train_loss": info.get("train_loss"), "val_loss": info.get("val_loss"),
                            "best_epoch": info.get("best_epoch"),
                        })
                        _write_live(self.job_id, history)
                    phase = info.get("phase") or info.get("stage") or "Training"
                    fold_no = int(info.get("fold") or 0)
                    folds = int(info.get("folds") or 1)
                    stage_text = f"{phase}"
                    if fold_no and folds:
                        stage_text += f" · fold {fold_no}/{folds}"
                    if epoch and info.get("epochs"):
                        stage_text += f" · epoch {epoch}/{info.get('epochs')}"
                    if info.get("test_rank_ic") is not None:
                        stage_text = "Completed"
                    last_stage["text"] = stage_text
                    self.throttled(
                        stage=stage_text[:120],
                        elapsed_seconds=info.get("elapsed_seconds"),
                        eta_seconds=info.get("eta_seconds"),
                        progress={
                            "phase": "training" if epoch else "preparing",
                            "fold": fold_no, "folds": folds, "epoch": epoch, "epochs": info.get("epochs"),
                            "percent": info.get("percent"), "train_loss": info.get("train_loss"), "val_loss": info.get("val_loss"),
                            "best_epoch": info.get("best_epoch"), "eta_seconds": info.get("eta_seconds"), "elapsed_seconds": info.get("elapsed_seconds"),
                        },
                    )

                model_manifest = train_and_save(
                    self.config, fingerprint, model_id, staging_dir,
                    progress=progress, checkpoint=self.checkpoint,
                )
                self.checkpoint()
                published = registry.publish_model(staging_dir, model_manifest, model_id)
                staging_dir = None
                elapsed = round(time.monotonic() - started, 3)
                self.update(
                    status="completed", completed_at=_now_iso(), stage=None, elapsed_seconds=elapsed,
                    model_id=model_id, dataset_id=fingerprint,
                    progress={"phase": "complete", "percent": 100.0, "epoch": model_manifest["training"]["epochs_run"], "epochs": self.config["model"]["epochs"]},
                    result={
                        "model_id": model_id, "name": published.get("name"), "architecture": published.get("architecture"),
                        "metrics": published.get("metrics"), "validation": published.get("validation"),
                        "training": published.get("training"),
                        "aux": aux_status,
                    },
                )
                print(f"[ML] model published: {model_id} ({published.get('name')})", flush=True)
                return
            raise ValueError(f"Unknown ML job action: {self.action}")
        except (TrainingCancelled, KeyboardInterrupt) as error:
            print("[ML] stopped at a safe checkpoint.", flush=True)
            if staging_dir is not None and staging_dir.exists():
                best = staging_dir / "best_checkpoint.npz"
                if best.is_file():
                    shutil.move(best, _job_dir(self.job_id) / best.name)
                shutil.rmtree(staging_dir, ignore_errors=True)
            self.update(status="cancelled", completed_at=_now_iso(), stage=None, error=None, elapsed_seconds=round(time.monotonic() - started, 3), progress={"phase": "cancelled"})
        except Exception as error:
            traceback.print_exc()
            if staging_dir is not None and staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
            message = str(error).strip() or type(error).__name__
            self.update(status="failed", completed_at=_now_iso(), stage=None, error=f"{type(error).__name__}: {message}"[:1600], elapsed_seconds=round(time.monotonic() - started, 3), progress={"phase": "failed"})
            raise


def main(argv=None) -> None:
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        raise SystemExit("Usage: python -m studio.ml.worker <request.json>")
    request = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
    runner = _Runner(request)
    try:
        runner.run()
    except Exception:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
