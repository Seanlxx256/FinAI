# 失败清单与修复计划（2026-12-09）

HEAD: f9d96c3 · 全 40 组基线：v22 = 18/40 (45%)

## A. 有候选但缺金额（最可修）
| 票 | 缺 | 根因 | 修法 |
|---|---|---|---|
| LOW-2026-11-13 | amount | 金额表述未覆盖 / 需 XBRL | 接 XbrlAdapter 季度带金额 |
| LOW-2026-08-28 | amount, record, pay | 同上 + 日期 | 同上 + 8-K 正文日期 |

## B. SEC 有文档但 0/不完整候选（提取层）
| 票 | SEC 现状 | 修法 |
|---|---|---|
| MCD-2026-09-17 | 1 filing / 2 docs / 0 cand | 查该 10-Q 股息表提取；XBRL 金额兜底 |
| MAR-2026-11-05 | 1 filing / 2 docs / 1 partial cand | 同上 |
| ECL-2026-08-06 | 待查 | 同上 |

## C. filing 未匹配（发现层）
| 票 | 现象 | 修法 |
|---|---|---|
| META-2026-09-10 | SEC matching_filings=0 | 接 EDGAR 全文检索（efts.sec.gov）按 "dividend" 检索 |

## D. 回归（v22 曾 PASS）
| 票 | 现象 | 修法 |
|---|---|---|
| BAC-2026-10-21 | 0 候选 | 与新预算/发现层时限相关性待查；单跑复现 |

## E. WAF 硬拦截（需绕行，非提取问题）
AXP, BKR, BMY, DOV, JNJ → robots/内容 403。
修法：SEC 优先（XBRL+全文检索）+ Wayback 兜底；不改 robots 403 语义。

## 已确认的最高杠杆动作
1. 接 `d2d/sources/xbrl.py` 的 `XbrlAdapter`（已存在但全库未 import）
   - companyconcept: CommonStockDividendsPerShareDeclared
   - 保留 _PERIOD_BANDS 的季度带过滤（审计显示 24 笔 miss 是取到年度口径）
2. 接 EDGAR 全文检索补 filing 匹配
3. SEC 合规 UA（含邮箱）+ ≤10 req/s 节流
4. BAC 单跑复现

## 审计证据
`tools/sec_xbrl_audit.py` → runs/sec-xbrl-audit.json
40 笔：hit 4 / miss 24（均为整数倍周期口径）/ no-fact 6 / err 6
