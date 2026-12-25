# Products in the Backtest

Snapshot date: **2026-12-17** (Asia/Shanghai).  
Fundamental source: Eastmoney public quote and performance-report endpoints.  
Price cache: `data/stocks.db`, both legacy and added rows ending **2026-12-11**
(the last date already present in the original cache).

The original screen covered **78 A-share stocks** and **2 benchmark indexes**. Studio now configures **90 A-share stocks**. The
original 12-stock watchlist is retained as-is for continuity. There are 66
additions in two waves: 29 initial theme additions and 37 second-wave
industry leaders requested for cars, oil, photovoltaic, metals, rare earth /
magnets, cameras, networks, optical communication, online infrastructure /
cloud / computing power, banks and low-risk industries. The screen is a
point-in-time research filter, not investment advice and not a claim that
these are the only qualifying companies in the whole A-share market.

## Selection Rules for All Additions

1. **A-share only**, listed in Shanghai or Shenzhen and belonging to one of:
   infrastructure / power equipment / rail, electricity generation, consumer
   electronics, AI infrastructure, chemicals, semiconductors, or business /
   commerce services; **or**, for the second wave: cars / auto chain, oil and
   oil services, photovoltaic / storage, metals and gold, rare earth and
   magnets, cameras and optics, networks / IoT, optical communication, online
   infrastructure / cloud / computing power, banks, or low-risk defensive
   industries.
2. **Positive price-to-earnings (TTM) below 40.** The table uses rolling TTM
   PE (`f115`); dynamic PE (`f9`) is shown as a second reference. Both happen
   to be below 40 for every addition. PE is a market snapshot and changes
   daily.
3. **Two consecutive years of non-decreasing annual attributable net profit**
   (parent-company net profit): FY2024 growth versus FY2023 `>= 0` and FY2025
   growth versus FY2024 `>= 0`. Monetary values below are in RMB 100 million.
4. **At most two bad quarters among the latest eight published report
   periods.** The eight periods are 2024Q4, 2025Q1, 2025Q2, 2025Q3, 2025Q4,
   2026Q1, 2026Q2 and 2026Q3. A bad period means reported cumulative
   year-on-year attributable-net-profit growth (`SJLTZ`) is negative. This
   uses the official cumulative report growth; it is not a reconstruction of
   standalone single-quarter profit.

All annual net-profit amounts, growth rates, PE values and bad-quarter counts
were checked directly against the downloaded snapshots before insertion.

## Added Universe — Wave 1 (29)

Annual profit columns are FY2023, FY2024 and FY2025. Growth columns are the
reported FY2024 and FY2025 year-on-year rates.

