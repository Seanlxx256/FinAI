# 按引擎 Required Terms 重构 CA Agent Workflow 设计方案

日期：2026-12-16

## 1. 目标变化

旧口径：

```text
业务目标：识别事件 + 找到最小价格影响字段
required_fields：从公告中实际可得的 minimal fields
```

新口径：

```text
业务目标：为下游 CA 价格调整引擎提供 Required terms
输入：ticker + announcement_date
agent：识别 action type，找到引擎 required terms
原公告缺失的字段：明确标记为 not disclosed / derived / not applicable
```

核心原则：

```text
“引擎需要该字段” ≠ “首次公告一定有该字段”
```

引擎 required terms 是目标字段集，但测试不能把公告没有的字段算成 agent 检索失败。

## 2. 引擎 Required Terms 映射

### 2.1 Regular Dividend

引擎类型：`REGULAR_DIVIDEND`

```text
amount
ccy
franking
ex_date
issuer identity
```

内部 canonical 建议：

```text
amount_per_share
currency
franking
ex_date
issuer_identity
```

说明：

```text
ex_date  是价格调整日期，应作为引擎 required
ccy      不是可选 metadata，跨币种引擎需要
franking 可能是市场特定字段，需要确认适用范围
issuer identity 需要统一成 ticker/CIK/legal name/exchange
```

### 2.2 Special Dividend

引擎类型：`SPECIAL_CASH`

```text
amount
ccy
franking
ex_date
issuer identity
```

内部字段同 regular dividend，并用事件类型区分 regular / special。

### 2.3 Return of Capital

引擎类型：`RETURN_OF_CAPITAL`

```text
amount
ccy
franking
ex_date
official capital-return classification
```

内部：

```text
amount_per_share
currency
franking
ex_date
distribution_nature / capital_return_classification
issuer_identity
```

注意：当前 GT 的 10 条都是 tax-character notices，没有 amount/date；若引擎要价格调整，需要换为真实的 ROC cash distribution GT，或保留 tax-character sub-cohort 但不进入价格调整评分。

### 2.4 Stock Split / Bonus

引擎类型：`STOCK_SPLIT_STOCK_BONUS`

```text
split_ratio → engine amount
split_direction
ex_date
issuer identity
```

内部当前有两个 canonical type：

```text
STOCK_SPLIT_REVERSE
STOCK_OR_BONUS_DIVIDEND
```

建议保留两个内部 type，但统一提供一个引擎投影：

```text
engine_action_type = STOCK_SPLIT_STOCK_BONUS
```

对于 stock/bonus dividend，内部仍需要：

```text
ratio
ratio_basis
ex_date / distribution date
```

否则引擎无法判断 `split_ratio` 的分母和计算方向。

### 2.5 Spin-off

引擎类型：`SPIN_OFF`

```text
stock_rate → stockRate
child_ticker → ChildTicker
child_ccy → ChildCCY
child_issuance → ChildIssuance
ex_date
parent identity
```

内部：

```text
distribution_ratio
child_ticker
child_currency
child_issuance
ex_date
parent_identity
```

需要确认 `child_issuance` 的准确含义：

```text
child 证券的发行数量？
child 分配比例？
child 发行证券类型？
```

当前 GT 中这些字段大多为空，需要后续官方文件或发行条款补充。

### 2.6 Rights Issue

引擎类型：`RIGHTS_ISSUE`

```text
subscription_price → SubscriptionPrice
subscription_ratio → Ratio
ccy
ex_date
issuer identity
```

内部：

```text
subscription_price
subscription_ratio
currency
ex_date
issuer_identity
```

当前只保存 `record_date` 和 `subscription_period`，但引擎需要的是 `ex_date`，二者不能混用。

### 2.7 Merger / Acquisition

引擎类型：`MERGER`

```text
target identity
acquirer identity
option/election
cash_term / cash_ccy → amount/ccy
stock_term → stockRate
applicable event dates
```

股票对价还需要：

```text
receiving security
receiving currency
```

内部建议：

