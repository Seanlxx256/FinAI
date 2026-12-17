# CA 缺失字段分类说明

日期：2026-12-16  
范围：US-only，v2.1；68 条 open chain；127 个缺失字段实例。  
当前检索来源：SEC（后续公告/文件）。尚未正式接入 issuer IR 与交易所公告。

## 1. 分类定义

```text
A. 该类事件可能不公示 / 可能不适用
B. 首次公告不一定有，后续公告通常可能补到
C. 属于交易所/市场/外部数据，不一定是发行人 CA 公告字段
D. 字段定义或 stage 条件需要澄清
```

## 2. 当前缺失字段总表

| 类型 | 缺失字段 | 数量 |
|---|---|---:|
| 回购 | `buyback_price` | 16 |
| 回购 | `buyback_ratio` | 17 |
| 分拆 | `child_ccy` | 10 |
| 分拆 | `child_issuance` | 10 |
| 分拆 | `child_ticker` | 8 |
| 分拆 | `stock_rate` | 8 |
| 分拆 | `ex_date` | 8 |
| 合并/收购 | `cash_term` | 2 |
| 合并/收购 | `stock_term` | 1 |
| RETURN_OF_CAPITAL | `amount_per_share` | 9 |
| RETURN_OF_CAPITAL | `ex_date` | 10 |
| 配股 | `ex_date` | 10 |
| 配股 | `subscription_price` | 2 |
| 特殊股息 | `ex_date` | 13 |
| 送股 | `ex_date` | 2 |
| 拆股 | `ex_date` | 1 |

合计：127。

## 3. 分类

### A. 可能不公示 / 可能不适用

#### A1. Buyback authorization 的 `buyback_price` / `buyback_ratio`

当前共有 19 条回购链 open，其中：

```text
14 条：price + ratio 都缺
 3 条：只有 price，缺 ratio
 2 条：只有 ratio，缺 price
```

其中多数是 authorization/open-market program：

```text
授权金额
最多回购股数
```

这类事件通常没有固定的：

```text
buyback_price
buyback_ratio
```

所以应收敛为：

```text
authorization/open-market:
  buyback_price = NOT_APPLICABLE
  buyback_ratio = NOT_APPLICABLE
  no fixed per-share price adjustment
```

而不是继续当作必须补齐的字段。

#### A2. RETURN_OF_CAPITAL 的 `amount_per_share` / `ex_date`

当前 10 条 ROC 是 SEC 税务定性文件（tax-character notice），不是新的现金分配公告。

因此：

```text
amount_per_share
ex_date
```

可能在原始 tax-character notice 里没有，也不代表一笔新的分配。

建议：

```text
若只有 tax-character notice:
  这两个字段可能 NOT_APPLICABLE
  或者将其作为非价格调整子类
```

需要保留真实 ROC cash distribution 的公告来评价格调整。

#### A3. `ex_date` 特殊股息/配股/分拆/送股/拆股

`ex_date` 经常由交易所或市场规则确定，不一定出现在发行人 8-K 中。

因此：

```text
issuer 公告没有 ex_date
不等于 ex_date 不存在
```

它仍然需要在除息日前由交易所/发行人/市场日历确定，否则无法按日调价。

### B. 首次公告不一定有，后续公告通常可能补到

#### B1. Buyback price / ratio：tender、ASR、已完成回购

对于：

```text
tender offer
ASR
completed repurchase
```

通常可以在：

```text
tender offer materials
results announcement
ASR settlement
earnings release
10-Q / 10-K
```

中找到：

```text
buyback_price
buyback_ratio
```

最终接受股数和平均价格通常晚于首次公告。

#### B2. Spin-off 字段

```text
child_ticker
child_ccy
child_issuance
stock_rate
ex_date
```

首次公告通常只是宣布分拆意向，后续可能披露在：

```text
后续 8-K
Form 10 / Form 10-12B
S-4 / proxy
issuer IR / press release
child 的注册文件或上市文件
```

