# 各 CA 类型的关键字段设计（决定"什么才算抓到"）

设计原则
- **P0 核心**：缺一即不能算该事件被识别（与 GT 的 exact-match 字段对齐）
- **P1 重要**：构成完整描述，参与部分得分/审计，但不单独判 PASS
- **P2 可选**：加分信息（溢价、融资、税负等）
- 每个字段必须写出：SEC 载体（表单+章节）、惯用句式、校验规则（交叉验证）

---

## 1. STOCK_SPLIT（8 例）
| 优先级 | 字段 | SEC 载体 | 句式/线索 | 校验 |
|---|---|---|---|---|
| P0 | 拆分比例 new_per_old | 8-K(2.02/8.01 ex99.1)、10-Q 股本附注、10-K、DEF 14A | "X-for-Y stock split"; "four-for-one"; "a 4:1 split" | 比例 ∈ 整数常见值；分拆前后股本 ≈ ×比例 |
| P0 | announcement_date | 8-K 新闻稿/委托书 | "announced a ... split" | 早于 record/effective |
| P0 | effective_date | 8-K/10-Q | "effective on Month D, YYYY"; "began trading split-adjusted" | 不早于 announcement |
| P1 | record_date | 8-K/10-Q | "record date", "holders of record" | announcement ≤ record ≤ effective |
| P1 | legal_effective_date / market_effective_date | 8-K/10-Q | "legal effective", "market effective" | 二者通常相差 1-2 天 |
| P1 | 拆股后代码/名称变化 | 8-K、FINRA notice | "will begin trading under symbol" | 与 effective 同日 |
| P2 | 零碎股处理（现金替代） | 8-K/10-Q | "cash in lieu of fractional shares" | — |
| P2 | 拆股动机/价格影响 | 新闻稿 | — | — |

## 2. MERGER / ACQUISITION（7 例）
| 优先级 | 字段 | SEC 载体 | 句式/线索 | 校验 |
|---|---|---|---|---|
| P0 | target 标的名称 | S-4/S-4A、425、8-K(2.01)、10-Q 附注 | "acquired X", "merger with X", "acquisition of X" | 与 acquirer 不同主体 |
| P0 | consideration 类型与金额（total / per-share） | S-4、425、8-K(9.01 exhibit)、10-Q 附注 | "$X million cash", "for $X per share", "stock-for-stock" | total ≈ per-share × 稀释股本（±10%）；币种一致 |
| P0 | completion_date（GT 口径） | 8-K(2.01)、10-Q/10-K 附注 | "completed the acquisition ... on Month D, YYYY" | ≥ announcement_date |
| P0 | transaction_status | 8-K(2.01)、10-Q | "completed"/"terminated"/"pending" | 与 completion_date 存在性一致 |
| P1 | announcement/signing_date | 8-K(8.01)、425 | "entered into a definitive agreement" | 早于 completion |
| P1 | exchange_ratio（股票对价时） | S-4、425 | "each share ... converted into X shares" | 比例与股价一致 |
| P2 | premium to unaffected price | 425/新闻稿 | "premium of X% to ..." | — |
| P2 | financing、breakup fee、regulatory approvals | S-4、8-K | — | — |

## 3. SPIN_OFF / SEPARATION（3 例）
| 优先级 | 字段 | SEC 载体 | 句式/线索 | 校验 |
|---|---|---|---|---|
| P0 | parent（ticker/名称） | Form 10、8-K(2.01)、10-Q | "spin-off of X by Y" | 与 child 不同 |
| P0 | child 名称与 ticker | Form 10/10-12B、S-1、8-K、10-Q | "distribution of shares of X (ticker: Z)" | ticker 1-5 位；与 parent 不同 |
| P0 | completion/distribution_date | 8-K(2.01)、10-Q | "completed the separation on Month D, YYYY"; "distributed" | ≥ record_date |
| P1 | record_date | 8-K/10-Q | "holders of record on" | record < distribution |
| P1 | distribution_ratio | 8-K/10-Q | "one share of X for every Y shares of Y" | ratio × parent shares ≈ child shares outstanding |
| P1 | 交易性质（tax-free/ taxable） | Form 10、8-K、10-Q | "tax-free distribution" | — |
| P2 | 分拆后资本结构、债务分配 | Form 10 | — | — |

## 4. OTHER_CORPORATE_ACTION（2 例，GT 为回购/终止类）
| 优先级 | 字段 | SEC 载体 | 句式/线索 | 校验 |
|---|---|---|---|---|
| P0 | action_type | 8-K(7.01/8.01/2.02)、10-Q 流动性附注 | "share repurchase program", "authorized", "terminated" | 与金额/股份字段匹配 |
| P0 | authorization_amount（币值）或 authorized_shares | 8-K、10-Q 附注、MD&A | "authorized ... $X billion", "up to N shares" | 金额与股份两者至少一项 |
| P0 | announcement/effective_date | 8-K、10-Q | "on Month D, YYYY, the Board approved" | — |
| P1 | program_status（new/extension/termination） | 8-K、10-Q | "replaced", "increased", "completed" | 与 description 语义一致 |
| P1 | expiry / remaining capacity | 10-Q、8-K | "remaining ... as of" | ≤ authorization |
| P1 | description（归一化中文/英文摘要） | 全部 | 由上述字段生成规范化描述 | GT 为中文描述，评分离不作严格字符串等值，用关键要素匹配 |

---

## 5. 抽取顺序与校验流水线（通用）
```
1) 8-K 优先：2.01/2.02/7.01/8.01 + exhibit 99.1（公告当天最全）
2) 定期报告附注：10-Q/10-K（金额、完成日、股本变动）
3) 专项文件：S-4/425（并购条款）、Form 10/10-12B（分拆）
4) 委托书 DEF 14A/DEFM14A（股东批准与生效条件）
5) 交叉校验：
   - 日期：announcement ≤ record ≤ effective/completion（按类型）
   - 数值：拆股比例 ↔ 股本变化；并购对价 ↔ 每股价×股本；
          分拆比例 ↔ 子公司股本；回购额度 ↔ 现金流出
   - 状态：completion_date 存在 ⇔ status=completed
6) 证据留存：每个字段记录 quote/span + 表单/日期（与股息管线同一套 evidence 结构）
```

## 6. 评分口径建议（与 GT 对齐）
- **PASS** = 该 family 的全部 P0 字段与 GT 完全一致（金额/比例按数值，日期按日期，名称按归一化）
- **PARTIAL** = P1 字段覆盖率（用于迭代与诊断，不改变 PASS 判定）
- `OTHER` 的 description 字段用要素匹配（金额/类型/日期齐备）代替字符串等值
