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

session = requests.Session(impersonate='chrome')
## Todo: elaborate and note down all strategy aimed to be implemented in Strategy.md
#=================================helper function=============================
class Helper:
    def period_start(self,period:str,end_date = None):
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
    def volumetransformation(self,volume,ratio):
        return max((volume*ratio) // 100, 1)


stockdic = {} ##stock dic record all stock name and corresponding index or the index name and the corresponding index
stocks = ['601138.SS', '601600.SS','002475.SZ','000988.SZ','603920.SS']
stockdic['gyfl'] = stocks[0]
stockdic['zgly'] = stocks[1]
stockdic['lxjm'] = stocks[2]
stockdic['hgkj'] = stocks[3]
stockdic['sydl'] = stocks[4] ##initializing stocks
stockrelation = {}
for i in stockdic.keys():
    stockrelation[i] = ['szzs','szcz']
stockrelation['gyfl'].append('cybz')
stockrelation['lxjm'].append('cybz')
stockrelation['hgkj'].append('cybz')
stockrelation['sydl'].append('cybz')
stockindex = ['szzs', 'szcz', 'kczj', 'cybz']
stockdic.update({'szzs': '000001.SS','szcz': '399001.SZ','kczj':'000680.SS','cybz':'399006.SZ'})
conn = sqlite3.connect('stocks.db')
wdict = {"macd": 0.4,"devour":0.3,"ma":0.1,"buylow":0.3}
##class stock, take real name in
class Stock: ##TODO: check index calculation process, and add more needed indexes into consideration
    def __init__(self,name:str,data = None):
        self.data = data
        self.name = name
        self.buyindicator = 0
        self.sellindicator = 0
        self.related_index = stockrelation[self.name]
    def committodatabase(self):
        self.data.to_sql(self.name,conn,if_exists='replace',index = True, index_label="Date")
        conn.commit()
    def download(self,timespan):##imput the string of time span, ##download new data (purely)
        data = yf.download(
            stockdic[self.name],
            period=timespan,
            multi_level_index=False,
            auto_adjust=True,
            progress=True,session = session)
        if data is None or data.empty:
            raise RuntimeError(f'Stock {self.name} not available')
        self.data = data.sort_index()
    def loadfromdatabase(self): ##load the stock data from stock.db, return False if there's now existing corresponding table
        table_exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",(self.name,)).fetchone()
        if table_exists is None:
            return False
        data = pd.read_sql_query(
            f'SELECT * FROM {self.name}',
            conn,
            parse_dates = ["Date"],
            index_col = "Date",
        )
        if data.empty:
            return False
        self.data = data.sort_index()
        return True
    def update(self,start_date ):  ##handle the case where the data is stale
        if not self.loadfromdatabase():
            return False
        latest_date = self.data.index.max()
        earliest_date= self.data.index.min()
        changed = False
        next_date = latest_date + pd.Timedelta(days=1)
        today = pd.Timestamp.today().normalize()
        forwarddata = pd.DataFrame()
        if next_date<=today:
            new_data = yf.download(
                stockdic[self.name],
                start=next_date,
                end=(today + pd.Timedelta(days=1)),
                multi_level_index=False,
                auto_adjust=True,
                progress=False,
                session=session,
            )
            if not new_data.empty:
                new_data = new_data[new_data.index > latest_date]
                if not new_data.empty:
                    self.data = pd.concat([self.data,new_data]).sort_index()
                changed = True
        startdate = pd.Timestamp(start_date)
        if startdate < earliest_date:
            forwarddata = yf.download(
                stockdic[self.name],
                start=startdate,
                end=earliest_date,
                multi_level_index=False,
                auto_adjust=True,
                progress=False,
                session=session,
            )
            if not forwarddata.empty:
                forwarddata = forwarddata[forwarddata.index < earliest_date]
                if not forwarddata.empty:
                    self.data = pd.concat([self.data,forwarddata]).sort_index()
                changed = True
        return changed
    def calculateallIndex(self,macd = [10,23,8],ma = [5,20],vma = [5,20],start_timestamp = None, warmup = 200):
        self.data = self.data.sort_index()
        if start_timestamp is None:
            start_pos = 0
        else:
            start_time = pd.Timestamp(start_timestamp)
            start_pos = self.data.index.searchsorted(start_time,side = "left")
        if start_pos >= len(self.data):
            return self.data.iloc[0:0].copy()
        calculation_start = max(0,start_pos-warmup)
        calculation_data = self.data.iloc[calculation_start:].copy()
        close = calculation_data["Close"]
        volume =calculation_data["Volume"]
        #===================================MA and VMA calculation=================================
        for i in ma:
            calculation_data[f"MA{i}"] = close.rolling(window = i).mean()
        for i in vma:
            calculation_data[f"VMA{i}"] = volume.rolling(window = i).mean()
        #===================================MACD calculation========================================
        if len(macd)!=3:
            raise ValueError("MACD requires 3 factors")
        ema_fast = close.ewm(span = macd[0], adjust = False).mean()
        ema_slow = close.ewm(span = macd[1], adjust = False).mean()
        dif = ema_fast - ema_slow
        dea = dif.ewm(span = macd[2], adjust = False).mean()
        calculation_data["DIF"] = dif
        calculation_data["DEA"] = dea
        calculation_data["MACD"] = 2 * (dif-dea)
        calculation_data["goldencross"] = (
        (dif > dea) & (dif.shift(1) <= dea.shift(1))
        )
        calculation_data["deadcross"] = (
        (dif < dea) & (dif.shift(1) >= dea.shift(1))
        )
        for column in ("goldencross", "deadcross"):
            if column in self.data.columns:
                self.data[column] = (
                    self.data[column]
                    .fillna(False)
                    .astype(bool)
                )
        calculation_data["Daily_pct_change"]= round((calculation_data["Close"]- calculation_data["Close"].shift(1))/calculation_data["Close"].shift(1),2)
##=============================monthly flunctuation pct calculation==============================#
        calculation_data["Monthly_pct_change"] = round((calculation_data["Close"]- calculation_data["Close"].shift(30))/calculation_data["Close"].shift(30),2)
        calculation_data["Weekly_pct_change"] = round((calculation_data["Close"] - calculation_data["Close"].shift(7))/calculation_data["Close"].shift(7),2)
##=============================syncing==================================================
        result = calculation_data.iloc[start_pos-calculation_start:].copy()
        for column in result.columns:
            self.data.loc[result.index,column] = result[column]
        return result

## Operation
## take paremeters and do stimulation
class Operation:
    def __init__(self, port: list[Stock], timespan: str, money: int, factorusage : list[str], weightdict :dict,
                 stop = 0.92, target = 1.15, macd = [0.1,0.5], ma_calculation = (5,20),
                 macd_calculation = (10,23,8), vma_calculation = (5,20), sizer_adjustment = 0.5, buy_low_gauge = 5, target_selling_ratio = 0.6):
        self.port = port
        self.timespan = timespan## such as "macd" : 0, "upsell": 15, "downsell": 15
        self.money = money
        self.indexs = () ##record all indexs data needed in a list
        self.indexsdata = [] ##passing stock object in it
        self.initial_money = money
        self.start_date = Helper.period_start(timespan)
        self.macd = macd
        self.weight = None
        self.weightdict = weightdict
        self.price_flunctuating_scope = None
        self.ma_calculation = list(ma_calculation)
        self.vma_calculation = list(vma_calculation)
        self.targetsell = target_selling_ratio
        self.buy_low_gauge  = buy_low_gauge
        self.macd_calculation = list(macd_calculation)
        self.sizer_adjustment = sizer_adjustment
        self.factorusage = factorusage
         ## stockname: indicators for operations
        self.target = target
        self.stop = stop
        self.equity_curve = pd.DataFrame(columns=["cash","position_value","portfolio_value","profit",]) ##record the panorama of trades
        self.totalprofit = 0 ##totalprofit
        self.transactions = pd.DataFrame({
            "averageprice": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "unrealizedprofit": pd.Series(dtype="float64"), ##flunctuating profit
            "realizedprofit": pd.Series(dtype="float64"),##the profit obtained from selling
        })
        ## name as index, indicating bought average price and bought v newest bought date, and totalprofit for each stock
        self.operations = pd.DataFrame({
            "name": pd.Series(dtype="object"),
            "date": pd.Series(dtype="datetime64[ns]"),
            "price": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="int64"),
            "buy": pd.Series(dtype="bool"),
            "totalprice": pd.Series(dtype="float64"),
        })
        ##dataframe storing comprehensive transaction details
    def initialize(self): ##Todo:check initialization for indexs needed
        for stock in self.port:
            loaded = stock.loadfromdatabase()
            if loaded:
                stock.update(start_date=self.start_date)
                indicator_columns = [
                    "DIF",
                    "DEA",
                    "MACD",
                    "goldencross",
                    "deadcross",
                    *[f"MA{window}" for window in self.ma_calculation],
                    *[f"VMA{window}" for window in self.vma_calculation],
                ]
                if not set(indicator_columns).issubset(stock.data.columns):
                    stock.calculateallIndex(macd=self.macd_calculation, ma=self.ma_calculation,
                                            vma=self.vma_calculation)
                    stock.committodatabase()
                else:
                    missing_rows = stock.data[indicator_columns].isna().any(axis=1)
                    if missing_rows.any():
                        first_missing_date = stock.data.index[missing_rows][0]
                        stock.calculateallIndex(
                            macd=self.macd_calculation,
                            ma=self.ma_calculation,
                            vma=self.vma_calculation,
                            start_timestamp=first_missing_date,
                            )
                    stock.committodatabase()
            else:
                stock.download(timespan=self.timespan)
                stock.calculateallIndex(macd = self.macd_calculation,ma = self.ma_calculation,vma = self.vma_calculation)
                stock.committodatabase()
            self.transactions.loc[stock.name] = [0.0,0,pd.Timestamp.today().normalize(),0.0,0.0]
        for index in self.indexs:
            index_stock = Stock(index)
            loaded = index_stock.loadfromdatabase()
            if loaded:
                index_stock.update(self.start_date)
            else:
                index_stock.download(timespan=self.timespan)
            index_stock.calculateallIndex()
            index_stock.committodatabase()
            self.indexsdata.append(index_stock)
        stockname = [st.name for st in self.port]
        all_date = pd.Index(
            sorted({
                date
                for stock in self.port
                for date in stock.data.index
                if date >= self.start_date
            }),
            name="date",
        )
        self.weight = pd.DataFrame(
            0,
            index=all_date,
            columns=stockname, ##if weight > 0 buy, if weight < 0: sell
            dtype="float64",
        ) ##initializing weight
        self.price_flunctuating_scope = pd.DataFrame(
            data = {"stop":self.stop, "target": self.target},
            index = [stockname],
            columns = ["stop","target"],
            dtype = "float64",
        )
            ## initialize transactions dataframe, add more attributes later
    def buy(self, chosenstock: Stock,date: int, price: float, volume: int) -> bool:
        if volume == 0:
            return False
        if self.money < price * volume:
            print("run out of money")
            return False
        self.money -= price*volume
        self.totalprofit -= price*volume
        sn = chosenstock.name
        ## modifying transactions
        newrow = {"name": chosenstock.name,"date" : chosenstock.data.index[date],"price" : price,"volume" : volume,"buy" : True}
        self.operations = pd.concat([self.operations,pd.DataFrame([newrow])],ignore_index = True)
        lastindex = self.operations.index[-1]
        self.operations.loc[lastindex,"totalprice"] = price*volume
        old_volume = self.transactions.loc[sn,"volume"]
        old_price = self.transactions.loc[sn,"averageprice"]
        self.transactions.loc[sn,"volume"] +=volume
        self.transactions.loc[sn,"averageprice"] = (old_price*old_volume+price*volume) / (old_volume+volume)
        self.transactions.loc[sn,"date"] = chosenstock.data.index[date]
        name = chosenstock.name
        actualdate = chosenstock.data.index[date]
        print(f"Buy {name} at {actualdate}, {volume} in price {price}, total price {volume*price}")
        print(self.totalprofit)
        return True
    def sell(self, chosenstock: Stock, date: int, price: float, volume: int) -> bool:
        if volume == 0:
            return False
        sn = chosenstock.name
        if volume > self.transactions.loc[sn,"volume"]:
            print("volume exceeds")
            return False
        self.money += price*volume
        self.totalprofit += price * volume
        newrow = {"name": chosenstock.name,"date" : chosenstock.data.index[date],"price" : price,"volume" : volume,"buy" : False}
        self.operations = pd.concat([self.operations,pd.DataFrame([newrow])],ignore_index = True)
        lastindex = self.operations.index[-1]
        self.operations.loc[lastindex, "totalprice"] = -price * volume
        old_volume = self.transactions.loc[sn,"volume"]
        old_price = self.transactions.loc[sn,"averageprice"]
        self.transactions.loc[sn,"realizedprofit"] += price*volume - old_price*volume
        self.transactions.loc[sn,"volume"] -=volume
        if volume == old_volume:
            self.transactions.loc[sn,"averageprice"] = 0
        name = chosenstock.name
        actualdate = chosenstock.data.index[date]
        print(f"Sell {name} at {actualdate}, {volume} in price {price}, total price {volume*price}")
        print(f"Current profit{int(self.totalprofit)}, {int(self.money)}remains")
        return True
    def prepare_closing_price(self,all_dates):
        closing_prices = pd.DataFrame({st.name:st.data['Close']
                                       for st in self.port})
        closing_prices = closing_prices.sort_index()
        closing_prices = closing_prices.reindex(all_dates).ffill()
        return closing_prices ##return a pd containing closing_prices only
    ##====================================== weight > 0: weight*self.money represents how much money would be used to purchase,
    # weight < 0: what's the proportion of current holding volume needed to be sold
    def calculateweight(self,date:pd.Timestamp): ##calculate the buying weight / selling weight for each stocks in every date possible
        macdindex = self.macd
        usage = self.factorusage
        all_dates = self.weight.index
        minimum_history = 34
        p = date
        interactive_list = {}
        for st in self.port:
            index_related = stockrelation[st.name]
            index_data_related = [p for p in self.indexsdata if p.name in index_related]
            realindex = st.data.index.get_loc(p)
            current = st.data.iloc[realindex]
            previous = st.data.iloc[realindex - 1]
            before_previous = st.data.iloc[realindex - 2]
            target_price = self.transactions.loc[st.name, "price"] * self.target
            stop_price = self.transactions.loc[st.name, "price"] * self.stop
            average_index_weekly_pctchange = round(sum([p.iloc[realindex,"Weekly_pct_change"] for p in index_data_related]) / len(index_data_related),2)
            weekly_pctchange = st.data.iloc[realindex,"Weekly_pct_change"]
            macd_signal = (
                    "macd" in self.factorusage
                    and previous["goldencross"]
                    and -self.macd[0] < previous["DIF"] < self.macd[0]
                    and before_previous["DEA"] < self.macd[1]  ##ensure the purchase is after a sudden golden cross
                    and before_previous["DIF"] < self.macd[1]
                    and previous["VMA{}".format(self.vma_calculation[0])] > previous[
                        "VMA{}".format(self.vma_calculation[1])]
                    and before_previous["VMA{}".format(self.vma_calculation[0])] <= before_previous[
                        "VMA{}".format(self.vma_calculation[1])]
                    and current["Open"] >= previous["Close"] * 0.99
            )
            devour_signal = (
                    "devour" in self.factorusage
                    and previous["Open"] <= before_previous["Low"]
                    and previous["Close"] >= before_previous["High"]
            )
            ma_signal = (  ##golden cross for MA
                    "ma" in self.factorusage
                    and previous["MA{}".format(self.ma_calculation[0])] >= previous[
                        "MA{}".format(self.ma_calculation[1])]
                    and before_previous["MA{}".format(self.ma_calculation[0])] <= before_previous[
                        "MA{}".format(self.ma_calculation[1])]
            )
            buylow_signal = (
                    "buylow" in self.factorusage
                    and weekly_pctchange < 0
                    and weekly_pctchange < self.buy_low_gauge * average_index_weekly_pctchange
            )
            weightcurrent = self.weight.loc[i, st.name]
            if macd_signal:
                weightcurrent += self.weightdict["macd"]
            if devour_signal:
                weightcurrent += self.weightdict["devour"]
            if ma_signal:
                weightcurrent += self.weightdict["ma"]
            if buylow_signal:
                weightcurrent += self.weightdict["buylow"]
            ##===============================selling dignal============================================
            if self.transactions.loc[st.name, "volume"] > 0 and i > self.transactions.loc[st.name, "date"]:
                reversed_devour_signal = (
                        previous["Open"] >= before_previous["High"]
                        and previous["Close"] <= before_previous["Low"]
                )
                macd_selling_signal = (
                        "macd" in self.factorusage
                        and previous["deadcross"]
                        and (previous["DEA"] < -self.macd[1] or previous["DEA"] > self.macd[1])
                )
                ma_selling_signal = (
                        "ma" in self.factorusage
                        and previous["MA{}".format(self.ma_calculation[0])] <= previous[
                            "MA{}".format(self.ma_calculation[1])]
                        and before_previous["MA{}".format(self.ma_calculation[0])] >= before_previous[
                            "MA{}".format(self.ma_calculation[1])]
                )
                if reversed_devour_signal:
                    weightcurrent -= self.weightdict["devour"]
                if macd_selling_signal:
                    weightcurrent -= self.weightdict["macd"]
                if ma_selling_signal:
                    weightcurrent -= self.weightdict["ma"]
                interactive_list[st] = weightcurrent
            self.weight.loc[i, st.name] = weightcurrent
        ##=================================================adjusting weight interactively
        adjustinglist = list(interactive_list.keys())
        fulfilled_stlist = []
        for st in interactive_list.keys():
            if st.data.loc[p, "Close"].shift(1) >= self.transactions.loc[st.name, "averageprice"] * self.sizer_adjustment:
                fulfilled_stlist.append = (st,round((st.data.loc[p,"Close"].shift(1) - self.transactions.loc[st.name, "averageprice"])/ self.transactions.loc[st.name,"averageprice"],2))
        num = len(fulfilled_stlist)
        availablemoney = 0
        for st in adjustinglist:
            if st.data.loc[p,"Close"].shift(1) < self.transactions.loc[st.name,"averageprice"]:
                self.weight.loc[p,st.name] = self.sizer_adjustment * -1
                sellingvolume = Helper.volumetransformation(volume = self.transactions.loc[st.name,"volume"],ratio = self.weight.loc[p,st.name])
                availablemoney = availablemoney + sellingvolume*st.data.loc[p,"Open"]
        profit_pct_list = [st[1] for st in fulfilled_stlist]
        pctsum = sum(profit_pct_list)
        profit_pct_dict = {}
        for st in fulfilled_stlist:
            profit_pct_dict[st[0]] = round((availablemoney * round(st[1]/pctsum,2)) / self.money,2)
        for key in profit_pct_dict.keys():
            self.weight.loc[p,key.name] += profit_pct_dict[key]
                #todo:fulfilling calculate weight
            #todo:add another strategy written in strategy.md
            ##calculating independent weight

    ##======================================================Strategy functions=======================================
    ##read the factor and execute it to get the corresponding data
    def readandexecute(self):
        all_dates = sorted({
            current_date
            for stock in self.port
            for current_date in stock.data.index
            if current_date >= self.start_date
        })
        minimum_history = 34
        for i in all_dates:
            self.calculateweight()
            for st in self.port:
                if i not in st.data.index:
                    continue
                st.data = st.data.sort_index()
                ##rl --> real index ( im too lazy to change i to date)
                rl = st.data.index.get_loc(i)
                current_weight = self.weight.iloc[rl,st.name]
                if rl < minimum_history:
                    continue
                row = st.data.iloc[rl]
                previous = st.data.iloc[rl-1]
                before_previous = st.data.iloc[rl-2]
    ##===============buy operation===================================
                if current_weight > 0:
                    entry_price = row[open]
                    volume = int(max(self.money//len(self.port), self.money*current_weight) / entry_price) //100
                    if volume > 0:
                        self.buy(st,rl,entry_price,volume)
    ##================sell determination====================================
                if self.transactions.loc[st.name,"volume"] > 0 and i > self.transactions.loc[st.name,"date"]: ## if price > the average price of the holding price then sold all
                    boughtprice = self.transactions.loc[st.name,"averageprice"]
                    targetratio = self.price_flunctuating_scope.loc[st.name,"target"]
                    targetprice = boughtprice * targetratio
                    stopprice = boughtprice * self.price_flunctuating_scope.loc[st.name,"stop"]
                    volume = self.transactions.loc[st.name,"volume"]
                    high = row["High"]
                    low = row["Low"]
                    open_price = row["Open"]
                    lots = int(volume)
                    targetsellingvolume = Helper.volumetransformation(volume= lots,ratio=self.targetsell)
                    partiallots = max(1, int(lots)) if lots else 0
                    if current_weight < 0:
                        sellvolume = Helper.volumetransformation(volume = lots,ratio = abs(current_weight))
                        self.sell(st,rl,open_price,sellvolume)
                    if open_price <= stopprice:
                        self.sell(st,rl,open_price,lots)
                    elif low <= stopprice:
                        self.sell(st,rl,stopprice,lots)
                    elif open_price >= targetprice:
                        if partiallots > 0:
                            self.sell(st,rl,open_price,partiallots)
                            self.price_flunctuating_scope.loc[st.name,"stop"] = self.price_flunctuating_scope.loc[st.name,"stop"]*targetratio
                            self.price_flunctuating_scope.loc[st.name,"target"] = targetratio **2
                    elif high >= targetprice:
                        if partiallots > 0:
                            self.sell(st,rl,targetprice,partiallots)
                            self.price_flunctuating_scope.loc[st.name,"stop"] = self.price_flunctuating_scope.loc[st.name,"stop"]*targetratio
                            self.price_flunctuating_scope.loc[st.name,"target"] = targetratio **2
    ##==================calculating position value=============================
            ##Todo: optimize the logic of showing results
            position_value = 0.0
            for st in self.port:
                shares = self.transactions.loc[st.name,"volume"]
                close = st.data["Close"].loc[i,st.name]
                if pd.notna(close):
                    position_value += shares*close
                self.transactions.loc[st.name,"unrealizedprofit"] = shares*close - self.transactions.loc[st.name,"averageprice"]*shares
            portfolio_value = position_value+self.money
            self.equity_curve.loc[i] = [
                self.money,
                position_value,
                portfolio_value,
                portfolio_value-self.initial_money,
            ]
        monthly_cumulative_profit = self.equity_curve["profit"].resample("ME").last()
        monthly_profit = monthly_cumulative_profit.diff()
        monthly_profit.iloc[0] = monthly_cumulative_profit.iloc[0]
        print(monthly_profit)
        print(self.transactions)
    ##Todo: better write a subclass for showing results and all stuff( less priority)
    def showresult(self):
        fig, ax = plt.subplots(figsize=(12,6))
        ax.plot(
            self.equity_curve.index,
            self.equity_curve["portfolio_value"],
            label = "Portfolio Value",
        )
        ax.plot(
            self.equity_curve.index,
            self.equity_curve["cash"],
            label = "Cash",
        )
        ax.plot(
            self.equity_curve.index,
            self.equity_curve["profit"],
            label = "Profit",
        )
        ax.set_title("Portfolio perfomance")
        ax.set_xlabel("Date")
        ax.set_ylabel("Value")
        ax.legend()
        plt.tight_layout()
        plt.show()
    def showstock(self,chosenstock):
        name = chosenstock.name if hasattr(chosenstock,"name") else chosenstock.name
        fig, ax = plt.subplots(figsize=(12,6))
        operations = self.operations[
            self.operations["name"] == name
        ].copy()
        if operations.empty:
            print(f"No operations for {name}")
            return
        buys = operations[operations["buy"]]
        sells = operations[~operations["buy"]]
        ax.scatter(
            buys["date"],
            buys["price"],
            marker="^",
            color="green",
            label="Buy",
        )
        ax.scatter(
            sells["date"],
            sells["price"],
            marker="v",
            color="red",
            label="Sell",
        )
        ax.set_title(f"Buys and sells for {name}")
        ax.set_xlabel("Date")
        ax.set_ylabel("Price")
        ax.tick_params(axis="x", rotation=45)
        ax.grid(alpha=0.3)
        ax.legend()
        plt.tight_layout()
        plt.show()

def backtest():
    tradable_names = ['gyfl', 'zgly', 'lxjm', 'hgkj', 'sydl']
    teststocklist = [Stock(name) for name in tradable_names]
    teststrategy = Operation(teststocklist,"2y",100000,["macd","devour","ma"],stop = 0.95,target=1.5) ##modify timespan, buying, selling, and signal logic
    teststrategy.initialize()
    teststrategy.readandexecute()
    teststrategy.showresult()
    teststrategy.showstock(Stock("zgly"))

##Todo: Write different stimulation and backtest, change the paremeters so we can find the most profitable Strategy


if __name__ == "__main__":
    backtest()