其中 `child_ticker` / `child_ccy` 也可能由 child 独立上市时确定；`child_issuance` 还可能要从 child 的发行文件/股本数据确认。

#### B3. M&A 的 `cash_term` / `stock_term`

首次公告可能只有交易结构，最终条款通常见：

```text
S-4
DEFM14A
merger agreement
subsequent 8-K
completion 8-K
```

但某些交易采用公式，不一定有固定数值：

```text
cash = Exchange Ratio × VWAP
```

这类字段应保存为公式，或标记为 `PENDING`，不能强行填成单一数字。

#### B4. Rights 的 `subscription_price` / `ex_date`

通常见于：

```text
rights offering launch 8-K
rights prospectus
S-3 / 424B
exchange notice
```

`subscription_price` 一般应在 rights offering 开始前确定；`ex_date` 可能是交易所决定。

#### B5. 普通/特殊股息、拆股/送股的 `ex_date`

- 普通股息：40 条已经用 US T+1 从 record date 推导；
- 特殊股息：可能只能由交易所/公告确定；
- 拆股/送股：通常应有 market effective date 或发行公告。

### C. 交易所 / 外部市场数据

这些字段不一定是发行人 CA 公告的内容：

```text
ex_date
P_cum
child market price
acquirer market price
FX
```

当前项目还没有正式接入：

```text
issuer IR
exchange official notices
market calendar / market data
```

因此当前的缺失清单不是“所有官方渠道都没有”。

### D. 需要澄清的字段定义

#### D1. `child_issuance`

目前内部假设是：

```text
child issuance quantity / child shares issued
```

如果 engine 实际指的是：

```text
child security issuance
child ISIN
child share class
child issuance ratio
```

字段定义和来源会不同，需要 engine 侧确认。

#### D2. `buyback_ratio`

可能分别指：

```text
授权上限比例
实际回购股数 / 流通股数
已回购股数 / 总股本
```

当前需要按 event stage 统一：

```text
authorization: 不适用
tender/ASR/completed: 实际比例
```

## 4. 后续是否能补到

| 字段 | 后续可能补到？ | 来源 |
|---|---|---|
| buyback_price / ratio（tender/ASR/completed） | 可能 | tender results、ASR settlement、10-Q/10-K、earnings release |
| buyback_price / ratio（authorization/open-market） | 通常没有固定值 | 不应作为 fixed required |
| spin child_ticker / child_ccy / stock_rate / ex_date | 可能 | Form 10、后续 8-K、招股书、issuer IR |
| spin child_issuance | 取决于定义 | child 发行/股本文件 |
| M&A cash_term / stock_term | 可能 | S-4、proxy、merger agreement、后续 8-K |
| rights subscription_price / ex_date | 可能 | rights prospectus、S-3/424B、exchange notice |
| ROC amount_per_share / ex_date | 原始 distribution 公告可能有；tax-character notice 不一定 | 分配公告/税务公告 |
| special / split / bonus ex_date | 可能由交易所或后续公告提供 | exchange notice / issuer IR |
| ordinary dividend ex_date | 40 条已由 T+1 推导；其余可能未披露/未找到 | record date + market calendar |

## 5. 结论

```text
不能把所有缺失都视为 agent 检索失败。

可能不公示/不适用：
  authorization buyback price/ratio
  tax-character ROC amount/ex_date
  普通/特殊/配股/分拆等由交易所确定的 ex_date

首次公告不一定有、后续有机会补：
  tender/ASR buyback price/ratio
  spin child 字段
  M&A terms
  rights subscription_price

需要外部源：
  ex_date
  child/acquirer market price
  FX

需要改字段定义：
  buyback_ratio
  child_issuance
```

当前 68 条 open chain 保留为 queue；每条字段的 ticker 级清单见
[ca-chain-missing-fields-20261216.md](docs/ca-chain-missing-fields-20261216.md)。
