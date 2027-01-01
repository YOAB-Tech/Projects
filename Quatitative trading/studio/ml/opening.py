"""Opening quote snapshot contract. No implicit live quote feed."""
from dataclasses import dataclass
from types import MappingProxyType
from datetime import datetime,time,timedelta,timezone
import hashlib,json,math
import pandas as pd

CHINA=timezone(timedelta(hours=8))

@dataclass(frozen=True)
class OpeningSnapshot:
    session:str
    previous_session:str
    observed_at:str
    basis:str
    source:str
    prices:dict
    snapshot_id:str=""

    def __post_init__(self):
        session=pd.Timestamp(self.session)
        prior=pd.Timestamp(self.previous_session)
        if (session.strftime("%Y-%m-%d")!=self.session or prior.strftime("%Y-%m-%d")!=self.previous_session
            or prior>=session or session.weekday()>=5):
            raise ValueError("Invalid opening session or previous session")
        observed=datetime.fromisoformat(self.observed_at)
        if observed.tzinfo is None:
            raise ValueError("Opening timestamp requires timezone")
        local=observed.astimezone(CHINA)
        if local.date().isoformat()!=self.session or not time(9,30)<=local.time()<=time(9,35) or local>datetime.now(CHINA):
            raise ValueError("Opening timestamp must be observed at the opening session, not future")
        if self.basis not in {"forward_adjusted","tushare_causal_adjusted"} or not self.source.strip() or not self.prices:
            raise ValueError("Opening price basis, source and batch required")
        clean={}
        for key,value in self.prices.items():
            if not isinstance(key,str) or not key or (value is not None and (isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or value<=0)):
                raise ValueError("Invalid opening quote")
            clean[key]=float(value) if value is not None else None
        payload=dict(session=self.session,previous_session=self.previous_session,observed_at=local.isoformat(),
                     basis=self.basis,source=self.source,prices=clean)
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        if self.snapshot_id and self.snapshot_id!=digest:
            raise ValueError("Opening snapshot checksum mismatch")
        object.__setattr__(self,"prices",MappingProxyType(clean))
        object.__setattr__(self,"snapshot_id",digest)

    def verify_members(self,contract,basis):
        if self.basis!=basis:
            raise ValueError("Opening snapshot basis differs from trained model")
        if set(self.prices)!={entry["key"] for entry in contract["members"]}:
            raise ValueError("Opening snapshot must include the frozen peer cohort; use null for missing quotes")
