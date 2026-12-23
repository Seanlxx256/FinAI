# 原单日搜索与历史高分修复对齐

结论：同一批9类CA真实在线复测为A=4、B=4、C=1，正确率8/9=88.9%。模型沿用deepseek-v4.1-flash；GT及评分规则没有修改。不能外推为全量90%。

## 已验证原因

1. 相同9个历史高分预测，对旧GT与当前冻结GT均为9/9；WDC从A变B但仍通过，GT修订不是本次骤降原因。
2. 新增规划/停止逻辑与证据重绑定改变了原单日流程。本次新运行中门禁前5/9、门禁后1/9；其中4个案例直接被门禁从通过变失败。门禁前5/9也不是原代码复现。
3. 修改前代码原入口重新在线运行是4/9；历史高分还执行了配股、拆股、并购、特别分红、股票股息等source re-extraction。这些已有修复函数未由实时入口自动调用。
4. 将已有纯函数应用到原入口自主发现的同日原文，诊断回放恢复8/9；接回实时入口后重新在线运行也为8/9。未使用GT值、答案URL、未来公告或后续补证摘录驱动搜索。

## 本次修复边界

- ca_profiles.py、research_agent.py、research_tools.py、ca_blind_router.py已按固定提交恢复，字节哈希一致。原模型提示、研究分支、停止条件及既有推导策略恢复。
- run_ca_blind_agent.py仅增加3行调用，把已有同日原文修复接回；新增ca_runtime_reextract.py只读取该case自主得到且不晚于截止日的SHA绑定原文。
- 默认announcement输出原预测供A/B/C/D评测。新门禁只提供旁路诊断，不再静默清空原字段；实验需显式--experimental-v4。daily实验入口默认隔离，不能覆盖原单日流程。
- 原新架构说明中严格提示/停止分支等描述已不再代表默认生产路径；以本说明为准。实验代码及备份保留，未删除冻结GT或历史报告。

## 在线结果

| 证券 | 公告日 | CA | 分类 | 正确字段/可得字段 |
|---|---|---|---|---|
|FGNX|2025-09-09|BUYBACK_OR_TENDER|B|1/1|
|FLEX|2026-05-05|DEMERGER_OR_SPIN_OFF|B|1/1|
|UNP|2025-07-29|MERGER_AND_ACQUISITION|A|8/8|
|WDC|2026-10-22|REGULAR_CASH_DIVIDEND|B|3/3|
|GNL|2026-02-02|RETURN_OF_CAPITAL|B|3/3|
|PLSE|2024-03-28|RIGHTS_ISSUE|C|3/4|
|UUU|2025-09-02|SPECIAL_CASH_DIVIDEND|A|4/4|
|CLRO|2025-06-30|STOCK_OR_BONUS_DIVIDEND|A|4/4|
|FTLF|2025-02-05|STOCK_SPLIT_REVERSE|A|4/4|

剩余PLSE失败字段：[{"field": "subscription_price", "expected": "lesser of $10.00/unit or 10-day VWAP", "predicted": "2.05"}]

UNP首次120秒超时未计分；仅重试一次，在相同模型、抓取和token额度下28.67秒完成。完整原始结果及首次失败均保留。

验证：原重抽取函数42项测试、原盲测工作流15项、运行时修复4项、原输出边界3项通过；共用核心12项中10项通过、2项被撤回的实验合同测试显式跳过。冻结GT101文件校验通过。

下一步：固定这套原单日路径及预算，处理PLSE具体差异后再跑33条公告回归；daily仅作为外层调用和独立评分，不再把实验门禁或提示变更混入原基线。