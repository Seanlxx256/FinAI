# Corporate Actions Ground Truth 设计方案

日期：2026-12-15  
范围：11 类 corporate action  
输入：`ticker + announcement date`  
公告日口径：发行人首次通过官方渠道向公众披露该 action 的日期  
数量：常见类型约 30 条/类型；稀有类型 15–30 条/类型，可扩大 universe 或时间窗  
参考数据：dividend 的最终 workflow（待补充后对齐具体阶段命名与输出格式）

---

## 1. 设计目标

建立一套：

```text
自动发现
→ 官方证据读取
→ 事件识别
→ 字段抽取
→ quote/span 校验
→ 冻结 ground truth
→ 阶段评分 + 字段评分
```

的 corporate action benchmark。

原则：

1. **只看官方来源**：SEC、发行人官方 host、交易所/监管机构官方公告。
2. **通讯社只作 lead**：PRNewswire、BusinessWire、Nasdaq 转载不进入 ground truth。
3. **输入统一**：`ticker + announcement_date`，不把 effective/completion date 作为入口。
4. **公告日统一**：发行人首次通过官方渠道公开披露该 action 的日期。
5. **字段完整但分层**：
   - `required_fields`：核心字段，必须全对；
   - `extended_fields`：尽量全面，单独统计覆盖率。
6. **自动发现，不维护人工公司路径目录**：路径来自 SEC filing、issuer website、exchange notice。
7. **多事件保留**：同一公司同一天可能发生多个 action，按事件拆分。
8. **多阶段保留**：announcement / commencement / effective / completion 分开记录。

---

## 2. 统一 Ground Truth 记录结构

每条 reference 使用 JSON 记录。

```json
{
  "schema_version": "ca-groundtruth-1",
  "dataset_version": "ca-test-2026-12-15",
  "reference_id": "CA-...",
  "event_id": "hash",
  "event_group_id": "hash",
  "parent_event_id": null,

  "action_type": "REGULAR_CASH_DIVIDEND",
  "action_subtype": null,
  "status": "announced",
  "certainty": "definitive",
  "stage": "announcement",

  "issuer": {
    "ticker": "XYZ",
    "cik": "0000000000",
    "name": "Example Corp",
    "exchange": "NYSE",
    "security_class": "Common Stock",
    "country": "US"
  },

  "announcement_date": "2026-01-15",
  "first_public_disclosure": {
    "datetime": "2026-01-15T08:00:00-05:00",
    "basis": "issuer press release",
    "source_type": "ISSUER"
  },

  "dates": {
    "declaration_date": null,
    "record_date": null,
    "ex_date": null,
    "payment_date": null,
    "distribution_date": null,
    "effective_date": null,
    "commencement_date": null,
    "expiration_date": null,
    "last_trading_date": null,
    "suspension_start": null,
    "suspension_end": null,
    "completion_date": null,
    "termination_date": null
  },

  "required_fields": {},
  "extended_fields": {},

  "related_securities": [],
  "related_events": [],

  "evidence": [
    {
      "field": "required_fields.amount",
      "value": "1.25",
      "quote": "quarterly cash dividend of $1.25 per share",
      "span": [1234, 1271],
      "source_url": "https://...",
      "sha256": "...",
      "source_type": "ISSUER",
      "source_tier": 1,
      "publication_basis": "issuer dated press release"
    }
  ],

  "sources": [
    {
      "url": "https://...",
      "sha256": "...",
      "source_type": "ISSUER",
      "source_tier": 1,
      "form": null,
      "items": null,
      "accession": null,
      "publication_date": "2026-01-15"
    }
  ],

  "discovery": {
    "method": "SEC_FILING",
    "query": "...",
    "discovered_from": "https://..."
  },

  "provenance": {
    "created_by": "automated_pipeline",
    "created_at": "2026-...",
    "review_status": "machine_validated",
    "frozen": true
  }
}
```

### 2.1 必有的公共字段

| 字段 | 说明 |
|---|---|
| `reference_id` | reference 唯一 ID |
| `event_id` | 事件唯一 ID，按 ticker/type/announcement/source 生成 |
| `action_type` | 11 类之一 |
| `status` | announced / effective / completed / withdrawn / cancelled / terminated / pending / unknown |
| `certainty` | definitive / preliminary / conditional |
| `issuer` | ticker、CIK、名称、交易所、证券类别 |
| `announcement_date` | 输入日期 |
| `first_public_disclosure` | 首次官方公开披露的时间和渠道 |
| `dates` | 该类型相关日期 |
| `required_fields` | 核心条款 |
| `extended_fields` | 扩展条款 |
| `evidence` | 每个字段的 quote/span/source |
| `sources` | 所有官方来源 |
| `discovery` | 发现方法 |
| `provenance` | 机器/人工状态、冻结标记 |

