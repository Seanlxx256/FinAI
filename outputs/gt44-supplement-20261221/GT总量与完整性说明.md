# 现有 GT 总量与 required 完整性说明

- 版本：`ca-announcement-gt-v3.3-gt44-supplement-01`
- 统计对象：全部 GT，不是仅本次 44 个补充事件。
- GT 口径：一个公告节点 = 一条 GT；同一经济事件可以有多个公告节点。
- 事件口径：一个 `economic_event_id` = 一个经济事件。
- required 完整：该节点/事件所有 required 字段均有 `PRESENT` / `DERIVED` 值，或已明确 `NOT_APPLICABLE`。
- 冲突处理：ONIT `6%`、SPRU `$2.70` 已标 `requires_adjudication`，不计入已补齐值。

## 一、GT（公告节点）

- 现有 GT 总数：**230 条**
- 其中 engine-applicable：**210 条**
- 其中 operational-excluded：**20 条**（required 字段合同为空，单列，不当作 required 完整）
- applicable 中 required 完整：**108 条**
- applicable 中 required 不完整：**102 条**
- required 完整的 108 条中：`inherited_unreviewed` 92 条、`source_reviewed` 9 条、`gap_fields_reviewed` 2 条、`requires_adjudication` 5 条。

即：**字段完整 ≠ 已复核**。有 5 条 required 字段齐全但仍标为 `requires_adjudication`。

## 二、事件（经济事件）

- 现有事件总数：**191 个**
- 其中 engine-applicable：**171 个**
- 其中 operational-excluded：**20 个**

在 171 个 applicable 事件中：

- 初始 required 就完整：**96 个**
- 初始缺失 required：**75 个**
  - 现在已补齐全部 required：**12 个**
  - 现在只补齐部分 required：**18 个**
  - 一直缺失、初始缺口未有任何一项被补齐：**45 个**

- 当前全部 required 完整的事件：**108 个**（96 + 12）
- 当前仍缺至少一个 required 的事件：**63 个**（部分补齐 18 + 一直缺失 45）

注意：如果你说的“一直缺失”是指“当前仍缺 required”，应取 **63 个**；如果是指“初始缺口一项都没补上”，应取 **45 个**。本表同时列出两者，避免歧义。

## 三、缺失 ex_date 的 GT 和事件

- 缺 ex_date 的 GT：**60 条**
  - 其中只缺 ex_date：**30 条**
- 缺 ex_date 的事件：**40 个**
  - 其中只缺 ex_date：**21 个**

## 口径提醒

- 本说明的 230 条 GT / 191 个事件，是全体口径。
- 本次 44 个补充目标的逐条结果见 `reports/ca-gt74/gt44-supplement-01.json`；那 44 个事件的非 ex 完整/部分/无新增/待裁决分布与全体口径不同（非 ex 完整 4、部分 8、无新增 9、待裁决 22、复核现有 1；ex_date 仍缺 18）。

