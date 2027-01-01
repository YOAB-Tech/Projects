"""Versioned prediction information-time and target contract."""
from dataclasses import dataclass
from numbers import Integral
import numpy as np

@dataclass(frozen=True)
class TargetSpec:
    decision_phase: str
    output: str
    horizon_sessions: int
    encoding: str

    def __post_init__(self):
        if self.decision_phase not in {"open","close"} or self.output not in {"open","high","low","close","return","excess_return"}:
            raise ValueError("Unsupported decision phase or target")
        if isinstance(self.horizon_sessions,bool) or not isinstance(self.horizon_sessions,Integral) or not 0<=self.horizon_sessions<=252:
            raise ValueError("Horizon must be a whole number of 0 to 252 sessions")
        if self.horizon_sessions==0 and (self.decision_phase=="close" or self.output=="open"):
            raise ValueError("Target is already known at the decision time")
        if self.output=="excess_return" and (self.decision_phase!="close" or self.encoding!="simple_return" or self.horizon_sessions<1):
            raise ValueError("Excess return requires close phase, positive horizon and simple encoding")
        if self.encoding not in {"simple_return","log_ratio"}:
            raise ValueError("Unsupported target encoding")

    @property
    def reference_field(self):
        return self.decision_phase

    @property
    def target_field(self):
        return "close" if self.output=="return" else self.output

    @property
    def metric_units(self):
        return "decimal_excess_return" if self.output=="excess_return" else "decimal_return" if self.output=="return" else "stored_price_basis"

    def to_dict(self):
        return dict(version=1,decision_phase=self.decision_phase,output=self.output,
                    horizon_sessions=int(self.horizon_sessions),encoding=self.encoding,
                    reference_field=self.reference_field,target_field=self.target_field,
                    units=self.metric_units)

    @classmethod
    def from_config(cls,dataset):
        explicit=dataset.get("target_spec")
        if explicit is not None:
            if not isinstance(explicit,dict) or explicit.get("version",1)!=1:
                raise ValueError("Unsupported target specification")
            try:
                spec=cls(explicit["decision_phase"],explicit["output"],explicit["horizon_sessions"],explicit["encoding"])
            except KeyError as error:
                raise ValueError(f"Missing target specification field: {error}") from error
            expected={"decision_phase":spec.decision_phase,"output":spec.output,
                      "horizon":spec.horizon_sessions,"target":"log_return" if spec.encoding=="log_ratio" else "simple_return"}
            for field,value in expected.items():
                if field in dataset and dataset[field]!=value:
                    raise ValueError(f"Conflicting legacy and explicit target field: {field}")
            return spec
        encoding={"simple_return":"simple_return","log_return":"log_ratio"}.get(dataset.get("target","simple_return"))
        return cls(dataset.get("decision_phase","close"),dataset.get("output","return"),dataset.get("horizon",1),encoding)

    def label_end_position(self,t):
        return t+int(self.horizon_sessions)

    def label(self,reference,target):
        r,q=np.asarray(reference,dtype=float),np.asarray(target,dtype=float)
        valid=np.isfinite(r)&np.isfinite(q)&(r>0)&(q>0)
        ratio=np.divide(q,r,out=np.full(np.broadcast_shapes(r.shape,q.shape),np.nan),where=valid)
        return np.log(ratio) if self.encoding=="log_ratio" else ratio-1

    def relative(self,encoded):
        value=np.asarray(encoded,dtype=float)
        with np.errstate(over="ignore",invalid="ignore"):
            move=np.expm1(value) if self.encoding=="log_ratio" else value
        return np.where(np.isfinite(move)&((move>-1) if self.output!="excess_return" else True),move,np.nan)

    def decode(self,reference,encoded):
        r=np.asarray(reference,dtype=float)
        move=self.relative(encoded)
        result=move if self.output in {"return","excess_return"} else r*(1+move)
        return np.where(np.isfinite(r)&(r>0)&np.isfinite(result),result,np.nan)


def label_panel(spec,panels,observed,origin_mask=None,benchmark_returns=None):
    """Fixed calendar offsets; absent endpoint is never replaced by next bar."""
    ref=np.asarray(panels[spec.reference_field],dtype=float)
    q=np.asarray(panels["close" if spec.output=="excess_return" else spec.target_field],dtype=float)
    result=np.full(ref.shape,np.nan,dtype=np.float32)
    h=spec.horizon_sessions
    if h>=len(ref):
        return result
    stop=len(ref)-h
    valid=np.asarray(observed,dtype=bool)
    encoded=spec.label(ref[:stop],q[h:])
    if spec.output=="excess_return":
        if benchmark_returns is None:
            raise ValueError("Excess return requires the frozen benchmark")
        import pandas as pd
        r=pd.Series(np.asarray(benchmark_returns,dtype=float))
        horizon_return=(1+r.where(r>-1)).rolling(h,min_periods=h).apply(np.prod,raw=True)-1
        encoded=encoded-horizon_return.to_numpy()[h:,None]
    origin=valid if origin_mask is None else np.asarray(origin_mask,dtype=bool)
    result[:stop]=np.where(origin[:stop]&valid[h:],encoded,np.nan).astype(np.float32)
    return result