### 2.2 日期字段命名

所有日期使用 ISO：

```text
YYYY-MM-DD
```

需要盘中时间的用：

```text
YYYY-MM-DDTHH:MM:SS±HH:MM
```

日期含义：

- `announcement_date`：首次官方披露日；
- `declaration_date` / `board_approval_date`：董事会/正式声明日（如有披露）；
- `record_date`：登记日；
- `ex_date`：除权/除息日；
- `payment_date` / `distribution_date`：付款/分配日；
- `effective_date` / `legal_effective_date`：法律生效日；
- `adjusted_trading_date`：拆股/合股后调整交易日；
- `commencement_date`：tender/rights 开始日；
- `expiration_date`：tender/rights 到期日；
- `last_trading_date`：最后交易日；
- `delisting_effective_date`：退市生效日；
- `suspension_start` / `suspension_end`：停牌开始/恢复；
- `completion_date` / `closing_date`：交易完成日；
- `termination_date`：终止日。

---

## 3. 11 类 CA 的测试重点

### 3.1 Regular Cash Dividend

**核心字段**

```text
amount_per_share
currency
share_class
record_date
ex_date
payment_date
frequency (quarterly/monthly/annual/other)
status
```

**扩展字段**

```text
board_approval_date
declaration_date
annualized_rate
increase_vs_prior
special_concurrent (false; true 时关联 special event)
security_type (common/preferred/ADR)
ADR_ratio
tax_withholding
```

**官方来源**

```text
8-K item 8.01
issuer press release
10-Q / 10-K / DEF 14A
XBRL dividend facts（辅助校验）
```

**必须区分的点**

```text
regular vs special
普通股 vs 优先股 vs ADS/ADR
每 share vs 每 ADS
同一公告中多证券、多股息
```

---

### 3.2 Special Cash Dividend

**核心字段**

```text
amount_per_share
currency
is_special = true
share_class
record_date
ex_date
payment_date
status
```

**扩展字段**

```text
concurrent_regular_dividend (关联 regular event)
one_time / recurring
rationale
financing_source
total_distribution_amount
tax_treatment
```

**官方来源**

```text
8-K item 8.01
issuer special dividend press release
10-Q / 10-K
```

**必须区分的点**

```text
same-day regular + special → 两个 event
special 不是普通季度股息
不能把 regular 金额与 special 金额合并成一个 event
```

---

### 3.3 Return of Capital

**核心字段**

```text
distribution_nature = ROC
amount_per_share
currency
share_class
record_date
distribution_date
status
```

**扩展字段**

```text
components [
  { type: ordinary_dividend, amount },
  { type: return_of_capital, amount },
  { type: capital_gain, amount }
]
tax_character
tax_year
character_basis
character_as_of
combined_with_dividend
```

**官方来源**

```text
8-K / 10-Q / 10-K
issuer distribution notice
issuer tax notice / 1099-DIV explanation
```

**重要边界**

Return of Capital 的税务性质可能在公告日之后才最终确定。参考事件应区分：

```text
announced_distribution_character
final_tax_character
character_known_at
```

如果公告日只披露“distribution”而未确认 ROC，不能凭空填 final ROC；可填 `announced_distribution_character` 并标记 `character_known_at`。

---

### 3.4 Stock or Bonus Dividend

**核心字段**

```text
distribution_ratio (e.g. 1 new per 10 held)
ratio_basis
new_shares_per_share
security_issued (same class/new class)
record_date
distribution_date
status
```

**扩展字段**

```text
fractional_treatment
cash_in_lieu
tax_treatment
par_value_change
legal_form (stock dividend / bonus issue)
```

**官方来源**

```text
8-K item 8.01
issuer press release
10-Q / 10-K
DEF 14A（如需股东批准）
```

**必须区分的点**

```text
stock dividend vs stock split
stock dividend 通常是按比例新增股份，面值/会计处理不同
不能仅按比例推断为 split；以发行人公告和 SEC 文件的法律描述为准
```

---

### 3.5 Stock Split / Reverse Stock Split

**核心字段**

```text
direction = split / reverse_split
ratio (old-to-new or new-to-old，必须明确方向)
share_class
effective_date
status
```