| Key | Name | Ticker | Theme / role | PE TTM | PE dyn. | NP 2023 | NP 2024 | NP 2025 | Growth 2024 | Growth 2025 | Bad quarters |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `中国化学` | 中国化学 | 601117.SS | 基础设施/专业工程 | 6.7 | 7.5 | 54.3 | 56.9 | 64.4 | +4.8% | +13.2% | 0/8 |
| `三一重工` | 三一重工 | 600031.SS | 基础设施/工程机械 | 17.4 | 15.2 | 45.3 | 59.6 | 84.1 | +32.0% | +41.2% | 0/8 |
| `思源电气` | 思源电气 | 002028.SZ | 基础设施/电网设备 | 23.8 | 25.0 | 15.6 | 20.5 | 31.5 | +31.4% | +53.7% | 0/8 |
| `特锐德` | 特锐德 | 300001.SZ | 基础设施/电网设备 | 22.4 | 28.4 | 4.9 | 9.2 | 12.4 | +86.6% | +35.6% | 0/8 |
| `时代电气` | 时代电气 | 688187.SS | 基础设施/轨交装备 | 15.2 | 17.0 | 30.4 | 37.0 | 41.0 | +21.8% | +10.6% | 0/8 |
| `中国中车` | 中国中车 | 601766.SS | 基础设施/轨交装备 | 14.3 | 14.1 | 117.1 | 123.9 | 131.8 | +5.8% | +6.4% | 0/8 |
| `长江电力` | 长江电力 | 600900.SS | 电力/水电 | 22.8 | 21.2 | 272.4 | 325.0 | 345.0 | +19.3% | +6.2% | 1/8 |
| `华能水电` | 华能水电 | 600025.SS | 电力/水电 | 25.3 | 21.4 | 76.4 | 83.0 | 85.0 | +8.6% | +2.5% | 1/8 |
| `歌尔股份` | 歌尔股份 | 002241.SZ | 消费电子 | 20.2 | 23.0 | 10.9 | 26.7 | 39.4 | +144.9% | +47.9% | 0/8 |
| `鹏鼎控股` | 鹏鼎控股 | 002938.SZ | 消费电子/PCB | 28.5 | 33.0 | 32.9 | 36.2 | 37.4 | +10.1% | +3.2% | 2/8 |
| `水晶光电` | 水晶光电 | 002273.SZ | 消费电子/光学 | 25.7 | 22.8 | 6.0 | 10.3 | 11.7 | +71.6% | +13.8% | 0/8 |
| `华勤技术` | 华勤技术 | 603296.SS | 消费电子/ODM | 19.2 | 17.6 | 27.1 | 29.3 | 40.5 | +8.1% | +38.5% | 0/8 |
| `中际旭创` | 中际旭创 | 300308.SZ | AI/光模块 | 20.7 | 18.1 | 21.7 | 51.7 | 108.0 | +137.9% | +108.8% | 0/8 |
| `新易盛` | 新易盛 | 300502.SZ | AI/光模块 | 19.3 | 18.6 | 6.9 | 28.4 | 95.3 | +312.3% | +235.9% | 0/8 |
| `沪电股份` | 沪电股份 | 002463.SZ | AI/服务器PCB | 23.8 | 21.3 | 15.1 | 25.9 | 38.2 | +71.0% | +47.7% | 0/8 |
| `生益科技` | 生益科技 | 600183.SS | AI/覆铜板材料 | 21.3 | 18.1 | 11.6 | 17.4 | 33.3 | +49.4% | +91.8% | 0/8 |
| `三美股份` | 三美股份 | 603379.SS | 化工/制冷剂 | 14.1 | 13.6 | 2.8 | 7.8 | 20.6 | +178.4% | +164.8% | 0/8 |
| `宝丰能源` | 宝丰能源 | 600989.SS | 化工/煤化工 | 9.2 | 8.0 | 56.5 | 63.4 | 113.5 | +12.2% | +79.1% | 0/8 |
| `新和成` | 新和成 | 002001.SZ | 化工/精细化工 | 10.6 | 9.9 | 27.0 | 58.7 | 67.6 | +117.0% | +15.3% | 1/8 |
| `永和股份` | 永和股份 | 605020.SS | 化工/氟化工 | 16.2 | 13.6 | 1.8 | 2.5 | 5.6 | +36.8% | +123.5% | 0/8 |
| `扬杰科技` | 扬杰科技 | 300373.SZ | 半导体/功率器件 | 23.7 | 21.9 | 9.2 | 10.0 | 12.6 | +8.5% | +25.6% | 0/8 |
| `兆易创新` | 兆易创新 | 603986.SS | 半导体/存储与MCU | 13.7 | 10.8 | 1.6 | 11.0 | 16.5 | +584.2% | +49.5% | 0/8 |
| `通富微电` | 通富微电 | 002156.SZ | 半导体/封装测试 | 19.9 | 16.6 | 1.7 | 6.8 | 12.2 | +299.9% | +79.9% | 0/8 |
| `华天科技` | 华天科技 | 002185.SZ | 半导体/封装测试 | 38.8 | 33.6 | 2.3 | 6.2 | 7.1 | +172.3% | +15.3% | 1/8 |
| `小商品城` | 小商品城 | 600415.SS | 商业/商贸零售 | 16.3 | 14.8 | 26.8 | 30.7 | 42.0 | +14.8% | +36.8% | 0/8 |
| `苏美达` | 苏美达 | 600710.SS | 商业/供应链 | 11.3 | 10.2 | 10.3 | 11.5 | 13.6 | +11.7% | +18.1% | 0/8 |
| `顺丰控股` | 顺丰控股 | 002352.SZ | 商业/物流 | 15.4 | 15.5 | 82.3 | 101.7 | 111.2 | +23.5% | +9.3% | 2/8 |
| `首旅酒店` | 首旅酒店 | 600258.SS | 商业/酒店服务 | 18.2 | 14.6 | 8.0 | 8.1 | 8.1 | +1.4% | +0.6% | 0/8 |
| `招商银行` | 招商银行 | 600036.SS | 商业/金融 | 7.0 | 6.9 | 1466.0 | 1483.9 | 1501.8 | +1.2% | +1.2% | 1/8 |

