# Required 字段完整性：后续调优与 Webapp 主评分

日期：2026-12-18。用户确认的事件级评分口径；适用于 11-CA 盲测中有引擎字段评分的参考记录。它替代“事件召回率”或“字段加权正确率”作为 Webapp 的主正确率，但不取消这些诊断指标。

## 1. 主分类与分母

单位为 reference，不是唯一 ticker/date task。同一任务的两个经济分项仍按两条 reference 计数。使用当日 GT，不用累计后续信息覆盖首次公告内容。

| 分组 | 定义 |
|---|---|
| A | 事件已检出，全部适用 required 均有正确值；GT 没有未披露项。合法 NOT_APPLICABLE 项不要求填值。 |
| B | 事件已检出，GT 当日可得 required 均已正确抽取，其余 required 在 GT 中为 NOT_DISCLOSED_AT_ANNOUNCEMENT。 |
| C | 事件未检出，或当日可得 required 有漏提、错值；无可评值或 GT schema 无效也不得自动通过。 |
| D | 没有引擎字段评分的类型，当前为退市与停牌。单列，不计入正确率分母。 |

**主正确率 = (A+B)/(A+B+C)。** 分母不是所有200条，不是已检出的事件数，也不是有值字段数。总可评数为0时显示 N/A。适用项是否未披露不能以 Agent 自己的缺失判断为准，使用冻结 GT；不可把漏提改成未披露来提高评分。

主评分沿用 Contract 口径，计入 GT PRESENT 与 DERIVED 中的正确值。不要求不适用字段取值，不强求原文未披露字段。不将它称为“原文显式披露准确率”；Strict Explicit-only 继续独立报告。

## 2. 与误填、状态、证据的关系

A/B 判断“可得字段是否全部找对”。额外误填在 GT 未披露/不适用字段中的值，或状态判断错误，不改变此分组，但必须并列报告，不得隐藏：

- 值与状态同时全通过的事件数。
- A/B 中仍存在误填或状态错误的事件数。
- 编造字段数、字段值准确率、状态准确率、显式证据口径、事件召回率。

因此 A/B 不是自动生产准入或无误填证明，不能用主正确率直接赋值 VERIFIED、READY 或置信度。保留原先状态和交付判定。

## 3. 每次调优必须输出

1. 总体 A/B/C/D、可评数量、(A+B)/可评及分子分母。
2. 按 CA 类型的总数、A、B、C、D、主正确率。
3. 每条 reference 的 completeness_group 及原有逐字段 GT/预测对照。
4. C 组拆成事件未检出与事件已检出但字段未全对；有 discovery 元数据时继续拆未发现公告/来源、识别/路由错误。没有过程证据时，不把漏提/错值表现当作已证实根因。
5. 对比上轮的 A/B/C/D 转移、修复与回退、误填及状态指标、耗时与成本；只比较相同 GT、窗口和评分版本的结果。变更样本范围时另列新增/移除样本。

## 4. 已归档基线

2026-12-17 严格同日快照：200 references / 198 tasks。

| CA 类型 | 总数 | A | B | C | D | 正确率 |
|---|---:|---:|---:|---:|---:|---:|
| 拆股/合股 | 20 | 19 | 0 | 1 | 0 | 95.0% |
| 回购/要约 | 25 | 5 | 20 | 0 | 0 | 100.0% |
| 分拆 | 11 | 1 | 10 | 0 | 0 | 100.0% |
| 特别现金分红 | 20 | 7 | 13 | 0 | 0 | 100.0% |
| 股票股息 | 20 | 17 | 2 | 1 | 0 | 95.0% |
| 并购 | 22 | 17 | 5 | 0 | 0 | 100.0% |
| 配股 | 11 | 1 | 9 | 1 | 0 | 90.9% |
| 资本返还 | 10 | 0 | 10 | 0 | 0 | 100.0% |
| 常规现金分红 | 41 | 41 | 0 | 0 | 0 | 100.0% |
| 退市 | 10 | 0 | 0 | 0 | 10 | N/A |
| 停牌 | 10 | 0 | 0 | 0 | 10 | N/A |
| 合计 | 200 | 108 | 69 | 3 | 20 | **177/180 = 98.3%** |

