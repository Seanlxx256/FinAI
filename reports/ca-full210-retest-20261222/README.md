# 210条公告全量复测结果

范围：冻结GT ca-gt-freeze-20261221-v3.3 的210条公告；停牌和退市20条排除。

执行状态：{'COMPLETED': 210}。

原始成绩：157/210 = 74.76%；A/B/C/D：88/69/53/0。
GT待裁决15条单列后：155/195 = 79.49%。原始分母与失败记录完整保留。

| 类别 | A | B | C | D | GT待裁决 |
|---|---:|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 5 | 20 | 11 | 0 | 3 |
| DEMERGER_OR_SPIN_OFF | 2 | 9 | 7 | 0 | 6 |
| MERGER_AND_ACQUISITION | 18 | 2 | 3 | 0 | 3 |
| REGULAR_CASH_DIVIDEND | 28 | 2 | 11 | 0 | 1 |
| RETURN_OF_CAPITAL | 0 | 10 | 0 | 0 | 0 |
| RIGHTS_ISSUE | 1 | 9 | 3 | 0 | 2 |
| SPECIAL_CASH_DIVIDEND | 3 | 14 | 11 | 0 | 0 |
| STOCK_OR_BONUS_DIVIDEND | 15 | 2 | 4 | 0 | 0 |
| STOCK_SPLIT_REVERSE | 16 | 1 | 3 | 0 | 0 |

模型：deepseek-v4.1-flash；2个worker；每条8次模型调用、20000 token、4个研究动作、2次规划、30秒研究预算，进程超时240秒。每条执行一次，没有失败重试。
用量：{'calls': 745, 'input_tokens': 608159, 'output_tokens': 89707}；总耗时2835.3秒。

代码快照指纹检查通过；文档公开日期检查957份，未来或无日期异常0份。此检查不证明可变网页历史正文。

## C类明细

