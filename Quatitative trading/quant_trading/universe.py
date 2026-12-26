"""Per-run product eligibility, independent of the signal and sizing rules."""

def tag_list(value):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set, frozenset)):
        raise ValueError("Use a list of tags")
    if any(not isinstance(tag, str) or not 0 < len(tag.strip()) <= 64 for tag in value):
        raise ValueError("Tags must contain 1–64 characters")
    return list(dict.fromkeys(tag.strip() for tag in value))


def eligibility(settings, stock_tags=None, strategy_scopes=None, *, product_keys=()):
    tags = dict(getattr(settings, "STOCK_TAGS", {}))
    scopes = dict(getattr(settings, "STRATEGY_SCOPES", {}))
    for overrides, target in ((stock_tags, tags), (strategy_scopes, scopes)):
        if overrides is not None:
            if not isinstance(overrides, dict):
                raise ValueError("Tags and scopes must be keyed by product or strategy")
            target.update(overrides)
    products = set(settings.STOCK_DICTIONARY).union(product_keys)
    classes = {cls.__name__: cls for cls in settings.ALL_STRATEGIES}
    for values, allowed in ((tags, products), (scopes, classes)):
        if unknown := set(values) - set(allowed):
            raise ValueError(f"Unknown tag or scope keys: {sorted(unknown)}")
    resolved = {}
    for name, cls in classes.items():
        scope = scopes.get(name, getattr(cls, "scope", None))
        resolved[name] = None if scope is None else tag_list(scope)
    return {key: tag_list(tags.get(key, [])) for key in products}, resolved


def snapshot(settings):
    return {
        "stock_tags": {
            key: tag_list(getattr(settings, "STOCK_TAGS", {}).get(key, []))
            for key in settings.STOCK_DICTIONARY
        },
        "strategy_scopes": {
            cls.__name__: strategy_scope(settings, cls)
            for cls in settings.ALL_STRATEGIES
        },
        "data_provider": getattr(settings, "DATA_PROVIDER", "yfinance"),
        "score_preset": getattr(settings, "SCORE_PRESET", "config"),
        "downloads": getattr(settings, "DOWNLOADS", []),
        "market_data_warnings": getattr(settings, "MARKET_DATA_WARNINGS", []),
    }


def strategy_scope(settings, cls):
    scope = getattr(settings, "STRATEGY_SCOPES", {}).get(cls.__name__, getattr(cls, "scope", None))
    return None if scope is None else tag_list(scope)
