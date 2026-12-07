# 公司行动事件合同（多事件族字段与日期角色 spec）

本文件来自队友 `integrations/corporate-action` 工程的业务定义，作为 FinAI 扩展
现金分红之外事件族的**目标合同**。当前 FinAI 只有 CASH_DIVIDEND 有完整发现/核验
链路；其余事件族先按此合同建研究、排期与人工状态，逐类补齐发现器与验收后再启用
正式裁决。字段与日期角色的权威实现仍在 `d2d/us_store.py`、`d2d/history.py`；本文件
是目标契约，不是已上线能力。

## 1. 事件族

`CASH_DIVIDEND`、`STOCK_SPLIT`、`REVERSE_STOCK_SPLIT`、`SPIN_OFF`、`CASH_MERGER`。

## 2. 日期角色（全集）

`announcement_date`、`disclosure_date`、`filing_date`、`ex_date`、`record_date`、
`distribution_date`、`pay_date`、`effective_date`、`legal_effective_date`、
`market_effective_date`、`scheduled_trade_date`、`scheduled_legal_effective_date`、
`completion_report_date`、`completion_date`、`cancellation_date`。

FinAI `history.ROLES` 已含 `record_date/ex_date/pay_date/effective_date/meeting_date/
deadline/trading_date/distribution_date/approval_date`；上表中新增的角色（尤其
`legal_effective_date`、`market_effective_date`、`scheduled_trade_date`、
`completion_date`、`cancellation_date`）在扩展时并入。

别名：`payment_date → pay_date`、`amount → amount_per_share`。

## 3. 每个事件族的业务日期角色（出日报用）

| 事件族 | 目标日角色 |
|---|---|
| CASH_DIVIDEND | ex_date、pay_date |
| STOCK_SPLIT | market_effective_date、scheduled_trade_date |
| REVERSE_STOCK_SPLIT | market_effective_date、scheduled_trade_date |
| SPIN_OFF | market_effective_date、completion_date、distribution_date |
| CASH_MERGER | completion_date |

## 4. 每个事件族的字段合同（核验所需）

| 事件族 | 必核字段 |
|---|---|
| CASH_DIVIDEND | announcement_date、ex_date、record_date、pay_date、amount_per_share、currency |
| STOCK_SPLIT | market_date、split_ratio、share_class |
| REVERSE_STOCK_SPLIT | market_date、split_ratio、share_class |
| SPIN_OFF | market_date、parent_ticker、child_ticker、child_per_parent、record_date |
| CASH_MERGER | completion_date、target、cash_per_share |

multi-event 精选回放里的更细合同（`multi_event.py` 的 `REQUIRED`）：

| 路由 | 必核字段 |
|---|---|
| FORWARD_SPLIT | share_class、new_per_old、effective_date、scheduled_trade_date |
| REVERSE_SPLIT | share_class、new_per_old、market_effective_date |
| SPIN_OFF | parent_ticker、child_ticker、child_per_parent、record_date、effective_date |
| CASH_MERGER | target_ticker、acquirer_ticker、cash_per_share、completion_date |
| REGULAR_AND_SUPPLEMENTAL_DIVIDENDS | cash_distributions、currency |

## 5. 核验方向性约束（复用并写进测试）

- 正向拆股：`new/old > 1`；反向拆股：`new/old < 1`。
- 分红行日期顺序：`announcement_date <= min(record, ex)` 且 `pay_date >= max(record, ex)`。
- 同字段多文档不一致 → conflict；缺字段或 conflict → BLOCKED，否则 VERIFIED。

## 6. 研究/核验状态到 FinAI 的映射

| 队友状态 | 含义 | FinAI 映射 |
|---|---|---|
| LEAD_REVIEW | 待查线索 | PENDING_EVIDENCE（研究候选，无官方证据） |
| SOURCE_SUPPORTED | 部分官方条款已支持 | 研究候选（有证据、未签核） |
| AWAITING_VERIFICATION | 事件已入核验队列 | REVIEW_REQUIRED（有可比证据待人工/正式裁决） |
| VERIFIED / BLOCKED / INDICATIVE | 裁决 | 同名复用 FinAI 裁决状态 |

矩阵格状态（`daily_matrix.py`，覆盖语义）映射到 FinAI `forward_coverage` 的
`execution_status` / `source_status`：

| 队友格状态 | 含义 |
|---|---|
| NOT_RUN / NOT_COMPLETED | 未执行 |
| COVERAGE_INSUFFICIENT | 来源覆盖不足 |
| PENDING_VERIFICATION | 已查、待核验 |
| PYTHON_VERIFIED / AI_VERIFIED / SEARCHED_UNDETECTED | 终态（规则/AI 已核 / 已查未发现） |

## 7. 修订状态机（改期/取消/确认）

队友 `ca_lifecycle.py` 的 `revision_records()`/`event_versions()` 定义了三类修订
动作，需并入 FinAI 的版本语义（当前 FinAI 只有 `announced/cancelled` 与
`revision_conflict`，缺"业务日期已确认/已执行"这一维）：

- `AMEND`：改期或改条款，保留 before/after（原值 → 新值），改期后原确认作废。
- `CANCEL`：取消。
- `CONFIRM`：某业务日期（如实际付款/市场生效/交割）已到期并确认，绑定事件 ID +
  角色 + 日期，且 `date <= public_date`（不得倒填）。

扩展时 FinAI 需要为每个事件族登记：发现器、字段合同、日期角色、撤回与负例。
