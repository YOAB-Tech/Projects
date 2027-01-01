"""Return-mode metrics, baselines, calibration and feature-importance helpers."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _finite_pairs(y_true, y_pred) -> tuple[np.ndarray, np.ndarray]:
    yt = np.asarray(y_true, dtype=np.float64).ravel()
    yp = np.asarray(y_pred, dtype=np.float64).ravel()
    mask = np.isfinite(yt) & np.isfinite(yp)
    return yt[mask], yp[mask]


def _pearson(a: np.ndarray, b: np.ndarray) -> float | None:
    if a.size < 2:
        return None
    a_std, b_std = float(np.std(a, ddof=0)), float(np.std(b, ddof=0))
    if a_std <= 1e-15 or b_std <= 1e-15:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def _average_ranks(values: np.ndarray) -> np.ndarray:
    """Average ranks for ties, 1-based, without requiring SciPy."""
    order = np.argsort(values, kind="mergesort")
    sorted_values = values[order]
    ranks = np.empty(len(values), dtype=np.float64)
    start = 0
    n = len(values)
    while start < n:
        end = start + 1
        while end < n and sorted_values[end] == sorted_values[start]:
            end += 1
        average = 0.5 * (start + 1 + end)
        ranks[order[start:end]] = average
        start = end
    return ranks


def _spearman(a: np.ndarray, b: np.ndarray) -> float | None:
    if a.size < 2:
        return None
    return _pearson(_average_ranks(a), _average_ranks(b))


def regression_metrics(y_true, y_pred, dates=None) -> dict:
    """Metrics in return units plus cross-sectional daily IC / Rank IC."""
    yt = np.asarray(y_true, dtype=np.float64).ravel()
    yp = np.asarray(y_pred, dtype=np.float64).ravel()
    mask = np.isfinite(yt) & np.isfinite(yp)
    result = {
        "n": int(mask.sum()),
        "mae": None, "rmse": None, "r2": None, "directional_accuracy": None,
        "ic": None, "ic_pooled": None, "rank_ic": None, "rank_icir": None,
        "ic_positive_share": None,
    }
    if result["n"] == 0:
        return result
    a, b = yt[mask], yp[mask]
    error = b - a
    result["mae"] = float(np.mean(np.abs(error)))
    result["rmse"] = float(np.sqrt(np.mean(error ** 2)))
    variance = float(np.sum((a - a.mean()) ** 2))
    result["r2"] = float(1.0 - np.sum(error ** 2) / variance) if variance > 1e-15 else None
    result["directional_accuracy"] = float(np.mean(np.sign(a) == np.sign(b)))
    result["ic_pooled"] = _pearson(a, b)
    if dates is not None:
        d = np.asarray(dates).ravel()[mask]
        ics, ranks = [], []
        for day in pd.unique(d):
            in_day = d == day
            if in_day.sum() < 2:
                continue
            y_day, p_day = a[in_day], b[in_day]
            ic = _pearson(y_day, p_day)
            rank_ic = _spearman(y_day, p_day)
            if ic is not None:
                ics.append(ic)
            if rank_ic is not None:
                ranks.append(rank_ic)
        if ics:
            result["ic"] = float(np.mean(ics))
            result["ic_positive_share"] = float(np.mean(np.asarray(ics) > 0))
        if ranks:
            result["rank_ic"] = float(np.mean(ranks))
            ranks_array = np.asarray(ranks)
            std = float(np.std(ranks_array, ddof=1)) if len(ranks_array) > 1 else 0.0
            result["rank_icir"] = float(np.mean(ranks_array) / std) if std > 1e-12 else None
    return result


def ranking_metrics(y_true,y_pred,dates,symbols):
    """Date-equal statistical ranking metrics, not executable portfolio returns."""
    frame=pd.DataFrame({"actual":y_true,"score":y_pred,"date":dates,"symbol":symbols})
    frame=frame[np.isfinite(frame.actual)&np.isfinite(frame.score)]
    if frame.duplicated(["date","symbol"]).any():
        raise ValueError("Duplicate evaluation date-symbol pair")
    top,bottom,prec5,prec10=[],[],[],[]
    months={}
    cohorts=[]
    for day,group in frame.groupby("date",sort=True):
        n=len(group)
        if n<2 or group.score.nunique()<2 or group.actual.nunique()<2:
            continue
        ranked=group.sort_values(["score","symbol"],ascending=[False,True])
        truth=group.sort_values(["actual","symbol"],ascending=[False,True])
        cohorts.append(n)
        rho=_spearman(group.actual.to_numpy(),group.score.to_numpy())
        if rho is not None:
            months.setdefault(str(day)[:7],[]).append(rho)
        if n>=10:
            k=max(1,int(np.ceil(n*.1)))
            top.append(float(ranked.head(k).actual.mean()))
            bottom.append(float(ranked.tail(k).actual.mean()))
        for k,values in [(5,prec5),(10,prec10)]:
            if n>k:
                values.append(len(set(ranked.head(k).symbol)&set(truth.head(k).symbol))/k)
    avg=lambda x:float(np.mean(x)) if len(x) else None
    return {"top_decile_mean_label":avg(top),"top_minus_bottom_label":avg(np.asarray(top)-np.asarray(bottom)) if top else None,
            "precision_at_5":avg(prec5),"precision_at_10":avg(prec10),
            "rank_ic_monthly":{m:avg(v) for m,v in months.items()},"valid_dates":len(cohorts),
            "decile_dates":len(top),"precision_at_5_dates":len(prec5),"precision_at_10_dates":len(prec10),
            "mean_cohort":avg(cohorts),"policy":"Equal date weights; deterministic symbol tie-break; realized top-K intersection; not investable returns."}


def round_metrics(metrics: dict, digits: int = 8) -> dict:
    return {key: (round(value, digits) if isinstance(value, float) and np.isfinite(value) else value) for key, value in metrics.items()}


def conformal_half_width(y_val, pred_val, level: float = 0.9) -> dict:
    """Finite-sample order statistic of independent calibration residuals."""
    if not np.isfinite(level) or not 0<level<1:
        raise ValueError("Calibration level must be between 0 and 1")
    yt,yp=_finite_pairs(y_val,pred_val)
    n=int(yt.size)
    k=int(np.ceil((n+1)*level))
    if n<30 or k>n:
        return {"level":level,"half_width":None,"n":n,"supported":False,
                "reason":"Fewer than 30 independent calibration residuals or no finite bound."}
    residual=np.sort(np.abs(yt-yp))
    return {"level":level,"half_width":float(residual[k-1]),"n":n,"rank":k,
            "supported":True,"method":"independent chronological absolute residuals",
            "limitation":"Correlated market observations do not guarantee nominal coverage."}


def previous_return(close_panel: np.ndarray, t_idx: np.ndarray, stock_idx: np.ndarray, horizon: int) -> np.ndarray:
    """Last horizon-period return ending at sample date (missing if unavailable)."""
    close = np.asarray(close_panel, dtype=np.float64)
    out = np.full(len(t_idx),np.nan,dtype=np.float64)
    for k, (t, i) in enumerate(zip(t_idx, stock_idx)):
        if t - horizon >= 0:
            c0 = close[t - horizon, i]
            c1 = close[t, i]
            if np.isfinite(c0) and np.isfinite(c1) and c0 > 0:
                out[k] = c1 / c0 - 1.0
    return out


def compute_baselines(
    arrays: dict,
    t_test: np.ndarray,
    i_test: np.ndarray,
    y_test: np.ndarray,
    dates_test: np.ndarray,
    *,
    train_y: np.ndarray,
    transformed_features: np.ndarray,
    t_train: np.ndarray,
    i_train: np.ndarray,
    horizon: int,
    ridge_lambda: float = 10.0,
    decision_phase: str = "close",
    target_type: str = "simple_return",
    model_predictions=None,
) -> dict:
    """Compare model test scores against simple, training-only baselines."""
    if y_test.size == 0:
        return {}
    close = np.asarray(arrays["close"])
    baselines: dict[str, Any] = {}
    zero = np.zeros_like(y_test, dtype=np.float64)
    baselines["zero_return"] = {"label": "Zero return", "description": "Predict no change; predicted close = reference close.", "predictions": zero}
    if target_type=="excess_return":
        prior=t_test-max(1,horizon)
        persistence=np.full(len(t_test),np.nan)
        valid=prior>=0
        persistence[valid]=np.asarray(arrays["target"])[prior[valid],i_test[valid]]
    else:
        persistence = previous_return(close, t_test-1 if decision_phase=="open" else t_test, i_test, max(1,horizon))
    baselines["persistence"] = {"label": "Previous return", "description": "Persist the most recent horizon-length return.", "predictions": persistence}
    train_mean = float(np.mean(train_y)) if train_y.size else 0.0
    baselines["train_mean"] = {"label": "Training mean", "description": "Constant mean of the training target.", "predictions": np.full_like(y_test, train_mean, dtype=np.float64)}
    # Ridge on the latest transformed feature vector of the training and test windows.
    try:
        X_train = np.asarray(transformed_features[t_train, i_train, :], dtype=np.float64)
        X_test = np.asarray(transformed_features[t_test, i_test, :], dtype=np.float64)
        keep_train = np.isfinite(X_train).all(axis=1) & np.isfinite(train_y)
        keep_test = np.isfinite(X_test).all(axis=1)
        if keep_train.sum() >= X_train.shape[1] + 2:
            Xt, yt = X_train[keep_train], train_y[keep_train]
            x_mean = Xt.mean(axis=0)
            y_mean = float(yt.mean())
            Xc = Xt - x_mean
            yc = yt - y_mean
            gram = Xc.T @ Xc + ridge_lambda * np.eye(Xc.shape[1])
            beta = np.linalg.solve(gram, Xc.T @ yc)
            pred = np.full_like(y_test, np.nan, dtype=np.float64)
            if keep_test.any():
                pred[keep_test] = (X_test[keep_test] - x_mean) @ beta + y_mean
            baselines["ridge"] = {"label": "Ridge regression", "description": "Closed-form ridge on the latest transformed features.", "predictions": pred}
        else:
            baselines["ridge"] = {"label": "Ridge regression", "description": "Skipped: too few complete training rows for the feature width.", "predictions": None, "skipped": True}
    except Exception as error:
        baselines["ridge"] = {"label": "Ridge regression", "description": f"Skipped: {error}", "predictions": None, "skipped": True}
    common=np.isfinite(y_test)
    if model_predictions is not None:
        common &= np.isfinite(model_predictions)
    for item in baselines.values():
        if item.get("predictions") is not None:
            common &= np.isfinite(item["predictions"])
    if model_predictions is not None:
        baselines["model_common_cohort"]={"label":"Model on shared cohort","description":"Same finite date-symbol rows as all available baselines","predictions":np.asarray(model_predictions)}
    for key, item in baselines.items():
        if item.get("predictions") is None:
            continue
        item["metrics"] = round_metrics(regression_metrics(y_test[common], item["predictions"][common], np.asarray(dates_test)[common]))
        item["cohort_n"]=int(common.sum())
        item["predictions"] = None
    return baselines
