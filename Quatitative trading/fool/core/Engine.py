import pandas as pd
from . import Portfolio
from . import Stock
from . import corporate_actions
from ..analysis import Analyzer
from ..analysis import Indicators
from ..strategy import Sizer

from ..utils import Helper

class Engine:
    def __init__(self):
        self.portfolio = Portfolio.Portfolio()
        self.timespan = None
        self.indicators = None
        self.start_date = None
        self.end_date = None
        self.start_date_timespan = None
        self.sizer = None
        self.all_dates = None
        self.databuffer = {}
        self.result = []
        self.initialized = False
        self.dividend_tax = 'gross'
        self.signal_basis = 'provider'
        self.analyzer = None

    def addstock(self, stock):
        if isinstance(stock, Stock.Stock):
            stock.Engine = self
            self.portfolio.addStock(stock)
        elif isinstance(stock, (list, tuple, set)):
            for item in stock:
                self.addstock(item)
        else:
            raise TypeError("Expected Stock or list[Stock]")


    def setup(
            self,
            products,
            timespan=None,
            cash=100000,
            commission=0.0,
            stamp=0.0,
            slippage=0.0,
            mode="t+1",
            start_date=None,
            end_date=None,
            dividend_tax='gross',
            signal_basis='provider',
    ):
        self.dividend_tax = dividend_tax
        self.signal_basis = signal_basis
        self.addanalyzer(Analyzer.Analyzer())
        self.addstock(products)
        self.settimespan(timespan = timespan,start_date = start_date, end_date = end_date)
        self.setcash(cash)
        self.setcommision(commission)
        self.setstampduty(stamp)
        self.setslippage(slippage)
        self.set_settlement_mode(mode)

    def settimespan(self, timespan = None,start_date = None, end_date = None):
        self.timespan = timespan
        self.start_date = (
            pd.Timestamp(start_date)
            if start_date is not None
            else None
        )
        self.end_date = (
            pd.Timestamp(end_date)
            if end_date is not None
            else None
        )

        if (
                self.start_date is not None
                and self.end_date is not None
                and self.start_date > self.end_date
        ):
            raise ValueError("start_date must not be after end_date")

        if self.timespan is None and (
                start_date is None or end_date is None
        ):
            raise ValueError(
                "Provide timespan or both start_date and end_date"
            )

        if self.timespan is not None:
            self.start_date_timespan = Helper.period_start(
                self.timespan,
                end_date=self.end_date,
            )
        # pyrefly: ignore [bad-argument-type]
        self.portfolio.settimespan(self.timespan)
        if self.timespan is not None and (self.start_date is not None or self.end_date is not None):
            # Explicit dates take effect even when a relative period supplies the other bound.
            if self.start_date is None:
                self.start_date = self.start_date_timespan
            if self.end_date is None:
                self.end_date = pd.Timestamp.today().normalize()
        self.portfolio.setperiod(self.start_date, self.end_date)



    def setcash(self, amount: int):
        self.portfolio.setcash(amount)

    def setcommision(self, commision: float):
        self.portfolio.setcommision(commision)

    def setstampduty(self, stamp_duty: float):
        self.portfolio.setstampduty(stamp_duty)

    def setslippage(self, slippage: float):
        self.portfolio.setslippage(slippage)

    def set_settlement_mode(self, mode: str):
        self.portfolio.set_settlement_mode(mode)

    def addstrategy(self, strategy):
        if type(strategy) == list:
            for s in strategy:
                self.portfolio.addstrategy(s)
        else:
            self.portfolio.addstrategy(strategy)

    def initialize(
            self,
            refresh=False,
            calculate_indicators=True,
            copy_data_buffer=True,
    ):
        has_dates = (
            self.start_date is not None
            and self.end_date is not None
        )
        if self.timespan is None and not has_dates:
            raise ValueError("Timespan or date range is required")
        if refresh:
            stocks = self.portfolio.stocks
            products = list(dict.fromkeys([*stocks, *(index for stock in stocks for index in stock.related_index)]))
            Stock.Stock.initialize_group(
                products, timespan=self.timespan, start_date=self.start_date,
                end_date=self.end_date, refresh=True,
            )
        self.portfolio.initialize(refresh=False)
        # Only unadjusted TuShare bars are compatible with explicit dividend cash accounting.
        raw_stocks = [s for s in self.portfolio.stocks if s.provider == "tushare" and not s.is_index]
        snapshots = {}
        if self.signal_basis not in ("provider", "causal") or (
                self.signal_basis == "causal" and len(raw_stocks) != len(self.portfolio.stocks)):
            raise ValueError("Causal signal basis requires raw TuShare equities")
        if self.signal_basis == "provider" and any(s.causal_signals for s in self.portfolio.stocks):
            raise ValueError("Prepared causal bars require the causal signal basis")
        if raw_stocks:
            if corporate_actions.iso(self.portfolio.all_dates[0]) < corporate_actions.COVERAGE_START:
                raise ValueError("Corporate-action coverage begins in 2000")
            through = corporate_actions.iso(self.portfolio.all_dates[-1])
            pro = None
            for stock in raw_stocks:
                if stock.database_activation and refresh:
                    if pro is None:
                        pro = Stock.tushare_pro()
                    snapshot = corporate_actions.sync_metadata(stock, pro, through)
                    stock.data.attrs["corporate_actions"] = snapshot.to_dict()
                elif stock.database_activation:
                    snapshot = corporate_actions.load_snapshot(stock.database_path, stock.symbol, through)
                    stock.data.attrs["corporate_actions"] = snapshot.to_dict()
                else:
                    snapshot = getattr(stock, "action_snapshot", None)
                    stored = stock.data.attrs.get("corporate_actions")
                    if snapshot is None and stored is not None:
                        snapshot = corporate_actions.ActionSnapshot.from_dict(stored)
                    if snapshot is None:
                        raise ValueError("Frozen raw bars lack a corporate-action snapshot")
                if snapshot.code != corporate_actions.canonical_symbol(stock.symbol) or snapshot.through < through:
                    raise ValueError("Frozen corporate-action snapshot does not cover the run")
                snapshots[stock.name] = snapshot
                if self.signal_basis == 'causal':
                    stock.use_causal_signals()
        corporate_actions.validate_tax_policy(self.dividend_tax, snapshots and len(raw_stocks) == len(self.portfolio.stocks))
        self.portfolio.configure_dividends(snapshots, self.dividend_tax)
        self.sizer = Sizer.Sizer()
        self.sizer.initialize(self.portfolio)
        for strategy in self.portfolio.strategy:
            strategy.addsizer(self.sizer)
        if calculate_indicators:
            self.indicators = Indicators.Indicators(engine=self)
            self.indicators.calculateallindex()
        self.databuffer = {
            stock: stock.data.copy() if copy_data_buffer else stock.data
            for stock in self.portfolio.stocks
        }
        self.all_dates = self.portfolio.all_dates
        self.initialized = True
        return self

    def run(self,printcontents = None):
        if not self.initialized:
            self.initialize()
        if not self.all_dates or not self.sizer:
            raise ValueError("Not initialized")
        for date in self.all_dates:
            self.portfolio.before_session(date)
            self.sizer.runstrategy(date)
            self.portfolio.after_session(date)
            self.portfolio.record_equity(date, defer_frame=True)
        self.portfolio.flush_equity_curve()
        self.portfolio.finalize_operations()
        if self.analyzer is not None:
            self.analyzer.initialize(self)
        self.record()
        if printcontents:
            print(f"running with parameter{printcontents}done")
        return self.portfolio.equity_curve.copy()

    def record(self):
        self.result.append(
            (
                list(self.portfolio.strategy),
                self.portfolio.equity_curve.copy(),
            )
        )

    def reset(self):
        self.portfolio.reset()
        if self.sizer is not None:
            self.sizer.reset()
        self.result.clear()
        self.initialized = False

    def addanalyzer(self, analyzer: Analyzer.Analyzer):
        self.analyzer = analyzer
