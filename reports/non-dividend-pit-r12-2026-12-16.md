# 非股息 PIT R12：EW 补入 20 题 + NVDA 口径 alias（04:30–04:35）

## 改动
1. **EW–Autus 纳入（20 runnable）**
   - 首个公开披露 = **2026-05-06 Q1 2026 10-Q**（`ew-20260331.htm`）；完成日 2026-02-06；SEC FTS "Autus" 无更早 8-K/新闻稿。overlay 写入 `data/gt-announcement-overlay.json`（basis/evidence_url）。
   - PIT：事件类文档未同时给出 target+cash 时，回退 10-Q/10-K 的 merger 字段（target Autus、cash $35.1M、acquisition date 2026-02-06）。
   - `ca_extract.merger_fields`：目标句含 "acquisition date"/"acquired … on" 时优先该日期为 completion，避免被同一 Note 中 2026-02-16 诉讼日期污染。
2. **NVDA effective_date 口径 alias**
   - `data/pit-field-roles.json`：`nvda-split-20240610.field_aliases = {"effective_date": "market_effective_date"}`（GT 用拆股调整交易起始 2024-06-10；8-K 给 legal 6/7 + market 6/10）。
   - `evaluate_pit` 支持 alias 并记录 `field_aliases_applied`。
3. **ATD 尝试（仍 blocked，不绕过）**
   - 无 SEC CIK / ANCTF；`corporate.couche-tard.com` robots 401/403 整域禁用；`sedarplus.ca`、`sedar.com` robots/TLS 不可达；`www.couche-tard.com` 可达但为 Circle K 集团门户，无股息公告内容 → 保持 blocked（TMX 仅 amount/ex/pay）。

## 单题验证（LLM 可用时/规则可判）
- **NVDA**：`pit_pass=True, full_pass=True`（alias 生效；证据 8-K 2024-05-22 / 6-07）。
- **EW**：`pit_pass=True, full_pass=True`（fields: target `Autus`、cash `$35.1 million`、completion `2026-02-06`；证据 10-Q 2026-05-06）。
- 合并预期（R11 全量 19 题 + 上述两项确定性修复）：**family 20/20、PIT 18/18、full 12/20**。

## 受限：LLM provider HTTP 429（04:35–04:38）
- 全量重跑（20 题）时 `gpt-4.1-mini` 与 `gpt-6.1-sol` 均返回 **HTTP 429 model request rejected**；6 个依赖 LLM 分类的事件（AZO、MMM、JNJ-Kenvue、WDC、BURL、PLTR）退回规则先验，family 降到 14/20、PIT 10/18；**不是代码回归**（同秒规则可判的 NVDA/EW/splits 均正常）。
- 处理：不将 429 降级跑数当成绩；待配额恢复后 R13 重跑全量并更新结果/webapp/快照/ops。R11 干净结果仍为 16/17、full 10/19。

## 证据
- `data/gt-announcement-overlay.json`（EW）、`data/pit-field-roles.json`（NVDA alias）、`docs/ca-pit-gt-contract.md`、`tests/test_pit_roles.py`。
