"""User-editable configuration for backtests and the strategy search."""

from __future__ import annotations

from pathlib import Path

from .strategies import (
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
    "refresh": False,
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
STOCK_DICTIONARY = { ##todo: add stock categorizing feature
    # Existing watchlist
    "gyfl": "601138.SS",  # 工业富联
    "zgly": "601600.SS",  # 中国铝业
    "lxjm": "002475.SZ",  # 立讯精密
    "hgkj": "000988.SZ",  # 华工科技
    "sydl": "603920.SS",  # 世运电路
    "jjwc": "300724.SZ",  # 捷佳伟创
    "wehc": "002130.SZ",  # 沃尔核材
    "zjky": "601899.SS",  # 紫金矿业
    "gsyh": "601398.SS",  # 工商银行
    "jhgf": "600160.SS",  # 巨化股份
    "dzsk": "301200.SZ",  # 大族数控
    "zgrs": "601628.SS",  # 中国人寿
    # Infrastructure / grid / rail equipment
    "zghx": "601117.SS",  # 中国化学
    "syzg": "600031.SS",  # 三一重工
    "sydq": "002028.SZ",  # 思源电气
    "trd": "300001.SZ",  # 特锐德
    "sddq": "688187.SS",  # 时代电气
    "zgzc": "601766.SS",  # 中国中车
    # Electricity / power generation
    "cjdl": "600900.SS",  # 长江电力
    "hnsd": "600025.SS",  # 华能水电
    # Consumer electronics
    "gegf": "002241.SZ",  # 歌尔股份
    "pdkg": "002938.SZ",  # 鹏鼎控股
    "sjgd": "002273.SZ",  # 水晶光电
    "hqjs": "603296.SS",  # 华勤技术
    # AI infrastructure: optical modules, PCB and high-speed materials
    "zjxc": "300308.SZ",  # 中际旭创
    "xys": "300502.SZ",  # 新易盛
    "hdgf": "002463.SZ",  # 沪电股份
    "sykj": "600183.SS",  # 生益科技
    # Chemicals
    "smgf": "603379.SS",  # 三美股份
    "bfny": "600989.SS",  # 宝丰能源
    "xhc": "002001.SZ",  # 新和成
    "yhgf": "605020.SS",  # 永和股份
    # Semiconductors
    "yjkj": "300373.SZ",  # 扬杰科技
    "zycx": "603986.SS",  # 兆易创新
    "tfwd": "002156.SZ",  # 通富微电
    "htkj": "002185.SZ",  # 华天科技
    # Business / commerce / services
    "xspc": "600415.SS",  # 小商品城
    "smd": "600710.SS",  # 苏美达
    "sfkg": "002352.SZ",  # 顺丰控股
    "sljd": "600258.SS",  # 首旅酒店
    "zsyh": "600036.SS",  # 招商银行
    # Cars and intelligent auto supply chain
    "zgqz": "000951.SZ",  # 中国重汽
    "dsxw": "002920.SZ",  # 德赛西威
    "xingyu": "601799.SS",  # 星宇股份
    "btl": "603596.SS",  # 伯特利
    "shcd": "002472.SZ",  # 双环传动
    "zgqy": "601965.SS",  # 中国汽研
    "hyjt": "002906.SZ",  # 华阳集团
    # Oil services and refining/polyester chain
    "zhyf": "601808.SS",  # 中海油服
    "hyfz": "600968.SS",  # 海油发展
    "tkgf": "601233.SS",  # 桐昆股份
    # Photovoltaic / energy storage inverter
    "dygf": "605117.SS",  # 德业股份
    # Metals: industrial, gold and tin
    "lymy": "603993.SS",  # 洛阳钼业
    "jxty": "600362.SS",  # 江西铜业
    "ylgf": "000807.SZ",  # 云铝股份
    "tsly": "002532.SZ",  # 天山铝业
    "jcx": "603979.SS",  # 金诚信
    "xbky": "601168.SS",  # 西部矿业
    "sdhj": "600547.SS",  # 山东黄金
    "cfhj": "600988.SS",  # 赤峰黄金
    "zjhj": "600489.SS",  # 中金黄金
    "xiye": "000960.SZ",  # 锡业股份
    # Rare earth / tungsten / magnetic materials
    "xmwy": "600549.SS",  # 厦门钨业
    "bkkj": "600980.SS",  # 北矿科技
    "ylh": "000795.SZ",  # 英洛华
    # Cameras and machine-vision optics
    "stw": "688213.SS",  # 思特威-W
    "ltgx": "688127.SS",  # 蓝特光学
    "ytgx": "300790.SZ",  # 宇瞳光学
    # Networks / IoT modules
    "yytx": "603236.SS",  # 移远通信
    # Cloud servers and online/cloud software infrastructure
    "lcxx": "000977.SZ",  # 浪潮信息
    "jsbg": "688111.SS",  # 金山办公
    "fwwl": "603039.SS",  # 泛微网络
    # Banks: strong regional growth and quality
    "hzyh": "600926.SS",  # 杭州银行
    "jsyh": "600919.SS",  # 江苏银行
    "cdyh": "601838.SS",  # 成都银行
    "csyh": "601128.SS",  # 常熟银行
    # Low-risk defensive leaders
    "mdjt": "000333.SZ",  # 美的集团
    "htwy": "603288.SS",  # 海天味业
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
)

ALL_STRATEGIES = (*FACTOR_STRATEGIES, *EXIT_STRATEGIES)

# Every value is tried jointly with every other tunable value of the same
# strategy (Cartesian product), never one-parameter-at-a-time coordinate passes.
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
        "functionparameter": {},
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
RANDOM_CONFIGURATIONS_PER_SUBSET = 3
# When True, Stage 1 tests every factor subset once with strategy class
# defaults (both mandatory exits are still attached). Stage 2 is unchanged.
# Setting RANDOM_CONFIGURATIONS_PER_SUBSET=0 also enables this default mode.
STAGE1_USE_DEFAULT_CONFIGURATIONS = False
RANDOM_SEED = 20110923
SAVED_EQUITY_COUNT = 10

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

