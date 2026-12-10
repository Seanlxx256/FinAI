# GT vs agent 全字段对照表（含原因说明）

## A. CASH_DIVIDEND（40 笔；26 PASS）

| 票 | 公告日 | GT ann | agent ann | GT amount | agent amount | GT record | agent record | GT pay | agent pay | 结果 | note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL | 2026-11-02 | 2026-11-02 | 2026-11-02 | 0.27 | 0.27 | 2026-11-12 | 2026-11-12 | 2026-11-16 | 2026-11-16 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| ABBV | 2026-09-10 | 2026-09-10 | 2026-09-10 | 1.73 | 1.73 | 2026-10-15 | 2026-10-15 | 2026-11-16 | 2026-11-16 | PASS | 5 字段全对；赢家候选来源 news.abbvie.com |
| ABBV | 2026-10-30 | 2026-10-30 | 2026-10-30 | 1.82 | 1.82 | 2027-01-15 | 2027-01-15 | 2027-02-16 | 2027-02-16 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| APH | 2026-08-06 | 2026-08-06 | 2026-08-06 | 0.125 | 0.125 | 2026-09-22 | 2026-09-22 | 2026-10-14 | 2026-10-14 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| APH | 2026-10-28 | 2026-10-28 | 2026-10-28 | 0.15 | 0.15 | 2026-12-22 | 2026-12-22 | 2027-01-13 | 2027-01-13 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| AVGO | 2026-09-02 | 2026-09-02 | 2026-09-02 | 0.65 | 0.65 | 2026-09-21 | 2026-09-21 | 2026-09-30 | 2026-09-30 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| AXP | 2026-09-28 | 2026-09-28 | 2026-09-28 | 0.95 | 0.95 | 2026-10-09 | - | 2026-11-10 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| BAC | 2026-10-21 | 2026-10-21 | 2026-10-21 | 0.32 | 0.32 | 2026-12-04 | 2026-12-04 | 2026-12-24 | 2026-12-24 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| BKR | 2026-10-27 | 2026-10-27 | 2026-10-27 | 0.23 | 0.23 | 2026-11-10 | - | 2026-11-20 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| BMY | 2026-09-16 | 2026-09-16 | 2026-09-16 | 0.63 | 0.63 | 2026-10-02 | - | 2026-11-02 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| DIS | 2026-11-17 | 2026-11-17 | 2026-11-17 | 1.00 | 1 | 2026-12-16 | 2026-12-16 | 2027-01-22 | 2027-01-22 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| DIS | 2026-11-17 | 2026-11-17 | 2026-11-17 | 1.00 | 1 | 2027-06-11 | 2027-06-11 | 2027-07-13 | 2027-07-13 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| DOV | 2026-11-06 | 2026-11-06 | 2026-11-06 | 0.525 | 1.55 | 2026-11-30 | - | 2026-12-15 | - | FAIL | 金额取错（1.55 vs GT 0.525）：10-Q 多季度股息表选错行；record/pay 亦缺 |
| ECL | 2026-08-06 | 2026-08-06 | 2026-08-06 | 0.73 | 0.73 | 2026-09-15 | - | 2026-10-15 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| GOOGL | 2026-10-28 | 2026-10-28 | 2026-10-28 | 0.22 | 0.22 | 2026-12-07 | 2026-12-07 | 2026-12-14 | 2026-12-14 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| HPE | 2026-11-23 | 2026-11-23 | 2026-11-23 | 0.17 | 0.17 | 2026-12-09 | 2026-12-09 | 2027-01-08 | 2027-01-08 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| JNJ | 2026-10-13 | 2026-10-13 | 2026-10-13 | 1.34 | 1.34 | 2026-11-24 | 2026-11-24 | 2026-12-08 | 2026-12-08 | PASS | 5 字段全对；赢家候选来源 www.investor.jnj.com |
| LOW | 2026-08-28 | 2026-08-28 | 2026-08-28 | 1.25 | 2.40 | 2026-10-21 | - | 2026-11-04 | - | FAIL | 金额取错（2.40 vs GT 1.25）：10-Q 多季度股息表选错行；record/pay 亦缺 |
| LOW | 2026-11-13 | 2026-11-13 | 2026-11-13 | 1.25 | 1.25 | 2027-01-20 | 2027-01-20 | 2027-02-03 | 2027-02-03 | PASS | 5 字段全对；赢家候选来源 corporate.lowes.com |
| MA | 2026-12-01 | 2026-12-01 | 2026-12-01 | 1.00 | 1.00 | 2027-01-08 | 2027-01-08 | 2027-02-09 | 2027-02-09 | PASS | 5 字段全对；赢家候选来源 investor.mastercard.com |
| MAR | 2026-11-05 | 2026-11-05 | 2026-11-05 | 0.73 | 0.41 | 2026-11-19 | - | 2026-12-31 | - | FAIL | 金额取错（0.41 vs GT 0.73）：10-Q 多季度股息表选错行；record/pay 亦缺 |
| MCD | 2026-09-17 | 2026-09-17 | 2026-09-17 | 1.93 | 1.93 | 2026-12-01 | - | 2026-12-15 | 2026-12-15 | FAIL | 仅缺 record：SEC 10-Q 只披露 payable 日期，登记日只在新闻稿 |
| META | 2026-09-10 | 2026-09-10 | 2026-09-10 | 0.525 | 0.525 | 2026-09-21 | - | 2026-09-28 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| MMM | 2026-11-03 | 2026-11-03 | 2026-11-03 | 0.78 | 0.78 | 2026-11-13 | 2026-11-13 | 2026-12-11 | 2026-12-11 | PASS | 5 字段全对；赢家候选来源 investors.3m.com |
| MS | 2026-10-14 | 2026-10-14 | 2026-10-14 | 1.15 | 1.15 | 2026-10-30 | 2026-10-30 | 2026-11-13 | 2026-11-13 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| MSFT | 2026-12-02 | 2026-12-02 | 2026-12-02 | 0.98 | 0.98 | 2027-02-18 | 2027-02-18 | 2027-03-11 | 2027-03-11 | PASS | 5 字段全对；赢家候选来源 news.microsoft.com |
| MU | 2026-09-30 | 2026-09-30 | 2026-09-30 | 0.15 | 0.15 | 2026-10-14 | 2026-10-14 | 2026-10-29 | 2026-10-29 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| NEE | 2026-10-22 | 2026-10-22 | 2026-10-22 | 0.6232 | 0.6232 | 2026-11-27 | 2026-11-27 | 2026-12-15 | 2026-12-15 | PASS | 5 字段全对；赢家候选来源 www.investor.nexteraenergy.com |
| NVDA | 2026-11-17 | 2026-11-17 | 2026-11-17 | 0.25 | 0.25 | 2026-12-02 | 2026-12-02 | 2026-12-23 | 2026-12-23 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| SCHW | 2026-10-22 | 2026-10-22 | 2026-10-22 | 0.32 | 0.32 | 2026-11-13 | - | 2026-11-27 | 2026-05-21 | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| SYK | 2026-08-05 | 2026-08-05 | 2026-08-05 | 0.88 | 0.88 | 2026-09-30 | 2026-09-30 | 2026-10-30 | 2026-10-30 | PASS | 5 字段全对；赢家候选来源 investors.stryker.com |
| UNH | 2026-11-04 | 2026-11-04 | 2026-11-04 | 2.32 | 2.32 | 2026-12-07 | 2026-12-07 | 2026-12-15 | 2026-12-15 | PASS | 5 字段全对；赢家候选来源 www.unitedhealthgroup.com |
| URI | 2026-10-21 | 2026-10-21 | 2026-10-21 | 1.97 | 1.97 | 2026-11-11 | 2026-11-11 | 2026-11-25 | 2026-11-25 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| USB | 2026-09-08 | 2026-09-08 | 2026-09-08 | 0.54 | 0.54 | 2026-09-30 | - | 2026-10-15 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| VTR | 2026-09-14 | 2026-09-14 | 2026-09-14 | 0.52 | 0.52 | 2026-09-30 | - | 2026-10-15 | - | FAIL | 金额对、record/pay 缺：SEC 穷尽审计确认这两个日期不在任何 SEC 申报（仅 IR 新闻稿有） |
| WDC | 2026-10-21 | 2026-10-21 | 2026-10-21 | 0.175 | 0.175 | 2026-12-04 | 2026-12-04 | 2026-12-17 | 2026-12-17 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| WFC | 2026-10-27 | 2026-10-27 | 2026-10-27 | 0.50 | 0.5 | 2026-11-06 | - | 2026-12-01 | - | FAIL | 金额取错（0.5 vs GT 0.50）：10-Q 多季度股息表选错行；record/pay 亦缺 |
| XOM | 2026-10-30 | 2026-10-30 | 2026-10-30 | 1.07 | 1.07 | 2026-11-16 | 2026-11-16 | 2026-12-10 | 2026-12-10 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |
| YUM | 2026-11-13 | 2026-11-13 | 2026-11-13 | 0.75 | 0.75 | 2026-11-27 | 2026-11-27 | 2026-12-11 | - | FAIL | 仅缺 pay：SEC 文档只有 record，支付日只在新闻稿 |
| YUMC | 2026-11-03 | 2026-11-03 | 2026-11-03 | 0.29 | 0.29 | 2026-12-01 | 2026-12-01 | 2026-12-22 | 2026-12-22 | PASS | 5 字段全对；赢家候选来源 www.sec.gov |

