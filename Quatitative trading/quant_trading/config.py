"""User-editable configuration for backtests and the strategy search."""


from __future__ import annotations

from pathlib import Path

from .strategies import (
    CrossStarStrategy,
    DownGapBreakoutStrategy,
    LoserToWinnerRebalanceStrategy,
    MACDStrategy,
    MonthlyDipBuyStrategy,
    MovingAverageCrossoverStrategy,
    OpeningGapStrategy,
    OutsideBarReversalStrategy,
    StopLossStrategy,
    SwingLevelBreakoutStrategy,
    TakeProfitStrategy,
    TwoBarContinuationStrategy,
    VolumeSurgeMomentumStrategy,
    BullishSellingStrategy,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "data" / "stocks.db"
FORWARD_DATABASE_PATH = PROJECT_ROOT / "data" / "forward_trading.db"

# ---------------------------------------------------------------------------
# Engine setup used by instance.py, execute.py and main.py
# ---------------------------------------------------------------------------
BACKTEST_TIMESPAN = "2y"
BACKTEST_START_DATE = None
BACKTEST_END_DATE = None

ENGINE_SETTINGS = {
    "timespan": BACKTEST_TIMESPAN,
    "start_date": BACKTEST_START_DATE,
    "end_date": BACKTEST_END_DATE,
    "cash": 100_000,
    "commission": 0.0002,
    "stamp": 0.0,
    "slippage": 0.0,
    "mode": "t+1",
    "dividend_tax": "gross",
    "signal_basis": "provider",
    "refresh": True,
}

# The ordinary single backtest (instance.py) runs these entry/managed
# strategies together with every exit strategy unless you edit this tuple.
BASIC_BACKTEST_STRATEGIES = (
    MACDStrategy,
    VolumeSurgeMomentumStrategy,
    MonthlyDipBuyStrategy,
)

# ---------------------------------------------------------------------------
# Product universe (the human-readable record is products.md)
# Existing watchlist + 66 fundamentals-filtered additions (29 initial + 37
# second-wave industry leaders from cars, oil, solar, metals, magnets,
# cameras, networks, cloud and banks).
# ---------------------------------------------------------------------------
# Historical data source. Tushare uses TUSHARE_TOKEN from the environment.
DATA_PROVIDER = "yfinance"  # or "tushare"
STOCK_TAGS = {}  # e.g. {"工业富联": ["technology", "large-cap"]}
# One matching tag permits a trade. None = all, [] = no stocks.
STRATEGY_SCOPES = {}  # e.g. {"MACDStrategy": ["technology"]}

STOCK_DICTIONARY = {
    # Existing watchlist
    "工业富联": "601138.SS",
    "中国铝业": "601600.SS",
    "立讯精密": "002475.SZ",
    "华工科技": "000988.SZ",
    "世运电路": "603920.SS",
    "捷佳伟创": "300724.SZ",
    "沃尔核材": "002130.SZ",
    "紫金矿业": "601899.SS",
    "工商银行": "601398.SS",
    "巨化股份": "600160.SS",
    "大族数控": "301200.SZ",
    "中国人寿": "601628.SS",
    # Infrastructure / grid / rail equipment
    "中国化学": "601117.SS",
    "三一重工": "600031.SS",
    "思源电气": "002028.SZ",
    "特锐德": "300001.SZ",
    "时代电气": "688187.SS",
    "中国中车": "601766.SS",
    # Electricity / power generation
    "长江电力": "600900.SS",
    "华能水电": "600025.SS",
    # Consumer electronics
    "歌尔股份": "002241.SZ",
    "鹏鼎控股": "002938.SZ",
    "水晶光电": "002273.SZ",
    "华勤技术": "603296.SS",
    # AI infrastructure: optical modules, PCB and high-speed materials
    "中际旭创": "300308.SZ",
    "新易盛": "300502.SZ",
    "沪电股份": "002463.SZ",
    "生益科技": "600183.SS",
    # Chemicals
    "三美股份": "603379.SS",
    "宝丰能源": "600989.SS",
    "新和成": "002001.SZ",
    "永和股份": "605020.SS",
    # Semiconductors
    "扬杰科技": "300373.SZ",
    "兆易创新": "603986.SS",
    "通富微电": "002156.SZ",
    "华天科技": "002185.SZ",
    # Business / commerce / services
    "小商品城": "600415.SS",
    "苏美达": "600710.SS",
    "顺丰控股": "002352.SZ",
    "首旅酒店": "600258.SS",
    "招商银行": "600036.SS",
    # Cars and intelligent auto supply chain
    "中国重汽": "000951.SZ",
    "德赛西威": "002920.SZ",
    "星宇股份": "601799.SS",
    "伯特利": "603596.SS",
    "双环传动": "002472.SZ",
    "中国汽研": "601965.SS",
    "华阳集团": "002906.SZ",
    # Oil services and refining/polyester chain
    "中海油服": "601808.SS",
    "海油发展": "600968.SS",
    "桐昆股份": "601233.SS",
    # Photovoltaic / energy storage inverter
    "德业股份": "605117.SS",
    # Metals: industrial, gold and tin
    "洛阳钼业": "603993.SS",
    "江西铜业": "600362.SS",
    "云铝股份": "000807.SZ",
    "天山铝业": "002532.SZ",
    "金诚信": "603979.SS",
    "西部矿业": "601168.SS",
    "山东黄金": "600547.SS",
    "赤峰黄金": "600988.SS",
    "中金黄金": "600489.SS",
    "锡业股份": "000960.SZ",
    # Rare earth / tungsten / magnetic materials
    "厦门钨业": "600549.SS",
    "北矿科技": "600980.SS",
    "英洛华": "000795.SZ",
    # Cameras and machine-vision optics
    "思特威-W": "688213.SS",
    "蓝特光学": "688127.SS",
    "宇瞳光学": "300790.SZ",
    # Networks / IoT modules
    "移远通信": "603236.SS",
    # Cloud servers and online/cloud software infrastructure
    "浪潮信息": "000977.SZ",
    "金山办公": "688111.SS",
    "泛微网络": "603039.SS",
    # Banks: strong regional growth and quality
    "杭州银行": "600926.SS",
    "江苏银行": "600919.SS",
    "成都银行": "601838.SS",
    "常熟银行": "601128.SS",
    "中信银行": "601998.SS",
    "建设银行": "601939.SS",
    "中国银行": "601988.SS",
    "农业银行": "601288.SS",
    "交通银行": "601328.SS",
    # Brokerage securities
    "中国银河": "601881.SS",
    "中信证券": "600030.SS",
    "招商证券": "600999.SS",
    "国信证券": "002736.SZ",
    "华泰证券": "601688.SS",
    "东方财富": "300059.SZ",
    "国泰海通": "601211.SS",

    # Low-risk defensive leaders
    "美的集团": "000333.SZ",
    "海天味业": "603288.SS",
}

INDEX_DICTIONARY = {
    "szzs": "000001.SS",
    "szcz": "399001.SZ",
}

# Weights used by evaluate_engine's integrated related-index comparison.
# Names must exist in INDEX_DICTIONARY; weights are normalized automatically.
BENCHMARK_INDEX_WEIGHTS = {
    "szzs": 0.5,
    "szcz": 0.5,
}

# Short aliases kept for scripts/users that imported the old names.
stockdic = STOCK_DICTIONARY
indexstock = INDEX_DICTIONARY

# ---------------------------------------------------------------------------
# Strategy groups and parameter grids
# ---------------------------------------------------------------------------
EXIT_STRATEGIES = (
    StopLossStrategy,
    TakeProfitStrategy,
)

FACTOR_STRATEGIES = (
    MACDStrategy,
    OutsideBarReversalStrategy,
    VolumeSurgeMomentumStrategy,
    LoserToWinnerRebalanceStrategy,
    MonthlyDipBuyStrategy,
    MovingAverageCrossoverStrategy,
    TwoBarContinuationStrategy,
    SwingLevelBreakoutStrategy,
    DownGapBreakoutStrategy,
    OpeningGapStrategy,
    BullishSellingStrategy,
    CrossStarStrategy,
)

ALL_STRATEGIES = (*FACTOR_STRATEGIES, *EXIT_STRATEGIES)

# Grid values and TPE bounds. Unlisted parameters remain fixed.
SEARCH_RANGES = {
    MACDStrategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        },
        "functionparameter": {

        },
    },
    OutsideBarReversalStrategy: {
        "sizerparameter": {
            "buy_parameter": [0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7],
        },
        "functionparameter": {
            "body_length":[0.03,0.04,0.05,0.06]
        },
    },
    BullishSellingStrategy:{
        "sizerparameter": {
            "sell":[0.8,0.9,1]
        },
        "functionparameter": {
            'pct_change':[0.04,0.05,0.06]
        }
    },
    VolumeSurgeMomentumStrategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
        "functionparameter": {
            "pct_change": [0.03, 0.04, 0.05, 0.06, 0.07, 0.08],
            "volume_proportion": [1.3, 1.5, 1.8, 2.0, 2.2, 2.5],
        },
    },
    LoserToWinnerRebalanceStrategy: {
        "sizerparameter": {
            "adjust_lossing": [0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
        },
        "functionparameter": {
            "run_profit": [1.1, 1.2, 1.3, 1.4, 1.5],
            "loss_limit": [0.90, 0.92, 0.93, 0.95, 0.97, 0.98],
        },
    },
    MonthlyDipBuyStrategy: {
        "sizerparameter": {
            "buy": [0.1, 0.15, 0.2, 0.25, 0.3, 0.4],
        },
        "functionparameter": {
            "buy_low": [-0.25, -0.3, -0.35, -0.4, -0.45, -0.5, -0.55, -0.6],
        },
    },
    MovingAverageCrossoverStrategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
        },
        "functionparameter": {},
    },
    TwoBarContinuationStrategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.15, 0.2, 0.25],
            "sell_parameter": [0.5, 0.75, 1.0],
        },
        "functionparameter": {},
    },
    CrossStarStrategy: {
        "sizerparameter": {
            "buy": [0.1, 0.2, 0.3],
            "sell": [0.5, 1.0],
        },
        "functionparameter": {
            "effective_span": [10, 15, 20, 30],
            "up_pct": [0.05, 0.10, 0.15],
            "down_pct": [-0.15, -0.10, -0.05],
            "body_size": [0.02, 0.03, 0.04],
            "min_wick_pct": [0.001 ,0.005, 0.01],
        },
    },
    DownGapBreakoutStrategy: {
        "sizerparameter": {
            "buy": [0.1, 0.2, 0.3],
        },
        "functionparameter": {
            "gauge": [0.01, 0.02, 0.03],
            "effective_span": [40, 100],
        },
    },
    OpeningGapStrategy: {
        "sizerparameter": {
            "buy": [0.05, 0.1, 0.2, 0.3],
            "sell": [0.5, 0.8, 1.0],
        },
        "functionparameter": {
            "gauge": [0.03, 0.05, 0.07],
        },
    },
    SwingLevelBreakoutStrategy: {
        "sizerparameter": {
            "buy": [0.1,0.2, 0.3],
            "sell": [0.5, 0.8, 1.0],
        },
        "functionparameter": {
            "breakout_gauge": [0.03, 0.05, 0.07],
            "effective_span": [60,120],
            "pivot_width": [7,10,15],
        },
    },
    StopLossStrategy: {
        "sizerparameter": {},
        "functionparameter": {
            "selllimit": [0.82, 0.85, 0.88, 0.90, 0.92, 0.94, 0.95, 0.96],
        },
    },
    TakeProfitStrategy: {
        "sizerparameter": {
            "selllimit": [0.5, 0.67, 1.0],
        },
        "functionparameter": {
            "run_profit": [1.15, 1.2, 1.25, 1.3, 1.4, 1.5, 1.6],
        },
    },
}