Notes:

- `华天科技` and `扬杰科技` have a few suspension/non-trading dates in the cache;
  strategy date guards skip those rows and portfolio valuation carries the
  latest available close, as the engine already did for missing dates.
- Static PE is intentionally not used for selection because trailing-earnings
  PE reacts faster to the profit growth that the filter rewards.

## Added Universe — Wave 2 (37)

Same PE TTM `< 40`, two-year annual profit growth and at most-two-bad-reported-
quarters rules. "Relatively strong" means a recognizable industry leader or
high-profitability specialist that passed the hard financial rules; where the
usual headline leader failed, it was left out instead of bending the filter.
Examples excluded by the rules: BYD and Great Wall Motor (FY2025 profit fell),
China Oilfield majors CNOOC / PetroChina / Sinopec (FY2025 profit fell or too
many weak periods), Sungrow (3 bad periods), Longi / Tongwei / Trina / Jinko
(loss-making), major rare-earth miners and several pure magnet peers (FY2024
profit fell), Hikvision / Dahua (FY2024 profit fell or too many bad periods),
and China Mobile / China Telecom (too many weak periods or FY2025 decline).

| Key | Name | Ticker | Theme / strength | PE TTM | PE dyn. | NP 2023 | NP 2024 | NP 2025 | Growth 2024 | Growth 2025 | Bad quarters |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `中国重汽` | 中国重汽 | 000951.SZ | 汽车/重卡龙头 | 11.1 | 11.8 | 10.8 | 14.8 | 16.7 | +37.0% | +12.6% | 0/8 |
| `德赛西威` | 德赛西威 | 002920.SZ | 汽车/智能座舱与智驾 | 19.1 | 19.5 | 15.5 | 20.0 | 24.5 | +29.6% | +22.4% | 1/8 |
| `星宇股份` | 星宇股份 | 601799.SS | 汽车/车灯龙头 | 13.4 | 15.3 | 11.0 | 14.1 | 16.2 | +27.8% | +15.3% | 2/8 |
| `伯特利` | 伯特利 | 603596.SS | 汽车/线控制动 | 17.8 | 18.8 | 8.9 | 12.1 | 13.1 | +35.6% | +8.3% | 1/8 |
| `双环传动` | 双环传动 | 002472.SZ | 汽车/齿轮与机器人减速器 | 32.6 | 34.1 | 8.2 | 10.2 | 12.6 | +25.4% | +23.2% | 0/8 |
| `中国汽研` | 中国汽研 | 601965.SS | 汽车/检测认证服务 | 13.3 | 15.6 | 8.4 | 9.0 | 10.6 | +8.6% | +17.6% | 1/8 |
| `华阳集团` | 华阳集团 | 002906.SZ | 汽车/智能座舱与精密压铸 | 14.6 | 14.8 | 4.6 | 6.5 | 7.8 | +40.1% | +20.0% | 0/8 |
| `中海油服` | 中海油服 | 601808.SS | 石油/海上油服龙头 | 15.4 | 13.8 | 30.1 | 31.4 | 38.4 | +4.1% | +22.5% | 1/8 |
| `海油发展` | 海油发展 | 600968.SS | 石油/能源技术服务 | 11.2 | 11.3 | 30.8 | 36.6 | 38.8 | +18.7% | +6.2% | 0/8 |
| `桐昆股份` | 桐昆股份 | 601233.SS | 石油链/涤纶长丝龙头 | 6.4 | 5.1 | 8.0 | 12.0 | 20.3 | +50.8% | +69.1% | 0/8 |
| `德业股份` | 德业股份 | 605117.SS | 光伏/逆变器与储能 | 15.9 | 14.2 | 17.9 | 29.6 | 31.7 | +65.3% | +7.1% | 0/8 |
| `洛阳钼业` | 洛阳钼业 | 603993.SS | 金属/铜钴钼全球龙头 | 8.9 | 8.3 | 82.5 | 135.3 | 203.4 | +64.0% | +50.3% | 0/8 |
| `江西铜业` | 江西铜业 | 600362.SS | 金属/铜冶炼龙头 | 8.1 | 6.6 | 65.1 | 69.6 | 71.3 | +7.0% | +2.4% | 0/8 |
| `云铝股份` | 云铝股份 | 000807.SZ | 金属/绿色铝 | 5.3 | 4.5 | 39.6 | 44.1 | 60.5 | +11.5% | +37.2% | 1/8 |
| `天山铝业` | 天山铝业 | 002532.SZ | 金属/铝一体化 | 6.0 | 5.5 | 22.1 | 44.6 | 48.2 | +102.0% | +8.1% | 0/8 |
| `金诚信` | 金诚信 | 603979.SS | 金属/矿服与铜矿 | 10.2 | 9.4 | 10.3 | 15.8 | 23.4 | +53.6% | +47.7% | 0/8 |
| `西部矿业` | 西部矿业 | 601168.SS | 金属/铜铅锌 | 8.3 | 6.9 | 27.9 | 29.3 | 36.4 | +5.0% | +24.0% | 0/8 |
| `山东黄金` | 山东黄金 | 600547.SS | 金属/黄金龙头 | 29.5 | 27.6 | 23.3 | 29.5 | 47.4 | +26.8% | +60.6% | 1/8 |
| `赤峰黄金` | 赤峰黄金 | 600988.SS | 金属/黄金成长 | 26.3 | 28.5 | 8.0 | 17.6 | 30.8 | +119.5% | +74.7% | 0/8 |
| `中金黄金` | 中金黄金 | 600489.SS | 金属/黄金央企 | 13.7 | 12.5 | 29.8 | 33.9 | 49.3 | +13.7% | +45.7% | 0/8 |
| `锡业股份` | 锡业股份 | 000960.SZ | 金属/锡铟龙头 | 12.7 | 10.3 | 14.1 | 14.4 | 19.7 | +2.5% | +36.1% | 0/8 |
| `厦门钨业` | 厦门钨业 | 600549.SS | 稀土与钨/钨钼稀土龙头 | 14.2 | 12.4 | 16.0 | 17.1 | 23.1 | +7.9% | +34.9% | 2/8 |
| `北矿科技` | 北矿科技 | 600980.SS | 磁材/磁性材料与矿冶装备 | 22.9 | 23.6 | 0.9 | 1.1 | 1.2 | +15.3% | +17.7% | 0/8 |
| `英洛华` | 英洛华 | 000795.SZ | 磁材/稀土永磁与电机 | 35.6 | 33.2 | 0.9 | 2.5 | 2.5 | +176.5% | +0.9% | 2/8 |
| `思特威-W` | 思特威-W | 688213.SS | 摄像/CMOS图像传感器 | 30.9 | 31.5 | 0.1 | 3.9 | 10.0 | +2662.8% | +154.9% | 0/8 |
| `蓝特光学` | 蓝特光学 | 688127.SS | 摄像/光学棱镜与镜头 | 29.6 | 29.4 | 1.8 | 2.2 | 3.9 | +22.6% | +76.3% | 0/8 |
| `宇瞳光学` | 宇瞳光学 | 300790.SZ | 摄像/安防镜头 | 32.6 | 31.7 | 0.3 | 1.8 | 2.5 | +494.9% | +34.1% | 0/8 |
| `移远通信` | 移远通信 | 603236.SS | 网络/物联网无线模组龙头 | 26.3 | 21.4 | 0.9 | 5.9 | 8.4 | +548.5% | +42.3% | 1/8 |
| `浪潮信息` | 浪潮信息 | 000977.SZ | 云服务器/AI服务器龙头 | 14.3 | 13.2 | 17.8 | 22.9 | 24.1 | +28.6% | +5.2% | 0/8 |
| `金山办公` | 金山办公 | 688111.SS | 云端软件/办公云龙头 | 29.6 | 27.8 | 13.2 | 16.5 | 18.4 | +24.8% | +11.6% | 0/8 |
| `泛微网络` | 泛微网络 | 603039.SS | 云端软件/协同办公云 | 25.5 | 37.5 | 1.8 | 2.0 | 2.9 | +13.6% | +42.2% | 1/8 |
| `杭州银行` | 杭州银行 | 600926.SS | 银行/高成长城商行 | 6.2 | 5.5 | 143.8 | 169.8 | 190.3 | +18.1% | +12.1% | 0/8 |
| `江苏银行` | 江苏银行 | 600919.SS | 银行/优质区域行 | 6.7 | 5.6 | 287.5 | 318.4 | 345.0 | +10.8% | +8.3% | 0/8 |
| `成都银行` | 成都银行 | 601838.SS | 银行/高ROE城商行 | 6.4 | 6.6 | 116.7 | 128.6 | 132.8 | +10.2% | +3.3% | 0/8 |
| `常熟银行` | 常熟银行 | 601128.SS | 银行/小微金融特色 | 5.0 | 4.7 | 32.8 | 38.1 | 42.2 | +16.2% | +10.7% | 0/8 |
| `美的集团` | 美的集团 | 000333.SZ | 低风险/白电与全球制造龙头 | 14.6 | 12.5 | 337.2 | 385.4 | 439.5 | +14.3% | +14.0% | 0/8 |
| `海天味业` | 海天味业 | 603288.SS | 低风险/调味品龙头 | 29.1 | 28.8 | 56.3 | 63.4 | 70.4 | +12.8% | +10.9% | 0/8 |

