# CA Engine Ground Truth v2 设计

日期：2026-12-16

## 1. 结论

需要按引擎 required terms 对齐 GT，但不建议直接删改当前的 frozen v1：

```text
保留：
  data/ca-all-groundtruth-20261215.json
  作为 source archive 和历史 benchmark

新建：
  data/ca-engine-groundtruth-v2.json
  作为 engine required-term 的 primary GT
```

v1 中旧字段不删除；只在 v2 中：

```text
- engine required terms 进入 primary
- 不再需要用于引擎评分的旧字段进入 archive/verification
- 缺失的新字段补进 GT
- 每个字段记录 value + field_status + provenance
```

## 2. v2 reference 结构

```json
{
  "schema_version": "ca-engine-groundtruth-2",
  "reference_id": "CA-...",
  "source_reference_id": "CA-...",
  "ticker": "XYZ",
  "announcement_date": "2026-01-15",
  "action_type": "REGULAR_CASH_DIVIDEND",
  "engine_action_type": "REGULAR_DIVIDEND",
  "subtype": null,
  "event_stage": "anticipated",
  "engine_required_terms": {
    "amount_per_share": {
      "value": "0.50",
      "status": "PRESENT",
      "quote": "...",
      "source_url": "...",
      "source_date": "2026-01-15"
    },
    "ex_date": {
      "value": null,
      "status": "NOT_DISCLOSED_AT_ANNOUNCEMENT"
    }
  },
  "verification_fields": {},
  "sources": [],
  "field_as_of": null,
  "freeze_version": "ca-engine-20261216-v1"
}
```

## 3. 按引擎字段做投影

### Regular / Special dividend

v1 中有：

```text
amount_per_share
currency
share_class
record_date
ex_date
payment_date
frequency
status
```

v2 primary：

```text
amount_per_share
currency
franking
ex_date
issuer_identity
```

v1 的：

```text
record_date
payment_date
share_class
frequency
status
```

移到 `verification_fields` 或 `archive_fields`。

注意：

```text
ex_date 缺失时不能拿 record_date/payment_date 代替
记录 ex_date_explicit / ex_date_derived / derivation_basis
```

### Return of capital

v2 primary：

```text
amount_per_share
currency
franking
ex_date
official capital-return classification
issuer_identity
```

当前 v1 的 10 条 tax-character notice：

```text
没有 amount/record/distribution
```

v2 中必须明确标记：

```text
current cohort type = tax_character_notice
price_adjustment_scorable = false
```

如果要保留价格调整用途，需要补充真实的 ROC cash distribution references，或把 tax-character 作为独立 subtype，不进入 engine primary。

### Stock split / bonus

引擎 grouping：

```text
STOCK_SPLIT_STOCK_BONUS
```

v2 primary：

```text
split_ratio
split_direction
ex_date
issuer_identity
```

内部 `STOCK_OR_BONUS_DIVIDEND` 仍需要：

```text
ratio_basis
security_issued
```

作为 verification/conditional，否则 `split_ratio` 的口径无法解释。

### Spin-off

v2 primary：

```text
stock_rate
child_ticker
child_ccy
child_issuance
ex_date
parent_identity
```

v1 当前：

```text
distribution_ratio 1/10
record_date 0/10
distribution_date 1/10
```

需要补充：

```text
child_ticker
child_ccy
child_issuance
ex_date
```

`record_date` 不是价格影响 primary，保留在 verification。

### Rights issue

v2 primary：

```text
subscription_price
subscription_ratio
currency
ex_date
issuer_identity
```

v1 当前有：

```text
record_date
subscription_period
transferable
```

这些进入 verification；其中 `record_date` 可用于推导 ex-rights date，但不能替代 ex-date。

### M&A

v2 primary：

```text
target_identity
acquirer_identity
option_election
cash_term
cash_ccy
stock_term
applicable_event_dates
receiving_security + receiving_currency (stock/mixed)
```

v1 当前有：

```text
acquirer
target
transaction_structure
consideration_type
cash_per_share
exchange_ratio
currency
```

v1 缺：

