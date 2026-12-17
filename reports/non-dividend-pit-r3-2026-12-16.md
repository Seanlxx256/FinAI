# 非股息 PIT R3：family 19/19 + PIT 11/17（2026-12-16 02:xx）

## 本轮改动
1. **公告日 overlay 纠错（AVGO 拆股）**：`data/gt-announcement-overlay.json` 的 `avgo-split-20240715` 原写 2023-12-07（错误）→ 改为 **2024-06-12**；依据：EDGAR FTS + 8-K 0001730168-24-000077 / EX-99.1（"ten-for-one forward stock split"）。旧 anchor 窗口内无拆股公告，family 误判由此而来。
2. **关键词命中片段 family 分类器**（`classify_family_llm`）：
   - 不再截前 1500 字；按类别（merger / split / spin / other）抽取高信号窗口，跳过 XBRL 标签噪声，避开长 10-Q 前部无关 "acquisition"；
   - 支持 10-Q/10-K 作为辅助证据（AMZN–One Medical 的 8-K 是 7/28 财报，合并协议披露在 7/29 10-Q："In July 2022, we entered into an agreement to acquire 1Life Healthcare ... $3.9 billion"）；
   - prompt 明确：忽略 anchor 前已生效/追溯调整的旧拆股；若近期签署 merger agreement 则选 MERGER。
3. **过期拆股防护**（`_signals`）：若某文档拆股字段的日期全部早于 anchor（如 AMZN 8-K 里 20-for-1 "effected May 27, 2022" < 7/22），不计入 rule 拆股信号/字段。
4. **PIT 接入自动 IR/Q4**：`_ir_docs()` 按 `ir_merged.json` 的 ir_home 探测 Q4 feed，把 anchor 窗口内新闻稿作为 `IR-PR` 文档并入 family/字段/LLM 核实；`--no-ir` 可回退 SEC-only（robots 合规，Fetcher 限速）。

## 结果（19 runnable；forward=60d，4 workers，136.8s）
| 指标 | 上一轮 | 本轮 |
|---|---|---|
| family_ok | 17/19 | **19/19** |
| PIT pass / 可计分 | 10/17 | **11/17**（2 题 pit_na）|
| full pass | 7/19 | **8/19** |
- 修复题：**AMZN–One Medical** family（rule STOCK_SPLIT → LLM MERGER；escalated），**AVGO 拆股** family+full/PIT（新 anchor 2024-06-12）。
- 仍缺：
  - AMZN MERGER 字段：target 缺失、cash=$9976M、completion=2021-06-30（公告时 10-Q 给 "$3.9B incl. debt"；GT 用 "$3.5B net of cash"），需公告时字段选择/LLM 纠正；
  - AMD/AZO MERGER 字段（target/cash 缺/旧）、NVDA effective 口径、AVGO–VMware/MSFT–ATVI completion（未来确认）、BURL/PLTR OTHER description。
- 证据：`reports/non-dividend-pit-results.jsonl`（19 行，含 family_rule/llm/model/task_anchor/evidence）；`data/ca_ledger/ledger.sqlite` 已追加本轮观察。
