"""Validated, persistent personalization settings for the local studio."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path

from quant_trading import config


PREFERENCES_PATH = Path(config.RESULTS_ROOT) / "studio_preferences.json"
DEFAULTS = {
    "theme": "oled",
    "background": "#000000",
    "surface": "#121212",
    "selection_color": "#0a0e27",
    "text_color": "#e5e7eb",
    "border_color": "#1f2937",
    "grid_color": "#1f2937",
    "accent_glow": True,
    "jobs_position": "bottom",
    "jobs_wrap": True,
    "jobs_font_size": 13,
    "crosshair_color": "#8d9eb8",
    "candle_up": "#26c281",
    "candle_down": "#f05d68",
    "wick_up": "#26c281",
    "wick_down": "#f05d68",
    "entry_color": "#38bdf8",
    "exit_color": "#e6ac54",
    "entry_shape": "arrowUp",
    "exit_shape": "arrowDown",
    "marker_labels": True,
    "strategy_colors": True,
    "indicators": True,
    "area_fill": True,
    "radius": 4,
    "row_height": 36,
    "nav_width": 200,
    "interface_font": "system",
    "data_font": "cascadia",
    "workspace_backdrop": "solid",
    "text_scale": 1.0,
    "style_version": 3,
    "density": "balanced",
    "gain_loss_colors": "international",
    "start_workspace": "home",
    "chart_grid": True,
    "reduce_motion": False,
    "show_hints": True,
    "chart_font_size": 12,
    "table_font_size": 13,
    "number_size": 18,
    "accent_color": "#39ff14",
    "profit_color": "#39ff14",
    "loss_color": "#ff687c",
    "chart_background": "#000000",
    "chart_line_width": 2.0,
    "panel_spacing": 12,
    "sidebar_width": 278,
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
    "theme": {"oled", "navy", "obsidian", "modern", "ember", "midnight", "graphite"},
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
            if int(stored.get("style_version") or 0) < 1:
                migrated = {**DEFAULTS, **stored}
                migrated["theme"] = "modern"
                migrated["text_scale"] = 1.36
                migrated["style_version"] = 1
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


def save(values: dict):
    updated = validate(values, base=load())
    _atomic_json(PREFERENCES_PATH, updated)
    return updated


def defaults():
    return dict(DEFAULTS)
