# Corporate Action Type Card Matrix

日期：2026-12-15  
状态：Type Card v1，尚未冻结测试集  
输入：`ticker + announcement_date`  
公告日：发行人首次通过官方渠道向公众披露该 action 的日期  
参考：`docs/corporate-actions-groundtruth-design-20261215.md`  
机器可读版本：`data/ca-type-cards-20261215.json`

---

## 1. 设计结论

先完成：

1. Type Card 矩阵：11 类 CA 的 SEC form/item、官方来源、required/extended 字段；
2. 三类试点：`STOCK_SPLIT_REVERSE`、`BUYBACK_OR_TENDER`、`DEMERGER_OR_SPIN_OFF`；
3. 等 dividend 最终 workflow 到达后，对齐字段命名、状态枚举、输出文件和评分阶段；
4. 再生成 11 类候选集和 ground truth。

来源顺序：

```text
SEC / issuer / exchange
  → Q4 official IR
  → web search fallback
  → 官方原文读取
```

Q4 是官方 IR 平台，web search 只作发现 fallback。

---

## 2. Type Card 总矩阵

| CA | canonical action_type | 现有 family 映射 | SEC form / item | 官方来源优先级 | required 核心字段 | extended 扩展字段 | Pilot |
|---|---|---|---|---|---|---|---|
| 普通现金派息 | `REGULAR_CASH_DIVIDEND` | `CASH_DIVIDEND` | 8-K 8.01；10-Q/10-K；DEF 14A | SEC → issuer release/IR → exchange → Q4 | amount、currency、share class、record、ex、payment、frequency、status | declaration、annualized、increase、ADR ratio、tax | 否 |
| 特别现金派息 | `SPECIAL_CASH_DIVIDEND` | `CASH_DIVIDEND` | 8-K 8.01；10-Q/10-K | SEC → issuer release/IR → exchange → Q4 | amount、currency、is_special、share class、record、ex、payment、status | concurrent regular、rationale、financing、total amount | 否 |
| 资本返还 | `RETURN_OF_CAPITAL` | `CASH_DIVIDEND` | 8-K 8.01；10-Q/10-K | issuer distribution/tax notice → SEC → Q4 | distribution nature、amount、currency、share class、record、distribution、status | components、announced/final tax character、tax year | 否 |
| 股票股息/送股 | `STOCK_OR_BONUS_DIVIDEND` | `STOCK_DIVIDEND` | 8-K 8.01；10-Q/10-K；DEF 14A | SEC → issuer release/IR → Q4 | ratio、ratio basis、security issued、record、distribution、status | fractional、cash-in-lieu、tax、par value、legal form | 否 |
| 拆股/合股 | `STOCK_SPLIT_REVERSE` | `STOCK_SPLIT` / `REVERSE_STOCK_SPLIT` | 8-K 8.01；10-Q/10-K；DEF 14A | SEC → issuer release/IR → exchange → Q4 | direction、ratio、ratio direction、share class、effective date、status | record、distribution、legal/market effective、adjusted trading、fractional | **是** |
| 合并与收购 | `MERGER_AND_ACQUISITION` | `CASH_MERGER` | 8-K 1.01/2.01；DEFM14A；S-4；SC TO | SEC → issuer release/IR → exchange → Q4 | acquirer、target、structure、consideration type、status；按 cash/stock/mixed 补条件字段 | equity/enterprise value、premium、financing、conditions、approvals、close/termination | 否 |
| 分拆 | `DEMERGER_OR_SPIN_OFF` | `SPIN_OFF` | 8-K 2.01/8.01；10-12B/10；information statement；S-1 | SEC → issuer release/IR → exchange → Q4 | parent、subsidiary、ratio、ratio basis、record、distribution、status | when-issued、ex-distribution、effective、listing exchange、child ticker、tax | **是** |
| 退市 | `DELISTING` | 新增 `DELISTING` | 8-K 3.01；Form 25；exchange rule filing | exchange notice → SEC 3.01 → issuer release | security、exchange、reason、voluntary、last trading、effective、status | notice ID、merger-related、successor security/exchange、appeal | 否 |
| 停牌 | `TRADING_SUSPENSION` | 新增 `TRADING_SUSPENSION` | 8-K（如有）；exchange halt notice；SEC order | exchange halt notice → issuer release → SEC | security、market、reason、suspension start、status | timezone、end、resumption、duration、halt code、market-wide | 否 |
| 股份回购/部分回购 | `BUYBACK_OR_TENDER` | 新增 `BUYBACK` | 8-K 7.01/8.01；10-Q/10-K；SC TO-I/SC TO-T | SEC → issuer release/IR → exchange → Q4 | event stage、method、authorization amount、currency、status；tender/program/completed 条件字段 | shares authorized、price range、term、actual repurchases、remaining authorization、ASR | **是** |
| 配股/供股 | `RIGHTS_ISSUE` | 新增 `RIGHTS_ISSUE` | 8-K；S-3；424B；prospectus | SEC → issuer release/IR → exchange → Q4 | subscription ratio、price、currency、record、subscription period、transferable、status | rights symbol/trading period、standby underwriting、oversubscription、offering size | 否 |

