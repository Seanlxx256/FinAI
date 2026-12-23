# 全量 Corporate Actions Agent 设计

日期：2026-12-15  
范围：11 个 canonical action type，191 条 frozen ground truth  
输入：`ticker + announcement_date`  
输出：事件类型、subtype/阶段、字段、证据、置信状态、覆盖范围

## 1. 现状与约束

Ground truth：

```text
150 条新收集：SEC 官方来源
  - 140 条 SEC 8-K / 8-K/A
  - 10 条 SEC 12(k) trading suspension orders
41 条 legacy REGULAR_CASH_DIVIDEND：来源元数据缺失
```

现有框架不能直接跑 191 条：

1. `tools/run_ca_agent.py` 只从 `data/ground-truth.sqlite` 读取非 CASH_DIVIDEND 事件；
2. 它使用 ground truth 的 `family` 选 extractor，不能直接满足“输入端只有 ticker + announcement_date”；
3. Q4 只覆盖 dividend / split / buyback / spin-off 的部分行为；
4. `run_other_ca.FORMS` 尚未覆盖 SC TO、S-3、424B、Form 25 等；
5. 交易停牌不是公司 filing，而是 SEC administrative order，需要单独来源；
6. legacy regular dividend 的 source metadata 为空，应该单独 cohort 汇报，不能伪装成已 source-pin。

## 2. 设计原则

```text
1. 输入只给 ticker + announcement_date
   action_type、required_fields、source_url、GT 文档都不进 prompt。

2. Ground truth 只进入 evaluator
   运行过程中 agent 不读取 data/ca-all-groundtruth-20261215.json。

3. 官方来源优先
   SEC / issuer官方host / exchange/regulator；wire只作 discovery lead。

4. 保留旧 contract
   event_contracts.FAMILIES / REQUIRED 不改，避免破坏 dividend pipeline。

5. field缺失不等于blocked
   区分 not_disclosed_at_announcement / not_found / blocked / found_later。

6. 多事件、多阶段
   同 ticker 同一天多个 action、一个 action 多个阶段都保留独立事件。
```

## 3. 总体流程

```text
Benchmark reference
  (ticker + announcement_date；去掉 action_type/fields/source)
        │
        ▼
Sanitized task builder
        │
        ▼
Source discovery
  SEC submissions
  SEC 12(k) orders
  issuer IR / Q4
  exchange notices
        │
        ▼
Document manifest
  url / sha256 / published_at / form / source tier
        │
        ▼
Action discovery + classification
  规则 + 可选的 LLM classifier
  → event candidates
        │
        ▼
Canonical ActionSpec
  rule extraction → LLM fallback → normalize
        │
        ▼
Evidence validation
  value / quote / span / source_url / source_date
        │
        ▼
Prediction record
        │
        ▼
Evaluator  (此时才加载 frozen GT)
```

## 4. Canonical ActionSpec

新增 canonical layer，不直接修改 legacy family contracts：

```text
d2d/ca_action_spec.py
  ActionSpec(
    action_type,
    profile,
    required_fields,
    optional_fields,
    date_roles,
    primary_forms,
    source_classes,
    stage_values,
    extractor,
  )
```

11 类：

| action_type | 现有可用基础 | 需要补 |
|---|---|---|
| `REGULAR_CASH_DIVIDEND` | dividend pipeline / CASH_DIVIDEND | canonical adapter；legacy cohort 单独评估 |
| `SPECIAL_CASH_DIVIDEND` | CASH_DIVIDEND | `is_special` 分类与字段 |
| `RETURN_OF_CAPITAL` | CASH_DIVIDEND | distribution nature / tax character / components |
| `STOCK_OR_BONUS_DIVIDEND` | 无 | family、profile、extractor、ratio_basis |
| `STOCK_SPLIT_REVERSE` | split / ca_pilot | 已有规范化和 date role |
| `MERGER_AND_ACQUISITION` | CASH_MERGER / merger | stock、mixed、collar、acquirer/consideration |
| `DEMERGER_OR_SPIN_OFF` | SPIN_OFF / spin_off | parent/sub/ratio basis/日期角色 |
| `BUYBACK_OR_TENDER` | buyback profile | stage/method/tender vs program |
| `DELISTING` | 无 | exchange、last trading、effective、voluntary、reason |
| `TRADING_SUSPENSION` | 无 | SEC 12(k) order source、start/end、reason |
| `RIGHTS_ISSUE` | 无 | subscription ratio/price/period/transferable |