Industry notes for the second wave:

- **Optical communication / computing power:** already covered by
  `中际旭创`, `新易盛`, `沪电股份`, `生益科技`, `工业富联`, `华勤技术` from
  wave 1; this wave adds cloud server leader `浪潮信息`, IoT/network module
  leader `移远通信`, and cloud software leaders `金山办公` / `泛微网络`.
- **Online data-centre names:** many popular IDC / cooling names either had
  PE TTM above 40 or more than two weak reported periods, so they were not
  forced into the universe. `浪潮信息` is the passing cloud-server leader.
- **Rare earth / magnets:** pure rare-earth miners and several magnet leaders
  had a down FY2024 and failed annual-growth rule. The passing representatives
  are tungsten/rare-earth leader `厦门钨业` and magnetic-material specialists
  `北矿科技` / `英洛华`.
- **Passenger cars:** headline passenger EV makers failed the profit rules;
  the passing auto-chain names are commercial-vehicle leader `中国重汽`,
  intelligent auto suppliers and testing specialist `中国汽研`.

## Retained Legacy Watchlist (12)

These keys and symbols were already in `Config.py` / `instance.py`. They are
kept even where their current valuation would not pass the new screen.

| Key | Name | Ticker | Role / industry | PE TTM | PE dyn. |
|---|---|---|---|---:|---:|
| `工业富联` | 工业富联 | 601138.SS | 消费电子/AI服务器 | 14.4 | 14.3 |
| `中国铝业` | 中国铝业 | 601600.SS | 工业金属/铝 | 6.8 | 5.6 |
| `立讯精密` | 立讯精密 | 002475.SZ | 消费电子/精密制造 | 20.9 | 21.8 |
| `华工科技` | 华工科技 | 000988.SZ | 自动化设备/光通信 | 38.3 | 31.3 |
| `世运电路` | 世运电路 | 603920.SS | 元件/PCB | 73.5 | 65.2 |
| `捷佳伟创` | 捷佳伟创 | 300724.SZ | 光伏/半导体设备 | 31.0 | 20.6 |
| `沃尔核材` | 沃尔核材 | 002130.SZ | 其他电子/线缆材料 | 16.1 | 16.5 |
| `紫金矿业` | 紫金矿业 | 601899.SS | 贵金属/有色 | 9.4 | 8.8 |
| `工商银行` | 工商银行 | 601398.SS | 银行/金融 | 8.1 | 8.1 |
| `巨化股份` | 巨化股份 | 600160.SS | 化学制品/制冷剂 | 17.9 | 15.6 |
| `大族数控` | 大族数控 | 301200.SZ | 自动化设备/PCB设备 | 36.2 | 33.0 |
| `中国人寿` | 中国人寿 | 601628.SS | 保险/金融 | 12.9 | 8.2 |

