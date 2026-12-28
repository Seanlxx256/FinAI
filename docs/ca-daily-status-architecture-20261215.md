# Corporate Actions 每日搜寻与状态架构

日期：2026-12-15

## 2026-12-18补充：Daily空结果的范围限定（优先于旧NO_CA示意）

采用 [Daily空结果判定与覆盖边界](ca-daily-empty-result-policy-20261218.md)。真实daily无GT，空结果不能自行判为漏检；必需来源、窗口、分页、解析和候选处理有效完成时，结论为“截至本次截止时间，在配置监控范围内未发现新增披露”。必要检查失败时，报告部分完成及待重试缺口，同时保留已发现的有效信息。Agent执行结束不等于coverage完整，COMPLETE不代表全网100%召回。

区分无新增公告、新公告但字段无变化、事件更新和待核验候选。空结果不清空字段、不关闭待补事件、不把既有事件状态改成NONE。后来找到旧公告时追加迟发现/经确认漏检记录，核查当时范围、可得性和SLA，保留原轮次历史。下文NO_CA/NONE只可按本补充的范围限定解释，不能作为永久无事件结论。

## 1. 主流程

![Corporate Actions 每日搜寻与状态架构](ca-daily-architecture-20261215.png)

核心路径：

```text
官方来源
  → Coverage gate（覆盖矩阵）
  → Daily sweep
  → Evidence & event model
  → State evaluator
  → Latest status + history
```

每日结果不是只有“找到/没找到”，而是要同时保存：

```text
observed_fields
field_status
event_version
source_url / source_published_at / field_as_of
coverage_state
```

字段状态至少包括：

```text
present
not_disclosed_at_announcement
found_later
not_found_in_source
blocked
```

重点：

```text
字段未在首次公告披露 ≠ 搜索失败
字段未在首次公告披露 ≠ 事件 blocked
```

---

## 2. 截止日与人工介入

![Human review, deadlines, blockers](ca-deadline-review-20261215.png)

### 2.1 State 维度

不建议用单一的 `verify / indicative / blocked` 同时表达事件、证据、字段和来源状态。后台建议至少分开：

| 维度 | 含义 | 值 |
|---|---|---|
| `event_state` | CA 本身处于什么阶段 | `NONE / UNKNOWN / POSSIBLE / ANNOUNCED / EFFECTIVE / COMPLETED / CANCELLED` |
| `verification_state` | 事件是否有足够官方证据 | `VERIFIED / INDICATIVE / BLOCKED` |
| `readiness_state` | 是否具备自动处理条件 | `READY / PARTIAL / NOT_READY` |
| `coverage_state` | 本次搜索覆盖是否完整 | `COMPLETE / PARTIAL / UNAVAILABLE / NOT_RUN` |

对外消息可以继续显示 `VERIFIED / INDICATIVE / BLOCKED`，但必须同时显示 `readiness` 和 `coverage`。

### 2.2 READY 的定义

```text
READY =
  verification_state = VERIFIED
  AND 该 action_type 的执行关键字段全部有值
  AND price_adjustment_date 已知
  AND 没有未解决的 blocker
  AND 没有 pending amendment / cancellation
```

`READY` 不是：

```text
事件存在
事件已经生效
事件已经完成
```

自动调价的唯一入口：

```text
VERIFIED + READY
```

### 2.3 T 的定义

`T` 是 `price_adjustment_date`，不是统一用 announcement date。

| Action | T |
|---|---|
| `STOCK_SPLIT_REVERSE` | legal effective date 或 trading effective date；两者都记录 |
| `CASH_DIVIDEND` | ex-date |
| `DEMERGER_OR_SPIN_OFF` | distribution date 或 ex-distribution date |
| `MERGER_AND_ACQUISITION` | completion / effective date |
| `RIGHTS_ISSUE` | ex-rights date |

### 2.4 人工介入

#### T 已知

```text
T-3: 仍未 READY → 自动 priority alert
T-1: 仍未 READY → 强制人工复核；自动 gate 关闭
T  : 仍未 READY → incident；禁止自动调价
```

#### T 未知

```text
事件已 ANNOUNCED，但关键日期缺失 ≥ 2 个交易日
→ 进入 DATE_MISSING queue
→ 人工追踪 + 每日重查
→ 官方日期出现后重新计算 T-3 / T-1
```

HBIA 的典型过程：

```text
2026-04-20: 2-for-1 已公告，effective date 缺失
2026-05-15: 实际生效
2026-05-20: 8-K 才披露 May 15 生效
```

因此不能等到 T-1 才开始查日期；日期缺失本身要进入人工队列。

#### 持续 blocked

```text
连续 2 个交易日 blocked → 人工队列
距 T-1 小于 3 个交易日 → 立即介入
长期源端问题 → 按 source incident 处理，并每周复核
```

---

## 3. blocked 与 NO_CA 的区别

