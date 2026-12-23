# CA 股价调整字段说明

日期：2026-12-16  
目标：不仅识别事件，还能确定“股价在什么日期、按什么公式调整”。

## 1. 两层字段

```text
price_impact_minimal
  当前 minimal required：
  基本数值 + 事件日期，用于事件识别和粗略价格影响

price_adjustment_required
  真正计算股价调整所需的字段：
  市场调价日、公式中的比例/金额、标的证券身份
```

当前 GT 主要覆盖第一层。`price_adjustment_required` 中有些字段在公告日尚不可得，必须通过后续公告、交易所规则或市场数据补齐。

## 2. 外部市场数据

以下字段通常不在发行人 CA 公告中，需要市场数据源：

```text
P_cum           调价前一日/除权前收盘价
P_acquirer      收购方在交割日的股价
P_child         被分拆公司在分配日的股价
P_cum_rights    除权前股价
FX              非 USD 金额的汇率
交易所日历       计算 derived ex-date
```

这些不应伪装成发行人披露字段；它们是价格调整公式的外部输入。

## 3. CA 字段与公式

| CA | 当前 minimal required | 股价调整所需新增/补充字段 | 价格调整日期 | 公式/说明 | 当前 GT 覆盖与缺失 |
|---|---|---|---|---|---|
| `REGULAR_CASH_DIVIDEND` | `amount_per_share`, `record_date`, `payment_date` | `ex_date`（explicit 或 derived）、`ex_date_derivation_basis`、`currency` | ex-date | `P_ex = P_cum - D` | amount/record/payment 41/41；ex_date 仅 1/41 |
| `SPECIAL_CASH_DIVIDEND` | `amount_per_share`, `record_date`, `payment_date` | `ex_date` 或 derived、`ex_date_derivation_basis`、`final_amount_per_share` | ex-date | 同现金分红 | amount/record/payment 20/20；ex_date 7/20 |
| `RETURN_OF_CAPITAL` | 当前无 | **真实现金 ROC**：`amount_per_share`, `ex_date`/`distribution_date`, `currency`；tax-character notice 不进入调价公式 | ex-date/分配日 | 实际现金分配按现金分配公式 | 当前 10/10 是 tax-character notice；amount/record/distribution_date 均 0/10 |
| `STOCK_OR_BONUS_DIVIDEND` | `ratio`, `record_date`, `distribution_date` | `ratio_basis`, `ex_date` 或 `distribution_date`, `security_issued`、share class | ex-date/分配日 | `P_ex = P_cum / (1 + r)`；r = new shares per old | ratio/ratio_basis/security_issued 20/20；record 19/20；distribution 18/20 |
| `STOCK_SPLIT_REVERSE` | `split_ratio`, `effective_date` | `market_effective_date`、`legal_effective_date`（若不同）、share class | market effective date | `P_ex = P_cum / (new/old)` | split_ratio 20/20；effective 19/20；market_effective 1/20 |
| `MERGER_AND_ACQUISITION` | `cash_per_share`, `exchange_ratio` | `completion_date`, `consideration_type`、`acquirer`/target identity、cash/stock 比例；复杂交易还需 earnout/CVR | completion date | `V_target = cash_per_share + exchange_ratio × P_acquirer`（按交易结构） | consideration_type/acquirer/target 20/20；cash 11/20；exchange 13/20；completion_date 0/20 |
| `DEMERGER_OR_SPIN_OFF` | `distribution_ratio`, `distribution_date` | `distribution_ratio_basis`, `subsidiary`/child ticker、child price、ex-distribution date | distribution/ex-distribution date | `P_parent_ex = P_parent_cum - P_child × distribution_ratio` | parent/subsidiary 10/10；distribution_ratio 1/10；distribution_date 1/10；record_date 0/10 |
| `DELISTING` | `last_trading_date`, `effective_date` | 无统一每股调价字段；如适用，额外记录最后交易价格/退市对价 | last trading/effective | 无统一每股价调整公式 | last_trading 5/10；effective 6/10 |
| `TRADING_SUSPENSION` | `suspension_start`, `suspension_end` | 无额外数值字段；可记录停牌代码/恢复时间 | suspension interval | 无每股价调整公式 | start/end 10/10 |
| `BUYBACK_OR_TENDER` | `event_stage`, `authorization_amount` | actual execution: `actual_shares_repurchased`, `actual_cash_spent`, execution/completion date；tender: offer price/price range、expiration、shares sought | execution/completion date | 一般没有统一 ex-date 调价公式；回购改变股数/现金 | authorization 20/20；actual fields 0/20；price_range 1/20；expiration 3/20 |
| `RIGHTS_ISSUE` | `subscription_ratio`, `subscription_price`, `record_date` | `ex_rights_date` 或 derived date、ratio direction/basis、currency | ex-rights date | `P_ex = (P_cum + subscription_price × n) / (1 + n)` | ratio 10/10；subscription_price 7/10；record 7/10；ex-rights 当前 GT 无专门字段 |

