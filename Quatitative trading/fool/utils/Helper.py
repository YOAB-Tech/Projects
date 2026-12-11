import re
from copy import deepcopy

import pandas as pd

from ..strategy import Strategy


def build_strategy(strategy_class) -> Strategy.Strategy:
    strategy = strategy_class(strategy_class.name)

    strategy.priority = strategy_class.priority
    strategy.param = strategy_class.param
    strategy.phase = getattr(strategy_class, "phase", strategy.phase)
    strategy.juncture = getattr(strategy_class, "juncture", strategy.juncture)
    strategy.functionparameter = deepcopy(
        strategy_class.functionparameter
    )
    strategy.sizerparameter = deepcopy(
        strategy_class.sizerparameter
    )
    strategy.initialavailableexecution = (
        strategy.availableexecution
    )

    return strategy

def period_start(period: str, end_date=None):
    match = re.fullmatch(r"(\d+)(d|wk|mo|y)", period.lower())
    if match is None:
        raise ValueError(f"Invalid period {period}")
    amount = int(match.group(1))
    unit = match.group(2)
    if end_date is None:
        end_date = pd.Timestamp.today().normalize()
    else:
        end_date = pd.Timestamp(end_date)
    offsets = {
        "d": pd.Timedelta(days=amount),
        "wk": pd.Timedelta(weeks=amount),
        "mo": pd.DateOffset(months=amount),
        "y": pd.DateOffset(years=amount),
    }
    result = end_date - offsets[unit]
    return pd.Timestamp(result)


def volumetransformation(volume, ratio, lotsize=100):
    if volume <= 0 or ratio <= 0:
        return 0
    if ratio > 1:
        raise ValueError(f"Volume ratio {ratio} is out of range")
    return int((volume * ratio) // lotsize) * lotsize

def compareorders(order1:tuple, order2:tuple): #return 1 if order1 should prior to order2, otherwise 0
    juncture1, tag1, priority1 = order1[5:]
    juncture2, tag2, priority2 = order2[5:]
    if juncture1 < juncture2:
        return 1
    elif juncture1 > juncture2:
        return 0
    else:
        if tag1 < tag2:
            return 1
        elif tag1 > tag2:
            return 0
        else:
            if priority1 < priority2:
                return 1
            elif priority1 > priority2:
                return 0
            else:
                return 0
