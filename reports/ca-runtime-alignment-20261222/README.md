## 最新复测（第三轮，2026-12-22）

- 新抽样固定复测：18/18 = 100%（A8/B10/C0）。
- 固定回归：29/33 = 87.9%（A14/B15/C4）；其中2条GT待裁决，单列后29/31 = 93.5%。
- 合计原始结果47/51 = 92.2%；单列2条待裁决后47/49 = 95.9%。
- 相比上一轮：FGNX与DD从C恢复为A；已通过案例回退0条。79项相关检查通过，冻结GT101文件校验通过。
- 本轮未改模型提示、研究规划、停止条件、GT或评分；修改是常规分红无预测恢复、分拆表达识别、执行回购价格/比例规范化与阶段隔离。
- 剩余：ORI事件未检出、KLXE字段匹配、FLEX/CART GT待裁决。18条已用于调优，不是未使用holdout成绩；不属于daily测试成绩。
- [本轮完整报告](round3/README.md)及[机器可读结果](round3/result.json)。

以下保留上一轮报告，供历史对照。

---

# CA runtime 对齐结果（2026-12-22）

范围：默认单日盲测入口，模型 `deepseek-v4.1-flash`，冻结 GT `ca-gt-freeze-20261221-v3.3`；预算与 `runs/r18v1/manifest.json` 相同。未修改 GT 和评分规则，未使用 holdout，未使用未来公告或后续补证摘录。

## 结果对比

| 批次 | 对齐前 | 对齐后 | 变化 |
|---|---:|---:|---|
| 固定回归 33 条 | A11 B14 C8，25/33 = 75.8% | A12 B15 C6，**27/33 = 81.8%** | PLSE、DIS 恢复；其余 6 条见下 |
| 新抽样 18 条 | A6 B8 C4，14/18 = 77.8% | A8 B10 C0，**18/18 = 100%** | LEE、FIZZ、AREB、TCPC 恢复 |
| 合计 51 条 | 39/51 = 76.5% | 45/51 = **88.2%** | +6 条通过 |

- 回归中 2 条 GT 仍为 `UNRESOLVED`（FLEX 2026-12-11、CART 2026-02-26），按设计应单列待裁决，不计入通过率分母。剔除后回归为 **27/31 = 87.1%**。
- 合计剔除这 2 条待裁决后为 **45/49 = 91.8%**。
- 旧 200 条后处理评估覆盖到的 46 条参考中，旧成绩有 45 条 A/B；对齐后这 46 条同样有 **45 条 A/B**。此前一轮新抽样 18 条为 18/18，本次与旧高覆盖集完全一致。
- 此前 9 条子集现为 **9/9**（原 8/9），PLSE、DIS 修复后 A/B/C/D 为 A4/B5/C0/D0。

## 对齐后仍为 C 的 6 条回归

| 参考 | 类型 | 原因 |
|---|---|---|
| KLXE 2026-08-10 | RIGHTS_ISSUE | `subscription_ratio` 预测为 `1 right per 1 share; 3.885 shares per right`，GT 为 `pro rata`；旧 200 后处理成绩中它本来也是 C |
| ORI 2025-12-17 | SPECIAL_CASH_DIVIDEND | 事件未检出（新增后续公告节点） |
| FGNX 2025-11-21 | BUYBACK_OR_TENDER | 后续公告价格未取到，比例预测 `8%`、GT `0.08`（新增后续节点） |
| DD 2025-10-15 | DEMERGER_OR_SPIN_OFF | `stock_rate` 与 `child_ticker` 未取到（新增后续节点） |
| FLEX 2026-12-11 | DEMERGER_OR_SPIN_OFF | 冻结 GT 含 `UNRESOLVED` required，待裁决 |
| CART 2026-02-26 | BUYBACK_OR_TENDER | 冻结 GT required 全部 `UNRESOLVED`，待裁决 |

也就是说，当前可评分差距主要来自 3 个旧 200 条没有的新增后续节点（ORI/FGNX/DD）、1 个旧 C（KLXE）和 2 个 GT 待裁决节点；此前 6 个“旧 A/B、本次 C”的差距已全部恢复。

## 字段与事件指标

| 批次 | 事件检出 | 值命中 | 状态命中 | 捏造字段 | 值+状态全通过 |
|---|---:|---:|---:|---:|---:|
| 回归 33 | 32/33 | 90/100 | 136/150 | 3（HBIA/SPRU/WDC，均与上一轮相同） | 24/33 |
| 新抽样 18 | 18/18 | 57/57 | 88/88 | 0 | 18/18 |

`D=0` 不能理解为零漏检：当前引擎在字段合同存在时会把 ORI 这种事件未检出归入 C，事件检出应以上表为准。

## 本轮修改

见 [PROGRESS.md](PROGRESS.md)。核心修改是：

- runtime 修复按旧工具源排序组合后一次性应用，避免后一份文档覆盖正确值；
- 恢复普通现金股息规则、DIS 两次分期、special cash 日期与金额消歧、split 日期守卫、M&A 证据补齐；
- CA 发现允许读取同 filing 的通用数字 exhibit；
- 增加对应回归测试。

未接入且仍保留的边界：

- 用后续公告补较早公告不被允许；LARK/SITC 的特定历史约定未泛化；
- 5 个旧 missed regular-cash 事件的“无 prediction 恢复”尚未接入；
- 回购授权比例不作为实际回购比例；新增后续节点的抽取规则仍可继续完善。

## 文件

- 对齐后回归：`runs/r33v2/batch-summary.json`
- 对齐后新抽样：`runs/r18v2/batch-summary.json`
- 对齐前结果：`runs/r33v1/batch-summary.json`、`runs/r18v1/batch-summary.json`
- 代码快照：`reports/ca-runtime-alignment-20261222/source-snapshot/manifest.json`
- 定向测试用于验证 CA 修复路径，236 项通过；全量 955 项在 Windows UTF-8 环境下仍有既有平台问题（缺 `fcntl`/`pwd`、文件锁、macOS 路径等），日志见 `runs/full-tests-utf8.log`。