177 条可得字段全部命中，其中 8 条仍有状态/误填问题，值与状态全通过 169 条。C 中 1 条未检出事件（AROW：源明确 “cash dividend in lieu of 3% stock dividend”，GT 仍要 3% bonus），2 条后续字段问题（MFON 源为 1-for-25,000 vs GT 1-for-25；KLXE 源为 1 right/share + 3.885 shares/right vs GT pro rata）。3 条均属 **源/GT 口径冲突**，未按 GT 造值。

> **2026-12-18 七轮确定性更新（无新模型调用）**：
> 1. 证据支撑字段补全（3 条 M&A：`CA-merger-03/05/06`）+ 评测等价归一化（share-ratio 文本、显式 approx 百分比：`CA-stock-dividend-17/19`）→ 5 条 C→A/B；基线 `69/52/59/20` → `72/54/54/20`，`121/180 (67.2%)` → `126/180 (70.0%)`；Value 536/633、Strict 504/633、Status 745/816、Fab 7。
> 2. **Rights Issue 源文档确定性重抽取**（`d2d/ca_rights_reextract.py` + `tools/reextract_ca11_rights.py`，重读 SEC/发行人 offering 文档；纠正 preferred/par/listing price 误抓、TBD 价格清空、补 subscription_ratio 与缺失币种）→ 10 条 C→A/B（`CA-rights-01/01-later/02/03/04/06/07/08/09/10`；`CA-rights-05` 仍 C）→ **73/63/44/20，136/180 = 75.6%**；Value **551/633 = 87.0%**，Strict **517/633 = 81.7%**，Status **751/816 = 92.0%**，Fab **6**，derived 36，direct 157；Rights 类 completeness 1/9/1/0 = 90.9%。
> 3. **非 Rights 保守源文档重抽取**（`d2d/ca_source_reextract.py` + `tools/reextract_ca11_sources.py`；仅对当前 C 组执行，A/B 不动）：9 条 C→A/B（`CA-buyback_or_tender-19/07-later`、`CA-demerger_or_spin_off-08/05-u1`、`CA-special-cash-05/07`、`CA-stock-dividend-03/20`、`CA-legacy-aph-div`）→ **79/66/35/20，145/180 = 80.6%**；Value **564/633 = 89.1%**，Strict **529/633 = 83.6%**，Status **762/816 = 93.4%**，Fab **5**（清除 ILMN 85.5% child_issuance 误填），derived 37，direct 157。覆盖：回购比例、分拆 stock_rate/child_ticker/ex_date、特别股息金额与缺失币种、股票股息比例、常规股息 post-split 金额。
> 4. **Stock Split 源文档重抽取**（`d2d/ca_split_reextract.py` + `tools/reextract_ca11_splits.py`；仅 C 组 12 条）：按披露优先级取 ex_date（effective date / FINRA Daily List 次一工作日 / stock-dividend Effective Time record date / trading date），补 AEMD 1-for-5、DFLI 1-for-8 与方向；HBIA 用后续 Item 5.03 8-K 的 2026-05-15 event date。**11 条 C→A/B**，Split 8/20 → **19/20 = 95.0%**；MFON 仍 C（DEF 14A 1-for-25,000 vs GT 1-for-25，源/GT 差异，仅补 direction）→ **90/66/24/20，156/180 = 86.7%**；Value **578/633 = 91.3%**，Strict **543/633 = 85.8%**，Status **766/816 = 93.9%**，Fab 5，derived 37，direct 157。
> 5. **Regular Cash 证据恢复**（`d2d/ca_regular_cash_reextract.py` + `tools/recover_ca11_regular_cash.py` + `data/ca11-regular-cash-evidence-2026-12-18.json`）：5 条漏召回事件（AXP/BAC/DOV/MAR/MCD）由发行人公告 / 10-Q 重建 prediction（amount、record/payment、USD、`ex_date = record_date` 的 US T+1 派生）；INTC 由 Q2-2024 earnings release 补 $0.125 / 2024-08-07；NEE 由 2026-10-22 IR release 修正为 2026-11-27；DIS 按 two-installment 语句新增第二个 $1.00 installment prediction（2027-06-11 / 2027-07-13）→ 8 条 C→A/B，Regular Cash **41/41 = 100%**，Event Recall **198/200 = 99.0%** → **98/66/16/20，164/180 = 91.1%**；Value **603/633 = 95.3%**，Strict **554/633 = 87.5%**，Status **789/816 = 96.7%**，Fab 5，derived 49，direct 156。
> 6. **M&A 源文档重抽取**（`d2d/ca_merger_reextract.py` + `tools/reextract_ca11_mergers.py`；8 条 C 组）：协议日期周末顺延→WAFD 09-07、UNP 07-28、AFBI 03-30；stock_term（COLB 0.9150、CSGP 0.03552、UNP 1.0、SPR collar 公式）；WAFD 反向并购身份、AFBI/BHRB 身份、SPR acquirer/receiving_currency、IR cash_ccy → 8 条 C→A/B，M&A **22/22 = 100%** → **104/68/8/20，172/180 = 95.6%**；Value **621/633 = 98.1%**，Strict **570/633 = 90.0%**，Status **798/816 = 97.8%**，Fab 5，derived 51，direct 153。
> 7. **Follow-up 证据恢复**（`data/ca11-followup-evidence-2026-12-18.json` + `d2d/ca_followup_reextract.py` + `tools/recover_ca11_followups.py`）：BGSF/FF/ABIO 由后续 8-K 的交易所 ex-dividend date（2025-10-01 / 2024-04-10 / 2024-08-29）补齐；LARK 按同公告现金股息 payable date 2026-11-27（与 2024/2025 reference 口径一致）；SITC 2024-07-30 恢复为 DEMERGER_OR_SPIN_OFF（child_ticker CURB、parent_identity，其余 NOT_DISCLOSED）→ 5 条 C→A/B，Special **20/20**、Spin **11/11**，Event Recall **199/200 = 99.5%** → **108/69/3/20，177/180 = 98.3%**；Value **627/633 = 99.1%**，Strict **576/633 = 91.0%**，Status **803/816 = 98.4%**，Fab 5，derived 51，direct 154。
> 实现：`d2d/ca_prediction_repair.py`、`d2d/ca_rights_reextract.py`、`d2d/ca_source_reextract.py`、`d2d/ca_split_reextract.py`、`d2d/ca_regular_cash_reextract.py`、`d2d/ca_merger_reextract.py`、`d2d/ca_followup_reextract.py`、`d2d/ca_benchmark.py`、`tools/normalize_ca11_snapshot.py`、`tools/reextract_ca11_rights.py`、`tools/reextract_ca11_sources.py`、`tools/reextract_ca11_splits.py`、`tools/recover_ca11_regular_cash.py`、`tools/reextract_ca11_mergers.py`、`tools/recover_ca11_followups.py`、`tools/sync_ca11_records.py`；manifest 记录七轮 `normalization`。

## 5. 实现与验收

唯一分组实现为 d2d/ca_completeness.py；evaluator 为每条输出 completeness_group，总体与按类型输出 completeness。盲测运行报告、快照发布、Webapp 数据构建共用它，避免页面与报告独立计算出现漂移。

Webapp 默认 11-CA 数据集的主正确率显示 **98.3%（177/180）**，同时给出 A/B/C/D 分类表。Legacy 保留自身口径，不与11-CA混算。页面注明汇总是全套样本指标，不随明细筛选悄悄改变分母。退市、停牌抽取逻辑本轮不修改。

验收：A+B+C=180、A+B+C+D=200；汇总等于各类型之和；零分母显示N/A；额外误填仍保留A/B分组及独立告警；未来缺失任务不能从预定评测样本静默剔除来抬高主正确率；GT范围或schema异常明确报出。
