import math
from itertools import combinations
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
    @staticmethod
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
    @staticmethod
    def volumetransformation(volume,ratio):
        return max(((volume*ratio) // 100)*100, 1)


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
        self.related_index = stockrelation.get(self.name,[])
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
    def \
            update(self,start_date ):  ##handle the case where the data is stale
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
        for p in ma:
            calculation_data[f"MA{p}"] = close.rolling(window = p).mean()
        for p in vma:
            calculation_data[f"VMA{p}"] = volume.rolling(window = p).mean()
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

##=========================================class portfolio==============================
class Portfolio:
    def __init__(self):
        self.stocks = None
        self.positions = None
        self.transactions = None
    def addstock(self,sts: list[Stock]):
        self.stocks = sts
##==========================================class strategy==================================
class Strategy:
    def __init__(self,name):
        self.name = name


##==========================================================================================
## Operation
## take paremeters and do stimulation
class Operation:
    def __init__(self, port: list[Stock], timespan: str, strategy ,weightdict: dict,
                 stop = 0.92, target = 1.15, macd = [0.1,0.5], ma_calculation = (5,20),
                 macd_calculation = (10,23,8), vma_calculation = (5,20), sizer_adjustment = 0.5, buy_low_gauge = 5, target_selling_ratio = 0.6):
        self.port = port
        self.timespan = timespan## such as "macd" : 0, "upsell": 15, "downsell": 15
        self.money = 0
        self.indexs = sorted({
            related
            for related_indexes in stockrelation.values()
            for related in related_indexes
        }) ##record all indexs data needed in a list
        self.indexsdata = [] ##passing stock object in it
        self.initial_money = 0
        self.start_date = Helper.period_start(timespan)
        self.macd = macd
        self.weight = None
        self.weightdict = weightdict ##todo: refine the structure
        self.price_flunctuating_scope = None
        self.ma_calculation = list(ma_calculation)
        self.vma_calculation = list(vma_calculation)
        self.targetsell = target_selling_ratio
        self.buy_low_gauge  = buy_low_gauge
        self.macd_calculation = list(macd_calculation)
        self.sizer_adjustment = sizer_adjustment
        self.strategy = strategy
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
    def addcash(self,money: int):
        self.money += money
        self.initial_money += money
    def addstrategy(self,strategy):
        self.strategy.append(strategy)
    def initialize(self): ##Todo:check initialization for indexs needed
        self.indexsdata.clear()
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
            index = stockname,
            columns = ["stop","target"],
            dtype = "float64",
        )
            ## initialize transactions dataframe, add more attributes later
    def buy(self, chosenstock: Stock,date: int, price: float, volume: int, show = False) -> bool:
        old_volume = self.transactions.loc[chosenstock.name,"volume"]
        if old_volume == 0:
            self.price_flunctuating_scope.loc[chosenstock.name,["stop","target"]] = [
                self.stop,
                self.target,
            ]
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
        if show:
            print(f"Buy {name} at {actualdate}, {volume} in price {price}, total price {volume*price}")
            print(self.totalprofit)
        return True
    def sell(self, chosenstock: Stock, date: int, price: float, volume: int,show =False) -> bool:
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
        if show:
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
    def calculateweight(self,date): ##calculate the buying weight / selling weight for each stocks in every date possible
        macdindex = self.macd
        usage = self.strategy
        all_dates = self.weight.index
        minimum_history = 34
        p = date
        interactive_list = {}
        for st in self.port:
            if p not in st.data.index:
                continue
            index_related = stockrelation[st.name]
            index_data_related = [p for p in self.indexsdata if p.name in index_related]
            realindex = st.data.index.get_loc(p)
            if realindex < 2:
                continue
            current = st.data.iloc[realindex]
            previous = st.data.iloc[realindex - 1]
            before_previous = st.data.iloc[realindex - 2]
            related_changes = []
            for index_stock in self.indexsdata:
                if(
                    index_stock.name in index_related
                    and p in index_stock.data.index
                ):
                    change = index_stock.data.at[p,"Weekly_pct_change"]
                    if pd.notna(change):
                        related_changes.append(change)
            average_index_weekly_pctchange = (
                sum(related_changes) / len(related_changes)
                if related_changes else 0.0
            )
            weekly_pctchange = st.data.at[p,"Weekly_pct_change"]
            macd_signal = (
                    "macd" in self.strategy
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
                    "devour" in self.strategy
                    and previous["Open"] <= before_previous["Low"]
                    and previous["Close"] >= before_previous["High"]
            )
            ma_signal = (  ##golden cross for MA
                    "ma" in self.strategy
                    and previous["MA{}".format(self.ma_calculation[0])] >= previous[
                        "MA{}".format(self.ma_calculation[1])]
                    and before_previous["MA{}".format(self.ma_calculation[0])] <= before_previous[
                        "MA{}".format(self.ma_calculation[1])]
            )
            buylow_signal = (
                    "buylow" in self.strategy
                    and bool(related_changes)
                    and weekly_pctchange < 0
                    and weekly_pctchange < self.buy_low_gauge * average_index_weekly_pctchange
            )
            weightcurrent = self.weight.loc[p, st.name]
            if macd_signal:
                weightcurrent += self.weightdict["macd"]
            if devour_signal:
                weightcurrent += self.weightdict["devour"]
            if ma_signal:
                weightcurrent += self.weightdict["ma"]
            if buylow_signal:
                weightcurrent += self.weightdict["buylow"]
            ##===============================selling dignal============================================
            if self.transactions.loc[st.name, "volume"] > 0 and p > self.transactions.loc[st.name, "date"]:
                reversed_devour_signal = (
                        "devour" in self.strategy
                        and previous["Open"] >= before_previous["High"]
                        and previous["Close"] <= before_previous["Low"]
                )
                macd_selling_signal = (
                        "macd" in self.strategy
                        and previous["deadcross"]
                        and (previous["DEA"] < -self.macd[1] or previous["DEA"] > self.macd[1])
                )
                ma_selling_signal = (
                        "ma" in self.strategy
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
            self.weight.loc[p, st.name] = weightcurrent
        ##=================================================adjusting weight interactively
        adjustinglist = list(interactive_list.keys())
        fulfilled_stlist = []
        for st in interactive_list.keys():
            position = st.data.index.get_loc(p)
            previousclose = st.data.iloc[position-1]["Close"]
            if previousclose >= self.transactions.loc[st.name, "averageprice"] * (1+self.sizer_adjustment):
                fulfilled_stlist.append((st,round((previousclose - self.transactions.loc[st.name, "averageprice"])/ self.transactions.loc[st.name,"averageprice"],2)))
        num = len(fulfilled_stlist)
        availablemoney = 0
        for st in adjustinglist:
            position = st.data.index.get_loc(p)
            previousclose = st.data.iloc[position-1]["Close"]
            if previousclose < self.transactions.loc[st.name,"averageprice"]:
                self.weight.loc[p,st.name] = self.sizer_adjustment * -1
                sellingvolume = Helper.volumetransformation(volume = self.transactions.loc[st.name,"volume"],ratio = abs(self.weight.loc[p,st.name]))
                availablemoney = availablemoney + sellingvolume*st.data.loc[p,"Open"]
        profit_pct_list = [st[1] for st in fulfilled_stlist]
        pctsum = sum(profit_pct_list)
        profit_pct_dict = {}
        rebalance_cash = self.money + availablemoney
        if fulfilled_stlist and pctsum > 0 and rebalance_cash > 0:
            for st in fulfilled_stlist:
                profit_pct_dict[st[0]] = round(
                    (availablemoney * round(st[1] / pctsum, 2))
                    / rebalance_cash,
                    2,
                )
        for key in profit_pct_dict.keys():
            self.weight.loc[p,key.name] += profit_pct_dict[key]
                #todo:fulfilling calculate weight
            #todo:add another strategy written in strategy.md
            ##calculating independent weight

    ##======================================================Strategy functions=======================================
    ##read the factor and execute it to get the corresponding data
    def run(self,show = False):
        all_dates = sorted({
            current_date
            for stock in self.port
            for current_date in stock.data.index
            if current_date >= self.start_date
        })
        minimum_history = 34
        closingprice = self.prepare_closing_price(all_dates)
        for d in all_dates:
            self.calculateweight(d)
            for st in self.port:
                if d not in st.data.index:
                    continue
                st.data = st.data.sort_index()
                ##rl --> real index ( im too lazy to change i to date)
                rl = st.data.index.get_loc(d)
                current_weight = self.weight.loc[d,st.name]
                if rl < minimum_history:
                    continue
                row = st.data.iloc[rl]
                previous = st.data.iloc[rl-1]
                before_previous = st.data.iloc[rl-2]
    ##===============buy operation===================================
                if current_weight > 0:
                    entry_price = row["Open"]
                    budget = min(self.money, max(self.money * current_weight, 0))
                    volume = int(budget // entry_price) //100 * 100
                    if volume > 0:
                        self.buy(st,rl,entry_price,volume,show = show)
    ##================sell determination====================================
                if self.transactions.loc[st.name,"volume"] > 0 and d > self.transactions.loc[st.name, "date"]: ## if price > the average price of the holding price then sold all
                    boughtprice = self.transactions.loc[st.name,"averageprice"]
                    targetratio = self.price_flunctuating_scope.loc[st.name,"target"]
                    targetprice = boughtprice * targetratio
                    stopprice = boughtprice * self.price_flunctuating_scope.loc[st.name,"stop"]
                    volume = self.transactions.loc[st.name,"volume"]
                    high = row["High"]
                    low = row["Low"]
                    open_price = row["Open"]
                    lots = int(volume)
                    if current_weight < 0:
                        sellvolume = Helper.volumetransformation(volume = lots,ratio = abs(current_weight))
                        self.sell(st,rl,open_price,sellvolume,show = show)
                        lots = self.transactions.loc[st.name,"volume"]
                        targetsellingvolume = min(lots,Helper.volumetransformation(volume= lots,ratio=self.targetsell))
                        if lots == 0:
                            continue
                    else:
                        targetsellingvolume = min(lots,Helper.volumetransformation(volume= lots,ratio=self.targetsell))
                    if open_price <= stopprice:
                        self.sell(st,rl,open_price,lots,show = show)
                    elif low <= stopprice:
                        self.sell(st,rl,stopprice,lots,show = show)
                    elif open_price >= targetprice:
                        if targetsellingvolume > 0:
                            sold = self.sell(st,rl,open_price,targetsellingvolume,show = show)
                            if sold and self.transactions.loc[st.name,"volume"] > 0:
                                self.price_flunctuating_scope.loc[st.name,"stop"] = self.price_flunctuating_scope.loc[st.name,"stop"]*targetratio
                                self.price_flunctuating_scope.loc[st.name,"target"] = targetratio **2
                    elif high >= targetprice:
                        if targetsellingvolume > 0:
                            sold = self.sell(st,rl,targetprice,targetsellingvolume,show = show)
                            if sold and self.transactions.loc[st.name,"volume"] > 0:    
                                self.price_flunctuating_scope.loc[st.name,"stop"] = self.price_flunctuating_scope.loc[st.name,"stop"]*targetratio
                                self.price_flunctuating_scope.loc[st.name,"target"] = targetratio **2
    ##==================calculating position value=============================
            ##Todo: optimize the logic of showing results
            position_value = 0.0
            for st in self.port:
                shares = self.transactions.loc[st.name,"volume"]
                close = closingprice.at[d,st.name]
                if pd.notna(close):
                    position_value += shares*close
                    self.transactions.loc[st.name,"unrealizedprofit"] = shares*close - self.transactions.loc[st.name,"averageprice"]*shares
            portfolio_value = position_value+self.money
            self.equity_curve.loc[d] = [
                self.money,
                position_value,
                portfolio_value,
                portfolio_value-self.initial_money,
            ]
        if show:
            maxprofit = max(self.equity_curve["profit"])
            monthly_cumulative_profit = self.equity_curve["profit"].resample("ME").last()
            monthly_profit = monthly_cumulative_profit.diff()
            monthly_profit.iloc[0] = monthly_cumulative_profit.iloc[0]
            print(monthly_profit)
            print(self.transactions)
            print(f"maxprofit:{maxprofit}")
        return self.equity_curve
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

def backtest(stop:float,target:float,strategy,showresult = False)->pd.DataFrame:
    tradable_names = ['gyfl', 'zgly', 'lxjm', 'hgkj', 'sydl']
    teststocklist = [Stock(name) for name in tradable_names]
    teststrategy = Operation(teststocklist,"2y",strategy, weightdict= wdict,stop = stop,target=target) ##modify timespan, buying, selling, and signal logic
    teststrategy.addcash(100000)
    teststrategy.initialize()
    equity_curve = teststrategy.run(show = showresult)
    if showresult:
        teststrategy.showresult()
        teststrategy.showstock(Stock("zgly"))
    return equity_curve

##Todo: Write different stimulation and backtest, change the paremeters so we can find the most profitable Strategy


if __name__ == "__main__":
    resultlist = []
    strategy = ["ma",'macd','devour','buylow']
    stop = 0.85
    while stop <= 0.95:
        stop+=0.01
        target = 1.15
        while target <= 2:
            target+=0.03
            for size in range(1,len(strategy)+1):
                for selected_factors in combinations(strategy,size):
                    resultlist.append((selected_factors,stop,target,backtest(stop = stop, target = target, strategy = selected_factors, showresult = False)))
    resultlist = sorted(resultlist, key = lambda x: x[3].iloc[len(x[3].index)-1]["profit"], reverse = True)
    print(resultlist[0])










