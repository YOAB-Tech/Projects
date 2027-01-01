"""Read-only price quality warnings. No price correction or auto-quarantine."""
import numpy as np
import pandas as pd

def warning_threshold(code):
    code=str(code).upper()
    if code.endswith(".BJ"):
        return .30
    if code.startswith(("300","301","688","689")):
        return .20
    return .10

def audit_close(code, adjusted, raw=None, factors=None, tolerance=.01):
    """Compare adjacent observed returns against raw cumulative-factor returns.
    
    Threshold is a screening heuristic, not a claim about actual daily limits
    (ST status, first listing days, relistings and session gaps can differ).
    """
    adjusted=pd.to_numeric(adjusted,errors="coerce").sort_index()
    if adjusted.index.has_duplicates:
        raise ValueError("Duplicate adjusted dates")
    threshold=warning_threshold(code)
    result=[]
    valid=adjusted.where(np.isfinite(adjusted)&(adjusted>0))
    ret=valid.pct_change(fill_method=None)
    raw_ret=pd.Series(np.nan,index=adjusted.index)
    expected=raw_ret.copy()
    if raw is not None and factors is not None:
        raw=pd.to_numeric(raw.reindex(adjusted.index),errors="coerce")
        factors=pd.to_numeric(factors.reindex(adjusted.index),errors="coerce")
        raw=raw.where(np.isfinite(raw)&(raw>0))
        factors=factors.where(np.isfinite(factors)&(factors>0))
        raw_ret=raw.pct_change(fill_method=None)
        expected=(raw*factors).pct_change(fill_method=None)
    for day in adjusted.index:
        observed=ret.loc[day]; comparator=expected.loc[day]
        if pd.isna(valid.loc[day]):
            reason="invalid_price"
        elif np.isfinite(observed) and np.isfinite(comparator) and abs(observed-comparator)>tolerance:
            reason="provider_adjustment_mismatch"
        elif np.isfinite(observed) and abs(observed)>threshold+.005:
            reason="large_observed_move"
        else:
            continue
        result.append({"code":code,"date":str(day.date()),"reason":reason,
            "observed_return":float(observed) if np.isfinite(observed) else None,
            "raw_return":float(raw_ret.loc[day]) if np.isfinite(raw_ret.loc[day]) else None,
            "factor_adjusted_return":float(comparator) if np.isfinite(comparator) else None,
            "threshold":threshold,"policy":"warning_only"})
    return result