# ---------------------------------------------------------------------------
# Search and result settings
# ---------------------------------------------------------------------------
TOP_SUBSET_COUNT = 3
RANDOM_CONFIGURATIONS_PER_SUBSET = 4
# False sends all configured strategies directly to Stage 2 as one subset.
STAGE1_ACTIVATED = False
# When True, Stage 1 tests every factor subset once with strategy class
# defaults (both mandatory exits are still attached). Stage 2 is unchanged.
# Setting RANDOM_CONFIGURATIONS_PER_SUBSET=0 also enables this default mode.
STAGE1_USE_DEFAULT_CONFIGURATIONS = True
# Stage 2 per retained subset. Studio and CLI can override these for one run.
STAGE2_OPTIMIZER = "exhaustive"  # exhaustive | coordinate | tpe
COORDINATE_PASSES = 3  # stop earlier when a complete pass finds no improvement
TPE_SPACE = "ranges"  # ranges = numeric bounds (integer or continuous), choices = listed values only
TPE_TRIALS = 100  # includes initial random trials, capped by unique grid size
RANDOM_SEED = 20110923
SAVED_EQUITY_COUNT = 10
STUDIO_MAX_CONCURRENT_JOBS = 2  # Set to 1 to serialize cached jobs. Refresh is always exclusive.
SEARCH_MEMORY_DIAGNOSTICS = True  # Write trial_memory.csv beside candidates.jsonl.

