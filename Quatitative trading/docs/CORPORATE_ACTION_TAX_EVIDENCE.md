# Individual dividend tax: verified event coverage

Verified 2026-12-31 against the local raw TuShare corporate-action snapshot. All 35 stock distributions from 2022-01-01 through 2026-12-30 in the configured universe have issuer-specific evidence for their tax basis. This is not a claim about earlier events, other securities, future vendor revisions, certified historical data vintages, or personalized broker settlement.

For post-2015 unrestricted mainland individual SH/SZ holdings, cash dividends and taxable stock dividends are assessed on transfer using the FIFO daily net balance rule. Share-premium capitalization is exempt; ordinary stock dividends are not. Evidence below is issuer-authored implementation notices (some published by designated newspapers or archived verbatim on finance sites) or financial statement notes identifying the share-premium amount. A 10% net amount matching cash gross minus 10% verifies the cash-only basis where the notice identifies the transfer. The last five use annual/half-year accounting evidence to establish the distribution source. These are archival economics, not guaranteed information-time vintages. Sources and exact amounts are pinned by event ID in the code; new or mismatched events remain fail-closed for potentially taxable lots.

Policy: [2015 individual dividend tax notice](https://guangdong.chinatax.gov.cn/gdsw/grsdsgg_hmqsc_pyzbsc_ssgs/2021-08/31/content_0e7cfaeb5b7e45af9d0137ad2c52447f.shtml), [holding-period explanation](https://shanghai.chinatax.gov.cn/zcfw/zcjd/201211/t400944.html). This simulation does not replace individualized tax advice.

Amounts in CNY per original share, share ratio in new shares per original share.

| Symbol | Record date | Ex date | Gross cash | Stock ratio | Taxable gross | Issuer evidence |
|---|---|---|---:|---:|---:|---|
| 000880.SZ | 2025-09-18 | 2025-09-19 | 0.09 | 0.4 | 0.09 | [2025-047](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=11455970&stockid=000880) |
| 002001.SZ | 2022-05-24 | 2022-05-25 | 0.7 | 0.2 | 0.7 | [2022 annual report note 33, share premium reduction](https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=9025924) |
| 300059.SZ | 2022-04-19 | 2022-04-20 | 0.08 | 0.2 | 0.08 | [2022 audited financial statements, share premium note](https://static.cninfo.com.cn/finalpage/2023-03-18/1216145360.PDF) |
| 300059.SZ | 2023-04-17 | 2023-04-18 | 0.07 | 0.2 | 0.07 | [CNINFO 1216371154](https://static.cninfo.com.cn/finalpage/2023-04-11/1216371154.PDF) |
| 300308.SZ | 2024-06-05 | 2024-06-06 | 0.45 | 0.4 | 0.45 | [CNINFO 1220213405 (prior verified handoff)](CORPORATE_ACTIONS_HANDOFF.md) |
| 300502.SZ | 2023-06-07 | 2023-06-08 | 0.126 | 0.4 | 0.126 | [CNINFO 1216958603](https://static.cninfo.com.cn/finalpage/2023-06-01/1216958603.PDF) |
| 300502.SZ | 2025-05-27 | 2025-05-28 | 0.45 | 0.4 | 0.45 | [CNINFO 1223608850](https://static.cninfo.com.cn/finalpage/2025-05-20/1223608850.PDF) |
| 300502.SZ | 2026-06-10 | 2026-06-11 | 1 | 0.4 | 1 | [SZSE 2026-025](https://disc.static.szse.cn/disc/disk03/finalpage/2026-06-04/09f24c83-c48a-4e76-9fdd-0d01e8f74775.PDF) |
| 300750.SZ | 2023-04-25 | 2023-04-26 | 2.52 | 0.8 | 2.52 | [2023-037](https://notice.10jqka.com.cn/api/pdf/a39f90fb2abe79f5.pdf) |
| 300790.SZ | 2022-05-26 | 2022-05-27 | 0.2 | 0.5 | 0.2 | [2022 half-year and annual report capital premium notes](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=8471081) |
| 300790.SZ | 2026-06-01 | 2026-06-02 | 0.1 | 0.4 | 0.1 | [SZSE 2026-039](https://disc.static.szse.cn/disc/disk03/finalpage/2026-05-26/e6cc5281-aa49-482b-937b-1891a0d8c959.PDF) |
| 601128.SH | 2024-05-28 | 2024-05-29 | 0.25 | 0.1 | 0.25 | [2024-020](https://epaper.stcn.com/att/202405/22/ZQ22B114-BB_eBook.pdf) |
| 601128.SH | 2025-06-04 | 2025-06-05 | 0.25 | 0.1 | 0.25 | [2025-021](https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=11145249&stockid=601128) |
| 601128.SH | 2026-06-08 | 2026-06-09 | 0.12 | 0.1 | 0.12 | [CNINFO 1225346607](https://static.cninfo.com.cn/finalpage/2026-06-03/1225346607.PDF) |
| 603039.SH | 2026-05-20 | 2026-05-21 | 0.075 | 0.2 | 0.075 | [2026-019](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12321643&stockid=603039) |
| 603236.SH | 2022-06-29 | 2022-06-30 | 0.74 | 0.3 | 0.74 | [2021 annual issuer notice](https://www.xinbaomu.com/info/42977.shtml) |
| 603236.SH | 2023-06-14 | 2023-06-15 | 1 | 0.4 | 1 | [2023 annual report notes 53/55](https://static.cninfo.com.cn/finalpage/2024-04-23/1219743846.PDF) |
| 603236.SH | 2026-05-29 | 2026-06-01 | 0.38 | 0.4 | 0.38 | [2026-024](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12351073&stockid=603236) |
| 603288.SH | 2022-04-28 | 2022-04-29 | 0.76 | 0.1 | 0.86 | [CNINFO 1214442287 (prior verified handoff)](CORPORATE_ACTIONS_HANDOFF.md) |
| 603288.SH | 2023-05-31 | 2023-06-01 | 0.7 | 0.2 | 0.9 | [2023-019](https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=9248372) |
| 603296.SH | 2024-06-07 | 2024-06-11 | 1.2 | 0.4 | 1.2 | [2024-040 (issuer notice in China Securities Journal)](https://epaper.cs.com.cn/zgzqb/html/2024-06/04/nw.D110000zgzqb_20240604_6-B070.htm) |
| 603296.SH | 2026-06-16 | 2026-06-17 | 1.2 | 0.4 | 1.2 | [CNINFO 1225361092](https://static.cninfo.com.cn/finalpage/2026-06-10/1225361092.PDF) |
| 603596.SH | 2024-05-17 | 2024-05-20 | 0.34 | 0.4 | 0.34 | [2024 half-year report note 55](https://static.cninfo.com.cn/finalpage/2024-08-30/1221057670.PDF) |
| 603596.SH | 2026-05-08 | 2026-05-11 | 0.38 | 0.48 | 0.38 | [2026-039](https://data.eastmoney.com/notices/detail/603596/AN202604291821757577.html) |
| 603596.SH | 2026-11-09 | 2026-11-10 | 0 | 0.42 | 0 | [2026-104](https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12690033&stockid=603596) |
| 603799.SH | 2022-06-07 | 2022-06-08 | 0.3 | 0.3 | 0.3 | [2021 annual issuer notice](https://www.xinbaomu.com/info/40185.shtml) |
| 605020.SH | 2023-06-15 | 2023-06-16 | 0.25 | 0.4 | 0.25 | [2022 annual issuer notice; corroborated later filing](https://dzmg.cn/news/22302.html) |
| 605111.SH | 2022-04-26 | 2022-04-27 | 0.575 | 0.4 | 0.575 | [2022-030](https://epaper.cs.com.cn/zgzqb/images/2022-04/20/B101/zqB10120.pdf) |
| 605111.SH | 2023-04-21 | 2023-04-24 | 0.409 | 0.4 | 0.409 | [2023-021](https://epaper.cs.com.cn/zgzqb/images/2023-04/18/B017/zqB01718.pdf) |
| 605111.SH | 2024-06-13 | 2024-06-14 | 0.21864 | 0.4 | 0.21864 | [CNINFO 1220289716](https://static.cninfo.com.cn/finalpage/2024-06-07/1220289716.PDF) |
| 605117.SH | 2022-05-25 | 2022-05-26 | 1.2 | 0.4 | 1.2 | [2021 annual issuer notice](https://www.xinbaomu.com/info/36032.shtml) |
| 605117.SH | 2023-05-22 | 2023-05-23 | 2.26 | 0.8 | 2.26 | [2023-040](https://epaper.stcn.com/att/202305/17/958dcb88-8b57-425c-b9ee-ac4c2b2ed744.pdf) |
| 605117.SH | 2024-05-28 | 2024-05-29 | 2.1 | 0.4 | 2.1 | [2024-027](https://epaper.oss.zqrb.cn/images/2024-05/23/D29/zqrb20240523D29.pdf) |
| 605117.SH | 2025-06-12 | 2025-06-13 | 2.6 | 0.4 | 2.6 | [CNINFO 1223766206](https://static.cninfo.com.cn/finalpage/2025-06-05/1223766206.PDF) |
| 605117.SH | 2026-05-21 | 2026-05-22 | 1.8 | 0.4 | 1.8 | [CNINFO 1225311877](https://static.cninfo.com.cn/finalpage/2026-05-18/1225311877.PDF) |

## Verification

- `tests/test_dividend_tax.py` covers all exact events, error-on-unknown, FIFO, holding periods and exempt lots.
- `backups/david-review-20261231-0612/actual-settlement-audit.py` independently reconciles actual raw reopening prices, cash and share entitlements, gross/individual tax, provider/causal signal bases and explicit illustrative fees. The read-only audit verified 140 isolated in-memory simulations. No production account or data modifications.
- Actual fractional share allocation needs the clearinghouse's full distribution ledger; the system uses conservative whole-share flooring. Cash/tax rounding, transfer timing and account-level broker details are approximations. No missing event is silently invented.
