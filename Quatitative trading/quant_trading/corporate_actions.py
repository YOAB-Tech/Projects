"""Populate separate raw TuShare bars, action snapshots and adjustment factors.

Use the existing configured provider credential; never copy the key into logs.
The caller chooses the universe/date range, and retries skip intact cached data.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

from fool.core import corporate_actions as actions
from fool.core.Stock import Stock, tushare_pro, _tushare_token
from quant_trading import config


def sync_one(stock, pro, start, end):
    stock.update(start, end, pro=pro)
    if stock.data is None or stock.data.empty:
        raise ValueError("No verified raw bars in requested range")
    actual = stock.data.loc[:pd.Timestamp(end)]
    if actual.empty:
        raise ValueError("No verified raw bars through requested date")
    if not stock.is_index:
        code = actions.canonical_symbol(stock.symbol)
        snapshot = actions.sync_metadata(stock, pro, end)
        return {"symbol": code, "bars":len(actual), "events":len(snapshot.events), "through":snapshot.through}
    return {"symbol":stock.symbol, "bars":len(actual), "events":None, "through":str(actual.index.max().date())}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start",required=True,help="First raw date (YYYY-MM-DD; >=2000)")
    parser.add_argument("--end",default=actions.today_china())
    parser.add_argument("--symbols",nargs="+",help="Configured names or exchange-qualified symbols. Omit for configured stocks and benchmarks.")
    parser.add_argument("--database",type=Path,default=config.DATABASE_PATH)
    args=parser.parse_args(argv)
    first,last=actions.iso(args.start),actions.iso(args.end)
    if first<actions.COVERAGE_START or first>last or last>actions.today_china():
        parser.error("Invalid date range")
    # Studio registry incorporates user-added symbols while preserving existing DB keys.
    from studio import instruments
    products = instruments.symbols()
    all_items = {**products, **config.INDEX_DICTIONARY}
    if args.symbols:
        picked=[]
        for value in args.symbols:
            if value in all_items:
                picked.append(value)
                continue
            code = value.upper().replace(".SS",".SH")
            matches=[key for key,symbol in all_items.items() if symbol.upper().replace(".SS",".SH")==code]
            if len(matches)!=1:
                parser.error(f"Unknown or ambiguous configured instrument: {value}")
            picked.extend(matches)
    else:
        picked=list(all_items)
    pro=tushare_pro()
    secret=_tushare_token()
    failures=[]
    for i,key in enumerate(dict.fromkeys(picked),1):
        stock=Stock(index=all_items[key],name=key,databasename=args.database,provider="tushare",is_index=key in config.INDEX_DICTIONARY)
        try:
            result=sync_one(stock,pro,first,last)
            print(f"[{i}/{len(picked)}] {result}",flush=True)
        except Exception as error:
            # Never forward arbitrary upstream strings; our adapters provide safe errors.
            failures.append(key)
            print(f"[{i}/{len(picked)}] {stock.symbol}: FAILED ({type(error).__name__}) {str(error).replace(secret, '[REDACTED]')[:180]}",flush=True)
        finally:
            stock.conn.close()
    print(f"Completed {len(picked)-len(failures)}/{len(picked)}. Failed: {failures}",flush=True)
    return 1 if failures else 0


if __name__=="__main__":
    raise SystemExit(main())