# ---------------------------------------------------------------------------
# Score / ranking standard
# ---------------------------------------------------------------------------
# Edit calculate_score() below to change how every candidate is ranked.
# `metrics` contains every gauge computed by analyze.evaluate_engine().
# The complete formula/schema reference is in api_analyzer.md.
# Common fields include total_return, annualized_return, max_drawdown,
# sharpe, sortino, calmar, return_to_drawdown, win_day_rate, profit_factor,
# average_exposure, turnover, benchmark_return, excess_return,
# information_ratio and tracking_error.
#
# Higher score is always better. Return any finite float.
# Examples:
#   return metrics["sharpe"]
#   return metrics["sortino"]
#   return metrics["total_return"]
#   return metrics["total_return"] - 0.5 * abs(metrics["max_drawdown"])
SCORE_MIN_DRAWDOWN = 0.01


def calculate_score(metrics: dict) -> float:
    """Rank candidates by a normalized multi-factor performance score.

    Formula:
        final_profit / initial_cash
        - 3 * abs(max_drawdown)
        + win_day_rate
        + sharpe
        + 5 * excess_return

    Profit, drawdown, win-rate and excess-return terms are decimal fractions
    (0.10 = 10%); Sharpe is already a ratio. Higher is better. Normalizing
    profit by initial_cash keeps the score consistent when starting capital
    changes in ENGINE_SETTINGS.
    """
    excess_return = float(metrics["excess_return"])
    sharpe = float(metrics["sharpe"])
    finalprofitrate = float(metrics["final_profit"])/float(metrics["initial_cash"])
    maxdrawdown = abs(float(metrics["max_drawdown"]))
    windayrate = float(metrics["win_day_rate"])
    return finalprofitrate- maxdrawdown*3 +windayrate+sharpe+excess_return*5


SCORE_FUNCTION = calculate_score
SCORE_DESCRIPTION = (
    "final_profit/initial_cash"
    " - abs(max_drawdown)*3 + win_day_rate + sharpe + 5*excess_return"
)


def __getattr__(name: str):
    """Resolve legacy strategy names for older scripts importing config."""
    from .strategies import LEGACY_STRATEGY_ALIASES

    canonical = LEGACY_STRATEGY_ALIASES.get(name)
    if canonical and canonical in globals():
        return globals()[canonical]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

# Each search creates an immutable timestamped directory below this root:
#   backtest_results/runs/<run_id>/
# and updates backtest_results/run_index.json atomically.
RESULTS_ROOT = PROJECT_ROOT / "backtest_results"
RUNS_SUBDIR = "runs"
RUN_INDEX_FILENAME = "run_index.json"

