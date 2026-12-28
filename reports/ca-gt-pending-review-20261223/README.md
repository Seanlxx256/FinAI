# 229条 GT 待裁决字段证据复核（2026-12-23）

> 裁定后的 15 条 live 复测见
> [`reports/ca-pending-gt-retest-20261223/README.md`](../ca-pending-gt-retest-20261223/README.md)：
> 13 C 仍为 C、2 A 仍为 A；10 条 C 的待裁决字段已清空，但抽取/发现仍未通过。

本报告只做 **GT 字段级裁定**，不是新的一轮 Agent 准确率成绩，也没有修改冻结父版
`ca-gt-freeze-20261221-v3.3`。候选公告 GT 为
`data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`。

## 范围与结果

- 复核对象：229 条全量报告中带 `gt_pending` 的 **15 条公告记录**，其中 **13 条 C**、**2 条 A**。
- 依据：任务日当天或之前的官方原文、官方 8-K/10-Q/10-K、SEC 附件、发行人或交易所公告。没有用模型预测反推 GT。
- 15 条合计有 **54 个原待裁决 required 字段**。本轮对其中 11 个 C 类案例的 42 个字段做了替换：
  **40 个**得到确定状态（含 `NOT_DISCLOSED_AT_ANNOUNCEMENT`），**2 个**仍为合同性 `UNRESOLVED`；
  MPTI/LEE 的 10 个字段按终止政策保留未决，2 条 A 的 2 个公式/collar 字段也保持未决。
- 因此最终仍有 **14 个未决 required 字段**（见下），其余 40 个从“待裁决”变为确定状态。
- 13 条 C 中，**10 条的待裁决字段已全部获得确定状态**；剩下 **3 条**仍保留未裁决：
  - TCBX 2026-02-02：现金/股票对价是持有人选择分支，不能压成一个无条件 scalar；
  - MPTI、LEE：权利发行取消/撤回，按既有 GT 政策不算 required 补齐，字段保持未决。
- 2 条 A（TCBX 初始 `cash_term`、CSGP 初始 `stock_term`）是公式/带 collar 的美元价值，
  复核确认继续保持 `UNRESOLVED`，没有为了凑 A 改成数值或 `NOT_APPLICABLE`。
- 合计仍有 14 个未决 required 字段（TCBX follow-up 2、MPTI 5、LEE 5、TCBX 初始 1、CSGP 初始 1），
  与冻结父版一致地保留，不冒充完成。
- **未升级**整条记录的 `review_status`/`source_reviewed_count`；父版冻结入口、`pending_gt_review`
  计数和 Webapp 均未改写。字段级结论记录在候选 GT 的 `pending_field_review` 和逐字段证据中。

候选文件来自父版哈希校验，只替换这 15 条记录中列明的字段，其余 215 条逐对象保持一致。
复核工具：`tools/adjudicate_ca_pending_gt.py`。可重复运行该工具重建候选。

## 关键口径

1. **`NOT_DISCLOSED_AT_ANNOUNCEMENT` 是已裁定状态**，不是补值失败。只有完整读源后确认该公告
   未给出字段，才使用该状态。
2. **`child_ccy`**：分拆公告只写 Nasdaq/NYSE 上市地，未写交易币种；按既有 GT 口径不用上市地或
   面值自动推导 USD，因此保留为未披露。
3. **`child_issuance`**：是分拆中发行的 child 股份总数，不是分配比例。FDX 的 Form 10 明确写出
   约 119,273,833 股（约数，按 2:1 分配和 2026-02-28 股本计算），记 `PRESENT` 并保留
   `value_qualifier=approximately`。其它分拆只写“all outstanding”或 88%/80.1% 比例，没有总数，
   记未披露。
4. **分拆 `ex_date`**：只使用原文明确的 **ex-distribution market 起始日**（FLEXV、HONIV、
   HON WI、FDX WI、GE WI），不把分配日、记录日或 child 首个交易日代替。GE HealthCare 原文只有
   record/distribution/child trading 日期，没有 ex-distribution 日期，保持未披露。
5. **回购后续节点的 `event_date`**：沿用同一经济事件的原始公告日（root event date），而不是后续
   10-K/10-Q/8-K 的 filing date。该事件日期在 root 节点及其官方来源中已经裁定。
6. **BAC `ex_date`**：官方股息稿给出 `payable 2026-12-24` 和 `record 2026-12-04`，没有字面
   ex-date。按本 GT 已在 AXP/DOV/MAR/MCD/MSFT 等常规股息使用的美国 T+1 规则，`ex-date = record date`，
   因此记 `DERIVED 2026-12-04` 并保留推导依据。官方新闻稿页面是 JS 渲染壳，文字经可索引的官方稿
   和独立转载交叉核对；这不是“无 ex-date”的缺省，也不是无依据填值。