## Additional Banks and Brokerage Securities

| Key | Name | Ticker | Role / industry |
|---|---|---|---|
| `中信银行` | 中信银行 | 601998.SS | 金融/银行 |
| `建设银行` | 建设银行 | 601939.SS | 金融/银行 |
| `中国银行` | 中国银行 | 601988.SS | 金融/银行 |
| `农业银行` | 农业银行 | 601288.SS | 金融/银行 |
| `交通银行` | 交通银行 | 601328.SS | 金融/银行 |
| `中国银河` | 中国银河 | 601881.SS | 金融/证券 |
| `中信证券` | 中信证券 | 600030.SS | 金融/证券 |
| `招商证券` | 招商证券 | 600999.SS | 金融/证券 |
| `国信证券` | 国信证券 | 002736.SZ | 金融/证券 |
| `华泰证券` | 华泰证券 | 601688.SS | 金融/证券 |
| `东方财富` | 东方财富 | 300059.SZ | 金融/证券 |
| `国泰海通` | 国泰海通 | 601211.SS | 金融/证券 |

## Legacy Cached Stocks Outside the Current Universe

| Key | Name | Ticker | Role / industry |
|---|---|---|---|
| `中国石化` | 中国石化 | 600028.SS | 石油/炼化 |
| `京东方A` | 京东方A | 000725.SZ | 电子/显示面板 |
| `网宿科技` | 网宿科技 | 300017.SZ | 计算机/网络服务 |

The 12 supplemental stock tables use Tencent Finance forward-adjusted OHLCV, with volume converted from lots to shares. The supplement ends on 2026-12-18.

## Benchmarks (not traded)

| Key | Name | Ticker | Purpose |
|---|---|---|---|
| `szzs` | 上证指数 | 000001.SS | Related-index comparison |
| `szcz` | 深证成指 | 399001.SZ | Related-index comparison |

## Price Data Notes

- Existing 12 stocks and two indexes: original cache retained unchanged,
  2023-12-13 through 2026-12-11.
- Added 66 stocks: Eastmoney daily forward-adjusted (`fqt=1`) OHLCV stored in
  `data/stocks.db` with columns `Date, Close, High, Low, Open, Volume`. Most have
  734 rows starting 2023-12-01; `扬杰科技` and `华天科技` have 724 rows, `赤峰黄金` 732,
  `华阳集团` 730, and a few others differ slightly only where the stock did not
  trade. All added series end 2026-12-11. Volume was converted from Eastmoney
  lots to shares (multiplied by 100) to match the legacy cache's units.
- Raw research snapshots used to verify this table are kept under
  `research/raw/` locally and are not runtime dependencies.