旧 family bridge：

```text
CASH_DIVIDEND → REGULAR / SPECIAL / ROC
STOCK_SPLIT / REVERSE_STOCK_SPLIT → STOCK_SPLIT_REVERSE
SPIN_OFF → DEMERGER_OR_SPIN_OFF
CASH_MERGER → MERGER_AND_ACQUISITION
```

缺失类型单独建 profile，不强行映射到 legacy `OTHER_CORPORATE_ACTION`。

## 5. 来源发现

### 5.1 SEC filing inventory

扩展 `tools/run_other_ca.FORMS`：

```text
8-K, 8-K/A
10-Q, 10-Q/A, 10-K, 10-K/A
DEF 14A, DEFA14A
S-4, S-4/A, 425
10-12B, 10-12B/A, 10, 10/A
SC TO-I, SC TO-I/A, SC TO-T, SC TO-T/A
SC 14D9, SC 14D9/A
S-3, S-3/A, 424B
Form 25, 25-NSE
6-K（非美国企）
```

但首次运行要明确：

```text
150 条新 GT 中，140 条来自 8-K/8-K/A；
10 条 suspension 来自 SEC order；
因此 8-K 能覆盖本批绝大多数，但不能把覆盖等同全部 CA。
```

### 5.2 Trading suspension

交易停牌需要新增：

```text
d2d/sources/sec_trading_suspensions.py
```

来源是 SEC 12(k) 官方停牌命令，不是公司 8-K。需要按：

```text
ticker
order date
suspension start/end
reason
market
```

解析并生成与公司 filing 同样格式的 document 记录。

### 5.3 Q4 / issuer IR

保留 Q4 官方 issuer IR，不作为第三方新闻源。把：

```text
Q4Adapter.find_dividend()
```

扩展为：

```text
Q4Adapter.find_action(base, ticker, announcement_date, action_type=None)
```

流程：

```text
releases() → CA classifier → canonical ActionSpec → extractor
```

但本轮 150 条新 GT 已由 SEC 对齐；Q4 主要做：

```text
1. 发行人 release 的 canonical evidence
2. SEC filing date 之前是否有 issuer release
3. dividend / 8-K 缺失时的官方 fallback
```

### 5.4 Web search

沿用现有 `run_independent_discovery.py --web-search`，但保持角色：

```text
web search = discovery lead
wire / aggregator = lead only
最终 field evidence 必须回到 Tier 1 官方文件
```

## 6. Action discovery 与 classification

输入只有 ticker/date，因此 agent 需要先找 event，再分类：

```text
1. 取 announcement window 内 SEC 文档
2. 发现 event sentence / item / exhibit
3. 规则分类 11 类 action
4. 低置信度时调用 LLM classifier
5. 同 ticker 同日记为多个 event，不合并不同 action
```

建议区分两个评估模式：

```text
main / untyped:
  只给 ticker + date
  action_type 由 agent 自己判断

diagnostic / typed:
  额外给 action_type 作为 oracle
  只用来讲 field extraction 的误差来源
  不能作为主指标
```

当前 legacy runner 使用 GT `family`，这只能在加标注的 diagnostic 模式中使用，不能用于主 benchmark。

## 7. Extraction / evidence

### 7.1 规则优先

对 11 类分别实现确定性规则：

```text
stock split          → ratio / direction / share class / dates
buyback              → stage / method / amount / expiry
spin-off             → parent / child / ratio / dates
merger               → acquirer / target / consideration / ratio / completion
rights issue         → subscription ratio / price / period / transferability
stock dividend       → ratio / ratio basis / security / record / distribution
delisting            → exchange / last trading / effective / reason / voluntary
trading suspension   → market / reason / start / end
special / ROC        → amount / dates / is_special / tax character
```

### 7.2 LLM fallback

沿用 `run_ca_agent` 的规则：

```text
rule pass → core fields 未齐 → LLM pass
```

新增 action-type profiles，按 `required_fields` 生成 prompt；LLM 只能看到：

```text
ticker
announcement_date
action candidates
官方文档文本 / URL / filed date
```

不能看到：