- NRIM 2025-08-25（CA-stock_split_reverse-08）：字段差异：ex_date
- MFON 2025-08-05（CA-stock_split_reverse-11）：字段差异：split_ratio
- SGN 2024-11-18（CA-stock_split_reverse-15）：字段差异：ex_date
- SITC 2024-07-30（CA-demerger_or_spin_off-05）：字段差异：child_ticker
- VGAS 2026-12-01（CA-special-cash-05）：未发现事件
- TDG 2025-08-20（CA-special-cash-08）：字段差异：ex_date
- SWI 2024-03-15（CA-special-cash-17）：字段差异：ex_date
- LARK 2024-10-30（CA-stock-dividend-13）：字段差异：ex_date
- LARK 2025-10-29（CA-stock-dividend-14）：字段差异：ex_date
- AROW 2024-10-03（CA-stock-dividend-16）：未发现事件
- NBBK 2025-06-05（CA-merger-17）：字段差异：receiving_currency
- KLXE 2026-08-10（CA-rights-05）：字段差异：subscription_ratio
- ABBV 2026-10-30（CA-legacy-abbv-div-2027-01-15）：字段差异：amount_per_share
- APH 2026-08-06（CA-legacy-aph-div-2026-09-22）：未发现事件
- APH 2026-10-28（CA-legacy-aph-div-2026-12-22）：未发现事件
- AXP 2026-09-28（CA-legacy-axp-div-2026-10-09）：未发现事件
- BAC 2026-10-21（CA-legacy-bac-div-2026-12-04）：GT待裁决：ex_date
- DOV 2026-11-06（CA-legacy-dov-div-2026-11-30）：未发现事件
- GOOGL 2026-10-28（CA-legacy-googl-div-2026-12-07）：字段差异：amount_per_share
- INTC 2024-08-01（CA-legacy-intc-div-2024-08-07）：字段差异：amount_per_share, currency, ex_date
- MAR 2026-11-05（CA-legacy-mar-div-2026-11-19）：未发现事件
- MCD 2026-09-17（CA-legacy-mcd-div-2026-12-01）：未发现事件
- MSFT 2026-12-02（CA-legacy-msft-div-finai-2026-12-02）：字段差异：amount_per_share, currency, ex_date
- ZYME 2025-11-18（CA-buyback_or_tender-07-later-20251118）：字段差异：buyback_ratio
- CSGP 2025-02-28（CA-merger-14-u1）：字段差异：
- BGSF 2025-09-16（CA-special-cash-01-update-20250916）：未发现事件
- FF 2024-03-15（CA-special-cash-10-update-20240315）：字段差异：amount_per_share, currency
- ABIO 2024-08-26（CA-special-cash-11-update-20240826）：未发现事件
- SIGA 2024-03-13（CA-special-cash-18-review02-20240313）：未发现事件
- ORI 2025-12-17（CA-special-cash-20-review02-20251217）：未发现事件
- GNTY 2025-09-18（CA-special-cash-06-review02-20250918）：未发现事件
- COST 2026-11-11（CA-special-cash-13-review02-20261111）：未发现事件
- LQR 2024-02-12（CA-stock-dividend-18-review02-20240212）：未发现事件
- ETD 2024-08-02（CA-special-cash-19-review02-20240802）：未发现事件
- PRG 2026-11-02（CA-buyback_or_tender-01-review02-20261102）：GT待裁决：buyback_price, buyback_ratio, event_date
- RMBS 2024-05-02（CA-buyback_or_tender-20-review02-20240502）：GT待裁决：buyback_ratio, event_date
- CART 2026-02-26（CA-buyback_or_tender-16-review02-20260226）：GT待裁决：buyback_price, buyback_ratio, event_date
- FLEX 2026-12-11（CA-demerger_or_spin_off-02-review02-20261211）：GT待裁决：child_ccy, child_issuance, ex_date, parent_identity
- HON 2026-06-05（CA-demerger_or_spin_off-09-review02-20260605）：GT待裁决：child_ccy, child_issuance, ex_date, parent_identity
- FDX 2026-05-13（CA-demerger_or_spin_off-07-review02-20260513）：GT待裁决：child_ccy, child_issuance, ex_date, parent_identity
- HON 2025-10-01（CA-demerger-hon-solstice-2024-10-08-review02-20251001）：GT待裁决：child_ccy, child_issuance, ex_date, parent_identity
- GE 2022-11-30（CA-demerger-ge-healthcare-2021-11-09-review02-20221130）：GT待裁决：child_ccy, child_issuance, ex_date, parent_identity
- MPTI 2025-02-27（CA-rights-07-review02-20250227）：GT待裁决：currency, ex_date, issuer_identity, subscription_price, subscription_ratio
- LEE 2026-09-11（CA-rights-06-review02-20260911）：GT待裁决：currency, ex_date, issuer_identity, subscription_price, subscription_ratio
- GE 2024-02-29（CA-demerger-ge-vernova-2021-11-09-review02-20240229）：GT待裁决：child_ccy, child_issuance, ex_date, parent_identity
- TCBX 2026-02-02（CA-merger-06-review02-20260202）：GT待裁决：acquirer_identity, cash_ccy, cash_term, event_dates, option_election, receiving_currency, receiving_security, stock_term, target_identity
- MQ 2026-05-05（CA-buyback_or_tender-05-later-20260505）：字段差异：buyback_price
- PD 2026-08-27（CA-buyback_or_tender-08-later-20260827）：字段差异：buyback_price
- ONIT 2026-11-05（CA-buyback_or_tender-12-later-20261105-10q）：字段差异：buyback_price
- SFIX 2026-12-10（CA-buyback_or_tender-13-later-20261210）：字段差异：buyback_price
- OPY 2024-07-26（CA-buyback_or_tender-19-later-20240726）：未发现事件
- DINO 2026-10-30（CA-buyback_or_tender-17-later-20261030）：字段差异：buyback_price
- TW 2026-10-29（CA-buyback_or_tender-15-later-20261029）：未发现事件

[逐条CSV](cases.csv)、[完整结果](result.json)、[原始运行汇总](run/batch-summary.json)。原始证据与评分位于run/o。

本轮固定代码及GT快照，源仓库与停牌、退市GT未修改。首个中止尝试位于相邻full210-20261222目录，不计入成绩。本轮为公告日复测，不代表daily能力；包含既有调优样本，不能把全量成绩称作全新holdout成绩。
