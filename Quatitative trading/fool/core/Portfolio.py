from __future__ import annotations
import pandas as pd
from ..utils import Helper
from . import Stock
from .corporate_actions import DividendLedger
from decimal import Decimal


class Portfolio:
    def __init__(self, stocks=None):
        self.stocks = list(stocks or [])
        self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
            "totalprice": pd.Series(dtype="float64"),
        })
        self.timespan = None
        self.start_date = None
        self.end_date = None
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"),  ##flunctuating profit
            "realizedprofit": pd.Series(dtype="float64"),  ##the profit obtained from selling
        })
        self.equity_curve = pd.DataFrame(columns=["cash", "position_value", "portfolio_value", "profit", "returnrate"])
        self.initialcash = 0
        self.cash = 0.0
        self.commission = 0.0
        self.stamp_duty = 0.0005
        self.slippage = 0.0
        self.settlement_mode = "t+1"
        self.indexstock = None
        self.startdate : pd.Timestamp =  pd.Timestamp.today()
        self.totalprofit = 0.0
        self.total_realized_profit = 0.0
        self.commissioncost = 0.0
        self.strategy = []
        self.all_dates = None
        self.operation_records = []
        self._operation_records_by_stock = {}
        self._remaining_lots_cache = {}
        self._equity_records = []
        self.dividend_ledger = None
        self._pending_bonus = {}
        self._share_awards = {}

    def configure_dividends(self, snapshots, policy='gross'):
        self.dividend_ledger = DividendLedger(snapshots, policy) if snapshots else None
        self._pending_bonus = {}
        self._share_awards = {}

    @property
    def dividend_receivable(self):
        return float(self.dividend_ledger.receivable) if self.dividend_ledger else 0.0

    def before_session(self, date):
        self.session_date = date
        if self.dividend_ledger is None:
            return
        before = self.dividend_ledger.income
        self.cash += float(self.dividend_ledger.before_session(date, self._apply_bonus))
        self.total_realized_profit += float(self.dividend_ledger.income - before)

    def after_session(self, date):
        if self.dividend_ledger is not None:
            ledger = self.dividend_ledger
            holdings = {stock.name: stock.held_volume for stock in self.stocks} if ledger.tax or ledger.has_record(date) else {}
            debit = float(ledger.after_session(date, holdings))
            self.cash -= debit
            self.total_realized_profit -= debit

    def _apply_bonus(self, phase, name, event, quantity):
        stock = next(s for s in self.stocks if s.name == name)
        key = (name,event.event_id)
        if phase == "entitlement":
            exact = Decimal(quantity) * event.bonus
            # Exact fractional allocation requires the clearing house's full
            # shareholder ledger. Use a conservative whole-share floor.
            shares = int(exact)
            held = int(stock.held_volume)
            if held != quantity:
                raise ValueError(f"Position changed between record and ex date: {event.event_id}")
            cost = float(self.transactions.at[stock,"averageprice"]) * held
            unit = cost / (held + shares)
            self.transactions.at[stock,"averageprice"] = unit
            self._pending_bonus[key] = (stock, shares, shares*unit)
            return shares
        stock, shares, cost = self._pending_bonus.pop(key)
        if not shares:
            return 0
        held = int(stock.held_volume)
        old_basis = held * float(self.transactions.at[stock,"averageprice"])
        self.transactions.at[stock,"averageprice"] = (old_basis+cost)/(held+shares)
        self.transactions.at[stock,"volume"] = held+shares
        if not held:
            self.transactions.at[stock,"date"] = pd.Timestamp(event.listing_date)
        stock.addvolume(shares)
        self._share_awards.setdefault(name, []).append({
            "date":pd.Timestamp(event.listing_date),"volume":shares,"buy":True,"available_same_day":True,
        })
        self._remaining_lots_cache.clear()
        return shares

    def pending_bonus_value(self, date, field="Close"):
        value = basis = 0.0
        for stock, shares, cost in self._pending_bonus.values():
            price = stock.latest_price(field,date)
            if pd.isna(price):
                raise ValueError(f"No valuation price for pending bonus shares in {stock.name}")
            value += float(price)*shares
            basis += cost
        return value, basis

    ## add stocks into portfolio
    def addStock(self, stock):
        self.stocks.append(stock)

    def _record_operation(self, operation):
        """Append once to the global log and a per-stock lookup index."""
        self.operation_records.append(operation)
        self._operation_records_by_stock.setdefault(
            operation["name"], []
        ).append(operation)
        if self._remaining_lots_cache:
            self._remaining_lots_cache.clear()

    def _operation_record(self, operation, attribution=None):
        provenance = dict(attribution or {})
        return {
            **operation,
            "strategy_id": provenance.get("strategy_id"),
            "strategy_name": provenance.get("strategy_name"),
            "strategy_version": provenance.get("strategy_version"),
            "signal_id": provenance.get("signal_id"),
            "order_id": provenance.get("order_id"),
            "execution_id": f"exec_{len(self.operation_records) + 1:08d}",
            "order_phase": provenance.get("order_phase"),
            "reason": provenance.get("reason"),
        }

    def setcommision(self, commission):
        self.commission = commission

    def setstampduty(self, stamp_duty):
        self.stamp_duty = max(float(stamp_duty), 0.0)

    def setslippage(self, slippage):
        self.slippage = max(float(slippage), 0.0)

    def set_settlement_mode(self, mode: str) -> None:
        normalized = mode.lower()
        if normalized not in {"t+0", "t+1"}:
            raise ValueError("settlement mode must be 't+0' or 't+1'")
        self.settlement_mode = normalized

    def _remaining_lots(self, stock, through_date=None):
        cutoff = (
            pd.Timestamp(through_date).normalize()
            if through_date is not None
            else None
        )
        stock_operations = self._operation_records_by_stock.get(
            stock.name, ()
        )
        awards = self._share_awards.get(stock.name, ())
        if awards:
            stock_operations = sorted([*stock_operations,*awards], key=lambda op: (
                pd.Timestamp(op["date"]), not op.get("available_same_day", False)))
        cache_key = (stock.name, cutoff, len(stock_operations))
        cached = self._remaining_lots_cache.get(cache_key)
        if cached is not None:
            return [
                {"date": lot_date, "volume": lot_volume, **({"available_same_day":True} if listed else {})}
                for lot_date, lot_volume, listed in cached
            ]

        lots = []
        for operation in stock_operations:
            operation_day = pd.Timestamp(operation["date"]).normalize()
            if cutoff is not None and operation_day > cutoff:
                continue

            if operation["buy"]:
                lots.append({
                    "date": pd.Timestamp(operation["date"]),
                    "volume": int(operation["volume"]),
                    **({"available_same_day":True} if operation.get("available_same_day") else {}),
                })
                continue

            remaining_to_sell = int(operation["volume"])
            updated_lots = []
            for lot in lots:
                lot_volume = int(lot["volume"])
                if remaining_to_sell > 0:
                    sold_from_lot = min(lot_volume, remaining_to_sell)
                    lot_volume -= sold_from_lot
                    remaining_to_sell -= sold_from_lot
                if lot_volume > 0:
                    updated_lots.append({**lot, "volume": lot_volume})
            lots = updated_lots
        cached = tuple(
            (lot["date"], lot["volume"], bool(lot.get("available_same_day"))) for lot in lots
        )
        if len(self._remaining_lots_cache) >= 2048:
            self._remaining_lots_cache.clear()
        self._remaining_lots_cache[cache_key] = cached
        return [
            {"date": lot_date, "volume": lot_volume, **({"available_same_day":True} if listed else {})}
            for lot_date, lot_volume, listed in cached
        ]

    def get_sellable_volume(self, stock, date: pd.Timestamp) -> int:
        held_volume = int(self.transactions.at[stock, "volume"])
        if held_volume <= 0:
            return 0
        if self.settlement_mode == "t+0":
            return held_volume

        sale_day = pd.Timestamp(date).normalize()
        return sum(
            int(lot["volume"])
            for lot in self._remaining_lots(stock, sale_day)
            if pd.Timestamp(lot["date"]).normalize() < sale_day or lot.get("available_same_day")
        )

    def can_close_position(self, stock, date: pd.Timestamp) -> bool:
        return self.get_sellable_volume(stock, date) > 0

    def setperiod(self, start_date, end_date):
        self.start_date = (
            pd.Timestamp(start_date) if start_date is not None else None
        )
        self.end_date = (
            pd.Timestamp(end_date) if end_date is not None else None
        )

        if (
                self.start_date is not None
                and self.end_date is not None
                and self.start_date > self.end_date
        ):
            raise ValueError("start_date must not be after end_date")

    def settimespan(self, timespan: str | None):
        self.timespan = timespan

        if timespan is not None:
            self.startdate = Helper.period_start(timespan)

    ##setting cash
    def initialize(self,refresh=False):
        has_dates = (
                self.start_date is not None
                and self.end_date is not None
        )

        if self.timespan is None and not has_dates:
            raise ValueError(
                "timespan or both start_date and end_date are required"
            )
        self.operation_records = []
        self._operation_records_by_stock = {}
        self._remaining_lots_cache = {}
        # pyrefly: ignore [bad-assignment]
        self.operations = self.operations.iloc[0:0].copy()
        for stock in self.stocks:
            stock.initialize(timespan=self.timespan,start_date = self.start_date, end_date = self.end_date, refresh=refresh)
            self.transactions.loc[stock] = [0.0, 0, pd.Timestamp.today().normalize(), 0.0, 0.0]
        seen = set()
        unique_indexes = []
        for stock in self.stocks:
            for index_stock in stock.related_index:
                if id(index_stock) not in seen:
                    seen.add(id(index_stock))
                    unique_indexes.append(index_stock)
        for index_stock in unique_indexes:
            index_stock.initialize(timespan=self.timespan, start_date = self.start_date, end_date = self.end_date,refresh=refresh)
        self.indexstock = unique_indexes
        if self.start_date is not None and self.end_date is not None:
            effective_start = self.start_date
            effective_end = self.end_date
        else:
            effective_start = self.startdate
            effective_end = None
        valid_date = set()
        for stock in self.stocks:
            required = stock.data[["Open","High","Low","Close","Volume"]]
            valid_rows = stock.data.loc[required.notna().all(axis=1)]
            for date in valid_rows.index:
                if date < effective_start:
                    continue
                if effective_end is not None and date > effective_end:
                    continue
                valid_date.add(date)
        self.all_dates = sorted(valid_date)
        if not self.all_dates:
            raise ValueError("No trading dates available")

    def setcash(self, cash):
        self.cash = cash
        self.initialcash = cash

    def getprofit(self, date: pd.Timestamp):
        return self.equity_curve.loc[date, "profit"]

    def getposition_value(self, date: pd.Timestamp):
        return self.equity_curve.loc[date, "position_value"]

    def getportfolio_value(self, date: pd.Timestamp):
        return self.equity_curve.loc[date, "portfolio_value"]
    ##todo: check portfolio logic
    def buy(self, stock, volume: int, price: float, date: pd.Timestamp, show=False, attribution=None) -> bool:
        volume = int(volume)
        quoted_price = float(price)
        if volume <= 0 or quoted_price <= 0:
            return False
        price = quoted_price * (1 + self.slippage)
        gross_cost = volume * price
        commission = self.commission * gross_cost
        if self.cash + 1e-9 < gross_cost + commission:
            return False
        commission = self.commission * price * volume
        self.commissioncost += commission
        self.cash -= (price * volume + commission)
        sn = stock
        ## modifying transactions
        self._record_operation(self._operation_record({
            "name": stock.name,
            "date": date,
            "price": price,
            "volume": volume,
            "buy": True,
            "totalprice": price * volume,
        }, attribution=attribution))
        old_volume = self.transactions.at[sn, "volume"]
        old_price = self.transactions.at[sn, "averageprice"]
        self.transactions.at[sn, "volume"] = old_volume + volume
        self.transactions.at[sn, "averageprice"] = (
            old_price * old_volume + gross_cost + commission
        ) / (old_volume + volume)
        self.transactions.at[sn, "date"] = date
        name = stock.name
        actualdate = date
        if show:
            print(f"Buy {name} at {actualdate}, {volume} in price {price}, total price {volume * price + commission}")
            print(self.totalprofit)
        stock.addvolume(volume)
        return True

    def sell(
        self,
        stock,
        date: pd.Timestamp,
        price: float,
        volume: int,
        show=False,
        sellable_volume: int | None = None,
        setbackvolume: int = 100,
        attribution=None,
    ) -> bool:
        volume = int(volume)
        quoted_price = float(price)
        if volume <= 0 or quoted_price <= 0:
            return False
        price = quoted_price * (1 - self.slippage)
        sn = stock
        if sellable_volume is None:
            sellable_volume = self.get_sellable_volume(stock, date)
        if volume > sellable_volume:
            if show:
                print("volume exceeds T+1 sellable volume")
            return False

        commission = self.commission * price * volume
        stamp_duty = self.stamp_duty * price * volume
        transaction_cost = commission + stamp_duty
        self.commissioncost += transaction_cost
        self.cash += (price * volume - transaction_cost)
        old_volume = self.transactions.at[sn, "volume"]
        old_price = self.transactions.at[sn, "averageprice"]
        realized = (price - old_price) * volume - transaction_cost
        self.total_realized_profit += realized
        self.transactions.at[sn, "realizedprofit"] = (
            self.transactions.at[sn, "realizedprofit"] + realized
        )
        self.transactions.at[sn, "volume"] = old_volume - volume
        if volume == old_volume:
            self.transactions.at[sn, "averageprice"] = 0
            self.transactions.at[sn, "unrealizedprofit"] = 0.0
            stock.attributes.pop("target_price", None)
        self._record_operation(self._operation_record({
            "name": stock.name,
            "date": date,
            "price": price,
            "volume": volume,
            "buy": False,
            "totalprice": -price * volume,
        }, attribution=attribution))
        name = stock.name
        actualdate = date
        if show:
            print(f"Sell {name} at {actualdate}, {volume} in price {price}, total price {volume * price}")
            print(f"Current profit{int(self.totalprofit)}, {int(self.cash)}remains")
        stock.addvolume(-volume)
        return True

    def reset(self):
        self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
            "totalprice": pd.Series(dtype="float64"),
        })
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"),
            "realizedprofit": pd.Series(dtype="float64"),
        })
        for stock in self.stocks:
            stock.held_volume = 0
            stock.attributes.clear()
        self.equity_curve = pd.DataFrame(columns=["cash", "position_value", "portfolio_value", "profit", "returnrate"])
        self.cash = self.initialcash
        self.totalprofit = 0
        self.total_realized_profit = 0.0
        self.commissioncost = 0
        self.operation_records = []
        self._operation_records_by_stock = {}
        self._remaining_lots_cache = {}
        self._equity_records = []
        self.dividend_ledger = None
        self._pending_bonus = {}
        self._share_awards = {}
        self.operations = self.operations.iloc[0:0].copy()

    def addstrategy(self, strategy):
        self.strategy.append(strategy)

    def getboughtdate(self, stock):
        return self.transactions.at[stock, "date"]

    def getboughtprice(self, stock):
        return self.transactions.at[stock, "averageprice"]

    def finalize_operations(self):
        self.operations = pd.DataFrame(
            self.operation_records,
            columns=[
                "name",
                "date",
                "price",
                "volume",
                "buy",
                "totalprice",
                "strategy_id",
                "strategy_name",
                "strategy_version",
                "signal_id",
                "order_id",
                "execution_id",
                "order_phase",
                "reason",
            ],
        )
        return self.operations

    def record_equity(self, date, defer_frame: bool = False):
        date = pd.Timestamp(date)
        position_value = 0.0
        unrealized_profit = 0.0
        for stock in self.stocks:
            volume = stock.held_volume
            if volume <= 0:
                continue
            close = stock.latest_price("Close", date)
            if pd.isna(close):
                continue
            averageprice = float(
                self.transactions.at[stock, "averageprice"]
            )
            unrealized = (close - averageprice) * volume
            self.transactions.at[stock, "unrealizedprofit"] = unrealized
            position_value += close * volume
            unrealized_profit += unrealized
        pending_value, pending_basis = self.pending_bonus_value(date)
        position_value += pending_value
        unrealized_profit += pending_value - pending_basis
        realized_profit = self.total_realized_profit
        self.totalprofit = realized_profit + unrealized_profit
        portfolio_value = self.cash + position_value + self.dividend_receivable
        row = [
            self.cash,
            position_value,
            portfolio_value,
            portfolio_value - self.initialcash,
            (portfolio_value - self.initialcash) / self.initialcash if self.initialcash else 0.0,
        ]
        if defer_frame:
            self._equity_records.append((date, *row))
        else:
            self.equity_curve.loc[date] = row
        return

    def flush_equity_curve(self):
        """Materialize deferred daily rows once, outside the simulation loop."""
        if not self._equity_records:
            return self.equity_curve
        records = self._equity_records
        self.equity_curve = pd.DataFrame(
            [record[1:] for record in records],
            index=pd.DatetimeIndex([record[0] for record in records]),
            columns=[
                "cash",
                "position_value",
                "portfolio_value",
                "profit",
                "returnrate",
            ],
        )
        self._equity_records = []
        return self.equity_curve

