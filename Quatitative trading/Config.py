from pathlib import Path

import pandas as pd
from Strategies import (
    adjust,
    buy_lowstrategy,
    devourstrategy,
    limit_prevent_loss_strategy,
    limit_sell_profit_strategy,
    macdstrategy,
    ma_strategy,
    pursue_trending,
    randomstrategy
)

BACKTEST_TIMESPAN = "2y"
BACKTEST_START_DATE = None
BACKTEST_END_DATE = None

stockdic = {}
stocks = ['601138.SS', '601600.SS','002475.SZ','000988.SZ','603920.SS']
stockdic['gyfl'] = stocks[0]
stockdic['zgly'] = stocks[1]
stockdic['lxjm'] = stocks[2]
stockdic['hgkj'] = stocks[3]
stockdic['sydl'] = stocks[4]
stockdic['jjwc'] = '300724.SZ'
stockdic['wehc'] = '002130.SZ'
stockdic['zjky'] = '601899.SS'
stockdic['gsyh'] = '601398.SS'
stockdic['jhgf'] = '600160.SS'
stockdic['dzsk'] = '301200.SZ'
stockdic['zgrs'] = '601628.SS'

indexstock = {'szzs': '000001.SS','szcz': '399001.SZ'}

SEARCH_RANGES = {
    macdstrategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
        "functionparameter": {
            "macd": [0.05, 0.1, 0.15],
            "macdbefore": [0.3, 0.5, 0.7],
        },
    },
    devourstrategy: {
        "sizerparameter": {
            "buy_parameter": [0.2, 0.3, 0.4, 0.5, 0.6],
        },
        "functionparameter": {},
    },
    pursue_trending: {
        "sizerparameter": {
            "buy_parameter": [0.2, 0.3, 0.4],
        },
        "functionparameter": {
            "pct_change": [0.04, 0.05, 0.06],
            "volume_proportion": [1.5, 1.8, 2.0, 2.2],
        },
    },
    adjust: {
        "sizerparameter": {
            "adjust_lossing": [0.5, 0.6, 0.7, 0.8, 0.9],
        },
        "functionparameter": {
            "run_profit": [1.2, 1.3, 1.4],
            "loss_limit": [0.93, 0.95, 0.97],
        },
    },
    buy_lowstrategy: {
        "sizerparameter": {
            "buy": [0.1, 0.2, 0.3],
        },
        "functionparameter": {
            "buy_low": [-0.3, -0.4, -0.5, -0.6],
        },
    },
    ma_strategy: {
        "sizerparameter": {
            "buy_parameter": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
        "functionparameter": {},
    },
    limit_prevent_loss_strategy: {
        "sizerparameter": {},
        "functionparameter": {
            "selllimit": [0.85, 0.88, 0.90, 0.92, 0.95],
        },
    },
    limit_sell_profit_strategy: {
        "sizerparameter": {
            "selllimit": [0.5, 1.0],
        },
        "functionparameter": {
            "run_profit": [1.2, 1.3, 1.4, 1.5, 1.6],
        },
    },
}

SEARCH_RESULTS_DIR = Path("backtest_results")
TOP_SUBSET_COUNT = 2
COORDINATE_PASSES = 1
SAVED_EQUITY_COUNT = 10