# Corporate Action Source/Code Gap Audit

日期：2026-12-15  
仓库：`E:\work\_UBS\combined-ca-1215`  
分支：`codex/combined-ca`  
HEAD：`449eb5c`  
范围：Type Card 11 类 vs 现有 CA code / contract / task profile / Q4 / web search

---

## 1. 当前基线

现有代码提供：

```text
d2d/event_contracts.py       5 个 family 的 contract
d2d/ca_extract.py             split / merger / spin-off extractor
d2d/sources/ca_extract.py     基于事件句子的 CA field extraction
d2d/ai/task_profiles.py       dividend / split / merger / spin_off / other profile
d2d/sources/q4.py             Q4 issuer IR official adapter
d2d/disclosure_search.py      Brave / OpenAI web search provider
tools/run_independent_discovery.py  --web-search off|openai|brave
tools/run_other_ca.py         非 dividend 基线 runner
tools/run_ca_agent.py         unified CA runner + optional LLM
```

基线测试：

```text
python -m unittest tests.test_event_contracts \
  tests.test_task_profiles tests.test_ca_extract tests.test_q4
Ran 35 tests, OK
```

### 现有 family

```text
CASH_DIVIDEND
STOCK_SPLIT
REVERSE_STOCK_SPLIT
SPIN_OFF
CASH_MERGER
```

### 现有 task profile

```text
dividend
split
merger
spin_off
other
```

### 现有 Q4

```text
Q4Adapter.find_dividend()
Q4Adapter.releases()
Q4 dividend_fields()
```

Q4 当前只做 dividend 抽取。

### 现有 web search

已经存在：

```text
--web-search openai
--web-search brave
```

角色是 discovery fallback，官方内容仍要回到 issuer/SEC/regulator original。

---

## 2. 11 类覆盖矩阵

| Type Card action_type | 当前 family | 当前 profile | 当前 extractor | Q4 | web search | 主要缺口 |
|---|---|---|---|---|---|---|
| REGULAR_CASH_DIVIDEND | `CASH_DIVIDEND` | `dividend` | dividend pipeline | 有 dividend | 有 fallback | contract 缺 share_class / frequency / status；profile 字段较少 |
| SPECIAL_CASH_DIVIDEND | `CASH_DIVIDEND` | `dividend` | dividend pipeline | 有 dividend | 有 | 缺 `is_special`、regular/special 分拆标记 |
| RETURN_OF_CAPITAL | `CASH_DIVIDEND` | `dividend` | dividend pipeline | 仅 dividend | 有 | 缺 distribution nature、components、tax character |
| STOCK_OR_BONUS_DIVIDEND | 无 | 无 | 无 | 无 | 有但无 profile | 缺 family、profile、extractor、股票股息 vs split 判定 |
| STOCK_SPLIT_REVERSE | `STOCK_SPLIT` / `REVERSE_STOCK_SPLIT` | `split` | `ca_extract.extract_split` | 无 CA | 有 | 字段名/日期角色需与 Type Card 对齐；direction/ratio direction 仍需规范化 |
| MERGER_AND_ACQUISITION | `CASH_MERGER` | `merger` | `ca_extract.extract_merger` | 无 CA | 有 | 当前基本是 cash merger；缺 stock/mixed、acquirer、structure |
| DEMERGER_OR_SPIN_OFF | `SPIN_OFF` | `spin_off` | `ca_extract.extract_spinoff` | 无 CA | 有 | 缺 parent/child 完整身份、ratio basis、record/distribution/effective 区分 |
| DELISTING | 无 | 无 | 无 | 无 | 有但无 profile | 缺 family、exchange notice、Form 25、8-K 3.01 |
| TRADING_SUSPENSION | 无 | 无 | 无 | 无 | 有但无 profile | 缺 exchange halt timestamp/timezone、resumption |
| BUYBACK_OR_TENDER | 无 | 无 | 无 | 无 | 有但无 profile | 缺 family、event_stage、SC TO-I/SC TO-T、program vs execution |
| RIGHTS_ISSUE | 无 | 无 | 无 | 无 | 有但无 profile | 缺 family、subscription ratio/price/period、rights transferability |

---

## 3. 现有代码与 Type Card 的命名差异

### Split

现有 contract/profile：

```text
STOCK_SPLIT / REVERSE_STOCK_SPLIT
new_per_old
market_date
```

Type Card：

```text
STOCK_SPLIT_REVERSE
split_ratio
split_ratio_direction
direction
effective_date
market_effective_date
legal_effective_date
```

需要增加转换层，不要直接覆盖旧 contract：

```text
new_per_old → split_ratio
market_date → market_effective_date
direction → forward/reverse
```

### Merger

现有：

```text
CASH_MERGER
target
cash_per_share
completion_date
```

Type Card：

```text
MERGER_AND_ACQUISITION
acquirer
target
transaction_structure
consideration_type
cash_per_share
exchange_ratio
currency
status
```

需要把 `CASH_MERGER` 扩展成更通用的 merger contract，但保留旧 cash merger 校验路径。

### Spin-off

现有：

```text
SPIN_OFF
parent_ticker
child_ticker
child_per_parent
record_date
```

Type Card：

```text
DEMERGER_OR_SPIN_OFF
parent
subsidiary
distribution_ratio
distribution_ratio_basis
record_date
distribution_date
effective_date
```