### NO_CA

```text
event_state = NONE
coverage_state = COMPLETE
required sources 均已成功检查
无匹配事件
as_of = 本次检查日期
```

`NO_CA` 不是永久结论：

```text
as of this sweep: no event found
```

### BLOCKED

```text
至少一个 required source 没有成功检查
event_state = UNKNOWN
不能下“没有 CA”结论
```

常见 blocker：

```text
Q4 无权限
SEC 503
解析失败
ticker 映射失败
```

### 事件已确认但字段缺失

```text
event_state = ANNOUNCED
verification_state = VERIFIED
readiness_state = PARTIAL
coverage_state = COMPLETE
```

这不是 `BLOCKED`，也不是 `NO_CA`。

---

## 4. 推送与版本

每次：

```text
新公告 / 更新公告 / 修订 / 取消
→ 生成 event_version
→ 重新计算状态
→ 更新 latest
→ 仅 material change 或 deadline warning 触发通知
```

保存策略：

```text
ca_daily_snapshot      append-only
ca_event_version       append-only
ca_field_history       append-only
ca_status_latest       materialized view
ca_review_queue        operational queue
```

`latest` 必须至少是 ticker × action_type 粒度，并在有事件时关联 event_id；同一 ticker 可以有多个事件或同一天多个 CA。

---

## 5. 一句话总结

```text
VERIFIED：事件和证据是否可靠
READY：能否进入自动处理
BLOCKED：无法判断，不能当作没有事件
NO_CA：来源覆盖完整且确实没有发现事件
```

只有把这四层分开，连续每日搜索、状态升级、人工复核和自动调价才不会混在一起。

---

## 6. 各标签的确认逻辑

### 6.1 证据等级

```text
Tier 1（可作为 VERIFIED 的依据）:
  SEC filing / EDGAR
  issuer 官方 IR / newsroom / Q4
  exchange / regulator 官方通知

Tier 2（只能作为发现线索，不能单独 VERIFIED）:
  PRNewswire / BusinessWire / Nasdaq article / web search / vendor data
```

确认规则：

```text
Tier 1 官方来源确认事件存在和身份 → 才可 VERIFIED
只有 Tier 2 → 只能 POSSIBLE / INDICATIVE
Tier 1 无法读取、无法映射或存在无法解释的官方冲突 → BLOCKED
```

### 6.2 event_state 判定

| 标签 | 确认条件 |
|---|---|
| `NONE` | 本次 sweep 覆盖完整，且没有事件候选；这是 `NO_CA` 的事件侧条件 |
| `UNKNOWN` | 覆盖不完整、源不可用、无法解析、ticker/security 映射失败，或存在事件存在性冲突；不能判断 |
| `POSSIBLE` | 只有非官方线索，或官方文件中只是模糊提及/传闻/待确认计划；尚未确认事件存在 |
| `ANNOUNCED` | 至少一个 Tier 1 官方来源确认了 action 和标的；事件尚未 effective/completed |
| `EFFECTIVE` | 官方来源确认 event 已生效，且 T 已到达；尚未完成 |
| `COMPLETED` | 官方来源确认交易完成、分配完成、合并交割完成等 |
| `CANCELLED` | 官方来源确认撤回、取消、终止；同一事件保留版本，不改成 NONE |

注意：

```text
NONE       是“确认没有”
UNKNOWN    是“不能确认有没有”
POSSIBLE   是“像是可能有”
```

### 6.3 verification_state 判定

| 标签 | 确认条件 |
|---|---|
| `VERIFIED` | 至少一个 Tier 1 来源确认事件存在、action type、issuer/security；没有未解决的官方存在性冲突 |
| `INDICATIVE` | 只有 Tier 2 线索；官方来源模糊、仅提及意向、或尚未确认 action 身份 |
| `BLOCKED` | 需要的 Tier 1 来源不可用/不可解析，或官方来源对事件是否存在/action type 存在无法解决的冲突 |

关键分离：

```text
VERIFIED 只表示“事件存在和身份可靠”
不代表 READY
```

字段缺失的处理：

```text
首次公告没披露 effective_date / ratio / record_date
→ 不能因此把 verification 改成 INDICATIVE 或 BLOCKED
→ 应该 VERIFIED + readiness PARTIAL
```

如果官方来源之间只是条款冲突（ratio 或日期不一致），且事件存在性已确认：

```text
verification_state = VERIFIED
readiness_state = NOT_READY
conflict_fields = [...]
```

如果官方来源对事件是否存在、action type、标的身份有冲突：

```text
verification_state = BLOCKED
event_state = UNKNOWN 或 POSSIBLE（按材料判断）
```

### 6.4 readiness_state 判定

