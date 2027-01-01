"""Read-only research prediction facade. No live trading, training or history writes."""
from copy import deepcopy
from types import MappingProxyType
import hashlib,json,re
from . import inference,registry
from .data import canonical_code
from .targets import TargetSpec
from .opening import OpeningSnapshot

class ScoreError(ValueError):
    def __init__(self,code,message):
        self.code=code
        super().__init__(message)

def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()

def _matches_target(spec, fields):
    contract = spec.to_dict()
    return all(k in contract and contract[k] == v for k,v in fields.items())

def score(model_id,*,origin_date,decision_phase,symbols=None,opening_snapshot=None,
          expected_target=None,allow_simulated=False,diagnostic=False):
    """Return a full-clock frozen-cohort score, optionally filtered after inference.

    The current vendor archives are not authenticated point-in-time snapshots.
    Callers must explicitly opt into simulated research; manual opening feeds
    require diagnostics and never produce eligible strategy scores.
    """
    if type(allow_simulated) is not bool or type(diagnostic) is not bool:
        raise ScoreError("invalid_request","Research and diagnostic flags must be booleans")
    if not isinstance(model_id,str) or not isinstance(origin_date,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",origin_date):
        raise ScoreError("invalid_request","Provide a model ID and YYYY-MM-DD origin date")
    try:
        model=registry.get_model(model_id)
        if model["model_id"] != model_id:
            raise ValueError("Model identity mismatch")
        spec=TargetSpec.from_config({"target_spec":model["target_spec"]})
    except (KeyError,ValueError,registry.RegistryError) as error:
        raise ScoreError("incompatible_model",str(error)) from error
    if spec.decision_phase!=decision_phase:
        raise ScoreError("incompatible_model","Decision phase is fixed by the trained model")
    if expected_target is not None:
        try:
            expected = TargetSpec.from_config({"target_spec":expected_target})
        except (TypeError, ValueError) as error:
            raise ScoreError("invalid_request",str(error)) from error
        if expected != spec or not _matches_target(spec, expected_target):
            raise ScoreError("incompatible_model","Expected target differs from the trained model")
    if not allow_simulated and not diagnostic:
        raise ScoreError("unavailable_data","This source has no independently verified historical-vintage or live opening feed. Explicit simulated research or diagnostics required.")
    available={canonical_code(item["code"]) for item in model["dataset"]["symbols"]}
    requested=None
    if symbols is not None:
        if not isinstance(symbols,list) or not 1<=len(symbols)<=500 or any(not isinstance(s,str) for s in symbols):
            raise ScoreError("invalid_request","Provide 1 to 500 stock codes")
        requested=list(dict.fromkeys(canonical_code(s) for s in symbols))
        unknown=set(requested)-available
        if unknown:
            raise ScoreError("unknown_symbol","Not in frozen model universe: "+", ".join(sorted(unknown)))
    if opening_snapshot is not None and not isinstance(opening_snapshot,OpeningSnapshot):
        raise ScoreError("invalid_request","OpeningSnapshot required")
    try:
        options={"diagnostic":diagnostic}
        if opening_snapshot is not None:
            options["opening_snapshot"]=opening_snapshot
        record=inference.predict(model,registry.model_dir(model_id),origin_date,"model",**options)
    except inference.InferenceError as error:
        raise ScoreError(error.code,str(error)) from error
    except (ValueError,OSError) as error:
        raise ScoreError("unavailable_data",str(error)) from error
    if not record.get("eligible_for_research") and not diagnostic:
        raise ScoreError("not_ready","Prediction is not eligible for research")
    record=deepcopy(record)
    if requested is not None:
        keyed={canonical_code(r["code"]):r for r in record["rows"]}
        record["rows"]=[keyed[code] for code in requested if code in keyed]
        record["unavailable"]=[{"code":code,"reason":"No complete tradable feature window"} for code in requested if code not in keyed]
    record["count"]=len(record["rows"])
    record.update(origin_date=origin_date,decision_phase=decision_phase,horizon_sessions=spec.horizon_sessions,
                  target_spec=spec.to_dict(),contract_sha256=_hash(spec.to_dict()),
                  artifact_sha256=_hash(model.get("checksums_sha256")),strict_eligible=False,
                  verification_status="diagnostic" if not record.get("eligible_for_research") else "simulated_historical_source",
                  price_basis=model.get("dataset",{}).get("price_basis"))
    return record

class PredictionSnapshotReader:
    """Immutable in-memory lookup of precomputed research batches, no per-bar I/O."""
    def __init__(self,records,*,allow_simulated=False):
        if type(allow_simulated) is not bool:
            raise ValueError("allow_simulated must be a boolean")
        self._rows={}
        for record in records:
            # This release cannot authenticate a live/historical vendor vintage.
            # No caller-supplied strict flag can promote a simulated batch;
            # accept only the known simulated contract on explicit opt-in.
            if (not allow_simulated or record.get("eligible_for_research") is not True
                    or record.get("strict_eligible") is not False
                    or record.get("verification_status") != "simulated_historical_source"):
                continue
            spec = TargetSpec.from_config({"target_spec":record["target_spec"]})
            if (not _matches_target(spec, record["target_spec"]) or spec.decision_phase != record["decision_phase"]
                    or _hash(spec.to_dict()) != record["contract_sha256"]):
                raise ValueError("Score snapshot target mismatch")
            for row in record.get("rows",[]):
                key=(record["model_id"],record["origin_date"],record["decision_phase"],record["contract_sha256"],canonical_code(row["code"]))
                if key in self._rows:
                    raise ValueError("Duplicate score snapshot key")
                self._rows[key]=MappingProxyType(deepcopy(row))
    def get(self,model_id,origin_date,decision_phase,symbol,expected_target):
        spec=TargetSpec.from_config({"target_spec":expected_target})
        if not isinstance(expected_target,dict) or not _matches_target(spec, expected_target):
            return None
        return self._rows.get((model_id,origin_date,decision_phase,_hash(spec.to_dict()),canonical_code(symbol)))
    def get_many(self,model_id,origin_date,decision_phase,symbols,expected_target):
        return {symbol:self.get(model_id,origin_date,decision_phase,symbol,expected_target) for symbol in symbols}
