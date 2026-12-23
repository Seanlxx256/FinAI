# Required 字段状态撤回与当前 GT 状态

本次按用户确认的固定 required 合同执行：17 条授权回购的价格和比例仍适用；10 条 ROC 和 IR 也保留原 required 及评测资格。未披露不等于不适用，不按授权阶段或公告子类排除这些样本。

用户要求在这次状态修正和必要同步完成后暂停，因此本版不继续补证、不合并其他补充草稿。

## 本次实际修改

- 17 条回购、34 个逻辑字段：`NOT_APPLICABLE` 撤回为 `NOT_DISCLOSED_AT_ANNOUNCEMENT`，数值均为 null，required 清单不变。
- TTMI 不恢复旧计划均价 86.31；OPY 不恢复约 5% 的授权上限或债券回购数据。
- 11 条继续适用的记录中，原缺失字段共 20 项均确认为未披露。发布父版中 19 项本就为未披露，保持原值；IR 的 `cash_term` 从 UNRESOLVED 改为未披露，并保留原文中的整笔交易对价资料作为上下文。
- 撤销 17 条因适用性豁免产生的结案，恢复后续官方执行披露跟踪。事件日期、其他继承字段及其审核状态不变。
- 取消、到期、未执行必须有证据，不能当作 required 补齐；MPTI、LEE 既有终止记录不变。

当日已披露的 required 全部抽取正确，可以评 B；生命周期仍可因其他 required 未披露而继续跟踪。此次没有重跑 Agent，不能预估 A/B 或正确率变化。

## 当前 74 条补充队列

| 状态 | 数量 |
| --- | ---: |
| 原缺口已有解决依据 | 8 |
| 取消／撤回，未完成 required | 2 |
| 仍需后续跟踪／核验 | 64 |
| 合计 | 74 |

8 条仅表示原缺口有证据，并不等于所有继承字段完成复核，更不表示 8 条 Agent 测试通过。

| 已有解决依据的记录 | 原任务日 | 已核验补齐日 | 内容 |
| --- | --- | --- | --- |
| TDG / CA-special-cash-08 | 2025-08-20 | 2025-08-20 | 同日官方除息通知 |
| SWI / CA-special-cash-17 | 2024-03-15 | 2024-03-15 | 同日官方除息通知 |
| SIGA / CA-special-cash-18 | 2024-03-12 | 2024-03-13 | 后续除息通知 |
| ORI / CA-special-cash-20 | 2025-12-12 | 2025-12-17 | 后续除息通知 |
| GNTY / CA-special-cash-06 | 2025-09-17 | 2025-09-18 | 后续除息通知 |
| COST / CA-special-cash-13 | 2026-11-10 | 2026-11-11 | 后续除息通知 |
| ETD / CA-special-cash-19 | 2024-07-31 | 2024-08-02 | 后续除息通知 |
| LQR / CA-stock-dividend-18 | 2024-02-02 | 2024-02-12 | 发行人后续除息公告 |

后续日期表示已核验来源范围内的日期，不能宣称已证明全市场最早公开日。

2 条终止记录：MPTI 的 2025 年配股于 2025-02-27 公告取消；LEE 对应申请的已核验正式撤回节点为 2026-09-11。均不计作 required 全部获得。

| 仍需补充的类型 | 数量 | 待补／跟踪内容 |
| --- | ---: | --- |
| 回购／要约 | 20 | 17 条恢复价格和比例；PRG、CART、RMBS 保留原待核验结论 |
| 分拆 | 10 | 各记录尚缺的分派比例、子证券代码、币种、发行数量、除权日 |
| ROC | 10 | 原缺失金额、除息日；不排除样本，不能跨证券、跨期间补值 |
| 配股 | 8 | 尚缺除权日，部分还缺认购价；已取消的 2 条另列 |
| 特别现金分红 | 6 | RELI、SSY、INDV、TCPC、CWT、EVI 的除息日 |
| 并购 | 4 | IR、TCBX 的现金条款，WAFD、CSGP 的股票条款等既有待核验事项 |
| 常规现金分红 | 3 | BAC、WDC、YUMC 的除息日 |
| 拆股／合股 | 2 | HBIA、MFON 的除权／调整后交易日期 |
| 股票股息 | 1 | GREH 的除权日 |
| 合计 | 64 | |

逐条列表以 `reports/ca-gt74/review-03.csv` 和 `data/ca-gt74/followup-queue-03.json` 为准。这里“尚需补充”包含已有部分后续证据但尚未完成整条 GT 的情况，不等于完全没有检索结果。

## 全体 GT 的范围

当前维护候选版是 `data/ca-announcement-groundtruth-v3.2-required-restored-03.json`，仍为 **221 条公告节点、191 个根事件**，此次没有新增公告。

按原扩展计划的根事件分组：94 条原本字段齐备（不代表逐字段来源复核已完成）、3 条先前单独核验的 BGSF／FF／ABIO 链、上述 74 条补充队列、20 条保持原口径的停牌／退市，共 191 条。全部公告节点中，14 条标为 source_reviewed，其余来源审查状态不因本次状态撤回而自动升级。

本次当前指针 `data/ca-gt-maintenance-current.json` 仅指定维护候选版、报告和队列，**不切换评分工具的默认冻结 GT**。历史 200 条预测、父 GT 和既有 Agent 分数保持不变。

此前“9 条新增补齐／11 条排除范围”的补充草稿未发布，不属于本次当前版本，也不计入当前完成数。11 条排除结论已撤回。

## 版本与文件

- 冻结父版：`data/ca-announcement-groundtruth-v3.1-followup-02.json`。
- 新公告候选：`data/ca-announcement-groundtruth-v3.2-required-restored-03.json`。
- 新生命周期候选：`data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json`。
- 修订前后差异：`reports/ca-gt74/required-restoration-03.json`。
- 当前报告及逐条清单：`reports/ca-gt74/review-03.json`、`review-03.csv`。
- 74 条跟踪队列：`data/ca-gt74/followup-queue-03.json`。
- 重建工具：`python tools/restore_ca_required_gt.py`。

本说明覆盖旧设计中与本批记录相冲突的授权回购豁免、按公告子类排除 ROC／IR 的处理；旧版本文件保留作为历史，不再代表当前维护口径。