## B. 非股息 CA（17 笔已跑）

| 事件 | 类型 | GT 字段 | agent 字段 | 结果 | note |
|---|---|---|---|---|---|
| crwd-split-20260701 | STOCK_SPLIT | new_per_old=4-for-1; announcement_date=2026-06-03; record_date=2026-06-25; effective_date=2026-07-01 | new_per_old=4-for-1; announcement_date=2026-06-17; record_date=2026-04-24; effective_date=2026-07-01 | FAIL | P0/P1 字段命中 2/4；缺 announcement_date(agent=2026-06-17), record_date(agent=2026-04-24) |
| anet-split-20241203 | STOCK_SPLIT | new_per_old=4-for-1; announcement_date=2024-11-07; legal_effective_date=2024-12-03; market_effective_date=2024-12-04 | new_per_old=-; announcement_date=2024-11-07; legal_effective_date=-; market_effective_date=2024-12-03 | FAIL | P0/P1 字段命中 1/4；缺 new_per_old(agent=None), legal_effective_date(agent=None), market_effective_date(agent=2024-12-03) |
| tsla-split-20220824 | STOCK_SPLIT | new_per_old=3-for-1; announcement_date=2022-08-05; record_date=2022-08-17; market_effective_date=2022-08-25 | new_per_old=3-for-1; announcement_date=2022-08-05; record_date=2022-08-17; market_effective_date=- | FAIL | P0/P1 字段命中 3/4；缺 market_effective_date(agent=None) |
| amd-silo-20240809 | MERGER | cash_consideration=$665 million; target=Silo AI Oy; completion_date=2024-08-09 | cash_consideration=$4.9 billion; target=Silo AI Oy; completion_date=2025-08-17 | FAIL | P0/P1 字段命中 1/3；缺 cash_consideration(agent=$4.9 billion), completion_date(agent=2025-08-17) |
| ew-autus-20260206 | MERGER | cash_consideration=$35.1 million cash; contingent consideration disclosed; target=Autus Valve Technologies, Inc.; completion_date=2026-02-06 | cash_consideration=$25.1 million; target=JenaValve Technology, Inc.; completion_date=2024-09-03 | FAIL | P0/P1 字段命中 0/3；缺 cash_consideration(agent=$25.1 million), target(agent=JenaValve Technology, Inc.), completion_date(agent=2024-09-03) |
| amzn-onem-20230222 | MERGER | cash_consideration=Approximately $3.5 billion, net of cash acquired; target=1Life Healthcare, Inc. (One Medical); completion_date=2023-02-22 | cash_consideration=$2.0 billion; target=MGM Holdings Inc.; completion_date=2020-12-31 | FAIL | P0/P1 字段命中 0/3；缺 cash_consideration(agent=$2.0 billion), target(agent=MGM Holdings Inc.), completion_date(agent=2020-12-31) |
| azo-imc-20140927 | MERGER | cash_consideration=$75.7 million, net of cash; target=Interamerican Motor Corporation; completion_date=2014-09-27 | cash_consideration=-; target=-; completion_date=- | FAIL | P0/P1 字段命中 0/3；缺 cash_consideration(agent=None), target(agent=None), completion_date(agent=None) |
| nvda-split-20240610 | STOCK_SPLIT | new_per_old=10-for-1; announcement_date=2024-05-22; record_date=2024-06-06; effective_date=2024-06-10 | new_per_old=-; announcement_date=2024-05-22; record_date=2024-06-11; effective_date=2024-06-06 | FAIL | P0/P1 字段命中 1/4；缺 new_per_old(agent=None), record_date(agent=2024-06-11), effective_date(agent=2024-06-06) |
| avgo-split-20240715 | STOCK_SPLIT | new_per_old=10-for-1; record_date=2024-07-11; effective_date=2024-07-12 | new_per_old=10-for-1; record_date=2024-11-15; effective_date=2024-02-04 | FAIL | P0/P1 字段命中 1/3；缺 record_date(agent=2024-11-15), effective_date(agent=2024-02-04) |
| aph-split-20240531 | STOCK_SPLIT | new_per_old=2-for-1; announcement_date=2024-05-20; record_date=2024-05-31 | new_per_old=2-for-1; announcement_date=2024-05-02; record_date=2024-07-10 | FAIL | P0/P1 字段命中 1/3；缺 announcement_date(agent=2024-05-02), record_date(agent=2024-07-10) |
| mmm-spinoff-solventum-20240401 | SPIN_OFF | parent_ticker=MMM; child_ticker=SOLV; completion_date=2024-04-01 | parent_ticker=-; child_ticker=-; completion_date=2024-04-01 | FAIL | P0/P1 字段命中 1/3；缺 parent_ticker(agent=None), child_ticker(agent=None) |
| jnj-spinoff-kenvue-20230823 | SPIN_OFF | parent_ticker=JNJ; child_ticker=KVUE; completion_date=2023-08-23 | parent_ticker=-; child_ticker=-; completion_date=- | FAIL | P0/P1 字段命中 0/3；缺 parent_ticker(agent=None), child_ticker(agent=None), completion_date(agent=None) |
| wdc-spinoff-sandisk-20250221 | SPIN_OFF | parent_ticker=WDC; child_ticker=SNDK; completion_date=2025-02-21 | parent_ticker=-; child_ticker=-; completion_date=2025-02-21 | FAIL | P0/P1 字段命中 1/3；缺 parent_ticker(agent=None), child_ticker(agent=None) |
| avgo-merger-vmware-20231122 | MERGER | completion_date=2023-11-22 | completion_date=2020-08-10 | FAIL | P0/P1 字段命中 0/1；缺 completion_date(agent=2020-08-10) |
| msft-merger-activision-20231013 | MERGER | completion_date=2023-10-13 | completion_date=2025-01-29 | FAIL | P0/P1 字段命中 0/1；缺 completion_date(agent=2025-01-29) |
| burl-other-2026-11-24 | OTHER_CORPORATE_ACTION | description=获授权回购额度 $750,000,000 | description=- | FAIL | P0/P1 字段命中 0/1；缺 description(agent=None) |
| pltr-other-2026-02-17 | OTHER_CORPORATE_ACTION | description=披露回购计划于 2026-01 终止 | description=- | FAIL | P0/P1 字段命中 0/1；缺 description(agent=None) |
