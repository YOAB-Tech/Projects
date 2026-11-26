import math

import yfinance as yf
import sqlite3
import pandas as pd
from curl_cffi import requests
import re
import random
import seaborn as sns
import matplotlib.pyplot as plt
from google.protobuf import timestamp
from matplotlib.font_manager import weight_dict
from matplotlib.style import available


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
    return end_date - offsets[unit]


def volumetransformation(volume, ratio):
    return max((volume * ratio) // 100, 1)