7. **TCBX branch terms**：现金选择股份约 $12.60 现金 + 0.13540 股，非现金选择股份 0.45925 股；
   这需要分支字段合同。`cash_term`/`stock_term` 保留 `UNRESOLVED` 并把 `disclosed_terms` 记全。
   其余身份、选择权、现金币种、事件日期、接收证券/币种已记 `PRESENT`。
8. **取消/撤回的配股**：MPTI（取消）和 LEE（撤回注册声明）的终止事实已由官方原文确认；依据
   `docs/ca-gt-required-restoration-03.md`，终止记录不升级为 required 全获得，字段保持未决。
   没有把 `NOT_APPLICABLE` 当作完成来制造通过。

## 字段裁定一览

| 记录 | 原待裁决字段 | 本次裁定 | 说明 |
|---|---|---|---|
| BAC 2026-10-21 | `ex_date` | `DERIVED 2026-12-04` | 官方 record date + 美国 T+1；另三个 required 已存在 |
| PRG 2026-11-02 | `buyback_price`、`buyback_ratio`、`event_date` | 价格/比例为 `NOT_DISCLOSED`；日期为 `2026-10-28`（root） | ASR 只给 $100m、初始约 2.59m 股，最终价格/比例待结算 |
| CART 2026-02-26 | 同上 | 价格/比例为 `NOT_DISCLOSED`；日期为 `2025-11-10`（root） | 10-K 有 5,357,621 + 553,349 股，没有均价/ratio |
| RMBS 2024-05-02 | `buyback_ratio`、`event_date` | ratio `NOT_DISCLOSED`；日期 `2024-03-01` | 均价 62.09 早在 GT 中；0.8m 股但没有 ratio 分母 |
| FLEX 2026-12-11 | `child_ccy`、`child_issuance`、`ex_date`、`parent_identity` | ccy/issuance 未披露；`ex_date=2026-12-28`；母体 FLEX | FLEXV ex-distribution market 起始日；88% 不是总股数 |
| FDX 2026-05-13 | 同上 | ccy 未披露；issuance `119,273,833`（约）；`ex_date=2026-05-27`；母体 FedEx | Form 10 给出约数和 1:2 分配；FDX WI 起始日 |
| HON 2026-06-05 | 同上 | ccy/issuance 未披露；`ex_date=2026-06-15`；母体 Honeywell | HONIV ex-distribution market 起始日 |
| HON 2025-10-01 | 同上 | ccy/issuance 未披露；`ex_date=2025-10-20`；母体 Honeywell | HON WI 起始日；不是 10-17 record date |
| GE HealthCare 2022-11-30 | 同上 | ccy/issuance/ex_date 未披露；母体 GE | 没有 ex-distribution 日期；child 首日 2023-01-04 不能代替 |
| GE Vernova 2024-02-29 | 同上 | ccy/issuance 未披露；`ex_date=2024-03-27`；母体 GE | GE WI 起始日；原模型把比例填成 issuance |
| TCBX 2026-02-02 | 9 个并购字段 | 7 个确定；`cash_term`/`stock_term` 仍 `UNRESOLVED` | 分支条款，记录 `disclosed_terms`；其余身份/币种/日期/证券已确定 |
| MPTI 2025-02-27 | 5 个配股字段 | 仍 `UNRESOLVED` | 取消已确认；按终止记录政策不计 required 补齐 |
| LEE 2026-09-11 | 5 个配股字段 | 仍 `UNRESOLVED` | 撤回已确认；按终止记录政策不计 required 补齐 |
| TCBX 2025-10-22（A） | `cash_term` | 仍 `UNRESOLVED` | 公式 `0.45925 × 20日VWAP`、上限 $20m，不是 scalar |
| CSGP 2024-04-22（A） | `stock_term` | 仍 `UNRESOLVED` | `$2.75` 股票价值 + 10% collar；不能回填 2025-02-28 的 0.03552 |

## 证据和机器可读文件

- `reports/ca-gt-pending-review-20261223/decisions.json`：15 条记录的逐字段决定、引文、来源 URL、
  来源日期、absence/qualifier、公式或终止证据。
- `reports/ca-gt-pending-review-20261223/manifest.json`：父版/候选哈希、字段计数。
- `data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`：候选 GT，不替换冻结入口。
- `tests/test_ca_pending_gt_review.py`：校验父版哈希、非目标记录不变、裁定状态、无未来来源日期。
- 本地证据原文：`outputs/gt-review-20261223/sources/`（官方页面下载、官方 SEC 文件及可访问的官方副本）。

## 尚未通过这些裁定自动修复的已知项

- HON 2026-06-05 的 pending 字段已经全部与模型预测一致，但 `stock_rate` 仍是
  GT `{new:1,old:2}` 对模型字符串 `"1:2"` 的比较器表示问题；本报告只做 GT 字段裁定，没有改评分器。
- 其余 9 条已裁定 C 仍有模型抽取/发现差距（事件漏检、event_date 仍用 filing date、
  ex_date 仍用分配日、RMBS 均价未抽、FDX issuance/ex_date 未抽等）；这些属于下一轮代码修复，
  不是继续留在 GT 待裁决里的理由。