| 标签 | 确认条件 |
|---|---|
| `READY` | verification=VERIFIED 且该 action type 的执行关键字段齐全且 T 已知，且无 blocker/未解决冲突/待处理修订 |
| `PARTIAL` | 事件已 VERIFIED，但某些执行字段在公告中尚未披露，仍有预期官方来源可获得 |
| `NOT_READY` | 事件未 VERIFIED、存在未解决条款冲突、T 不可得导致无法进入执行，或关键字段来源 blocked |

动作类型的关键字段（用于判断 READY）：

| Action | 执行关键字段 |
|---|---|
| `STOCK_SPLIT_REVERSE` | direction, split_ratio, share_class, price_adjustment_date |
| `CASH_DIVIDEND` | amount, currency, record_date, payment_date, ex_date 或官方可验证的推导依据 |
| `DEMERGER_OR_SPIN_OFF` | parent, subsidiary, distribution_ratio, record_date, distribution_date/ex-distribution_date |
| `MERGER_AND_ACQUISITION` | consideration, exchange_ratio, completion/effective date |
| `RIGHTS_ISSUE` | rights_ratio, subscription_price, record/ex-rights/expiry |
| `BUYBACK_OR_TENDER` | event_stage, method, authorization_amount/currency, relevant deadline |

`PARTIAL` 和 `NOT_READY` 的区别：

```text
PARTIAL:
  event 已确认，字段还没有披露，来源没有坏

NOT_READY:
  不能确认事件/条款，或被 blocker/冲突/取消卡住
```

`effective_date` 未披露通常属于：

```text
verification VERIFIED
readiness PARTIAL
T = unknown
→ DATE_MISSING queue
```

### 6.5 coverage_state 判定

| 标签 | 确认条件 |
|---|---|
| `COMPLETE` | 本次 sweep 中，该 ticker × action type 的 required sources 全部成功检查，查询结果可解释 |
| `PARTIAL` | 部分 required source 未检查或失败，但其他来源已检查；可能已有事件，也可能没有 |
| `UNAVAILABLE` | required sources 基本不可用，或无法完成有效检查 |
| `NOT_RUN` | 本次调度尚未执行 |

各 action type 应配置 required source matrix；不能因为只搜了 SEC 没搜 issuer IR 就认定 `COMPLETE`。

### 6.6 综合优先级

建议按以下顺序判定：

```text
1. 先看 coverage_state
2. 再看是否有事件候选
3. 再确认 event_state 和 verification_state
4. 最后根据关键字段和 T 判定 readiness_state
```

伪代码：

```text
if coverage_state != COMPLETE:
    if official event found:
        event_state = ANNOUNCED / EFFECTIVE / COMPLETED / CANCELLED
        verification_state = VERIFIED (if official evidence enough)
        coverage_state = PARTIAL
    else:
        event_state = UNKNOWN
        verification_state = BLOCKED
        # 不允许输出 NO_CA
else:
    if no event candidate:
        event_state = NONE
        # NO_CA
    elif only lead / ambiguous:
        event_state = POSSIBLE
        verification_state = INDICATIVE
    elif official event:
        event_state = ANNOUNCED / EFFECTIVE / COMPLETED / CANCELLED
        verification_state = VERIFIED
        if event_state in (CANCELLED, COMPLETED):
            readiness = NOT_READY / NOT_APPLICABLE
        elif all execution-critical fields and T:
            readiness = READY
        elif no field-source blocker:
            readiness = PARTIAL
        else:
            readiness = NOT_READY
```

### 6.7 NO_CA 与 BLOCKED 的最终判定

```text
NO_CA:
  event_state = NONE
  coverage_state = COMPLETE
  没有未解决的事件候选
  as_of 记录清楚

BLOCKED:
  event_state = UNKNOWN (or POSSIBLE, when only a lead exists)
  coverage_state = PARTIAL / UNAVAILABLE
  不能下没有事件的结论
```

特别注意：

```text
NONE + coverage COMPLETE → NO_CA
UNKNOWN + coverage PARTIAL/UNAVAILABLE → BLOCKED
```

### 6.8 示例

| 情况 | event_state | verification | readiness | coverage | 输出 |
|---|---|---|---|---|---|
| HBIA 2026-04-20，effective date 未披露 | ANNOUNCED | VERIFIED | PARTIAL | COMPLETE | 进入 DATE_MISSING |
| HBIA 后续 8-K 给出 effective date | ANNOUNCED | VERIFIED | READY | COMPLETE | 可进入调价 gate |
| FLEX 2026-05-05，只宣布 intention | ANNOUNCED | VERIFIED | PARTIAL | COMPLETE | 继续追踪条款 |
| 只有 PR wire 报道 | POSSIBLE | INDICATIVE | NOT_READY | PARTIAL | 等待 Tier 1 |
| Q4 不可用且 SEC 无结果 | UNKNOWN | BLOCKED | NOT_READY | UNAVAILABLE | BLOCKED，不是 NO_CA |
| 所有 required sources 成功且无事件 | NONE | — | — | COMPLETE | NO_CA |

