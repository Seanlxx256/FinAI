# 229条全量复测

主评分：{'A': 96, 'B': 80, 'C': 53, 'D': 0, 'evaluated': 229, 'passed': 176, 'accuracy': 0.768559}。229/229执行完成，内部研究异常0。

210条沿用冻结GT；停牌退市使用已审核19条GT（LASE已移除），没有修改GT答案。
模型deepseek-v4.1-flash，windows_curl；cli、计费表及pypdf依赖齐全；2个worker，原单例预算，从空缓存执行一次。

模型回执：{'succeeded': 822, 'suppressed': 59, 'cache_hit': 18}；错误类型：{'none': 840, 'shared_budget_exhausted': 59}。
总耗时：2725.0秒。GT待裁决15条，单列保留。

| 类别 | A | B | C | D |
|---|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 5 | 20 | 11 | 0 |
| DELISTING | 8 | 1 | 0 | 0 |
| DEMERGER_OR_SPIN_OFF | 2 | 9 | 7 | 0 |
| MERGER_AND_ACQUISITION | 17 | 2 | 4 | 0 |
| REGULAR_CASH_DIVIDEND | 28 | 2 | 11 | 0 |
| RETURN_OF_CAPITAL | 0 | 10 | 0 | 0 |
| RIGHTS_ISSUE | 1 | 9 | 3 | 0 |
| SPECIAL_CASH_DIVIDEND | 4 | 14 | 10 | 0 |
| STOCK_OR_BONUS_DIVIDEND | 15 | 2 | 4 | 0 |
| STOCK_SPLIT_REVERSE | 16 | 1 | 3 | 0 |
| TRADING_SUSPENSION | 0 | 10 | 0 | 0 |

## C类明细

- NRIM 2025-08-25：ex_date
- MFON 2025-08-05：split_ratio
- SGN 2024-11-18：ex_date
- SITC 2024-07-30：未发现事件
- TDG 2025-08-20：ex_date
- SWI 2024-03-15：ex_date
- LARK 2024-10-30：ex_date
- LARK 2025-10-29：ex_date
- AROW 2024-10-03：未发现事件
- ONB 2024-11-25：event_dates
- NBBK 2025-06-05：acquirer_identity
- KLXE 2026-08-10：subscription_ratio
- ABBV 2026-09-10：未发现事件
- ABBV 2026-10-30：amount_per_share
- APH 2026-08-06：ex_date
- AXP 2026-09-28：未发现事件
- BAC 2026-10-21：GT待裁决 ex_date
- DOV 2026-11-06：未发现事件
- GOOGL 2026-10-28：amount_per_share
- INTC 2024-08-01：amount_per_share,currency,ex_date
- MAR 2026-11-05：未发现事件
- MCD 2026-09-17：未发现事件
- MSFT 2026-12-02：未发现事件
- ZYME 2025-11-18：buyback_ratio
- CSGP 2025-02-28：
- BGSF 2025-09-16：未发现事件
- FF 2024-03-15：amount_per_share,currency
- ABIO 2024-08-26：未发现事件
- SIGA 2024-03-13：未发现事件
- ORI 2025-12-17：未发现事件
- GNTY 2025-09-18：未发现事件
- COST 2026-11-11：未发现事件
- LQR 2024-02-12：未发现事件
- PRG 2026-11-02：GT待裁决 buyback_price,buyback_ratio,event_date
- ETD 2024-08-02：未发现事件
- CART 2026-02-26：GT待裁决 buyback_price,buyback_ratio,event_date
- RMBS 2024-05-02：GT待裁决 buyback_ratio,event_date
- FLEX 2026-12-11：GT待裁决 child_ccy,child_issuance,ex_date,parent_identity
- HON 2026-06-05：GT待裁决 child_ccy,child_issuance,ex_date,parent_identity
- FDX 2026-05-13：GT待裁决 child_ccy,child_issuance,ex_date,parent_identity
- GE 2022-11-30：GT待裁决 child_ccy,child_issuance,ex_date,parent_identity
- HON 2025-10-01：GT待裁决 child_ccy,child_issuance,ex_date,parent_identity
- MPTI 2025-02-27：GT待裁决 subscription_price,subscription_ratio,currency,ex_date,issuer_identity
- LEE 2026-09-11：GT待裁决 subscription_price,subscription_ratio,currency,ex_date,issuer_identity
- GE 2024-02-29：GT待裁决 child_ccy,child_issuance,ex_date,parent_identity
- TCBX 2026-02-02：GT待裁决 target_identity,acquirer_identity,option_election,cash_term,cash_ccy,stock_term,event_dates,receiving_security,receiving_currency
- MQ 2026-05-05：buyback_price
- PD 2026-08-27：buyback_price
- ONIT 2026-11-05：buyback_price
- TW 2026-10-29：未发现事件
- SFIX 2026-12-10：buyback_price
- DINO 2026-10-30：buyback_price
- OPY 2024-07-26：未发现事件
