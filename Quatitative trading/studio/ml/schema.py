"""Configuration defaults, schema metadata and validation for the ML lab."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

from . import SCHEMA_VERSION
from .candles import PRICE_ENCODINGS, VOLUME_ENCODINGS
from .targets import TargetSpec
from .features import (
    DEFAULT_SELECTED,
    FEATURE_BY_ID,
    feature_schema,
    period_validation_errors,
)


ARCH_OPTIONS = [
    {"value": "gru", "label": "GRU · sequence model"},
    {"value": "lightgbm", "label": "LightGBM · tabular benchmark"},
]
UNIVERSE_OPTIONS_FALLBACK = [{"value": "all", "label": "All local stocks (108)"}]
LGBM_INPUT_OPTIONS = [
    {"value": "auto", "label": "Automatic"},
    {"value": "candle_lags_plus_summaries_v1", "label": "Ordered candles + factor summaries"},
    {"value": "all_lags_v1", "label": "Ordered lags for all channels"},
    {"value": "summary_v1", "label": "Summaries only (discards candle order)"},
]

DEFAULTS: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "dataset": {
        "start": "2024-01-02",
        "end": "2026-12-25",
        "universe": "all",
        "lookback": 60,
        "horizon": 1,
        "target": "simple_return",
        "decision_phase": "close",
        "output": "return",
        "frequency": "1d",
        "adjustment": "forward_adjusted",
        "benchmark": "szzs",
        "missing_policy": "median_impute",
        "missing_flags": False,
        "min_coverage": 0.98,
        "max_forward_fill": 5,
        "target_clip": 0.2,
        "quarantine_bad_sessions": True,
    },
    "features": {
        "selected": list(DEFAULT_SELECTED),
        "periods": {},
        "candle_lookback": 0,
        "candle_price_encoding": "previous_close_relative",
        "candle_volume_encoding": "log1p",
        "normalization": "train_zscore",
        "winsorize": True,
        "winsor_lower": 0.01,
        "winsor_upper": 0.99,
    },
    "model": {
        "architecture": "gru",
        "lgbm_input_mode": "auto",
        "name": "GRU baseline",
        "description": "",
        "seed": 42,
        "device": "auto",
        "optimizer": "adamw",
        "loss": "mse",
        "learning_rate": 0.001,
        "scheduler": "plateau",
        "batch_size": 512,
        "epochs": 80,
        "hidden_size": 48,
        "num_layers": 1,
        "dropout": 0.2,
        "weight_decay": 0.0001,
        "grad_clip": 1.0,
        "num_leaves": 31,
        "max_depth": -1,
        "min_child_samples": 50,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambda_l1": 0.0,
        "lambda_l2": 1.0,
    },
    "validation": {
        "method": "chronological",
        "train_ratio": 0.7,
        "val_ratio": 0.15,
        "test_ratio": 0.15,
        "embargo_sessions": 0,
        "calibration_fraction": 0.35,
        "early_stopping": True,
        "patience": 8,
        "min_delta": 0.0001,
        "monitor": "val_loss",
        "wf_folds": 3,
        "wf_val_sessions": 40,
        "wf_step_sessions": 40,
    },
}

LIGHTGBM_PRESET = {
    "architecture": "lightgbm",
    "name": "LightGBM benchmark",
    "learning_rate": 0.03,
    "epochs": 400,
    "num_leaves": 31,
    "min_child_samples": 50,
    "train_ratio": 0.7,
    "val_ratio": 0.15,
    "test_ratio": 0.15,
}


def _f(path: str, label: str, type_: str, help_: str, *, section: str, options=None, minimum=None, maximum=None, step=None, unit=None, basic=True, show_if=None, placeholder=None) -> dict:
    field = {
        "path": path,
        "label": label,
        "type": type_,
        "help": help_,
        "section": section,
        "basic": basic,
    }
    if options is not None:
        field["options"] = options
    if minimum is not None:
        field["min"] = minimum
    if maximum is not None:
        field["max"] = maximum
    if step is not None:
        field["step"] = step
    if unit:
        field["unit"] = unit
    if show_if:
        field["show_if"] = show_if
    if placeholder:
        field["placeholder"] = placeholder
    return field


def _is_gru() -> dict:
    return {"path": "model.architecture", "in": ["gru"]}


def _is_lgbm() -> dict:
    return {"path": "model.architecture", "in": ["lightgbm"]}


FIELDS: list[dict] = [
    # ── Dataset ──────────────────────────────────────────────────────────────
    _f("dataset.start", "Effective span start", "date", "First session from which training and evaluation samples are drawn. Lookback and indicator warm-up may read earlier history.", section="dataset"),
    _f("dataset.end", "Effective span end", "date", "Last session in the effective span. The final horizon sessions cannot form training labels, but remain available as an as-of prediction date.", section="dataset"),
    _f("dataset.universe", "Stock universe", "select", "All local stocks is the default and avoids picking only historically successful names. Saved universes mirror the existing Studio lists.", section="dataset", options=UNIVERSE_OPTIONS_FALLBACK),
    _f("dataset.lookback", "Lookback window", "number", "Completed sessions per input, including today after close or ending yesterday at opening. The forecast horizon is separate.", section="dataset", minimum=5, maximum=252, step=1, unit="sessions"),
    _f("dataset.decision_phase","Decision time","select","After close uses completed daily data. At opening uses only today's observed open and prior completed sessions.",section="dataset",options=[{"value":"close","label":"After close"},{"value":"open","label":"At opening (open known)"}]),
    _f("dataset.output","Forecast output","select","Direct target field on the target session, not a maximum or minimum across the horizon.",section="dataset",options=[{"value":v,"label":v.replace("_"," ").title()} for v in ("return","open","high","low","close","excess_return")]),
    _f("dataset.horizon","Prediction horizon","number","Exchange sessions after origin: 1 is next session, 20 is twenty following sessions. 0 is same-day opening mode only.",section="dataset",minimum=0,maximum=252,step=1,unit="sessions"),
    _f("dataset.target","Target encoding","select","Dimensionless move relative to origin price. Log ratio is natural for price forecasts; both encodings use the same scalar model architecture.",section="dataset",options=[{"value":"simple_return","label":"Simple relative move"},{"value":"log_return","label":"Log price ratio"}]),
    _f("dataset.adjustment", "Price basis", "select", "Legacy adjusted bars, or TuShare raw bars times causal cumulative adjustment factors. The latter is a research adjusted-price scale, not an actual execution price. Missing factors block the dataset.", section="dataset", options=[{"value": "forward_adjusted", "label": "Legacy adjusted cache"}, {"value": "tushare_causal_adjusted", "label": "TuShare causal adjusted"}]),
    _f("dataset.benchmark", "Market benchmark", "select", "Explicit benchmark; missing index observations never switch to a different benchmark. Equal-weight uses observable stock returns from the frozen cohort.", section="dataset", options=[{"value":"szzs","label":"Shanghai Composite"}, {"value":"equal_weight","label":"Equal-weight cohort"}]),
    _f("dataset.missing_policy", "Missing feature policy", "select", "How NaN feature values are handled. Median imputation uses training-only medians; drop rows removes samples whose window contains a missing value.", section="dataset", options=[{"value": "median_impute", "label": "Training-median imputation"}, {"value": "drop_rows", "label": "Drop incomplete samples"}]),
    _f("dataset.missing_flags", "Add missing-indicator channels", "checkbox", "When imputing, append a 0/1 flag for every selected feature to preserve missingness information. Increases input width; ignored in drop mode.", section="dataset", basic=False),
    _f("dataset.min_coverage", "Minimum span coverage", "number", "Minimum fraction of canonical sessions with a valid bar required for a stock to remain eligible.", section="dataset", minimum=0.5, maximum=1.0, step=0.01),
    _f("dataset.max_forward_fill", "Max price forward-fill", "number", "Maximum consecutive missing sessions whose prices may be carried forward for feature continuity. Targets still require actual tradable observations.", section="dataset", minimum=0, maximum=20, step=1, unit="sessions", basic=False),
    _f("dataset.target_clip", "Training target clip", "number", "Training labels are clipped to ±this return; validation/test labels stay raw. Set 0 to disable. Limits distortion from adjustment/data outliers.", section="dataset", minimum=0.0, maximum=0.5, step=0.01, basic=False),
    _f("dataset.quarantine_bad_sessions", "Quarantine bad calendar sessions", "checkbox", "Exclude sessions where more than half of the universe has zero-volume flat bars (e.g. 2024-07-05). Missing or suspended single stocks remain flagged, not silently filled.", section="dataset", basic=False),
    # ── Features (normalisation / transforms) ───────────────────────────────
    _f("features.candle_lookback", "Candle lookback", "number", "Latest completed OHLCV sessions per prediction, independent of model lookback. 0 inherits the model lookback.", section="features", minimum=0, maximum=252, step=1, unit="sessions"),
    _f("features.candle_price_encoding", "Candle prices", "select", "Each OHLC price divided by the previous session’s observed close minus one, or its level on the selected adjusted research basis. Scaling then applies per channel.", section="features", options=[
        {"value": "previous_close_relative", "label": "Relative to prior close"},
        {"value": "raw_level", "label": "Level on selected price basis"},
    ]),
    _f("features.candle_volume_encoding", "Candle volume", "select", "Log(1 + volume) reduces skew. Both options preserve observed zeros and leave absent bars missing before preprocessing.", section="features", options=[
        {"value": "log1p", "label": "Log(1 + volume)"},
        {"value": "raw_volume", "label": "Raw volume"},
    ]),
    _f("features.normalization", "Normalisation", "select", "Training statistics are fitted only on training dates. Cross-sectional options normalise per date using that day's peers.", section="features", options=[
        {"value": "train_zscore", "label": "Training z-score"},
        {"value": "train_robust", "label": "Training robust (median/IQR)"},
        {"value": "cs_zscore", "label": "Cross-sectional z-score"},
        {"value": "cs_rank", "label": "Cross-sectional percentile rank"},
        {"value": "none", "label": "None"},
    ]),
    _f("features.winsorize", "Winsorise features", "checkbox", "Clip extreme feature values at training quantiles before scaling. Bounds are fitted on training data only.", section="features"),
    _f("features.winsor_lower", "Lower winsor quantile", "number", "Lower clipping quantile fitted on training data.", section="features", minimum=0.0, maximum=0.2, step=0.005, basic=False),
    _f("features.winsor_upper", "Upper winsor quantile", "number", "Upper clipping quantile fitted on training data.", section="features", minimum=0.8, maximum=1.0, step=0.005, basic=False),
    # ── Model ────────────────────────────────────────────────────────────────
    _f("model.architecture", "Architecture", "select", "GRU consumes ordered windows and supports CUDA. LightGBM uses ordered lags or window summaries on CPU.", section="model", options=ARCH_OPTIONS),
    _f("model.lgbm_input_mode", "LightGBM inputs", "select", "Automatic keeps each candle value in order and uses six statistics per other channel. All lags can require more memory for long windows.", section="model", options=LGBM_INPUT_OPTIONS, show_if=_is_lgbm()),
    _f("model.name", "Model name", "text", "Display name in the Model Library and prediction records. A unique internal id is assigned separately.", section="model", placeholder="e.g. GRU 60d · balanced"),
    _f("model.description", "Experiment description", "textarea", "Optional note recording the hypothesis or configuration intent.", section="model"),
    _f("model.seed", "Random seed", "number", "Seeds Python, NumPy, PyTorch and batch shuffling. Saved with the model.", section="model", minimum=0, maximum=4294967295, step=1),
    _f("model.device", "Compute device", "select", "Auto uses CUDA when available. GRU supports GPU; the installed LightGBM wheel runs on CPU.", section="model", options=[{"value": "auto", "label": "Auto"}, {"value": "cpu", "label": "CPU"}, {"value": "cuda", "label": "GPU (CUDA)"}], show_if=_is_gru()),
    _f("model.optimizer", "Optimizer", "select", "GRU parameter update rule. AdamW decouples weight decay and is the default.", section="model", options=[{"value": "adamw", "label": "AdamW"}, {"value": "adam", "label": "Adam"}], show_if=_is_gru()),
    _f("model.loss", "Loss function", "select", "MSE is the default; Huber is more robust to outlying training targets. Applied in standardised target space.", section="model", options=[{"value": "mse", "label": "MSE"}, {"value": "huber", "label": "Huber"}]),
    _f("model.learning_rate", "Learning rate", "number", "Step size. GRU starts around 1e-3; LightGBM around 0.03.", section="model", minimum=0.00001, maximum=0.2, step=0.0001),
    _f("model.epochs", "Maximum epochs / boosting rounds", "number", "GRU training epochs or LightGBM boosting rounds. Early stopping may finish sooner.", section="model", minimum=1, maximum=2000, step=1),
    _f("model.hidden_size", "GRU hidden size", "number", "Width of the recurrent state. 32–64 keeps capacity modest for noisy daily returns.", section="model", minimum=8, maximum=512, step=1, show_if=_is_gru()),
    _f("model.num_layers", "GRU layers", "number", "Stacked recurrent layers. One layer is usually safest with a few years of data.", section="model", minimum=1, maximum=4, step=1, show_if=_is_gru(), basic=False),
    _f("model.dropout", "Dropout", "number", "Dropout applied to GRU input/output representations. 0 disables.", section="model", minimum=0.0, maximum=0.9, step=0.05, show_if=_is_gru()),
    _f("model.batch_size", "Batch size", "number", "Training windows per gradient step.", section="model", minimum=16, maximum=4096, step=16, show_if=_is_gru(), basic=False),
    _f("model.scheduler", "Learning-rate schedule", "select", "None keeps the learning rate fixed; cosine decays across epochs; plateau reduces it when validation loss stalls.", section="model", options=[{"value": "none", "label": "None"}, {"value": "cosine", "label": "Cosine decay"}, {"value": "plateau", "label": "Reduce on plateau"}], show_if=_is_gru(), basic=False),
    _f("model.weight_decay", "Weight decay (L2)", "number", "L2 regularisation for GRU (or AdamW decoupled decay).", section="model", minimum=0.0, maximum=0.5, step=0.0001, show_if=_is_gru(), basic=False),
    _f("model.grad_clip", "Gradient clipping", "number", "Maximum gradient norm; 0 disables clipping.", section="model", minimum=0.0, maximum=20.0, step=0.1, show_if=_is_gru(), basic=False),
    _f("model.num_leaves", "Number of leaves", "number", "LightGBM tree complexity. 15–63 is a sensible initial range.", section="model", minimum=2, maximum=255, step=1, show_if=_is_lgbm()),
    _f("model.max_depth", "Max tree depth", "number", "-1 means unlimited; otherwise bounds depth to reduce overfitting.", section="model", minimum=-1, maximum=32, step=1, show_if=_is_lgbm(), basic=False),
    _f("model.min_child_samples", "Minimum child samples", "number", "Minimum training rows per leaf. Larger values regularise the trees.", section="model", minimum=5, maximum=1000, step=5, show_if=_is_lgbm(), basic=False),
    _f("model.feature_fraction", "Feature fraction", "number", "Fraction of input columns sampled for each tree.", section="model", minimum=0.1, maximum=1.0, step=0.05, show_if=_is_lgbm(), basic=False),
    _f("model.bagging_fraction", "Bagging fraction", "number", "Fraction of rows sampled per boosting round (requires bagging frequency > 0).", section="model", minimum=0.1, maximum=1.0, step=0.05, show_if=_is_lgbm(), basic=False),
    _f("model.bagging_freq", "Bagging frequency", "number", "Run row bagging every N rounds; 0 disables.", section="model", minimum=0, maximum=20, step=1, show_if=_is_lgbm(), basic=False),
    _f("model.lambda_l1", "L1 regularisation", "number", "LightGBM L1 leaf penalty.", section="model", minimum=0.0, maximum=100.0, step=0.1, show_if=_is_lgbm(), basic=False),
    _f("model.lambda_l2", "L2 regularisation", "number", "LightGBM L2 leaf penalty.", section="model", minimum=0.0, maximum=100.0, step=0.1, show_if=_is_lgbm(), basic=False),
    # ── Overfitting & validation ─────────────────────────────────────────────
    _f("validation.method", "Validation method", "select", "Chronological holdout fits once with early stopping on the validation block. Walk-forward evaluates several sequential train/validation folds and publishes the last fold's best checkpoint.", section="validation", options=[{"value": "chronological", "label": "Chronological holdout"}, {"value": "walk_forward", "label": "Walk-forward folds"}]),
    _f("validation.train_ratio", "Training proportion", "number", "Fraction of candidate dates used for training before purging the boundary.", section="validation", minimum=0.05, maximum=0.9, step=0.01),
    _f("validation.val_ratio", "Validation proportion", "number", "Fraction reserved for checkpoint selection and separate optional calibration.", section="validation", minimum=0.05, maximum=0.9, step=0.01),
    _f("validation.test_ratio", "Testing proportion", "number", "Final chronological block, locked until evaluation. The three proportions must sum to 1.", section="validation", minimum=0.05, maximum=0.9, step=0.01),
    _f("validation.calibration_fraction", "Calibration fraction", "number", "Reserve this fraction of validation for independent calibration, with an additional purged boundary.", section="validation", minimum=0, maximum=0.7, step=0.05, basic=False),
    _f("validation.embargo_sessions", "Embargo", "number", "Extra sessions removed between splits beyond the prediction horizon. Default 0; horizon sessions are always purged.", section="validation", minimum=0, maximum=50, step=1, unit="sessions", basic=False),
    _f("validation.early_stopping", "Early stopping", "checkbox", "Stop when the monitored validation score does not improve by the minimum delta for the configured patience.", section="validation"),
    _f("validation.patience", "Patience", "number", "Epochs or boosting rounds without sufficient improvement before stopping.", section="validation", minimum=1, maximum=200, step=1),
    _f("validation.min_delta", "Minimum improvement", "number", "Required decrease in loss (or increase in Rank IC) to count as an improvement.", section="validation", minimum=0.0, maximum=1.0, step=0.0001, basic=False),
    _f("validation.monitor", "Early-stopping metric", "select", "Validation loss (lower is better) or mean daily validation Rank IC (higher is better). Rank IC monitoring is available for GRU only.", section="validation", options=[{"value": "val_loss", "label": "Validation loss"}, {"value": "val_rank_ic", "label": "Validation Rank IC"}], basic=False),
    _f("validation.wf_folds", "Walk-forward folds", "number", "Sequential validation folds inside train+validation. The final chronological block remains the isolated test set.", section="validation", minimum=2, maximum=10, step=1, show_if={"path": "validation.method", "in": ["walk_forward"]}),
    _f("validation.wf_val_sessions", "Validation window", "number", "Sessions in each walk-forward validation block.", section="validation", minimum=5, maximum=252, step=1, unit="sessions", show_if={"path": "validation.method", "in": ["walk_forward"]}),
    _f("validation.wf_step_sessions", "Fold step", "number", "Sessions the validation block advances between folds.", section="validation", minimum=1, maximum=252, step=1, unit="sessions", show_if={"path": "validation.method", "in": ["walk_forward"]}),
]

OPTIONS = {
    "architecture": ARCH_OPTIONS,
    "optimizer": [{"value": "adamw", "label": "AdamW"}, {"value": "adam", "label": "Adam"}],
    "loss": [{"value": "mse", "label": "MSE"}, {"value": "huber", "label": "Huber"}],
    "scheduler": [{"value": "none", "label": "None"}, {"value": "cosine", "label": "Cosine decay"}, {"value": "plateau", "label": "Reduce on plateau"}],
    "validation_method": [{"value": "chronological", "label": "Chronological holdout"}, {"value": "walk_forward", "label": "Walk-forward folds"}],
}


def default_config() -> dict:
    return deepcopy(DEFAULTS)


def _deep_merge(base: dict, update: Any) -> dict:
    result = deepcopy(base)
    if not isinstance(update, dict):
        return result
    for key, value in update.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        elif key in result:
            result[key] = deepcopy(value)
    return result


def normalize_config(data: Any) -> dict:
    """Merge accepted keys over defaults; unknown keys are ignored."""
    if not isinstance(data, dict):
        return default_config()
    raw_features = data.get("features")
    periods = raw_features.get("periods", {}) if isinstance(raw_features, dict) else {}
    raw_dataset=data.get("dataset") or {}
    if isinstance(raw_dataset,dict) and raw_dataset.get("target_spec") is not None:
        spec=TargetSpec.from_config(raw_dataset)
        data=deepcopy(data)
        data["dataset"].pop("target_spec",None)
        data["dataset"].update(decision_phase=spec.decision_phase,output=spec.output,horizon=spec.horizon_sessions,
            target="log_return" if spec.encoding=="log_ratio" else "simple_return")
    normalized = _deep_merge(DEFAULTS, data)
    normalized["schema_version"] = SCHEMA_VERSION
    # Dynamic feature IDs aren't keys in DEFAULTS. Preserve them for validation.
    if isinstance(normalized["features"], dict):
        normalized["features"]["periods"] = deepcopy(periods)
    return normalized


def _add(errors: list[dict], path: str, message: str) -> None:
    errors.append({"path": path, "message": message})


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _range(errors: list[dict], value: Any, path: str, label: str, minimum: float | int, maximum: float | int, *, whole: bool = False) -> bool:
    if not _is_number(value):
        _add(errors, path, f"{label} must be a number.")
        return False
    if whole and float(value) != int(value):
        _add(errors, path, f"{label} must be a whole number.")
        return False
    if not (minimum <= float(value) <= maximum):
        _add(errors, path, f"{label} must be between {minimum} and {maximum}.")
        return False
    return True


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate_config(config: Any) -> list[dict]:
    """Return actionable validation errors. Empty list means executable."""
    errors: list[dict] = []
    if not isinstance(config, dict):
        return [{"path": "", "message": "Configuration must be a JSON object."}]
    data = config
    dataset = data.get("dataset") or {}
    model = data.get("model") or {}
    validation = data.get("validation") or {}
    features = data.get("features") or {}

    start, end = _parse_date(dataset.get("start")), _parse_date(dataset.get("end"))
    if start is None:
        _add(errors, "dataset.start", "Use a valid date (YYYY-MM-DD).")
    if end is None:
        _add(errors, "dataset.end", "Use a valid date (YYYY-MM-DD).")
    if start and end and start >= end:
        _add(errors, "dataset.start", "Effective span start must be before its end.")
    _range(errors, dataset.get("lookback"), "dataset.lookback", "Lookback", 5, 252, whole=True)
    try:
        TargetSpec.from_config(dataset)
    except ValueError as error:
        _add(errors,"dataset.horizon",str(error))
    _range(errors, dataset.get("min_coverage"), "dataset.min_coverage", "Minimum coverage", 0.5, 1.0)
    _range(errors, dataset.get("max_forward_fill"), "dataset.max_forward_fill", "Max forward fill", 0, 20, whole=True)
    _range(errors, dataset.get("target_clip"), "dataset.target_clip", "Training target clip", 0.0, 0.5)
    if dataset.get("target") not in {"simple_return", "log_return"}:
        _add(errors, "dataset.target", "Choose simple_return or log_return.")
    if dataset.get("missing_policy") not in {"median_impute", "drop_rows"}:
        _add(errors, "dataset.missing_policy", "Choose median_impute or drop_rows.")
    if dataset.get("frequency") != "1d":
        _add(errors, "dataset.frequency", "Only daily (1d) data is available in the local cache.")
    if dataset.get("adjustment") not in {"forward_adjusted", "tushare_causal_adjusted"}:
        _add(errors, "dataset.adjustment", "Choose a supported adjusted price basis.")

    if dataset.get("benchmark", "szzs") not in {"szzs","equal_weight"}:
        _add(errors,"dataset.benchmark","Choose a supported benchmark.")
    selected = features.get("selected")
    if not isinstance(selected, list) or not selected:
        _add(errors, "features.selected", "Select at least one feature.")
        selected = []
    else:
        unknown = [item for item in selected if not isinstance(item, str) or item not in FEATURE_BY_ID]
        if unknown:
            _add(errors, "features.selected", f"Unknown feature(s): {', '.join(map(str, unknown[:5]))}.")
        duplicates = sorted({item for item in selected if isinstance(item, str) and selected.count(item) > 1})
        if duplicates:
            _add(errors, "features.selected", f"Feature selected more than once: {', '.join(duplicates)}.")
    _range(errors, features.get("candle_lookback", 0), "features.candle_lookback", "Candle lookback", 0, 252, whole=True)
    if features.get("candle_price_encoding", "previous_close_relative") not in PRICE_ENCODINGS:
        _add(errors, "features.candle_price_encoding", "Choose a supported candle price encoding.")
    if features.get("candle_volume_encoding", "log1p") not in VOLUME_ENCODINGS:
        _add(errors, "features.candle_volume_encoding", "Choose a supported candle volume encoding.")
    if features.get("normalization") not in {"train_zscore", "train_robust", "cs_zscore", "cs_rank", "none"}:
        _add(errors, "features.normalization", "Choose a supported normalisation method.")
    if not isinstance(features.get("winsorize"), bool):
        _add(errors, "features.winsorize", "Winsorise must be true or false.")
    low = features.get("winsor_lower")
    high = features.get("winsor_upper")
    if _range(errors, low, "features.winsor_lower", "Lower winsor quantile", 0.0, 0.2) and _range(errors, high, "features.winsor_upper", "Upper winsor quantile", 0.8, 1.0):
        if float(low) >= float(high):
            _add(errors, "features.winsor_lower", "Lower winsor quantile must be below the upper quantile.")
    errors.extend(period_validation_errors(features.get("periods", {})))

    arch = model.get("architecture")
    if model.get("lgbm_input_mode", "auto") not in [option["value"] for option in LGBM_INPUT_OPTIONS]:
        _add(errors, "model.lgbm_input_mode", "Choose a supported LightGBM input design.")
    if arch not in {"gru", "lightgbm"}:
        _add(errors, "model.architecture", "Choose GRU or LightGBM.")
    name = model.get("name")
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 80):
        _add(errors, "model.name", "Model name must contain 1–80 characters.")
    description = model.get("description", "")
    if not isinstance(description, str) or len(description) > 500:
        _add(errors, "model.description", "Description must be at most 500 characters.")
    _range(errors, model.get("seed"), "model.seed", "Seed", 0, 4294967295, whole=True)
    if model.get("device") not in {"auto", "cpu", "cuda"}:
        _add(errors, "model.device", "Choose auto, cpu or cuda.")
    if model.get("optimizer") not in {"adam", "adamw"}:
        _add(errors, "model.optimizer", "Choose Adam or AdamW.")
    if model.get("loss") not in {"mse", "huber"}:
        _add(errors, "model.loss", "Choose MSE or Huber.")
    _range(errors, model.get("learning_rate"), "model.learning_rate", "Learning rate", 0.00001, 0.2)
    _range(errors, model.get("epochs"), "model.epochs", "Epochs / boosting rounds", 1, 2000, whole=True)
    _range(errors, model.get("batch_size"), "model.batch_size", "Batch size", 16, 4096, whole=True)
    _range(errors, model.get("hidden_size"), "model.hidden_size", "Hidden size", 8, 512, whole=True)
    _range(errors, model.get("num_layers"), "model.num_layers", "GRU layers", 1, 4, whole=True)
    _range(errors, model.get("dropout"), "model.dropout", "Dropout", 0.0, 0.9)
    if model.get("scheduler") not in {"none", "cosine", "plateau"}:
        _add(errors, "model.scheduler", "Choose none, cosine or plateau.")
    _range(errors, model.get("weight_decay"), "model.weight_decay", "Weight decay", 0.0, 0.5)
    _range(errors, model.get("grad_clip"), "model.grad_clip", "Gradient clipping", 0.0, 20.0)
    _range(errors, model.get("num_leaves"), "model.num_leaves", "Number of leaves", 2, 255, whole=True)
    _range(errors, model.get("max_depth"), "model.max_depth", "Max tree depth", -1, 32, whole=True)
    _range(errors, model.get("min_child_samples"), "model.min_child_samples", "Minimum child samples", 5, 1000, whole=True)
    _range(errors, model.get("feature_fraction"), "model.feature_fraction", "Feature fraction", 0.1, 1.0)
    _range(errors, model.get("bagging_fraction"), "model.bagging_fraction", "Bagging fraction", 0.1, 1.0)
    _range(errors, model.get("bagging_freq"), "model.bagging_freq", "Bagging frequency", 0, 20, whole=True)
    _range(errors, model.get("lambda_l1"), "model.lambda_l1", "L1 regularisation", 0.0, 100.0)
    _range(errors, model.get("lambda_l2"), "model.lambda_l2", "L2 regularisation", 0.0, 100.0)

    if validation.get("method") not in {"chronological", "walk_forward"}:
        _add(errors, "validation.method", "Choose chronological or walk_forward.")
    ratios_ok = True
    for key, label in (("train_ratio", "Training proportion"), ("val_ratio", "Validation proportion"), ("test_ratio", "Testing proportion")):
        ratios_ok = _range(errors, validation.get(key), f"validation.{key}", label, 0.05, 0.9) and ratios_ok
    if ratios_ok:
        total = float(validation["train_ratio"]) + float(validation["val_ratio"]) + float(validation["test_ratio"])
        if abs(total - 1.0) > 0.005:
            _add(errors, "validation.train_ratio", f"Training + validation + testing proportions must sum to 1.00 (currently {total:.2f}).")
    if not isinstance(validation.get("early_stopping"), bool):
        _add(errors, "validation.early_stopping", "Early stopping must be true or false.")
    _range(errors, validation.get("patience"), "validation.patience", "Patience", 1, 200, whole=True)
    _range(errors, validation.get("min_delta"), "validation.min_delta", "Minimum improvement", 0.0, 1.0)
    if validation.get("monitor") not in {"val_loss", "val_rank_ic"}:
        _add(errors, "validation.monitor", "Choose val_loss or val_rank_ic.")
    if arch == "lightgbm" and validation.get("monitor") == "val_rank_ic":
        _add(errors, "validation.monitor", "LightGBM early stopping supports validation loss only. Choose GRU to monitor Rank IC.")
    _range(errors, validation.get("calibration_fraction"), "validation.calibration_fraction", "Calibration fraction", 0, 0.7)
    _range(errors, validation.get("embargo_sessions"), "validation.embargo_sessions", "Embargo", 0, 50, whole=True)
    if validation.get("method") == "walk_forward":
        _range(errors, validation.get("wf_folds"), "validation.wf_folds", "Walk-forward folds", 2, 10, whole=True)
        _range(errors, validation.get("wf_val_sessions"), "validation.wf_val_sessions", "Validation window", 5, 252, whole=True)
        _range(errors, validation.get("wf_step_sessions"), "validation.wf_step_sessions", "Fold step", 1, 252, whole=True)
    return errors


def schema_payload(universe_options: list[dict] | None = None) -> dict:
    fields = deepcopy(FIELDS)
    if universe_options:
        for field in fields:
            if field["path"] == "dataset.universe":
                field["options"] = universe_options
                break
    return {
        "schema_version": SCHEMA_VERSION,
        "defaults": default_config(),
        "fields": fields,
        "options": OPTIONS,
        "features": feature_schema(),
        "sections": [
            {"id": "dataset", "name": "Dataset"},
            {"id": "features", "name": "Features"},
            {"id": "model", "name": "Model configuration"},
            {"id": "validation", "name": "Overfitting & validation"},
        ],
    }
