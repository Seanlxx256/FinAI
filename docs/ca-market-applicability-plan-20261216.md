# 按市场决定适用字段集的修改计划

日期：2026-12-16

## 1. 当前基线

当前已有：

```text
d2d/security_master.py
  仅 US ticker → CIK
  data/security_master/us-identities.json

d2d/ca_action_spec.py
  当前 11 类 CA 的 required / verification fields

d2d/ca_benchmark.py
  按 action_type + reference fields 评分

d2d/ca_agent.py
  当前一次 generic CA LLM 调用

tools/run_ca_benchmark.py
  ticker + announcement_date 输入
```

当前没有：

```text
ticker → primary market/exchange
market → applicable required fields
franking 的 AU/US 适用性
agent 输出里的 field_status
```

因此要按以下顺序修改。

## 2. Step 0：冻结市场 taxonomy 和适用规则

先定义统一市场代码：

```text
market_code:
  US
  AU
  ...
```

每条规则明确：

```text
field:
  franking

applicable_markets:
  AU

not_applicable_markets:
  US
  other non-AU
```

初始规则建议：

```text
franking:
  AU → required
  US → NOT_APPLICABLE

issuer_identity:
  all markets → required

ccy:
  all monetary fields → required/derived

receiving_security / receiving_currency:
  stock or mixed consideration → required
  cash-only → NOT_APPLICABLE

child_ticker / child_ccy / child_issuance:
  spin-off → required if engine requires
  non-spin-off → absent/not applicable
```

注意：适用性应按**上市市场/listing venue**判断，不应按发行人注册地判断。美国上市 ADR 的 franking 不能因为发行人是澳洲公司就自动适用。

## 3. Step 1：补 security master / market resolver

当前 `d2d/security_master.py` 只有：

```text
defaults() → us-identities, us-official-origins
```

需要增加：

```text
resolve_security(ticker) → {
  security_id,
  ticker,
  cik,
  legal_name,
  market,
  exchange,
  trading_currency,
  listing_valid_from,
  listing_valid_to,
  source
}
```

数据源：

```text
US:
  SEC company_tickers + SEC cover page listing
  existing us-identities.json
AU:
  ASX official listing / exchange notices
  issuer official listing page
```

处理规则：

```text
multiple listings:
  记录 primary market 和 all listings
  适用性默认使用 primary listing

market unknown:
  market = UNKNOWN
  不默认成 US
  franking applicability = UNKNOWN
```

需要复用/扩展现有的：

```text
d2d/disclosure_evidence.py  verified_listing()
d2d/issuer_origin.py
```

而不是再从 GT action label 反推市场。

## 4. Step 2：给 ActionSpec 增加 market applicability

`d2d/ca_action_spec.py` 增加：

```text
required_fields
market_required_fields
conditional_required_fields
field_applicability
verification_fields
engine_action_type
```

推荐不把 `franking` 直接写进所有 action_type 的固定 required，而是：

```text
franking:
  applicable_markets = {AU}
```

这样 US 的 required 字段集是：

```text
REGULAR_CASH_DIVIDEND:
  amount_per_share, currency, ex_date, issuer_identity
```

AU 的 required 字段集是：

```text
REGULAR_CASH_DIVIDEND:
  amount_per_share, currency, franking, ex_date, issuer_identity
```

其余条件字段同理。

## 5. Step 3：构建 market-aware GT v2

每个 v2 reference 增加：

```text
market
exchange
cik
issuer_identity
trading_currency
listing_source
```

然后生成：

```text
engine_required_terms = resolve_required_terms(
  action_type,
  market,
  consideration_type,
  event_stage,
)
```

当前 191 条主要是美国 SEC 来源；这些 reference：

```text
franking = NOT_APPLICABLE
```

如果引擎需要澳洲股票，需要另外补 AU 市场 GT；不能把美国 GT 直接套 franking。

## 6. Step 4：修改 agent 输入与上下文

任务输入仍保持：

```text
ticker + announcement_date
```

不直接把 market 作为 GT 答案传进去。

agent 内部先做：

```text
ticker
→ security master
→ market / primary exchange / trading currency
→ applicable field schema
```

或者由运行环境提供独立的 security master 查询工具。  
如果 resolver 失败：

```text
market = UNKNOWN
```

不能用 US 作为默认值。

agent 输出增加：

```text
issuer_identity
market
field_status
```

## 7. Step 5：修改 extractor / prompt

需要修改：

```text
d2d/ca_agent.py
d2d/ai/task_profiles.py
d2d/sources/ca_all_extract.py
```

规则：

```text
US dividend:
  不要求 franking
  可输出 field_status.franking = NOT_APPLICABLE
  也可按 schema 不包含 franking

AU dividend:
  franking 是 required
  查 official notice/issuer source

unknown market:
  franking status = UNKNOWN / BLOCKED
  不猜
```

同时把一次 generic prompt 改成更小的 typed extraction，避免把所有 required terms 塞进一个输出 JSON。

## 8. Step 6：修改 evaluator

当前 evaluator 需要增加：

```text
market resolution
applicability resolution
not_applicable fields
derived fields
missing status correctness
```

评分区分：

```text
engine_required_fields
applicable_fields
not_applicable_fields
scorable_fields
present_fields
not_disclosed_fields
derived_fields
GT_gap_fields
hallucination_fields
```

US dividend 示例：

```text
engine required:
  amount, ccy, franking, ex_date, issuer

US:
  franking → NOT_APPLICABLE，不进分母
  ex_date 未披露 → 不进 value 分母
```

结果仍然可以给：

```text
field_accuracy = scorable hits / scorable total
completeness = present or derived applicable fields / applicable fields
engine_ready = all applicable fields present/derived and no unresolved blocker
```

## 9. Step 7：补测试

必须新增：

```text
US regular dividend:
  franking NOT_APPLICABLE
  required fields 不含 franking

AU regular dividend:
  franking required

unknown market:
  franking UNKNOWN/BLOCKED
  不默认 US

spin-off:
  child_ccy/child_ticker child_issuance applicability

M&A:
  cash-only → receiving security/currency NOT_APPLICABLE
  stock/mixed → receiving security/currency required
```

还要验证：

```text
market 不是从 GT action_type/required_fields 推断出来的
```

## 10. Step 8：重跑 benchmark

先做：

```text
1. market resolver 单元测试
2. 旧 191 条 mock/evaluation 回归
3. 小样本 US/AU 混合
4. 再全量运行
```

每条 task 的 progress 记录应增加：

```text
market
issuer_identity
applicability
field_status
not_applicable_fields
```

## 修改顺序总览

```text
1. market taxonomy + security master
2. market-aware ActionSpec / engine spec
3. market-aware GT v2
4. agent market resolution + output
5. extractor / prompt
6. evaluator
7. tests
8. full benchmark
```

最关键依赖：

```text
先有 security master 的 market/exchange
→ 才能决定 franking 等字段是否适用
→ 才能改 prompt、GT 和 evaluator
```

否则只会在每次任务里靠 LLM 猜市场，结果不可复现。