**扩展字段**

```text
record_date
distribution_date
adjusted_trading_date
fractional_treatment
cash_in_lieu
par_value_change
ticker_change
authorization_required
reverse_split_ratio
```

**官方来源**

```text
8-K item 8.01
issuer press release
10-Q / 10-K
DEF 14A（若需股东批准）
exchange notice
```

**必须区分的点**

```text
正向拆股 vs 反向合股
ratio 的方向必须写入 schema
拆股后价格/股数调整
split 与 stock dividend 的区别
```

---

### 3.6 Merger and Acquisition

**核心字段**

```text
acquirer
target
transaction_structure (merger/asset purchase/tender/other)
consideration_type (cash/stock/mixed)
cash_per_share (nullable)
exchange_ratio (nullable)
currency
status
announcement_date
```

**扩展字段**

```text
total_equity_value
enterprise_value
premium
cash_consideration
stock_consideration
exchange_ratio_range / collar
financing
conditions
regulatory_approvals
shareholder_vote
expected_close_date
completion_date
termination_date
break_fee
termination_fee
competing_bids
```

**官方来源**

```text
8-K item 1.01 / 2.01
DEFM14A / S-4
SC TO-T / SC 14D9
10-K / 10-Q
issuer press release
exchange notice
```

**必须区分的点**

```text
announcement date vs completion date
acquirer vs target
cash vs stock vs mixed
per-share consideration vs aggregate value
条件性/非约束性 proposal 不能当作 definitive event
terminated/cancelled 保持 status
同一并购的 tender offer 可能作为独立事件
```

---

### 3.7 Demerger / Spin-off

**核心字段**

```text
parent
subsidiary / spinco
distribution_ratio
record_date
distribution_date
status
```

**扩展字段**

```text
transaction_structure (spin-off/split-off/carve-out)
ratio_basis
when_issued
ex_distribution_date
effective_date
listing_exchange
ticker_of_spinco
tax_treatment
fractional_treatment
completion_date
```

**官方来源**

```text
8-K item 2.01
Form 10-12B / 10
information statement
issuer press release
S-1 / registration statement
exchange notice
```

**必须区分的点**

```text
母公司 vs 子公司
distribution ratio 的方向
record vs distribution vs effective
spin-off 与 split-off/carve-out
上市新公司的 ticker/exchange
```

---

### 3.8 Delisting

**核心字段**

```text
security
exchange
delisting_reason
voluntary (true/false)
last_trading_date
delisting_effective_date
status
```

**扩展字段**

```text
announcement_source
exchange_notice_id
merger_related
successor_security
successor_exchange
appeal
compliance_failure
ticker_change
```

**官方来源**

```text
8-K item 3.01
Form 25
NYSE / Nasdaq official notice
issuer press release
exchange rule filing
```

**必须区分的点**

```text
voluntary vs involuntary
merger-induced delisting
last trading date vs effective delisting date
delisting 与 trading suspension 不同
退市后是否转板/OTC
```

---

### 3.9 Trading Suspension

**核心字段**

```text
security
market / exchange
reason
suspension_start
suspension_status
```

**扩展字段**

```text
suspension_start_local
timezone
suspension_end
resumption_date
duration
halt_code
regulatory / news pending / merger related
voluntary
market_wide
```

**官方来源**

```text
exchange trading halt notice
issuer press release
8-K
SEC trading suspension order（如有）
```

**必须区分的点**

```text
停牌开始是盘中时间，必须带 timezone
announcement date 可能是日期级别，但 suspension_start 必须 datetime
临时停牌 vs 长期停牌
停牌 vs 退市
是否恢复交易
```

---

### 3.10 Share Buyback / Partial Buyback

**核心字段**

```text
event_stage (authorization/program/tender/execution/completion)
buyback_method (open market/tender/ASR/other)
authorization_amount (cash)
currency
shares_authorized (nullable)
price_range (nullable)
program_term
status
```

**扩展字段**

```text
board_approval_date
number_of_shares
percentage_of_shares
minimum/maximum price
tender_offer_expiration
tender_offer_conditions
actual_shares_repurchased
actual_cash_spent
remaining_authorization
ASR terms
financing
```

**官方来源**

```text
8-K item 7.01 / 8.01
10-Q / 10-K
DEF 14A
SC TO-I / SC TO-T
issuer press release
```

**必须区分的点**

```text
authorization vs program vs actual repurchase
open-market program vs tender offer
buyback amount vs actual execution
partial buyback
same-day multiple buyback stages
```

