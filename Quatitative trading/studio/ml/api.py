"""HTTP endpoints for the Studio Machine Learning workspace."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
import re
import traceback
from urllib.parse import quote, unquote

from . import registry
from . import service


MODEL_ROUTE = re.compile(r"^/api/ml/models/([^/]+)(?:/(evaluation|export|rename|delete|retrain))?/?$")
PREDICTION_ROUTE = re.compile(r"^/api/ml/predictions/([^/]+)(?:/(export\.csv))?/?$")
TRAINING_ROUTE = re.compile(r"^/api/ml/training/([^/]+)/?$")
DATASET_ROUTE = re.compile(r"^/api/ml/datasets/([^/]+)/preview/?$")


def _download_headers(filename: str) -> dict[str, str]:
    ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "-", filename).strip("-") or "download"
    quoted = quote(filename, safe="")
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quoted}"}


def _body(handler) -> dict:
    try:
        length = int(handler.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        return {}
    data = handler._read_json_body()
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object.")
    return data


def _fail(handler, error: Exception) -> None:
    if isinstance(error, (KeyError, FileNotFoundError)) or (isinstance(error, RuntimeError) and "not found" in str(error).lower()):
        handler._error(str(error).strip("'"), HTTPStatus.NOT_FOUND)
    elif isinstance(error, ValueError):
        handler._error(str(error), HTTPStatus.BAD_REQUEST)
    elif isinstance(error, (RuntimeError, PermissionError)):
        handler._error(str(error), HTTPStatus.CONFLICT)
    else:
        traceback.print_exc()
        handler._error(f"{type(error).__name__}: {error}", HTTPStatus.INTERNAL_SERVER_ERROR)


def _download(handler, data: bytes, filename: str, content_type: str) -> None:
    handler._send_bytes(data, content_type=content_type, extra_headers=_download_headers(filename))


def handle_get(handler, route: str, query: dict) -> None:
    try:
        if route in {"/api/ml/bootstrap", "/api/ml/bootstrap/"}:
            handler._json(service.bootstrap())
            return
        if route in {"/api/ml/models", "/api/ml/models/"}:
            handler._json(service.models())
            return
        if route in {"/api/ml/predictions", "/api/ml/predictions/"}:
            handler._json(service.predictions())
            return
        if route in {"/api/ml/training/active", "/api/ml/training/active/"}:
            handler._json(service.active_training())
            return
        match = TRAINING_ROUTE.match(route)
        if match:
            handler._json(service.training_state(unquote(match.group(1))))
            return
        match = DATASET_ROUTE.match(route)
        if match:
            limit = int(query.get("limit", ["40"])[0])
            sample = int(query.get("sample", ["0"])[0])
            handler._json(service.dataset_preview(unquote(match.group(1)), limit, sample))
            return
        match = PREDICTION_ROUTE.match(route)
        if match:
            prediction_id, action = unquote(match.group(1)), match.group(2)
            if action == "export.csv":
                data, filename = service.prediction_export(prediction_id)
                _download(handler, data, filename, "text/csv; charset=utf-8")
            else:
                handler._json(service.prediction_detail(prediction_id))
            return
        match = MODEL_ROUTE.match(route)
        if match:
            model_id, action = unquote(match.group(1)), match.group(2)
            if action == "evaluation":
                handler._json(service.evaluation(model_id))
            elif action == "export":
                data, filename = service.export_model(model_id)
                _download(handler, data, filename, "application/zip")
            else:
                handler._json(service.model_detail(model_id))
            return
        handler._error("Endpoint not found", HTTPStatus.NOT_FOUND)
    except Exception as error:
        _fail(handler, error)


def _opening_snapshot(body):
    from .opening import OpeningSnapshot
    snapshot = body.get("opening_snapshot")
    if snapshot is None:
        if body.get("snapshot_id"):
            raise ValueError("Supply a manual opening snapshot for diagnostics")
        return None
    if not isinstance(snapshot, dict):
        raise ValueError("Opening snapshot must be a JSON object")
    try:
        parsed = OpeningSnapshot(**snapshot)
    except (TypeError, AttributeError, OverflowError) as error:
        raise ValueError("Invalid opening snapshot fields") from error
    if body.get("snapshot_id") and body["snapshot_id"] != parsed.snapshot_id:
        raise ValueError("Opening snapshot ID mismatch")
    return parsed


def handle_post(handler, route: str) -> None:
    try:
        body = _body(handler)
        if route in {"/api/ml/plan", "/api/ml/plan/"}:
            handler._json(service.plan(body.get("config", body)))
            return
        if route in {"/api/ml/config", "/api/ml/config/"}:
            handler._json(service.save_config(body.get("config", body)))
            return
        if route in {"/api/ml/config/reset", "/api/ml/config/reset/"}:
            handler._json(service.reset_config())
            return
        if route in {"/api/ml/config/from-model", "/api/ml/config/from-model/"}:
            handler._json(service.config_from_model(str(body.get("model_id") or ""), bool(body.get("duplicate"))))
            return
        if route in {"/api/ml/presets", "/api/ml/presets/"}:
            handler._json(service.save_preset(str(body.get("name") or ""), body.get("config"), str(body.get("description") or "")))
            return
        if route in {"/api/ml/presets/apply", "/api/ml/presets/apply/"}:
            handler._json(service.apply_preset(str(body.get("id") or "")))
            return
        if route in {"/api/ml/presets/delete", "/api/ml/presets/delete/"}:
            handler._json(service.delete_preset(str(body.get("id") or "")))
            return
        if route in {"/api/ml/data/sync", "/api/ml/data/sync/"}:
            handler._json(service.start_job("sync", body.get("config", body)), status=HTTPStatus.ACCEPTED)
            return
        if route in {"/api/ml/dataset/prepare", "/api/ml/dataset/prepare/"}:
            handler._json(service.start_job("prepare", body.get("config", body)), status=HTTPStatus.ACCEPTED)
            return
        if route in {"/api/ml/train", "/api/ml/train/"}:
            handler._json(service.start_job("train", body.get("config", body)), status=HTTPStatus.ACCEPTED)
            return
        if route.rstrip("/") in {"/api/ml/score", "/api/ml/predict"} and {
                "horizon", "horizon_sessions", "target", "target_spec", "output", "encoding"} & body.keys():
            handler._json({"error":"Target and horizon are fixed by the model", "code":"invalid_request"},
                          status=HTTPStatus.BAD_REQUEST)
            return
        if route in {"/api/ml/score", "/api/ml/score/"}:
            from . import predictor
            snapshot = _opening_snapshot(body)
            try:
                result=predictor.score(str(body.get("model_id") or ""),origin_date=str(body.get("origin_date") or ""),
                    decision_phase=str(body.get("decision_phase") or ""),symbols=body.get("symbols"),
                    opening_snapshot=snapshot,allow_simulated=body.get("allow_simulated", False),
                    diagnostic=body.get("diagnostic", False),expected_target=body.get("expected_target"))
            except predictor.ScoreError as error:
                handler._json({"error":str(error),"code":error.code},status=HTTPStatus.BAD_REQUEST)
                return
            handler._json(result)
            return
        if route in {"/api/ml/predict", "/api/ml/predict/"}:
            snapshot = _opening_snapshot(body)
            handler._json(service.predict(
                str(body.get("model_id") or ""), str(body.get("prediction_date") or ""),
                str(body.get("universe") or "model"), diagnostic=body.get("diagnostic") is True, opening_snapshot=snapshot,
            ))
            return
        match = MODEL_ROUTE.match(route)
        if match:
            model_id, action = unquote(match.group(1)), match.group(2)
            if action == "rename":
                handler._json(service.rename_model(model_id, str(body.get("name") or "")))
            elif action == "delete":
                handler._json(service.delete_model(model_id))
            elif action == "retrain":
                handler._json(service.retrain(model_id), status=HTTPStatus.ACCEPTED)
            else:
                handler._error("Endpoint not found", HTTPStatus.NOT_FOUND)
            return
        handler._error("Endpoint not found", HTTPStatus.NOT_FOUND)
    except Exception as error:
        _fail(handler, error)
