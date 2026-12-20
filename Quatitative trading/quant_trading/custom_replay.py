"""User-editable settings for test.py top-N custom replays.

Edit this file to choose which saved settings are replayed and which engine
settings / products they are tested on. This does not modify the original run
or config.py.
"""

from __future__ import annotations

from . import config
import fool.utils.Helper as helper


# None or "latest" = latest completed run in backtest_results/run_index.json.
# You can also put a run id such as "20261217_215359_989700" or a folder path.
SOURCE_RUN_ID = None

# Number of top rows to load. Duplicate identical configurations are skipped.
TOP_N = 10
UNIQUE_CONFIGURATIONS = True

# ---------------------------------------------------------------------------
# Custom product set
# ---------------------------------------------------------------------------
# PRODUCT_KEYS=None means use all 78 configured stocks.
# Example subset:
# PRODUCT_KEYS = ["gyfl", "lxjm", "zghx", "sddq", "cjdl", "zsyh"]
# PRODUCT_KEYS = [
#     "gyfl",  # 工业富联
#     "zgly",  # 中国铝业
#     "lxjm",  # 立讯精密
#     "hgkj",  # 华工科技
#     "sydl",  # 世运电路
#     "jjwc",  # 捷佳伟创
#     "wehc",  # 沃尔核材
#     "zjky",  # 紫金矿业
#     "gsyh",  # 工商银行
#     "jhgf",  # 巨化股份
#     "dzsk",  # 大族数控
#     "zgrs",  # 中国人寿
# ]
PRODUCT_KEYS = None

# Optional completely custom mapping. None = use config.STOCK_DICTIONARY.
# Example: CUSTOM_PRODUCTS = {"moutai": "600519.SS", "catl": "300750.SZ"}
# Every key still needs a matching table in stocks.db.
CUSTOM_PRODUCTS = None

INDEX_KEYS = None
CUSTOM_INDEXES = None

# ---------------------------------------------------------------------------
# Custom engine setup
# ---------------------------------------------------------------------------
# Any keys entered here override config.ENGINE_SETTINGS for the replay only.
# Example:
# ENGINE_OVERRIDES = {
#     "cash": 200_000,
#     "commission": 0.0003,
#     "stamp": 0.0005,
#     "slippage": 0.001,
#     "mode": "t+1",
#     "timespan": "2y",
#     "start_date": None,
#     "end_date": None,
#     "refresh": False,
# }
startdate, enddate = helper.generateseasondate([3], [2026])
ENGINE_OVERRIDES = {"refresh": False, "timespan":None,'start_date':startdate,'end_date':enddate}

BENCHMARK_INDEX_WEIGHTS = dict(config.BENCHMARK_INDEX_WEIGHTS)

# None uses config.calculate_score. You may instead define a callable here:
# SCORE_FUNCTION = lambda metrics: metrics["sharpe"]
SCORE_FUNCTION = None
SCORE_DESCRIPTION = None

# ---------------------------------------------------------------------------
# Output behavior
# ---------------------------------------------------------------------------
SAVE_RESULTS = False
MAKE_PLOT = True
SHOW_PLOT = True

# Saved under backtest_results/<REPLAYS_SUBDIR>/runs/<timestamp>/.
REPLAYS_SUBDIR = "custom_replays"