---

### 3.11 Rights Issue / Rights Offering

**核心字段**

```text
subscription_ratio
subscription_price
currency
record_date
subscription_period_start
subscription_period_end
rights_transferable
status
```

**扩展字段**

```text
entitlement
rights_trading_symbol
rights_trading_period
standby_underwriting
oversubscription_right
minimum_subscription
fractional_treatment
use_of_proceeds
shareholder_approval
offering_size
```

**官方来源**

```text
8-K
S-3 / 424B
prospectus / prospectus supplement
issuer press release
exchange notice
```

**必须区分的点**

```text
subscription ratio 方向
record date vs subscription period
rights 是否可转让
rights trading symbol 与普通股不同
rights issue 与私募/普通增发不同
```

---

## 4. 每类 CA 的官方来源映射

| CA | 首选 SEC filing | 其他官方来源 | 关键证据 |
|---|---|---|---|
| Regular Cash Dividend | 8-K 8.01, 10-Q/10-K | issuer release, exchange | 金额、日期、股类 |
| Special Cash Dividend | 8-K 8.01 | issuer release | special 属性、与 regular 分开 |
| Return of Capital | 8-K, 10-Q/10-K | issuer tax notice | ROC 性质、分项 |
| Stock/Bonus Dividend | 8-K 8.01 | issuer release, DEF 14A | 送股比例、法律性质 |
| Split/Reverse Split | 8-K 8.01 | issuer release, DEF 14A, exchange | 方向、比例、生效日 |
| M&A | 8-K 1.01/2.01, S-4/DEFM14A, SC TO | issuer release, exchange | 对价、双方、状态 |
| Spin-off | 8-K 2.01, 10-12B/10, info statement | issuer release, exchange | 母子、比例、日期 |
| Delisting | 8-K 3.01, Form 25 | exchange notice | 原因、最后交易日、生效日 |
| Trading Suspension | 8-K（如有） | exchange halt notice, SEC order | 开始时间、原因、恢复 |
| Buyback | 8-K 7.01/8.01, 10-Q/10-K, SC TO-I | issuer release | 授权/执行/完成阶段 |
| Rights Issue | 8-K, S-3/424B | issuer release, exchange | 认购比例、价格、期限 |

---

## 5. 多事件与多阶段规则

### 5.1 同日多事件

同一公司同一天可能同时有：

```text
regular dividend + special dividend
merger + tender offer
delisting + merger
buyback authorization + tender offer
```

处理：

```text
支持多 reference events
parent_event_id / event_group_id 关联
不得把不同 action 合并成一个 event
regular + special 必须分别匹配金额和证据
```

### 5.2 多阶段事件

一个 action 可能有多个阶段：

```text
announcement → definitive agreement → vote → regulatory → completion
```

处理：

```text
reference 以 announcement 为测试入口
全生命周期阶段仍写入 related_events / dates
status 表示最终状态
不得用 completion date 作为任务输入
```

### 5.3 重复公告与修订

```text
首次公告
news release 重发
8-K 补充
修订协议
termination/cancellation
```

处理：

```text
以首次官方公告建立主 event
后续修订作为 child event 或 related_event
同一 event 不能因多份文件重复计数
```

---

## 6. 发现工作流

### Step 1：Type Card

为每个 action 定义：

```text
action_type
SEC form/item
公告日定义
required_fields
extended_fields
官方来源
去重规则
多阶段规则
```

### Step 2：候选生成

```text
universe
→ 按 CIK 拉取 SEC submissions
→ form/item/全文关键词筛选
→ 读取 primary document / exhibits
→ 抽取候选 event
→ 去重
```

候选生成可以组合：

```text
SEC submissions API
SEC EDGAR full-text search
10-K/10-Q/DEF 14A 检索
XBRL facts（辅助，不替代公告）
issuer official IR / newsroom
exchange notice
```

### Step 3：官方证据读取

优先：

```text
SEC filing / exhibit
issuer official host
exchange / regulator official notice
```

通讯社只保留 `discovery_lead`。

### Step 4：事件和字段抽取

每个字段必须：

```text
quote + span + source_url + sha256
```

需要计算的值（例如 total value、ratio、premium）需保存：

```text
derivation
inputs
formula
```

不能只保存模型结果。

### Step 5：交叉验证

```text
CIK/ticker/name 一致
SEC filing 日期在窗口
issuer release 与 SEC 条款一致
exchange notice 与 issuer 公告一致
多来源冲突 → 记录 conflict，不静默选择
```

