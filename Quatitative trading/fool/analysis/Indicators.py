from __future__ import annotations

from typing import TYPE_CHECKING, Callable

import pandas as pd

from . import IndicatorFunctions as functions

if TYPE_CHECKING:
    from ..core import Engine
    from ..core import Stock


class Indicators:
    """Calculate and attach TA-Lib-style indicators to stock data."""

    def __init__(self, engine: Engine.Engine, start_date=None):
        self.start_date = start_date
        self.engine = engine
        self.parameters = {
            "macd": [10, 23, 8],
            "ma": [5, 20],
            "vma": [5, 20],
            "ema": [5, 20, 50],
            "wma": [5, 20],
            "rsi": [6, 14, 24],
            "bollinger": {"period": 20, "deviations": 2.0},
            "atr": [14],
            "donchian": [20],
            "keltner": {
                "period": 20,
                "atr_period": 14,
                "multiplier": 2.0,
            },
            "stochastic": {
                "k_period": 9,
                "d_period": 3,
                "smooth_k": 3,
            },
            "stochastic_rsi": {
                "rsi_period": 14,
                "stochastic_period": 14,
                "k_period": 3,
                "d_period": 3,
            },
            "williams_r": [14],
            "cci": [20],
            "roc": [12],
            "momentum": [10],
            "adx": [14],
            "aroon": [25],
            "mfi": [14],
            "cmf": [20],
            "trix": [15, 9],
            "tsi": {
                "long_period": 25,
                "short_period": 13,
                "signal_period": 13,
            },
            "awesome_oscillator": [5, 34],
            "ultimate_oscillator": [7, 14, 28],
            "vortex": [14],
            "linear_regression": [14],
            "adosc": [3, 10],
        }

    @property
    def allstocks(self) -> list[Stock.Stock]:
        portfolio = self.engine.portfolio
        indexes = portfolio.indexstock or []
        stocks = []
        seen = set()

        for stock in [*portfolio.stocks, *indexes]:
            if id(stock) not in seen:
                stocks.append(stock)
                seen.add(id(stock))

        return stocks

    def adjustparameter(self, parametername: str, parameter):
        if parametername not in self.parameters:
            raise KeyError(f"Unknown indicator: {parametername}")
        self.parameters[parametername] = parameter

    def calculateallindex(self):
        for stock in self.allstocks:
            self.calculateTrend(stock)
            self.calculateMomentum(stock)
            self.calculateVolatility(stock)
            self.calculateVolume(stock)

    def _calculation_window(
        self,
        product: Stock.Stock,
        start_timestamp=None,
        warmup: int = 300,
    ) -> tuple[pd.DataFrame, int, int]:
        if product.data is None or product.data.empty:
            raise ValueError(f"No market data available for {product.symbol}")

        product.data = product.data.sort_index()

        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = product.data.index.searchsorted(
                start_time,
                side="left",
            )

        if start_pos >= len(product.data):
            return product.data.iloc[0:0].copy(), start_pos, start_pos

        calculation_start = max(0, start_pos - max(warmup, 0))
        return (
            product.data.iloc[calculation_start:].copy(),
            start_pos,
            calculation_start,
        )

    @staticmethod
    def _write_result(
        product: Stock.Stock,
        result: pd.DataFrame,
    ) -> pd.DataFrame:
        for column in result.columns:
            values = result[column]

            if column not in product.data.columns:
                product.data[column] = values
                continue

            target_dtype = product.data[column].dtype

            if (
                pd.api.types.is_bool_dtype(values.dtype)
                and pd.api.types.is_numeric_dtype(target_dtype)
            ):
                values = values.fillna(False).astype(target_dtype)
            elif pd.api.types.is_bool_dtype(target_dtype):
                values = values.fillna(False).astype(bool)

            product.data.loc[values.index, column] = values
        return result

    @staticmethod
    def _mark_calculated(product: Stock.Stock, name: str):
        if name not in product.indexname:
            product.indexname.append(name)

    def _finish(
        self,
        product: Stock.Stock,
        calculation_data: pd.DataFrame,
        result: pd.DataFrame,
        start_pos: int,
        calculation_start: int,
        name: str,
    ) -> pd.DataFrame:
        self._write_result(product, result)
        self._mark_calculated(product, name)

        return result.iloc[
            start_pos - calculation_start:
        ].copy()

    @staticmethod
    def _combine(frames: list[pd.DataFrame]) -> pd.DataFrame:
        return pd.concat(frames, axis=1)

    def calculateTrend(
        self,
        product: Stock.Stock,
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data

        ma_windows = self.parameters["ma"]
        ema_windows = self.parameters["ema"]
        wma_windows = self.parameters["wma"]

        ma = pd.DataFrame(
            {
                f"MA{period}": functions.sma(data["Close"], period)
                for period in ma_windows
            },
            index=data.index,
        )
        ema = pd.DataFrame(
            {
                f"EMA{period}": functions.ema(data["Close"], period)
                for period in ema_windows
            },
            index=data.index,
        )
        wma = pd.DataFrame(
            {
                f"WMA{period}": functions.wma(data["Close"], period)
                for period in wma_windows
            },
            index=data.index,
        )
        adx_frames = [
            functions.adx(data, period)
            for period in self.parameters["adx"]
        ]
        aroon_frames = [
            functions.aroon(data, period)
            for period in self.parameters["aroon"]
        ]
        regression_frames = [
            functions.linear_regression(data["Close"], period)
            for period in self.parameters["linear_regression"]
        ]
        bop = functions.bop(data).rename("BOP")

        result = self._combine(
            [
                ma,
                ema,
                wma,
                *adx_frames,
                *aroon_frames,
                *regression_frames,
                bop,
            ]
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "trend",
        )

    def calculateMomentum(
        self,
        product: Stock.Stock,
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data

        macd_parameters = self.parameters["macd"]
        macd = functions.macd(
            data["Close"],
            macd_parameters[0],
            macd_parameters[1],
            macd_parameters[2],
        )
        rsi = pd.DataFrame(
            {
                f"RSI{period}": functions.rsi(data["Close"], period)
                for period in self.parameters["rsi"]
            },
            index=data.index,
        )
        pct_change = pd.DataFrame(index=data.index)
        pct_change["Daily_pct_change"] = round(
            data["Close"].pct_change(fill_method=None),
            5,
        )
        pct_change["Weekly_pct_change"] = round(
            data["Close"].pct_change(periods=7, fill_method=None),
            5,
        )
        pct_change["Monthly_pct_change"] = round(
            data["Close"].pct_change(periods=30, fill_method=None),
            5,
        )

        stochastic = functions.stochastic(
            data,
            **self.parameters["stochastic"],
        )
        stochastic_rsi = functions.stochastic_rsi(
            data["Close"],
            **self.parameters["stochastic_rsi"],
        )
        williams_r = pd.DataFrame(
            {
                f"WILLR{period}": functions.williams_r(data, period)
                for period in self.parameters["williams_r"]
            },
            index=data.index,
        )
        cci = pd.DataFrame(
            {
                f"CCI{period}": functions.cci(data, period)
                for period in self.parameters["cci"]
            },
            index=data.index,
        )
        roc = pd.DataFrame(
            {
                f"ROC{period}": functions.roc(data["Close"], period)
                for period in self.parameters["roc"]
            },
            index=data.index,
        )
        momentum = pd.DataFrame(
            {
                f"MOM{period}": functions.momentum(data["Close"], period)
                for period in self.parameters["momentum"]
            },
            index=data.index,
        )
        trix_parameters = self.parameters["trix"]
        trix = functions.trix(
            data["Close"],
            trix_parameters[0],
            trix_parameters[1],
        )
        tsi = functions.tsi(
            data["Close"],
            **self.parameters["tsi"],
        )
        ao_parameters = self.parameters["awesome_oscillator"]
        awesome = functions.awesome_oscillator(
            data,
            ao_parameters[0],
            ao_parameters[1],
        ).rename(f"AO{ao_parameters[0]}_{ao_parameters[1]}")
        ultimate_parameters = self.parameters["ultimate_oscillator"]
        ultimate = functions.ultimate_oscillator(
            data,
            ultimate_parameters[0],
            ultimate_parameters[1],
            ultimate_parameters[2],
        ).rename("ULTOSC")

        result = self._combine(
            [
                macd,
                rsi,
                pct_change,
                stochastic,
                stochastic_rsi,
                williams_r,
                cci,
                roc,
                momentum,
                trix,
                tsi,
                awesome,
                ultimate,
            ]
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "momentum",
        )

    def calculateVolatility(
        self,
        product: Stock.Stock,
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data

        bollinger = self.parameters["bollinger"]
        bb = functions.bollinger(
            data["Close"],
            bollinger["period"],
            bollinger["deviations"],
        )
        atr = pd.DataFrame(
            {
                f"ATR{period}": functions.atr(data, period)
                for period in self.parameters["atr"]
            },
            index=data.index,
        )
        natr = pd.DataFrame(
            {
                f"NATR{period}": functions.natr(data, period)
                for period in self.parameters["atr"]
            },
            index=data.index,
        )
        donchian_frames = [
            functions.donchian(data, period)
            for period in self.parameters["donchian"]
        ]
        keltner = functions.keltner(
            data,
            **self.parameters["keltner"],
        )

        result = self._combine(
            [bb, atr, natr, *donchian_frames, keltner]
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "volatility",
        )

    def calculateVolume(
        self,
        product: Stock.Stock,
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data

        vma = pd.DataFrame(
            {
                f"VMA{period}": data["Volume"].rolling(
                    window=period,
                    min_periods=period,
                ).mean()
                for period in self.parameters["vma"]
            },
            index=data.index,
        )
        obv = functions.obv(data).rename("OBV")
        ad_line = functions.ad(data).rename("AD")
        adosc_parameters = self.parameters["adosc"]
        adosc = functions.adosc(
            data,
            adosc_parameters[0],
            adosc_parameters[1],
        ).rename("ADOSC")
        mfi = pd.DataFrame(
            {
                f"MFI{period}": functions.mfi(data, period)
                for period in self.parameters["mfi"]
            },
            index=data.index,
        )
        cmf = pd.DataFrame(
            {
                f"CMF{period}": functions.cmf(data, period)
                for period in self.parameters["cmf"]
            },
            index=data.index,
        )
        vwap = functions.vwap(data).rename("VWAP")

        result = self._combine(
            [vma, obv, ad_line, adosc, mfi, cmf, vwap]
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "volume",
        )

    def calculateMACD(
        self,
        product: Stock.Stock,
        macd: list[int] | tuple[int, int, int] = (10, 23, 8),
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = functions.macd(
            data["Close"],
            macd[0],
            macd[1],
            macd[2],
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "macd",
        )

    def calculateMA(
        self,
        product: Stock.Stock,
        ma: list[int] | tuple[int, ...] = (5, 20),
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = pd.DataFrame(
            {
                f"MA{period}": functions.sma(data["Close"], period)
                for period in ma
            },
            index=data.index,
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "ma",
        )

    def calculateEMA(
        self,
        product: Stock.Stock,
        ema: list[int] | tuple[int, ...] = (5, 20, 50),
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = pd.DataFrame(
            {
                f"EMA{period}": functions.ema(data["Close"], period)
                for period in ema
            },
            index=data.index,
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "ema",
        )

    def calculateWMA(
        self,
        product: Stock.Stock,
        wma: list[int] | tuple[int, ...] = (5, 20),
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = pd.DataFrame(
            {
                f"WMA{period}": functions.wma(data["Close"], period)
                for period in wma
            },
            index=data.index,
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "wma",
        )

    def calculateVMA(
        self,
        product: Stock.Stock,
        vma: list[int] | tuple[int, ...] = (5, 20),
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = pd.DataFrame(
            {
                f"VMA{period}": data["Volume"].rolling(
                    window=period,
                    min_periods=period,
                ).mean()
                for period in vma
            },
            index=data.index,
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "vma",
        )

    def calculatePCTCHANGE(
        self,
        product: Stock.Stock,
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = pd.DataFrame(index=data.index)
        result["Daily_pct_change"] = round(
            data["Close"].pct_change(fill_method=None),
            2,
        )
        result["Weekly_pct_change"] = round(
            data["Close"].pct_change(periods=7, fill_method=None),
            2,
        )
        result["Monthly_pct_change"] = round(
            data["Close"].pct_change(periods=30, fill_method=None),
            2,
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "pct_change",
        )

    def calculateRSI(
        self,
        product: Stock.Stock,
        rsi: list[int] | tuple[int, ...] = (6, 14, 24),
        start_timestamp=None,
        warmup: int = 300,
    ) -> pd.DataFrame:
        data, start_pos, calculation_start = self._calculation_window(
            product,
            start_timestamp,
            warmup,
        )
        if data.empty:
            return data
        result = pd.DataFrame(
            {
                f"RSI{period}": functions.rsi(data["Close"], period)
                for period in rsi
            },
            index=data.index,
        )
        return self._finish(
            product,
            data,
            result,
            start_pos,
            calculation_start,
            "rsi",
        )

    def calculateindex(
        self,
        product: Stock.Stock,
        name: str,
        calculation_function: Callable[..., pd.Series | pd.DataFrame],
    ):
        result = calculation_function(
            product.data,
            timespan=product.timespan,
        )
        product.addindex(name=name, indexdata=result)
        self._mark_calculated(product, name)
        return result