```text
GT action_type
GT required_fields
GT source_url
GT values
```

### 7.3 字段状态

每个字段不只存 value：

```text
field_status = present
             | not_disclosed_at_announcement
             | found_later
             | not_found_in_source
             | blocked
```

规则：

```text
first announcement 缺少日期/ratio
→ 不编造
→ 记录 field_status，允许进入 partial 统计

后续官方文件补齐
→ add event_version / field_as_of / source_date
```

## 8. Evaluator

### 8.1 两个 cohort

```text
A. 150 source-backed CA
   140 SEC 8-K / 8-K/A
   10 SEC 12(k) suspension orders

B. 41 legacy REGULAR_CASH_DIVIDEND
   source metadata empty
   ex_date coverage gap
```

A 和 B 分开汇报，不能把 B 的 source 缺失算成 agent 的失败。

### 8.2 事件匹配

主 benchmark 使用：

```text
ticker
predicted action_type
announcement_date
subtype / event stage
```

对于同一天多个 event：

```text
保留 predicted event list
按 action_type + subtype + official source/identity 匹配
extra candidate 计 false positive
缺少事件计 false negative
```

### 8.3 字段评分

对每条 GT 只评估 GT 有值的 required_fields：

```text
event_found
type_correct
field_precision
field_recall
field_exact_match
field_coverage
abstention_accuracy
evidence_source_tier
quote_support
latency / LLM calls / cost
```

规范化后比较：

```text
dates → ISO
ratios → new/old
amounts → numeric + currency
boolean → bool
strings → trim/case/normalize punctuation
```

GT `missing_required_fields` 不作为 agent 必须猜出的字段；agent 如果返回 null 则不计入 hallucination，若返回错误值才扣分。

### 8.4 Evidence 评分

每条字段必须带：

```text
value
quote
source_url
source_date
sha256
```

评分：

```text
Tier 1 official? yes/no
quote actually contains value?
source date 是否在允许窗口?
是否来自正确 filing (post-hoc match against GT source, not used at inference)
```

## 9. 运行计划

### Phase 0：冻结测试协议

```text
master GT: data/ca-all-groundtruth-20261215.json
input builder: 只输出 ticker + announcement_date
leakage test: 禁止 action_type / required_fields / source_url 出现在 prompt
```

### Phase 1：canonical layer + evaluator

```text
新增 d2d/ca_action_spec.py
新增 tools/run_ca_benchmark.py
增强 task_profiles 的 11 类 profile
旧 event_contracts.FAMILIES 不动
```

### Phase 2：source discovery

```text
扩展 FORMS
增加 SEC 12(k) suspension source
Q4 find_action
```

### Phase 3：run

建议先跑两轮：

```text
run 1: rule-only
run 2: rule + LLM fallback
```

输出：

```text
runs/ca-all-20261215-rules/predictions.jsonl
runs/ca-all-20261215-rules/evaluation.json
runs/ca-all-20261215-rules/summary.md

runs/ca-all-20261215-agent/predictions.jsonl
runs/ca-all-20261215-agent/evaluation.json
runs/ca-all-20261215-agent/summary.md
```

### Phase 4：误差归因

优先分析：

```text
1. source discovery 漏文件
2. action classification 错类
3. 正确类但 extractor 漏字段
4. 字段找到但 evidence/quote 不强
5. 后续文件补充字段被误认为 first announcement
6. GT 本身 source metadata 缺失的 legacy cohort
```

## 10. 验收标准

```text
- 旧 dividend / split / merger / spin-off tests 不回归
- benchmark 输入不包含 GT 标签
- 150 条 source-backed 与 41 条 legacy dividend 分开 report
- 所有预测字段都有 source/evidence 或明确 null
- 不把 missing field 当成 blocked
- 输出 per-action-type + overall 结果
```

## 11. 最小可交付

第一版不追求把 11 类都做成完美 extractor，而是先做到：

```text
1. 11 类都能识别并路由到 canonical profile
2. 191 条 GT 全部进入同一 benchmark 输入格式
3. 140 条 8-K 可被读取
4. 10 条 suspension 可从 SEC official order 读取
5. 每个事件输出 fields + evidence + typed status
6. evaluator 给出按类型的结果和失败原因
```

在这个基础上再根据 per-type 结果补字段规则。