## 4. 日期角色的关键区别

### Dividend

```text
record_date   登记日
payment_date  现金支付日
ex_date       市场价格调整日
```

`record_date` 不能当 `ex_date`，`payment_date` 也不能当 `ex_date`。

可记录：

```text
ex_date_explicit
ex_date_derived
ex_date_derivation_basis
```

### Split

```text
legal_effective_date    法律生效日
market_effective_date   股票开始按拆股后价格交易的日期
```

如果两者不同，股价调整应使用 `market_effective_date`；不能用 `record_date` 代替。

### Merger

```text
announcement_date   输入日
completion_date     交易完成/交割日
```

当前 20 条 M&A GT 都是 announcement-stage，`completion_date` 0/20。因此：

```text
announcement-stage:
  可计算公告时隐含价值
  但不能声称某个确定日期已经完成价格调整

completed-stage:
  必须有 completion_date
```

### Spin-off

```text
record_date          分配资格登记日
distribution_date    分配日/价格调整日
ex_distribution_date 可能由交易所规则确定
```

当前 GT 中 spin-off 的 `record_date` 0/10，且 `distribution_ratio` 和 `distribution_date` 只有 1/10；大多数只是首次宣布意向。要计算实际调整，通常还需要后续公告、Form 10-12B 和 child 市场价格。

### Rights

```text
record_date      权利登记日
ex_rights_date   理论除权/市场调整日
```

当前 GT 没有 `ex_rights_date` 字段；`record_date` 7/10，不能假定二者相同。

## 5. 可能是不可得或易缺失的字段

### 公告当时不可得

```text
M&A completion_date
spin-off 最终 distribution_ratio / distribution_date
buyback actual_shares_repurchased / actual_cash_spent
rights ex_rights_date
split 的 market_effective_date（当只给 legal date 时）
```

### 通常由外部确定

```text
dividend ex_date（常由交易所规则确定）
ex_date_derived
child / acquirer / cum-rights 市场价格
汇率
```

### 当前 GT 覆盖不足

```text
regular dividend ex_date: 1/41
special dividend ex_date: 7/20
split market_effective_date: 1/20
M&A completion_date: 0/20
spin-off distribution_ratio: 1/10
spin-off distribution_date: 1/10
buyback actual_shares_repurchased: 0/20
buyback actual_cash_spent: 0/20
rights ex_rights_date: 暂无独立字段
```

这些缺失分三种：

```text
not_disclosed_at_first_announcement
  已确认首次公告没有披露

derived
  可由 record date、交易所日历、汇率等推导

gt_coverage_gap
  当前 GT 没有采集/验证，不等于发行人没有披露
```

## 6. 推荐的新增字段

```text
price_adjustment_date
price_adjustment_date_basis
ex_date_explicit
ex_date_derived
ex_date_derivation_basis
market_effective_date
legal_effective_date
ex_distribution_date
ex_rights_date
completion_date
actual_shares_repurchased
actual_cash_spent
execution_date
price_adjustment_formula_inputs
price_adjustment_price_source
```

这些字段不需要全部同时成为 required；应按 CA 类型和 event stage 取最小集合。

## 7. 结论

```text
当前 minimal required:
  用于识别事件及其基础数值/日期

真正价格调整:
  还必须拿到市场调价日 + 公式所需的对照字段
```

最重要的新增缺口是：

```text
现金分配：ex_date
拆股：market_effective_date
并购：completion_date + consideration
分拆：distribution_ratio/date + child price
配股：ex_rights_date + subscription terms
回购：actual execution data，而不是仅 authorization_amount
```

这些字段中很多在首次公告时不存在；不能作为 announcement-stage GT 的失败字段，应标记为未披露、可推导或后续补充。
