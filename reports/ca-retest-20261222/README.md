# CA 单日公告抽样复测结果（2026-12-22）

模型：`deepseek-v4.1-flash`（DashScope，`chat` profile）  
冻结 GT：`ca-gt-freeze-20261221-v3.3`（冻结校验 101 个文件通过）  
本次未修改产品代码、GT、预测或评分规则；未使用 holdout，未替换或重试样本。所有 51 条公告均一次完成。

## 1. 总体结果

| 批次 | 范围 | 评估公告 | A | B | C | D（引擎分组） | 主通过 (A+B)/(A+B+C) | 95% Wilson 区间 | 值+状态全通过 | 事件检出 |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 回归 | 固定 regression 划分，27 事件 / 33 公告 | 33 | 11 | 14 | 8 | 0 | **25/33 = 75.8%** | 59.0%–87.2% | 22/33 | 32/33 |
| 新抽样 | 9 类各 2 个未参与前 9 条和回归的 development 事件 | 18 | 6 | 8 | 4 | 0 | **14/18 = 77.8%** | 54.8%–91.0% | 14/18 | 18/18 |

- 回归批次中 2 条冻结 GT 节点含 `UNRESOLVED` required 字段（CART 2026-02-26、FLEX 2026-12-11），按设计应列为 GT 待裁决、不计入 A/B/C。剔除后为 **25/31 = 80.6%**（63.7%–90.8%）；上表的主通过是把它们当作 C 的引擎原始结果。
- 新抽样 18 条没有 `UNRESOLVED/BLOCKED` required 字段，无需剔除。
- 当前引擎的 `completeness_group` 在字段合同存在时会把“事件未检出”也归入 C（ORI 2025-12-17 即如此），所以“D=0”不能当作事件零漏检；事件检出请另看本表最后一列。
- 值是冻结引擎口径的 `(A+B)/(A+B+C)`，不是来源审核签核；B 表示事件识别成功、已知字段正确，但该公告 required 中存在 GT 标注的“公告日未披露”字段。

### 字段级补充

| 批次 | 值命中/总数 | 状态命中/总数 | 捏造字段（GT 为未披露/未知而预测出值） | 严格仅显式值 |
|---|---:|---:|---:|---:|
| 回归 33 | 88/100 | 135/150 | 3 | 75/100 |
| 新抽样 18 | 53/57 | 87/88 | 0 | 41/57 |

回归批次的 3 个捏造字段分别出现在 HBIA（`ex_date`=2026-06-08，PRESENT）、SPRU（`buyback_price`=$2.70，PRESENT）、WDC（`ex_date`=2026-12-04，DERIVED）；WDC 的问题在上一轮 9 条复测中已存在。  
新抽样 18 条未出现捏造字段。

## 2. 新抽样 18 条按类型

| CA 类型 | A | B | C | 通过/评估 |
|---|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 0 | 2 | 0 | 2/2 |
| DEMERGER_OR_SPIN_OFF | 0 | 2 | 0 | 2/2 |
| MERGER_AND_ACQUISITION | 2 | 0 | 0 | 2/2 |
| REGULAR_CASH_DIVIDEND | 2 | 0 | 0 | 2/2 |
| RETURN_OF_CAPITAL | 0 | 2 | 0 | 2/2 |
| RIGHTS_ISSUE | 0 | 1 | 1 | 1/2 |
| SPECIAL_CASH_DIVIDEND | 0 | 0 | 2 | 0/2 |
| STOCK_OR_BONUS_DIVIDEND | 1 | 1 | 0 | 2/2 |
| STOCK_SPLIT_REVERSE | 1 | 0 | 1 | 1/2 |

FAIL 详情：

| 证券/公告日 | CA | 失败字段 | GT | 预测 |
|---|---|---|---|---|
| LEE 2025-11-10 | RIGHTS_ISSUE | `subscription_ratio` | one basic right plus over-subscription | 1 right per 1 common share |
| FIZZ 2024-06-13 | SPECIAL_CASH_DIVIDEND | `ex_date` | 2024-06-24 | NOT_DISCLOSED_AT_ANNOUNCEMENT |
| AREB 2026-01-22 | STOCK_SPLIT_REVERSE | `ex_date` | 2026-02-02 | 2025-01-05 |
| TCPC 2025-02-27 | SPECIAL_CASH_DIVIDEND | `amount_per_share` | 0.04 | 0.25 |

