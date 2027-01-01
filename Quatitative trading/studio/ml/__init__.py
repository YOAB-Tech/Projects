"""Machine Learning workbench for Quant Studio.

The package is intentionally independent from the backtesting engine: it reads
the existing market cache without modifying it and keeps its own auxiliary,
dataset, model and prediction stores.
"""

from __future__ import annotations

__all__ = ["CODE_VERSION", "SCHEMA_VERSION", "FEATURE_VERSION"]

CODE_VERSION = "ml-1.0.0"
SCHEMA_VERSION = 1
FEATURE_VERSION = 8