```text
target_identity
acquirer_identity
option_election
cash_term
cash_currency
stock_term
price_adjustment_date / event_dates
receiving_security
receiving_currency
```

当前 GT 已有：

```text
acquirer, target, consideration_type, cash_per_share, exchange_ratio, currency
```

缺少：

```text
option/election
cash_term/cash_ccy 的明确拆分
stock_term 的 receiving security/currency
completion/applicable event date
```

### 2.8 Buyback

引擎类型：`BUY_BACK`

```text
engine reads BuyBackPrice, Ratio on the event date
verification schema not specified
```

内部当前有：

```text
event_stage, authorization_amount
```

但引擎需要：

```text
buyback_price
buyback_ratio
event_date
```

当前 GT 没有 BuyBackPrice/Ratio；`price_range` 只有 1/20，`actual_shares_repurchased`/`actual_cash_spent` 为 0/20。这一项在引擎 schema 明确前不能用现有字段替代。

### 2.9 Engine 表中没有的类型

引擎表没有：

```text
DELISTING
TRADING_SUSPENSION
```

需要确认：

```text
1. 这两类是否不属于价格调整引擎？
2. 如果属于，引擎是否需要 last_trading_date/suspension_start/end？
3. 当前 CA 11 类 benchmark 是否继续保留这两类仅做事件识别？
```

## 3. 字段状态模型

每条 prediction 的字段不能只有 null，需要明确状态：

```text
PRESENT
  公告或官方来源有值

NOT_DISCLOSED_AT_ANNOUNCEMENT
  首次官方公告没有披露

DERIVED
  由官方日期/交易规则推导
  ex_date_derived
  fx_translation
  etc.

NOT_APPLICABLE
  例如 USD issuer 的 franking
  当前市场/证券类型不适用

GT_GAP
  当前 GT 未采集或未验证，不等于发行人未披露

BLOCKED
  官方来源不可访问、不可解析或存在冲突
```

引擎消费规则：

```text
PRESENT   → 可直接使用
DERIVED   → 需附带 derivation_basis，可使用
NOT_DISCLOSED / GT_GAP / BLOCKED → 标记缺失，不伪造
NOT_APPLICABLE → 从 required 分母排除
```

## 4. 新的 benchmark 题目定义

输入仍保持：

```text
ticker
announcement_date
```

不传入：

```text
action_type
required_fields 的答案值
source_url
GT document id
```

但评测题目可以只要求 agent 返回：

```text
1. 识别 action_type
2. 对该 action_type 返回引擎 required terms
3. 对缺失字段返回 field_status
```

输入不需要列出 required field names；required terms 由 action type 的 schema 决定。

评测不要求 agent 返回：

```text
historical status
share_class（除非引擎要求）
payment_date（当前引擎表未要求）
frequency
extended fields
```

这些仍可作为 verification/optional 字段返回，但不进入 primary score。

## 5. Evaluator 改造

### 5.1 字段评分

对于每个 action type 的引擎 required terms：

```text
type-level required = 引擎需要哪些字段
reference-level expected = current GT 中官方公告确实有值的字段
reference-level absent = GT 确认没有值
reference-level unknown = GT 未验证
```

评分：

```text
present field:
  value 是否正确

absent field:
  agent 是否标记为 NOT_DISCLOSED / GP_GAP / NOT_APPLICABLE
  agent 若乱填值 → 扣分

derived field:
  derivation 是否正确，basis 是否有来源

not applicable:
  不计入 required 分母
```

主指标：

```text
event_detected
action_type_correct
required_field_hit / required_field_total
missing_field_status_correct
hallucination_count
```

旧 full-field 指标可以保留为 diagnostic，不作为主结果。

### 5.2 字段分数示例

```text
引擎要求：
  amount, ccy, franking, ex_date, issuer identity

公告：
  amount = 0.50
  ccy = USD
  franking = not applicable
  ex_date = 没有明确披露，但可由 record_date 推导
  issuer identity = WFC

agent 输出：
  amount="0.50"       PRESENT
  ccy="USD"           PRESENT
  franking=null       NOT_APPLICABLE
  ex_date=derived     DERIVED + basis
  issuer identity     PRESENT
```