```text
option/election
cash_term / cash_ccy 的显式拆分
receiving security / receiving currency
completion / election dates
```

### Buyback

v2 primary 假设：

```text
buyback_price
buyback_ratio
event_date
```

v1 当前只有：

```text
event_stage
authorization_amount
price_range 1/20
expiration_date 3/20
```

v1 缺：

```text
buyback_price
buyback_ratio
actual_shares_repurchased
actual_cash_spent
```

authorization-stage reference 可以合法地没有 buyback_price/ratio；此时应标：

```text
NOT_DISCLOSED_AT_ANNOUNCEMENT
```

而不是拿 authorization_amount 替代。

## 4. v2 字段状态

```text
PRESENT
NOT_DISCLOSED_AT_ANNOUNCEMENT
DERIVED
NOT_APPLICABLE
GT_GAP
BLOCKED
```

状态含义：

```text
NOT_DISCLOSED_AT_ANNOUNCEMENT:
  已读官方 original，确认公告日没有该字段

GT_GAP:
  当前 GT 未采集或未验证，不能断言发行人未披露

DERIVED:
  由 record date、交易所日历、FX 等规则推导，需要 derivation_basis

NOT_APPLICABLE:
  如美国股票的 franking，或 cash-only M&A 的 receiving_security
```

## 5. 需要补充采集的字段

```text
dividend/ROC:
  franking（仅澳洲需要）
  ex_date explicit/derived
  issuer identity（CIK/legal name/exchange）

split/bonus:
  split_direction if not already explicit
  ex_date / market-effective date
  ratio basis for stock bonus

spin-off:
  child_ticker
  child_ccy
  child_issuance
  ex_date
  parent identity

rights:
  ex_date / ex-rights date
  issuer identity
  subscription currency

M&A:
  option/election
  cash_term/cash_ccy
  stock_term
  receiving_security/currency
  election_deadline
  completion_date / applicable event dates

buyback:
  buyback_price
  buyback_ratio
  event_date
  actual execution data if stage is execution/completion
```

## 6. 需要淘汰或降级的 v1 字段

以下不再作为 engine primary：

```text
status
share_class
frequency
record_date
payment_date
exchange
reason
voluntary
subscription_period
transferable
parent/subsidiary/acquirer/target
assorted verification metadata
```

但它们仍保留在：

```text
archive_fields / verification_fields
```

因为仍可用于事件识别、证据核查、审计和兼容旧 benchmark。

## 7. 需要按范围处理的 CA

以下两类不在引擎表中：

```text
DELISTING
TRADING_SUSPENSION
```

建议：

```text
继续保留在 11 类 event benchmark
但不进入 engine price-adjustment primary
```

如果引擎后续要求它们，再增加 engine required terms。

## 8. Source policy

所有补采仍遵循：

```text
Tier 1:
  SEC filing/exhibit
  issuer official IR
  exchange/regulator official notice

Tier 2:
  wire/aggregator
  只能 discovery lead，不能最终 evidence
```

后续公告补齐时记录：

```text
field_as_of
source_date
source_url
quote
```

不能把后续公告的值静默写成 first-announcement value。

## 9. GT 验证流程

```text
1. 从 v1 生成 v2 skeleton
2. 每个 reference 只保留 engine required term 键
3. 从 v1 映射已有值，缺值标为 GT_GAP / NOT_DISCLOSED
4. 重新读取 official filing
5. 补采缺失字段
6. 对推导字段附 derivation_basis
7. 对 franking / receiving security / etc 应用 applicability
8. 抽取至少一份 evidence quote
9. 冻结 v2 + sha256
10. 保留 v1->v2 mapping 和 source_reference_id
```

## 10. Acceptance

```text
- v1 frozen file unchanged
- v2 engine primary fields explicit
- every field has status
- missing fields are not confused with agent miss
- US franking marked NOT_APPLICABLE
- stock/mixed M&A requires receiving security/currency
- cash-only M&A marks those NOT_APPLICABLE
- ROC tax-character refs not silently used as price-adjustment refs
- progress and evaluation files saved
```