---

## 3. 字段命名约定

### 3.1 统一类型

```text
amount_per_share      decimal string
currency              ISO 4217
split_ratio           {new, old}
distribution_ratio    {child, parent} 或 {new, old}，必须带 basis
dates                 ISO YYYY-MM-DD
datetime              ISO 8601 with offset
status                announced/effective/completed/withdrawn/cancelled/terminated/pending/unknown
event_stage           authorization/program/tender/execution/completion
```

### 3.2 每条 reference 都有的公共字段

```text
reference_id, event_id, event_group_id, parent_event_id
action_type, action_subtype, status, certainty, stage
issuer {ticker, cik, name, exchange, security_class}
announcement_date
first_public_disclosure {datetime, basis, source_type}
dates
required_fields
extended_fields
evidence[] {field, value, quote, span, source_url, sha256, source_type, source_tier}
sources[]
discovery {method, discovered_from, query}
provenance {created_by, created_at, review_status, frozen, dataset_version}
```

### 3.3 evidence 规则

每个字段必须能回到原文：

```text
value
quote
span
source_url
sha256
source_type
```

计算得到的值还要有：

```text
derivation
inputs
formula
```

通讯社/聚合站只能出现在 `discovery` 或 `rejected_leads`，不能出现在正式 evidence。

---

## 4. 三类试点 Type Card

### 4.1 Pilot 1：STOCK_SPLIT_REVERSE

#### 事件定义

发行人正式宣布同时调整同一证券的股份数量与价格，但股东权益不变：

```text
forward split
reverse split
```

只把“普通股拆分”本身作为一个事件；同类公告中提到的旧拆股、历史拆股不能替代当前事件。

#### 输入与公告日

```text
ticker + announcement_date
announcement_date = 首次官方披露拆分决议或计划的日期
```

如果公告日只有新闻稿，后来才有 8-K，则公告日为新闻稿日，8-K 作为补充来源。

#### required 核心字段

```text
direction             forward | reverse
split_ratio           {new, old}
split_ratio_direction explicit; e.g. 10-for-1
share_class           common / preferred / class A ...
effective_date        法律或正式生效日
status                announced / effective / completed / withdrawn
```

#### conditional required

```text
如果公告给出 record date → record_date
如果公告给出市场生效日 → market_effective_date
如果公告给出 legal effective date → legal_effective_date
如果公告给出后交易日 → adjusted_trading_date
```

#### extended 字段

```text
record_date
distribution_date
legal_effective_date
market_effective_date
adjusted_trading_date
fractional_treatment
cash_in_lieu
par_value_change
ticker_change
authorization_required
```

#### 官方来源

```text
8-K item 8.01
10-Q / 10-K equity note
DEF 14A（若需股东批准）
issuer press release / IR
exchange notice
Q4 issuer IR platform
```

#### 抽取规则

```text
ratio 必须从拆分句提取
不能从旧的 split history 页面取
forward/reverse 必须由文本判断
10-for-1 与 1-for-10 不能互换
record/effective/legal/market 日期要分别绑定到对应词
```

#### 测试重点

```text
forward vs reverse
ratio direction
split vs stock dividend
record date vs effective date vs trading date
旧拆股页面干扰
```

#### 样本

```text
30 条
```

#### 官方来源偏好

```text
SEC 8-K / 10-Q
issuer release
exchange notice
Q4
```

---

### 4.2 Pilot 2：BUYBACK_OR_TENDER

#### 事件定义

按阶段拆分：

```text
authorization
program
tender offer
execution
completion
```

同一公告里可能同时出现“授权”和“启动”，必须按 `event_stage` 拆分，不能合并成一条“回购 50 亿”。

#### 输入与公告日

```text
ticker + announcement_date
announcement_date = 首次官方披露该阶段或计划的日期
```

#### required 核心字段

```text
event_stage          authorization / program / tender / execution / completion
buyback_method       open_market / tender / asr / other
authorization_amount cash 授权额
currency             ISO 4217
status               announced / pending / completed / expired / withdrawn
```

#### conditional required

```text
program:
  program_term
tender:
  price_range
  expiration_date
completed:
  actual_shares_repurchased
  actual_cash_spent
```

#### extended 字段

```text
shares_authorized
percentage_of_shares
number_of_shares
minimum/maximum price
tender conditions
actual shares/cash
remaining authorization
ASR terms
financing
board approval date
```

#### 官方来源

```text
8-K item 7.01 / 8.01
10-Q / 10-K
SC TO-I / SC TO-T
DEF 14A
issuer press release / IR
Q4
```

#### 抽取规则

```text
authorization ≠ execution
authorized amount ≠ actual spent
open-market program ≠ tender offer
tender price range ≠ fixed price
expiration date ≠ announcement date
ASR 单独标记
```

#### 测试重点

```text
authorization / program / execution / completion 阶段
partial buyback
tender 条件
同日多阶段
```

