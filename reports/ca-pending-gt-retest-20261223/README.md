# GT 待裁决子集 live 复测（15 条，2026-12-23）

## 结论

- 复测对象：229 条全量报告中带 `gt_pending` 的 **13 条 C + 2 条 A**；使用裁定后的候选公告 GT
  `data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`。
- 15/15 执行完成；2 个 worker；每条独立单例预算；从空来源缓存开始。**0 条 C 转 A/B，0 条回退**。
  结果仍为 **2 A / 13 C**。这不是 229 条全量成绩，也不是 daily 成绩。
- 字段层面：13 条 C 的 GT 未决字段由复测前 **52** 个降至复测后 **12** 个；
  **10 条 C 的 GT 待裁决字段已全部获得确定状态**。它们仍为 C 是抽取/发现问题，不是 GT 仍未决。
- 2 条 A（TCBX 初始 `cash_term`、CSGP 初始 `stock_term`）维持 A；它们的公式/带 collar 字段
  按合同继续 `UNRESOLVED`，没有回退，也没有强行补 scalar。
- 本次没有更新 Webapp / 冻结入口；229 条正式总分仍不能据此改写。

## 运行条件

| 项目 | 值 |
|---|---|
| 候选 GT | `data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json` |
| 旧报告基准 | `reports/ca-full229-retest-20261223` |
| 模型 | `deepseek-v4.1-flash` |
| 传输 | `windows_curl` |
| 单例预算 | 8 次模型调用 / 20,000 token / 4 research actions / 2 plans / 30s；进程 240s |
| worker | 2 |
| 来源缓存 | 新建空缓存（未复用旧的 229 缓存） |
| 总用时 | 257.0 秒 |
| 模型用量 | 68 calls，55,764 input tokens，8,991 output tokens，2 cached calls |
| 执行状态 | 15/15 COMPLETED，无超时/失败进程 |

复测只给 runner ticker/date 及 `--reference-id` 选择，不把 GT 字段或答案 URL 传入运行端。
每条由独立子进程运行，预算不跨案例合并。

## 结果明细

“模型差异”只列已裁定的、要求值/状态或未披露状态的字段，不含仍按合同 `UNRESOLVED` 的字段。

| 案例 | 旧→新 | 模型差异 | 仍待裁决字段 |
|---|---|---|---|
| BAC 2026-10-21 | C→C | 事件未检出（amount/currency/ex_date/issuer） | — |
| PRG 2026-11-02 | C→C | `event_date`：2026-11-02 vs 原事件日 2026-10-28 | — |
| CART 2026-02-26 | C→C | `event_date`：2026-02-26 vs 2025-11-10 | — |
| RMBS 2024-05-02 | C→C | `buyback_price` 未抽（应 62.09）；`event_date` 2024-05-02 vs 2024-03-01 | — |
| FLEX 2026-12-11 | C→C | `stock_rate` 表示法；`ex_date` 2027-01-04（分配日）vs 2026-12-28（ex-distribution 起点） | — |
| FDX 2026-05-13 | C→C | `stock_rate`；`child_issuance` 未抽（约 119,273,833）；`ex_date` 2026-05-15（record）vs 2026-05-27 | — |
| HON 2026-06-05 | C→C | 仅 `stock_rate` 表示法（其余 pending 字段均对齐） | — |
| HON 2025-10-01 | C→C | `stock_rate`；`ex_date` 2025-10-17（record）vs 2025-10-20 | — |
| GE HealthCare 2022-11-30 | C→C | `stock_rate`；`child_ccy` 被填 USD（应为未披露）；`ex_date` 用 child 首日 2023-01-04 | — |
| GE Vernova 2024-02-29 | C→C | `stock_rate`；`child_issuance` 被填比例；`ex_date` 2024-04-02 vs 2024-03-27 | — |
| TCBX 2026-02-02 | C→C | `cash_ccy` 为 NOT_APPLICABLE（应为 USD） | `cash_term`、`stock_term`（分支合同） |
| MPTI 2025-02-27 | C→C | 事件未检出 | 5 个配股字段（终止记录政策） |
| LEE 2026-09-11 | C→C | 事件未检出 | 5 个配股字段（终止记录政策） |
| TCBX 2025-10-22 | A→A | — | `cash_term`（公式） |
| CSGP 2024-04-22 | A→A | — | `stock_term`（美元价值+collar） |

## 如何解读

1. **GT 裁定与抽取修复是两件事。** 10 条 C 的 GT 字段现在已经全部有确定状态，但 live 模型仍在
   事件发现、字段抽取或字段状态上错误，所以不能因为“GT 裁完了”就预期自动通过。
2. **HON 2026 只差原有 `stock_rate` 表示法。** GT 是 `{new:1, old:2}`，模型输出 `"1:2"`；
   本轮没有改评分器，因此仍为 C。若后续把 `stock_rate` 做等价归一化，这条不需要改模型抽取即可进入 B。
3. **分拆字段的 `child_ccy` 未披露口径保持与旧 GT 一致**：上市地不自动等于已披露交易币种。
   因此 GE HealthCare 模型新填的 USD 会被记为状态错误，而不是正确。
4. **MPTI/LEE 不应当为了抬高分数改成完成项。** 取消/撤回已被官方源确认，但按既有 GT 政策，
   终止记录不是 required 补齐；要改变的是业务判定，不是字段填充。
5. **回购项需要事件日期/执行价抽取修复**；分拆项需要 ex-distribution 日期、child issuance 和
   child 币种/比例字段角色修复；BAC 需要发现并抽取正确的股息公告来源。它们是下一步的代码问题。

## 文件

- `result.json`：15 条完整字段评估、模型用量、旧/新分数对照。
- `cases.csv`：逐条旧/新等级、模型差异、仍待裁决字段。
- `predictions.jsonl`：15 条 live 预测。
- `groundtruth-15.json`：复测使用的 15 条候选 GT 子集。
- `manifest.json`：候选 GT、旧报告、代码指纹、预算与批量状态。
- 原始运行：`runs/ca-pending-gt-retest-20261223/`。
- 裁定报告：`reports/ca-gt-pending-review-20261223/README.md`。

## 范围声明

这不是 229 条全量重新测试，也不是 daily 复测。未发布到 Webapp，未替换
`data/ca-gt-frozen-current.json`，未改冻结父版。
