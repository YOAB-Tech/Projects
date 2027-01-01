"""Market-data checks for research downloads, separate from order execution."""

import numpy as np
import pandas as pd

from fool.core.Stock import Stock


class ResearchStock(Stock):
    """Request gaps only on observed sessions, inside the instrument's history."""

    sessions = None

    def _missing_ranges(self, start_date, end_date):
        ranges = super()._missing_ranges(start_date, end_date)
        if self.sessions is None or self.data is None or self.data.empty:
            return ranges
        dates = self.data.index
        start = max(dates.min(), pd.Timestamp(start_date)) if start_date is not None else dates.min()
        end = min(dates.max(), self._last_completed_date())
        if end_date is not None:
            end = min(end, pd.Timestamp(end_date))
        observed = self.sessions[(self.sessions >= start) & (self.sessions <= end)]
        missing = observed.difference(dates)
        if not missing.empty:
            # Coalesce adjacent missing sessions for range requests. Do not
            # manufacture a bar when the provider confirms no trading.
            positions = observed.get_indexer(missing)
            for gap in np.split(missing.to_numpy(), np.flatnonzero(np.diff(positions) > 1) + 1):
                ranges.append((pd.Timestamp(gap[0]), pd.Timestamp(gap[-1])))
        return sorted(ranges)

    def _fetch_range(self, first, last, **kwargs):
        if self.provider != "yfinance" or self.data is None or self.data.empty:
            return super()._fetch_range(first, last, **kwargs)
        # Check adjusted prices on the nearest cached session before merging.
        before = self.data.index[self.data.index < first]
        after = self.data.index[self.data.index > last]
        left = before.max() if len(before) else first
        right = after.min() if len(after) and after.min() <= self._last_completed_date() else last
        prices = super()._fetch_range(left, right, **kwargs)
        if prices.empty:
            return prices
        overlap = prices.index.intersection(self.data.index)
        if not np.allclose(prices.loc[overlap, "Close"], self.data.loc[overlap, "Close"],
                           rtol=1e-5, atol=1e-5):
            raise ValueError(f"Yahoo revised adjusted prices for {self.symbol}. "
                             "Use Refresh Data in Dataset Explorer to refresh full history.")
        return prices.loc[first:last]

    def update(self, start_date, end_date=None, **kwargs):
        updated = super().update(start_date, end_date, **kwargs)
        if self.sessions is not None and self.data is not None and not self.data.empty:
            missing = self._missing_ranges(start_date, end_date)
            internal = [(a, b) for a, b in missing if self.data.index.min() < a < self.data.index.max()]
            if internal:
                warning = (f"{self.symbol} has {len(internal)} unresolved price gap(s) "
                           f"starting {internal[0][0].date()}. Possible suspension or missing provider data.")
                self.refresh_warnings.append(warning)
                print(f"[Market data] {warning}", flush=True)
        return updated


def prepare_calendar(products):
    sessions = pd.DatetimeIndex([])
    for stock in products:
        if stock.checkpoint:
            stock.checkpoint()
        if stock.loadfromdatabase() and stock._uses_china_sessions:
            sessions = sessions.union(stock.data.index)
    for stock in products:
        if stock._uses_china_sessions:
            stock.sessions = sessions
