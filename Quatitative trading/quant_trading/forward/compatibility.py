"""Reviewed engine identities. Only this registry can authorize a transition."""
from __future__ import annotations

import ast
import hashlib
import inspect
from functools import lru_cache

from . import execution
from .store import canonical_json

STOCK = "fool/core/Stock.py"
STRATEGIES = "quant_trading/strategies.py"
OLD = "7235a89eb1bd0e76e88ffef8fc4a30ea594c0c8210cd90bb2a9c90cee6112102"
NEW = "7cb3534e3634a90d4e159ae9b7713ef1e0621223a03e4bc9e840726974e7045b"
OLD_STOCK = "d0eff1c1ad56f02a53666dc7ecb451a86c07e8c201001e5e5839de8c76f5dc50"
TRANSITION = "stock-window-return-v1"
# Also pin code omitted by v1. Adding a strategy class does not change shared logic.
EXTRA = ("fool/utils/Helper.py", "quant_trading/kline_patterns.py",
         "quant_trading/forward/market.py", "quant_trading/forward/execution.py")
REVIEWED_EXTRA = "cfeeff782a02bc68440dcc5be7c57dd0745afdd0d540d1775b1138fdb542096b"


def digest(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def _source(relative):
    return (execution.PROJECT_ROOT / relative).read_text(encoding="utf-8")


@lru_cache(maxsize=4)
def _method_digest(source, method):
    node, = (n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == method)
    return digest(source.splitlines()[node.lineno - 1:node.end_lineno])


def _dependencies():
    hashes = {key: execution._source_fingerprint(_source(key)) for key in EXTRA}
    # Pin orchestration/accounting writes without binding accounts to UI or export code.
    for filename, method in (("service", "_process_session"), ("store", "commit_session")):
        source = _source(f"quant_trading/forward/{filename}.py")
        hashes[method] = _method_digest(source, method)
    source = _source(STRATEGIES)
    lines = source.splitlines(keepends=True)
    shared = [lines[node.lineno - 1:node.end_lineno] for node in ast.parse(source).body
              if not isinstance(node, ast.ClassDef)]
    hashes[STRATEGIES] = digest(shared)
    return hashes


_BOOT = execution.engine_fingerprint()
_BOOT_EXTRA = _dependencies()
_BOOT_STRATEGIES = execution._source_fingerprint(_source(STRATEGIES))
_COMPONENTS = {key: execution._source_fingerprint(_source(key)) for key in execution.ENGINE_COMPONENT_PATHS}


def current_identity():
    if (execution.engine_fingerprint() != _BOOT or _dependencies() != _BOOT_EXTRA
            or execution._source_fingerprint(_source(STRATEGIES)) != _BOOT_STRATEGIES):
        raise execution.StrategyCompatibilityError("Source changed on disk, restart Studio or the worker.")
    return dict(version=execution.FORWARD_ENGINE_VERSION, fingerprint=_BOOT,
                components={**_COMPONENTS, **_BOOT_EXTRA}, behavior_contract=1)


def assess_compatibility(instance):
    old = instance["engine_fingerprint"]
    report = dict(classification="incompatible", old_version=instance["engine_version"],
                  new_version=execution.FORWARD_ENGINE_VERSION, old_fingerprint=old, new_fingerprint=_BOOT,
                  can_process=False, can_upgrade=False, transition_id=None, reason="Unreviewed engine change.")
    try:
        identity = current_identity()
    except (execution.StrategyCompatibilityError, SyntaxError, OSError, ValueError) as error:
        return dict(report, reason=f"{error} Please restart.")
    try:
        specs = instance["strategy_specs"]
        if not specs:
            return dict(report, reason="No pinned strategies.")
        classes = [execution.resolve_strategy_class(spec) for spec in specs]
        report["strategies"] = {spec["strategy_id"]: spec["source_fingerprint"] for spec in specs}
        saved = instance.get("engine_identity")
        if saved and saved != identity:
            return dict(report, reason="Pinned engine components changed.")
        if (instance.get("_json_errors") or report["old_version"] != identity["version"]
                or (not saved and (digest(_BOOT_EXTRA) != REVIEWED_EXTRA or _BOOT != NEW))):
            return report
        if old == _BOOT:
            return dict(report, classification="current", reason="Engine matches.", can_process=True)
        if (old, _BOOT) != (OLD, NEW) or identity["version"] != "1.0.0" or saved:
            return report
        if any("window_return" in inspect.getsource(cls) for cls in classes):
            return dict(report, reason="A pinned strategy references the added method.")
        return dict(report, classification="compatible", reason="Reviewed Stock.window_return addition.",
                    transition_id=TRANSITION, can_upgrade=instance["status"] != "archived")
    except (execution.StrategyCompatibilityError, SyntaxError, OSError, KeyError, TypeError) as error:
        return dict(report, reason=str(error), strategy_error=True)