### Step 6：冻结

冻结后生成：

```text
reference_answers.json
source_manifest.json
schema_version
dataset_version
frozen_at
```

修改 reference 必须升版本，不覆盖旧版。

---

## 7. Sampling 方案

### 常见类型

```text
约 30 条 / 类型
```

适用：

```text
regular dividend
special dividend
return of capital
stock dividend
split/reverse split
M&A
buyback
rights issue
```

### 稀有类型

```text
15–30 条 / 类型
```

适用：

```text
spin-off
delisting
trading suspension
```

若不足，可以：

```text
扩大 universe
延长历史窗口
扩大到 US-listed / non-US issuer
```

不能为凑数量降低官方来源标准。

### 抽样平衡

每个类型尽量覆盖：

```text
标准事件
修订/变更
取消/撤回
多阶段事件
同日多事件
现金/股票/混合对价
不同交易所/证券类别
```

并保留困难负例：

```text
只有媒体传闻
只有非官方转载
pending/conditional proposal
旧 action 被搜索命中但不在窗口
```

---

## 8. 评分设计

### 阶段分

```text
located_source
read_source
action_type_correct
found_event
```

### 字段分

```text
required_fields_pass
extended_fields_coverage
wrong_field
missing_field
```

### 语义分

```text
wrong_event
duplicate_event
wrong_type
date_role_error
currency_error
ratio_direction_error
status_error
false_positive
```

### 匹配规则

```text
ticker 匹配
action_type 匹配
announcement_date 匹配
事件条款匹配
同一天多事件按 terms 配对
```

字段比较：

```text
amount：Decimal 精确匹配
ratio：归一化方向后比较
currency：ISO 代码
date：ISO 日期；suspension 用 datetime + timezone
name：官方名称规范化后比较
status：枚举匹配
```

---

## 9. 示例：同日 regular + special

```json
[
  {
    "reference_id": "XYZ-REG-2026-01-15",
    "action_type": "REGULAR_CASH_DIVIDEND",
    "announcement_date": "2026-01-15",
    "required_fields": {
      "amount_per_share": "1.00",
      "currency": "USD",
      "record_date": "2026-02-01",
      "payment_date": "2026-02-15"
    },
    "related_events": ["XYZ-SPEC-2026-01-15"]
  },
  {
    "reference_id": "XYZ-SPEC-2026-01-15",
    "action_type": "SPECIAL_CASH_DIVIDEND",
    "announcement_date": "2026-01-15",
    "required_fields": {
      "amount_per_share": "2.50",
      "currency": "USD",
      "is_special": true
    },
    "related_events": ["XYZ-REG-2026-01-15"]
  }
]
```

---

## 10. 示例：M&A event

```json
{
  "action_type": "MERGER_ACQUISITION",
  "announcement_date": "2026-03-01",
  "required_fields": {
    "acquirer": "Acquirer Inc",
    "target": "Target Inc",
    "consideration_type": "mixed",
    "cash_per_share": "12.50",
    "exchange_ratio": "0.2500",
    "currency": "USD"
  },
  "extended_fields": {
    "premium": "32.5%",
    "expected_close_date": "2026-09-30",
    "status": "pending",
    "completion_date": null,
    "termination_date": null
  },
  "sources": [
    {
      "url": "https://www.sec.gov/Archives/...",
      "source_type": "SEC",
      "source_tier": 1,
      "form": "8-K",
      "items": "1.01,2.01"
    }
  ]
}
```

---

## 11. 实施阶段建议

### Phase 1：schema 和 2-3 类试点

先选：

```text
stock split
tender offer / buyback
spin-off
```

验证：

```text
候选能否自动发现
公告日是否一致
核心字段是否可稳定抽取
ground truth 是否能冻结
评分是否通用
```

### Phase 2：扩展到 11 类

建立：

```text
type card
SEC form/item 映射
字段 schema
候选集
reference
```

### Phase 3：冻结测试集

```text
每类 15–30 条
冻结 version
复跑阶段统计
保留 confidence 与 source evidence
```

---

## 12. 待确认项

后续需要补充：

1. dividend 最终 workflow 的具体阶段命名与输出 schema；
2. universe 最终范围；
3. 每类是否需要固定的 15/20/30 条；
4. 是否把 pending/withdrawn 作为独立测试事件；
5. 是否对 trading suspension 使用交易所时间戳和时区；
6. 是否需要非美国 issuer / ADR；
7. 字段值的容差规则（金额、比例、日期）。
