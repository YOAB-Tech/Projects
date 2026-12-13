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
    return strategy

def period_start(period, end_date=None):
    if not period:
        return pd.Timestamp.today()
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
    juncture1, tag1, priority1 = order1[5:8]
    juncture2, tag2, priority2 = order2[5:8]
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

def generateseasondate(season, year):
    if len(season) not in {1, 2}:
        raise ValueError("season must contain one or two values")
    if len(year) not in {1, 2}:
        raise ValueError("year must contain one or two values")
    if any(value not in {1, 2, 3, 4} for value in season):
        raise ValueError("season values must be 1, 2, 3, or 4")

    start_season = season[0]
    end_season = season[-1]
    start_year = year[0]
    end_year = year[-1]

    start_date = seasonstart(start_year, start_season)
    end_date = seasonend(end_year, end_season)

    if end_date < start_date:
        raise ValueError("end season must not precede start season")

    return start_date, end_date

def seasonstart(year,season):
    starts = {
        1:(3,1),
        2:(6,1),
        3:(9,1),
        4:(12,1),
    }
    month,day = starts[season]
    return pd.Timestamp(year,month,day)

def seasonend(year,season):
    if season == 1:
        return pd.Timestamp(year,5,31)
    if season == 2:
        return pd.Timestamp(year, 8, 31)
    if season == 3:
        return pd.Timestamp(year, 11, 30)
    return pd.Timestamp(year+1,2,1)+ pd.offsets.MonthEnd(0)