此时：

```text
required fields  = 4 个可评字段（franking 为 not_applicable）
ex_date 的推导不被纳入字段数值命中
但 ex_date_derived + derivation_basis 必须被记录
```

## 6. 需要修改的模块

### 6.1 `d2d/ca_action_spec.py`

改成引擎 required terms 的 schema，包括：

```text
required_fields
verification_fields
engine_action_type
engine_terms
date_roles
conditional_required_fields
field_applicability
```

并保留旧 11 类 canonical type。

### 6.2 `d2d/ca_agent.py`

当前一次 generic prompt 输出所有类型和字段，容易截断。建议：

```text
Step 1: classifier
  只输出 action_type / subtype / stage

Step 2: typed extraction
  只输出该 action_type 的 required terms
```

这样可以缩短输出 JSON，解决 68 条 `finish_reason=length` 的问题。

Prompt schema 不应再说“所有类型的完整字段”，而应：

```text
1. 先分类
2. 只填该类 required terms
3. 缺失字段输出 status
```

### 6.3 `d2d/ca_benchmark.py`

改成按引擎 required terms 评分：

```text
present / missing / derived / not applicable
```

并保留：

```text
gt_coverage_gap
type-level required
reference-level expected
```

### 6.4 `d2d/sources/ca_all_extract.py`

需要新增或补强：

```text
currency
franking
issuer_identity
ex_date（explicit/derived）
child_ticker / child_ccy / child_issuance
option/election
cash_term/cash_ccy
stock_term
receiving security/currency
buyback_price/buyback_ratio
```

### 6.5 GT 数据

当前 frozen GT 是旧结构；建议：

```text
保留 data/ca-all-groundtruth-20261215.json 不动
新增 data/ca-engine-groundtruth-v2.json
  required terms
  field_status
  field_source
  field_as_of
```

需要补采：

```text
spin-off child_ticker/child_ccy/child_issuance
M&A option/election/cash_ccy/receiving security
rights ex_date
buyback BuyBackPrice/Ratio
dividend/ROC franking
```

并重新核对现有 field 是：

```text
PRESENT
NOT_DISCLOSED_AT_ANNOUNCEMENT
DERIVED
NOT_APPLICABLE
GT_GAP
```

### 6.6 任务集

输入仍为：

```text
ticker + announcement_date
```

但评测任务只需要：

```text
识别 CA 类型
输出该类型的 required terms
输出字段状态
```

不再把旧 full required fields 全量评分。

## 7. 需要确认的业务定义

这些问题不能由代码自行猜测：

1. `franking` 是否是澳大利亚市场的必填字段？美国证券是否统一标记 `NOT_APPLICABLE`？
2. `child_issuance` 指 child 发行数量、child 证券类型，还是分配比例？
3. M&A 的 `option/election`、`cash_term`、`stock_term` 的精确定义？
4. `receiving security` 和 `receiving currency` 是否只在 stock consideration 下需要？
5. `BuyBackPrice` 与 `BuyBack Ratio` 的价格来源和 ratio 方向？
6. `DELISTING` / `TRADING_SUSPENSION` 是否属于这个引擎？如不属于，是否从主 bound 移除？
7. `STOCK_SPLIT_STOCK_BONUS` 是否接受内部拆股和 stock dividend 两个类型映射到同一引擎类型？

## 8. 实施顺序

```text
Phase 1:
  确认上述业务定义
  建立 engine field mapping

Phase 2:
  修改 ActionSpec / profile / prompt
  新 required terms + field status

Phase 3:
  生成 engine-required GT v2
  标记 present/absent/derived/not_applicable

Phase 4:
  修改 agent extraction 和 evaluator
  先 typed diagnostic 再 untyped 主测试

Phase 5:
  跑旧 191 条兼容评测 + 新引擎口径评测
  保存 progress / predictions / evaluation
```