## 3. 回归 33 条失败详情

| 证券/公告日 | CA | 失败字段/问题 | GT | 预测 |
|---|---|---|---|---|
| PLSE 2024-03-28 | RIGHTS_ISSUE | `subscription_price` | lesser of $10.00/unit or 10-day VWAP | 2.05 |
| KLXE 2026-08-10 | RIGHTS_ISSUE | `subscription_ratio` | pro rata | 1 right per 1 share; 3.885 shares per right |
| DIS 2026-11-17 | REGULAR_CASH_DIVIDEND | `amount_per_share` | 1.00 | 2.00 |
| ORI 2025-12-17 | SPECIAL_CASH_DIVIDEND | 事件未检出 | amount 2.50, ex_date 2026-01-02 等 | 无预测 |
| FGNX 2025-11-21 | BUYBACK_OR_TENDER | `buyback_price`、`buyback_ratio` | $3.45/股、0.08 | 未披露、8% |
| DD 2025-10-15 | DEMERGER_OR_SPIN_OFF | `stock_rate`、`child_ticker` | child 1 / parent 2、Q | 均未披露 |
| FLEX 2026-12-11 | DEMERGER_OR_SPIN_OFF | 部分字段，且有 `UNRESOLVED` GT | `stock_rate` 1:1；child_ccy/child_issuance 等 UNRESOLVED | `stock_rate` 未披露；其余待裁决 |
| CART 2026-02-26 | BUYBACK_OR_TENDER | 全部 required 为 `UNRESOLVED` GT | 待裁决 | 未披露 |

FLEX 2026-12-11、CART 2026-02-26 两条应作为 GT 待裁决单独保留，不应计入通过率分母。

## 4. 与上一轮 9 条的对应关系

回归 33 条包含上一轮 9 条（FGNX 2025-09-09、FLEX 2026-05-05、UNP 2025-07-29、WDC 2026-10-22、GNL 2026-02-02、PLSE 2024-03-28、UUU 2025-09-02、CLRO 2025-06-30、FTLF 2025-02-05），本次复跑逐条分组与上一轮完全一致：A=4、B=4、C=1（PLSE）。WDC 的捏造 `ex_date` 也复现。

## 5. 运行信息与文件

- 回归：`runs/r33v1/batch-summary.json`；逐案目录 `runs/r33v1/o/`；33 条，墙钟 519.67 秒，模型调用 122 次，输入 103,027 / 输出 14,810 tokens。
- 新抽样：`runs/r18v1/batch-summary.json`；逐案结果 `runs/r18v1/o/`；18 条，墙钟 255.59 秒，模型调用 58 次，输入 46,068 / 输出 7,152 tokens。
- 运行驱动：`runs/batch_retest.py`（每个案例独立预算、一次执行，无重试；GT 文件只用评分端，未传入 agent）。
- 预算沿用 `runs/r18v1/manifest.json`：每案最多 8 次模型调用、20,000 tokens、4 个研究动作、2 个计划、30 秒研究、8 份 filing、12 份文档、11 个 family、35 次 SEC 请求，单案例超时 240 秒，2 并发。
- 代码指纹与 `runs/r18v1/manifest.json` 的 9 个文件哈希一致；冻结 GT 读取自 `data/ca-gt-freezes/ca-gt-freeze-20261221-v3.3/`。
- holdout（34 事件 / 43 公告）未运行，保持封存。

## 6. 结论边界

- 本次是两条 development 侧样本的实时复测，不是 holdout 验收，不是全量 210 公告成绩，也不能外推为全量约 75%–78% 的准确率。
- 新抽样每类仅 2 条，类型成绩只用于定位问题，不足以形成类型级能力结论。
- 4 个新抽样失败集中在 `ex_date`（FIZZ 缺、AREB 错年）、特别股息金额（TCPC）和配股比例（LEE）；回归批次还暴露配股价、股息金额、分拆字段、回购比例表示以及 1 条事件漏检。
- 下一步应优先修这些具体字段规则，再在相同预算、模型和评分口径下复跑固定回归；不要使用本轮结果反向调整 GT，也不要把 holdout 用于调参。
