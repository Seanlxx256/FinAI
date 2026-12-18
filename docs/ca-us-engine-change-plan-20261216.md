# 美股 CA Engine 对齐：当前修改清单

日期：2026-12-16  
范围：**仅美国市场**  
原则：搜索逻辑不变；先对齐 required 字段；缺少字段要能标明。

## 1. 本次范围

```text
只做 US market
不做 AU / 其他市场
franking 不进入 US required
franking 只在设计文档中保留为未来 AU 扩展
```

当前 191 条 GT 全部按美国市场处理。

## 2. US required 字段

| CA | 本次要核验的字段 |
|---|---|
| `REGULAR_CASH_DIVIDEND` | `amount_per_share`, `currency`, `ex_date`, `issuer_identity` |
| `SPECIAL_CASH_DIVIDEND` | `amount_per_share`, `currency`, `ex_date`, `issuer_identity` |
| `RETURN_OF_CAPITAL` | `amount_per_share`, `currency`, `ex_date`, `official_capital_return_classification`, `issuer_identity` |
| `STOCK_SPLIT_REVERSE` | `split_ratio`, `split_direction`, `ex_date`, `issuer_identity` |
| `STOCK_OR_BONUS_DIVIDEND` | `split_ratio`, `split_direction`, `ex_date`, `issuer_identity`；内部仍需 `ratio_basis` |
| `DEMERGER_OR_SPIN_OFF` | `stock_rate`, `child_ticker`, `child_ccy`, `child_issuance`, `ex_date`, `parent_identity` |
| `RIGHTS_ISSUE` | `subscription_price`, `subscription_ratio`, `currency`, `ex_date`, `issuer_identity` |
| `MERGER_AND_ACQUISITION` | `target_identity`, `acquirer_identity`, `option_election`, `cash_term`, `cash_ccy`, `stock_term`, `event_dates`；股票/混合对价还需 `receiving_security`, `receiving_currency` |
| `BUYBACK_OR_TENDER` | `buyback_price`, `buyback_ratio`, `event_date` |
| `DELISTING` | 不属于当前 engine 字段表；保留事件识别，不做价格调整评分 |
| `TRADING_SUSPENSION` | 同上 |

说明：

```text
US 不要求 franking。
record_date / payment_date / status / share_class 等保留为 verification，不作为 engine primary。
```

## 3. 需要修改的部分

### 1) 字段 schema

修改：

```text
d2d/ca_action_spec.py
```

改为两层：

```text
engine_required_fields   US 引擎字段
verification_fields      旧完整字段
```

新增：

```text
issuer_identity
franking 不加入 US
child_issuance
option_election
cash_ccy
receiving_security / receiving_currency
buyback_price / buyback_ratio
```

### 2) GT v2

保留 v1，新建：

```text
data/ca-engine-groundtruth-v2.json
```

做法：

```text
复用 v1 的事件、ticker、announcement_date、source
按 US engine required 字段投影
已有字段直接复用
缺失字段按官方来源补采
```

每个字段带：

```text
value
field_status
source_url
source_date
quote
derivation_basis
```

### 3) missing 标记

统一字段状态：

```text
PRESENT
NOT_DISCLOSED_AT_ANNOUNCEMENT
DERIVED
NOT_APPLICABLE
GT_GAP
BLOCKED
```

US 场景：

```text
franking 不进入 allowed/required 字段
公告没披露 ex_date → NOT_DISCLOSED_AT_ANNOUNCEMENT
可由 record_date 推导 → DERIVED + basis
GT 还没有核 → GT_GAP
```

### 4) Agent prompt / 抽取

修改：

```text
d2d/ca_agent.py
d2d/sources/ca_all_extract.py
```

要求：

```text
输入仍然是 ticker + announcement_date
agent 自己识别 action type
只要求填该类型的 engine required fields
缺失字段返回 status
不要为了填满 required 而编造
```

同时把当前一次大 prompt 改成：

```text
先识别类型
再按该类型抽取 required fields
```

减少输出 JSON 截断。

### 5) Evaluator

修改：

```text
d2d/ca_benchmark.py
```

主评分：

```text
只比较 US engine required 字段
NOT_DISCLOSED 不进 value 分母
GT_GAP 不计 agent 失败
agent 编造值要扣分
```

不再把旧 full fields 全部算入主分。

### 6) 记录

修改：

```text
tools/run_ca_benchmark.py
```

每条 progress 增加：

```text
market = US
engine_required_fields
field_status
not_disclosed_fields
```

## 4. 搜索逻辑不变

以下不改：

```text
ticker → CIK
SEC submissions
±7 天文档窗口
documents_for
SEC 8-K / exhibit 抓取
SEC 12(k) suspension source
rule detector
官方来源优先级
```

当前只改“抽什么字段、怎么给缺失状态、怎么评分”。

## 5. 当前 GT 的缺口

需要补或标记：

```text
dividend ex_date
currency / issuer_identity
spin-off child_ticker / child_ccy / child_issuance
M&A option/election / cash_ccy / receiving security/currency / event date
buyback buyback_price / buyback_ratio
rights ex_date
```

当前 v1 中：

```text
regular dividend ex_date 1/41
M&A completion_date 0/20
spin-off distribution_ratio 1/10
buyback actual execution 0/20
```

这些不能直接当作 agent 检索失败。

## 6. 结论

```text
本次只改 US engine required 字段对齐。
搜索链路继续沿用现有 agent。
v1 保留，v2 增量构建。
字段缺失必须区分未披露/可推导/GT未采集。
暂不实现 AU 和 franking。
```
