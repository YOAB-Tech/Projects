"""Stage 2 proposal policies. Only the caller can run or rank a backtest."""

from copy import deepcopy
from math import isfinite, prod
from random import Random
import warnings


METHODS = ("exhaustive", "coordinate", "tpe")


def _integer_axis(name, values):
    return name in ("pivot_width", "effective_span") or all(type(v) is int for v in values)


def _validate_bounds(settings, bounds):
    if not isinstance(bounds, dict):
        raise ValueError("TPE bounds must be a parameter map")
    allowed = {
        f"{cls.__name__}.{group}.{name}": (name, values)
        for cls in settings.ALL_STRATEGIES
        for group in ("sizerparameter", "functionparameter")
        for name, values in settings.SEARCH_RANGES.get(cls, {}).get(group, {}).items()
        if values and all(type(v) in (int, float) for v in values)
    }
    clean = {}
    for key, pair in bounds.items():
        if key not in allowed:
            raise ValueError(f"Unknown TPE parameter: {key}")
        if (not isinstance(pair, list) or len(pair) != 2
                or not all(type(v) in (int, float) and isfinite(v) for v in pair)
                or pair[0] > pair[1]):
            raise ValueError(f"{key} requires finite minimum and maximum in ascending order")
        name, values = allowed[key]
        if _integer_axis(name, values):
            if any(int(v) != v for v in pair):
                raise ValueError(f"{key} needs whole-number bounds")
            if name in ("pivot_width", "effective_span") and pair[0] < 1:
                raise ValueError(f"{key} must be at least 1")
            clean[key] = list(map(int, pair))
        else:
            clean[key] = list(map(float, pair))
    return clean


def options(settings, overrides=None):
    """Validate the same options for CLI, Studio jobs and restored searches."""
    overrides = overrides or {}
    method = overrides.get("stage2_optimizer", getattr(settings, "STAGE2_OPTIMIZER", "exhaustive"))
    if method not in METHODS:
        raise ValueError("Stage 2 optimizer must be exhaustive, coordinate or tpe")
    space = overrides.get("tpe_space", getattr(settings, "TPE_SPACE", "ranges"))
    if space not in ("ranges", "choices"):
        raise ValueError("TPE space must be ranges or choices")
    result = {"stage2_optimizer": method, "tpe_space": space}
    if method == "tpe" and space == "ranges":
        bounds = overrides.get("tpe_bounds", getattr(settings, "TPE_BOUNDS", {}))
        result["tpe_bounds"] = _validate_bounds(settings, bounds)
    for key, default, limit in (("coordinate_passes", 3, 50), ("tpe_trials", 100, 10000)):
        value = overrides.get(key, getattr(settings, key.upper(), default))
        if isinstance(value, str) and value.isdecimal():
            value = int(value)
        if type(value) is not int or not 1 <= value <= limit:
            raise ValueError(f"{key} must be an integer from 1 to {limit}")
        result[key] = value
    return result


def coordinate(defaults, grid, passes, evaluate, better):
    """Block coordinate descent on negative score. Commit only after a full block."""
    current = defaults
    best = evaluate(current, 0, "baseline", "Class defaults")
    if not better(best, None):
        best = None
    yield 0, "Baseline", best
    for sweep in range(1, passes + 1):
        previous = best
        for strategy in defaults:
            winner = current
            for label, params in grid(strategy):
                candidate = {**current, strategy: params}
                record = evaluate(candidate, sweep, strategy.__name__, label)
                if better(record, best):
                    best, winner = record, candidate
            current = winner
            yield sweep, strategy.__name__, best
        if best is previous:
            break


def axes(classes, settings):
    """One distribution per strategy/group/parameter, even for shared names."""
    from optuna.distributions import CategoricalDistribution, FloatDistribution, IntDistribution

    ranges = getattr(settings, "TPE_SPACE", "ranges") == "ranges"
    bounds = getattr(settings, "TPE_BOUNDS", {}) if ranges else {}
    space = {}
    for cls in classes:
        spec = settings.SEARCH_RANGES.get(cls, {})
        for group in ("sizerparameter", "functionparameter"):
            for name, values in spec.get(group, {}).items():
                if not values:
                    continue
                limits = bounds.get(f"{cls.__name__}.{group}.{name}", values)
                choices = tuple(dict.fromkeys(limits))
                if not ranges or len(choices) == 1 or not all(type(v) in (int, float) for v in choices):
                    distribution = CategoricalDistribution(choices)
                elif _integer_axis(name, values):
                    if any(int(v) != v for v in choices):
                        raise ValueError(f"{cls.__name__}.{name} needs whole-number bounds")
                    distribution = IntDistribution(int(min(choices)), int(max(choices)))
                else:
                    distribution = FloatDistribution(min(choices), max(choices))
                space[cls, group, name] = distribution
    return space


def _choices(distribution):
    from optuna.distributions import CategoricalDistribution, IntDistribution

    if isinstance(distribution, CategoricalDistribution):
        return distribution.choices
    if isinstance(distribution, IntDistribution):
        return range(distribution.low, distribution.high + 1)
    return None


def tpe_budget(space, trials):
    choices = [_choices(dist) for dist in space.values()]
    if any(values is None for values in choices):
        return trials
    return min(trials, prod(map(len, choices)))


def _finite_points(distributions):
    """Lazy fallback near exhaustion. Never build the joint grid in memory."""
    choices = [_choices(dist) for dist in distributions]
    if any(values is None for values in choices):
        return
    for index in range(prod(map(len, choices))):
        point = []
        for values in choices:
            index, digit = divmod(index, len(values))
            point.append(values[digit])
        yield tuple(point)


def tpe(defaults, space, trials, seed, evaluate, better):
    """Fit a joint density model per subset. Replay ask/tell in order on resume."""
    import optuna

    budget = tpe_budget(space, trials)
    warmup = min(10, max(2, budget // 4))
    distributions = {
        f"{cls.__name__}.{group}.{name}": dist
        for (cls, group, name), dist in space.items()
    }
    # Optuna 4.x marks the multivariate API experimental. Pin its version for resume.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", optuna.exceptions.ExperimentalWarning)
        sampler = optuna.samplers.TPESampler(
            multivariate=True, seed=Random(seed).getrandbits(32),
            n_startup_trials=warmup, n_ei_candidates=48,
        )
    study = optuna.create_study(direction="maximize", sampler=sampler)
    fallback = _finite_points(distributions.values())
    seen, best, valid = set(), None, 0
    for number in range(1, budget + 1):
        policy = "Warm-up" if valid < warmup else "TPE"
        for _ in range(4):
            trial = study.ask(distributions)
            params = trial.params
            point = tuple(params[key] for key in distributions)
            if point not in seen:
                break
            study.tell(trial, state=optuna.trial.TrialState.FAIL)
        else:
            point = next((p for p in fallback if p not in seen), None)
            if point is None:
                raise RuntimeError("TPE could not sample another distinct configuration")
            study.enqueue_trial(dict(zip(distributions, point)))
            trial = study.ask(distributions)
            policy = "Untried"
        seen.add(point)
        candidate = deepcopy(defaults)
        for (cls, group, name), value in zip(space, point):
            candidate[cls][group][name] = value
        record = evaluate(candidate, number, "joint", f"{policy} {number}/{budget}")
        if not isfinite(record["score"]) or record.get("error"):
            study.tell(trial, state=optuna.trial.TrialState.FAIL)
            continue
        study.tell(trial, float(record["score"]))
        valid += 1
        if better(record, best):
            best = record
    yield 1, "Bayesian TPE", best
