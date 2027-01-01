"""Read editable TPE inputs from Studio requests, without retrying the job."""

from quant_trading import config, optimizers, universe
from studio import catalog, jobs


_FIELDS = (
    "products", "strategies", "stock_tags", "strategy_scopes", "data_provider",
    "engine", "score_preset", "random_seed", "random_configurations", "top_subsets",
    "stage1_defaults", "stage1_activated", "saved_equities", "tpe_space", "tpe_trials",
)


def _request(job_id):
    request = jobs.get_request(job_id)
    options = request.get("options")
    if (request.get("kind") != "search" or not isinstance(options, dict)
            or options.get("stage2_optimizer") != "tpe"):
        raise KeyError("No saved TPE search for this job")
    return options


def summaries():
    # The job dock only shows the latest 30 jobs. Older searches remain reusable.
    items = []
    for job in jobs.job_records():
        job_id = job.get("job_id")
        if job.get("kind") != "search" or not isinstance(job_id, str):
            continue
        try:
            options = _request(job_id)
        except KeyError:
            continue
        items.append({
            "job_id": job_id, "created_at": job.get("created_at"), "status": job.get("status"),
            "trials": options.get("tpe_trials"),
            "stocks": len(options["products"]) if isinstance(options.get("products"), list) else None,
            "strategies": len(options["strategies"]) if isinstance(options.get("strategies"), list) else None,
        })
    return sorted(items, key=lambda item: item["job_id"], reverse=True)


def _saved_ranges(run_id):
    if run_id:
        try:
            _, directory = catalog.resolve_run("search", run_id)
        except (KeyError, FileNotFoundError):
            return None
        snapshot = catalog._read_json_cached(directory / "run_config.json")
        if isinstance(snapshot, dict):
            return snapshot.get("search_ranges")
    return None


def _restore_bounds(options, ranges):
    """The form stores only changed limits. Fill in the others from the saved grids."""
    if not isinstance(ranges, dict):
        return ["Original grids unavailable. Unedited parameters use current defaults."]
    warnings = []
    selected = set(options["strategies"]) | {cls.__name__ for cls in config.EXIT_STRATEGIES}
    for cls in config.ALL_STRATEGIES:
        name = cls.__name__
        if name not in selected:
            continue
        grid = ranges.get(name, {})
        if not isinstance(grid, dict):
            raise ValueError(f"Invalid saved grid for {name}")
        if grid != config.SEARCH_RANGES.get(cls, {}):
            warnings.append(f"{name} has a different grid. Review its parameters.")
        if options["tpe_space"] != "ranges":
            continue
        for group, params in grid.items():
            if not isinstance(params, dict):
                raise ValueError(f"Invalid saved parameters for {name}")
            for param, values in params.items():
                if isinstance(values, list) and values and all(type(v) in (int, float) for v in values):
                    key = f"{name}.{group}.{param}"
                    options["tpe_bounds"].setdefault(key, [min(values), max(values)])
    return warnings


def load(job_id):
    job = jobs.get_job(job_id)
    saved = _request(job_id)
    missing = [key for key in _FIELDS if saved.get(key) is None]
    if missing:
        raise ValueError("Incomplete search settings. Missing " + ", ".join(missing))
    options = {key: saved[key] for key in _FIELDS}
    for key in ("products", "strategies"):
        if (not isinstance(options[key], list) or not options[key]
                or not all(isinstance(value, str) for value in options[key])):
            raise ValueError(f"Missing saved {key}")
    for key in ("engine", "stock_tags", "strategy_scopes"):
        if not isinstance(options[key], dict):
            raise ValueError(f"Invalid saved {key}")
    options["stock_tags"] = {k: universe.tag_list(v) for k, v in options["stock_tags"].items()}
    options["strategy_scopes"] = {
        k: None if v is None else universe.tag_list(v) for k, v in options["strategy_scopes"].items()
    }
    options["stage2_optimizer"] = "tpe"
    if options["tpe_space"] == "ranges":
        if not isinstance(saved.get("tpe_bounds", {}), dict):
            raise ValueError("Invalid saved TPE bounds")
        options["tpe_bounds"] = dict(saved.get("tpe_bounds", {}))
    warnings = _restore_bounds(options, _saved_ranges(job.get("run_id")))
    options.update(optimizers.options(config, options))
    return {"options": options, "warnings": warnings}