需要补 parent/child 名称、ratio basis 和日期角色。

---

## 4. 三个 pilot 的优先级

### Pilot 1：`STOCK_SPLIT_REVERSE`

复用度最高：

```text
已有 STOCK_SPLIT / REVERSE_STOCK_SPLIT
已有 split task profile
已有 extract_split
```

优先做：

```text
1. canonical mapping
2. ratio direction normalization
3. record / legal / market date 绑定
4. 30 条候选
```

### Pilot 2：`BUYBACK_OR_TENDER`

代码缺口最大：

```text
没有 family
没有 task profile
没有 extractor
没有 SC TO-I/SC TO-T form 支持
```

需要新增：

```text
BUYBACK family
authorization / program / tender / execution / completion stage
SC TO-I / SC TO-T / 8-K 7.01/8.01
```

### Pilot 3：`DEMERGER_OR_SPIN_OFF`

已有基础，但字段不完整：

```text
已有 SPIN_OFF family
已有 spin_off profile
已有 extract_spinoff
```

需要补：

```text
parent / subsidiary identity
distribution_ratio basis
record/distribution/effective dates
child ticker only from explicit exchange mention
```

---

## 5. 来源链差距

当前来源链已经是：

```text
SEC / issuer / exchange
  → Q4 issuer IR
  → web search fallback
```

但三个地方仍需扩展。

### 5.1 Q4

当前：

```text
Q4Adapter.find_dividend()
dividend_fields()
```

需要改为通用：

```text
Q4Adapter.releases()
  → CA classifier
  → family extractor
  → multi-event split
```

Q4 仍然只在 issuer official IR 语境下使用，不能变成第三方新闻源。

### 5.2 SEC forms

`run_other_ca.FORMS` 当前主要覆盖：

```text
8-K, 8-K/A, 10-Q, 10-Q/A, 10-K, 10-K/A,
DEF 14A, DEFA14A, S-4, S-4/A, 425,
10-12B, 10-12B/A, 10, 10/A
```

pilot 需要新增：

```text
SC TO-I / SC TO-I/A
SC TO-T / SC TO-T/A
SC 14D9 / SC 14D9/A
S-3 / S-3/A
424B
Form 25
```

### 5.3 web search

现有 web search 是 generic fallback，但需要为 11 类增加：

```text
type-specific query templates
official-host guard
announcement-date guard
no wire evidence
```

它不能替代 Q4/SEC/issuer 主路径。

---

## 6. 建议的代码改动顺序

### Step A：只做映射，不改行为

新增：

```text
action_type -> legacy_family
```

例如：

```text
STOCK_SPLIT_REVERSE -> STOCK_SPLIT / REVERSE_STOCK_SPLIT
DEMERGER_OR_SPIN_OFF -> SPIN_OFF
MERGER_AND_ACQUISITION -> CASH_MERGER
REGULAR/SPECIAL/ROC -> CASH_DIVIDEND
```

保证现有 35 个 unittest 继续通过。

### Step B：扩三个 pilot

```text
1. split: normalize field names + date roles
2. spin-off: extend identity and distribution fields
3. buyback: add new family/profile/extractor
```

### Step C：扩 Q4

```text
Q4 general release feed
→ classify CA
→ extract split / buyback / spin-off
→ keep dividend existing behavior
```

### Step D：生成 candidate manifest

```text
split 30
buyback 30
spin-off 15-30
```

### Step E：冻结 ground truth

每字段：

```text
quote + span + source_url + sha256
```

然后等 dividend 最终 workflow 对齐。

---

## 7. 验收门槛

现有回归：

```text
35 tests still pass
```

新增 pilot 回归：

```text
split:
  forward/reverse
  ratio direction
  record/effective distinction

buyback:
  authorization vs execution
  program vs tender
  partial buyback

spin-off:
  parent/child
  ratio direction
  record/distribution/effective
```

不允许：

```text
把手动公司路径写死
用通讯社作为最终证据
用 agent 已成功的题反选 ground truth
覆盖已有 dividend contract
```

---

## 8. 本轮已实施

已新增：

```text
d2d/ca_taxonomy.py
tests/test_ca_taxonomy.py
d2d/ca_pilot.py
tests/test_ca_pilot.py
```

用途：

```text
11 个 canonical action_type
  → legacy family / task profile
  → coverage / missing fields

pilot canonical helpers:
  split: new_per_old → split_ratio / direction
  spin-off: child_name/child_per_parent → subsidiary/distribution_ratio
  buyback: stage / method / authorization / price / expiration extraction
```

没有修改：

```text
d2d/event_contracts.FAMILIES
d2d/event_contracts.REQUIRED
d2d/ai/task_profiles
d2d/ca_extract
```

回归结果：

```text
tests.test_ca_taxonomy
tests.test_ca_pilot
tests.test_event_contracts
tests.test_task_profiles
tests.test_ca_extract
tests.test_q4

Ran 46 tests, OK
```

## 9. 下一步

先完成：

```text
data/ca-pilot-candidates-20261215.json
```

内容仅包含候选元数据：

```text
ticker
CIK
action_type
announcement_date
source_url
form/accession
source_type
source_tier
discovery_method
```

字段 ground truth 先不冻结，等 dividend 最终 workflow 对齐后再写。