#### 样本

```text
30 条，混合 authorization / tender / execution
```

---

### 4.3 Pilot 3：DEMERGER_OR_SPIN_OFF

#### 事件定义

母公司向股东分配子公司/新公司的股份：

```text
spin-off
demerger
separation
split-off（需与 spin-off 区分）
carve-out（如仅 IPO 子部分，另行标记）
```

#### 输入与公告日

```text
ticker + announcement_date
announcement_date = 首次官方披露分拆/分配计划的日期
```

#### required 核心字段

```text
parent                     母公司
subsidiary                 子公司/新公司
distribution_ratio         child per parent；必须带 basis
record_date
distribution_date
status
```

#### extended 字段

```text
transaction_structure     spin-off/split-off/carve-out
when_issued
ex_distribution_date
effective_date
listing_exchange
child_ticker
tax_treatment
fractional_treatment
completion_date
```

#### 官方来源

```text
8-K item 2.01 / 8.01
Form 10-12B / 10
information statement
S-1
issuer press release / IR
exchange notice
Q4
```

#### 抽取规则

```text
parent 与 subsidiary 必须分别绑定
ratio 方向必须显式
record / distribution / effective 分开
child ticker 只能来自明确交易所标注，不能推断
spin-off 与 split-off/carve-out 分开
```

#### 测试重点

```text
ratio 方向
母子公司身份
record vs distribution vs effective
spin-off vs split-off
```

#### 样本

```text
15–30 条（稀有类型）
```

---

## 5. 候选发现计划

### 5.1 统一入口

```text
ticker
→ CIK
→ SEC submissions
→ forms/items 初筛
→ primary document / exhibit
→ issuer official release / exchange notice
→ Q4 official IR
→ web search fallback
```

### 5.2 三类试点检索词与 SEC 入口

#### Split

```text
forms: 8-K, 10-Q, 10-K, DEF 14A
items: 8.01
keywords: stock split, reverse stock split, share split,
          ratio, par value, authorized shares
```

#### Buyback / Tender

```text
forms: 8-K, 10-Q, 10-K, SC TO-I, SC TO-T
items: 7.01, 8.01
keywords: repurchase program, share repurchase, buyback,
          tender offer, authorization, share count
```

#### Spin-off

```text
forms: 8-K, 10-12B, 10, S-1
items: 2.01, 8.01
keywords: spin-off, separation, demerger, distribution,
          record date, distribution ratio
```

### 5.3 去重

```text
同一 accession = 同一文档
同一 action + ticker + announcement_date = 同一主事件
同一天多个分项/阶段 = 多个 event_id，共用 event_group_id
press release + 8-K + exhibit = 同一 event_group
```

---

## 6. 现有代码对齐点

当前本地 CA contract 已有：

```text
CASH_DIVIDEND
STOCK_SPLIT
REVERSE_STOCK_SPLIT
SPIN_OFF
CASH_MERGER
```

本 Type Card 新增/细化为：

```text
REGULAR_CASH_DIVIDEND
SPECIAL_CASH_DIVIDEND
RETURN_OF_CAPITAL
STOCK_OR_BONUS_DIVIDEND
STOCK_SPLIT_REVERSE
MERGER_AND_ACQUISITION
DEMERGER_OR_SPIN_OFF
DELISTING
TRADING_SUSPENSION
BUYBACK_OR_TENDER
RIGHTS_ISSUE
```

建议对齐方式：

```text
action_type      = benchmark / 研究层 Canonical 类型
legacy_family    = 当前 code 的 FAMILIES
subtype          = regular/special/ROC/forward/reverse/tender...
```

不要一次性改坏现有 `event_contracts.REQUIRED`；先增加 mapping 和测试，再逐类替换。

当前 Q4 与 web search 的角色：

```text
Q4 = issuer official IR platform，优先于 web search
web search = 官方路径失败后的 discovery fallback
```

当前 Q4 adapter 还是 dividend-specific，后续需扩展：

```text
Q4 press release feed
→ CA classifier
→ action family extractor
→ 多事件拆分
```

---

## 7. 待 dividend 最终 workflow 对齐

等收到 dividend workflow 后，需要确认：

```text
1. action_type 命名是否沿用当前 FAMILIES
2. required_fields 与现有 event_contracts.REQUIRED 的合并方式
3. 输出文件结构
4. 状态枚举
5. 评分阶段名称
6. event_id / reference_id 生成方式
7. source evidence 字段
8. stage 评分与 field 评分口径
```

在上述对齐完成前，本文件只冻结 Type Card 和 pilot 选择，不冻结最终 ground truth schema。

---

## 8. 下一步

1. 生成三类 pilot 候选 manifest（split / buyback / spin-off）；
2. 每类先找 30/30/15-30 条官方候选；
3. 对候选做官方原文读取和字段抽取；
4. 冻结 pilot 的 ground truth；
5. 等 dividend workflow 到位后，统一 schema 和评分；
6. 扩展其余 8 类 CA。
