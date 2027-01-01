"""Validated, persistent personalization settings for the local studio."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path

from quant_trading import config
from studio.persistence import serialized_update


PREFERENCES_PATH = Path(config.RESULTS_ROOT) / "studio_preferences.json"
DEFAULTS = {
    "theme": "graphite-ember",
    "background": "#101114",
    "surface": "#191b20",
    "selection_color": "#22252c",
    "text_color": "#e4e6eb",
    "border_color": "#292d35",
    "grid_color": "#242830",
    "accent_glow": False,
    "jobs_position": "bottom",
    "jobs_wrap": True,
    "jobs_font_size": 12,
    "crosshair_color": "#8b909b",
    "candle_up": "#35b98a",
    "candle_down": "#e06370",
    "wick_up": "#35b98a",
    "wick_down": "#e06370",
    "entry_color": "#8aa7d0",
    "exit_color": "#e8a35d",
    "entry_shape": "arrowUp",
    "exit_shape": "arrowDown",
    "marker_labels": True,
    "strategy_colors": True,
    "indicators": True,
    "area_fill": True,
    "radius": 3,
    "row_height": 34,
    "nav_width": 212,
    "interface_font": "system",
    "data_font": "cascadia",
    "workspace_backdrop": "solid",
    "text_scale": 1.0,
    "style_version": 5,
    "density": "balanced",
    "gain_loss_colors": "international",
    "start_workspace": "home",
    "chart_grid": True,
    "reduce_motion": False,
    "show_hints": True,
    "chart_font_size": 11,
    "table_font_size": 12,
    "number_size": 22,
    "accent_color": "#e8a35d",
    "profit_color": "#35b98a",
    "loss_color": "#e06370",
    "chart_background": "#101114",
    "chart_line_width": 2.0,
    "panel_spacing": 12,
    "sidebar_width": 356,
    "date_format": "iso",
    "number_format": "full",
    "timezone": "local",
    "show_volume": True,
    "show_trade_markers": True,
    "default_timeframe": "6m",
    "chart_precision": 2,
}
ALLOWED = {
    "interface_font": {
        "system", "segoe", "bahnschrift", "arial", "verdana", "calibri", "corbel",
        "tahoma", "trebuchet", "century-gothic", "georgia", "cambria", "palatino",
        "noto-sans-sc", "yahei", "dengxian", "simsun",
    },
    "data_font": {
        "cascadia", "cascadia-code", "consolas", "courier", "lucida-console",
        "lucida-typewriter", "ms-gothic", "system", "calibri", "noto-sans-sc",
    },
    "workspace_backdrop": {"solid", "profit_loss"},
    "entry_shape": {"arrowUp", "circle", "square"},
    "exit_shape": {"arrowDown", "circle", "square"},
    "theme": {"graphite-ember", "deep-navy", "carbon-teal"},
    "jobs_position": {"bottom", "left", "right", "floating"},
    "density": {"comfortable", "compact", "balanced"},
    "gain_loss_colors": {"international", "china"},
    "start_workspace": {"home", "market", "backtests", "research", "compare", "strategies", "datasets", "forward"},
    "date_format": {"iso", "locale", "us"},
    "number_format": {"full", "compact"},
    "timezone": {"local", "UTC", "Asia/Shanghai"},
    "default_timeframe": {"1m", "3m", "6m", "1y", "2y", "all"},
}


def _atomic_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(
        f"{path.name}.{os.getpid()}.{datetime.now().timestamp():.6f}.tmp"
    )
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(path)


def validate(values: dict, base=None):
    current = dict(DEFAULTS if base is None else base)
    if not isinstance(values, dict):
        raise ValueError("Preferences must be a JSON object")
    unknown = sorted(set(values) - set(DEFAULTS))
    if unknown:
        raise ValueError(f"Unknown preference keys: {unknown}")
    for key, value in values.items():
        if key in ALLOWED:
            value = str(value)
            if value not in ALLOWED[key]:
                raise ValueError(
                    f"{key} must be one of {sorted(ALLOWED[key])}"
                )
            current[key] = value
        elif key == "text_scale":
            try:
                value = float(value)
            except (TypeError, ValueError) as error:
                raise ValueError("text_scale must be a number") from error
            if value not in {1.0, 1.24, 1.36, 1.4}:
                raise ValueError("text_scale must be 1.0, 1.24, 1.36 or 1.4")
            current[key] = value
        elif isinstance(DEFAULTS[key], str) and DEFAULTS[key].startswith("#"):
            color = str(value).strip().upper()
            if len(color) != 7 or not color.startswith("#") or any(
                char not in "0123456789ABCDEF" for char in color[1:]
            ):
                raise ValueError(f"{key} must be a #RRGGBB colour")
            current[key] = color.lower()
        elif key in {"chart_font_size", "table_font_size", "jobs_font_size"}:
            try:
                number = int(value)
            except (TypeError, ValueError) as error:
                raise ValueError(f"{key} must be an integer") from error
            if not 9 <= number <= 20:
                raise ValueError(f"{key} must be between 9 and 20")
            current[key] = number
        elif key in {"number_size", "panel_spacing", "sidebar_width", "nav_width", "radius", "row_height"}:
            try:
                number = int(value)
            except (TypeError, ValueError) as error:
                raise ValueError(f"{key} must be an integer") from error
            limits = {
                "radius": (0, 12),
                "row_height": (24, 56),
                "nav_width": (175, 300),
                "number_size": (13, 28),
                "panel_spacing": (6, 24),
                "sidebar_width": (220, 380),
            }[key]
            if not limits[0] <= number <= limits[1]:
                raise ValueError(
                    f"{key} must be between {limits[0]} and {limits[1]}"
                )
            current[key] = number
        elif key == "chart_precision":
            try:
                number = int(value)
            except (TypeError, ValueError) as error:
                raise ValueError("chart_precision must be an integer") from error
            if not 0 <= number <= 6:
                raise ValueError("chart_precision must be between 0 and 6")
            current[key] = number
        elif key == "style_version":
            try:
                number = int(value)
            except (TypeError, ValueError) as error:
                raise ValueError("style_version must be an integer") from error
            if number < 1:
                raise ValueError("style_version must be >= 1")
            current[key] = number
        elif key == "chart_line_width":
            try:
                number = float(value)
            except (TypeError, ValueError) as error:
                raise ValueError("chart_line_width must be numeric") from error
            if not 1.0 <= number <= 5.0:
                raise ValueError("chart_line_width must be between 1 and 5")
            current[key] = number
        else:
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false")
            current[key] = value
    return current


def load():
    try:
        stored = json.loads(PREFERENCES_PATH.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            if stored.get("theme", DEFAULTS["theme"]) not in ALLOWED["theme"] or int(stored.get("style_version") or 0) < 5:
                # Palette-only migration: preserve workspace, formatting, layouts and job settings.
                migrated = {**DEFAULTS, **stored}
                for key, value in DEFAULTS.items():
                    if key in {"theme", "accent_glow", "style_version"} or (
                        isinstance(value, str) and value.startswith("#")
                    ):
                        migrated[key] = value
                validated = validate(migrated, base=DEFAULTS)
                try:
                    _atomic_json(PREFERENCES_PATH, validated)
                except OSError:
                    pass
                return validated
            return validate(stored, base=DEFAULTS)
    except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError):
        pass
    return dict(DEFAULTS)


@serialized_update
def save(values: dict):
    updated = validate(values, base=load())
    _atomic_json(PREFERENCES_PATH, updated)
    return updated


def defaults():
    return dict(DEFAULTS)
