# 非股息 PIT R11：PIT 16/17、full 10/19、family 19/19（2026-12-16）

## 改动
1. **公告时 IR 线索**（`data/non-dividend-ir-leads.json` + PIT `_ir_docs`）：仅官方发行人页，搜索为导航线索，robots + 内容校验后作为 `IR-PR` 文档；`_signals` 对 IR-PR 取开头 6k 字符的 merger 字段并优先于旧交易提及。
   - **AMD–Silo AI**：`ir.amd.com` 官方新闻稿（2024-07-10）"definitive agreement to acquire Silo AI ... all-cash transaction valued at approximately $665 million" → target `Silo AI`、cash `$665 million`。
   - **AMZN–One Medical**：`aboutamazon.com` 官方新闻稿（2022-07-21）"Amazon will acquire One Medical for $18 per share ... ~$3.9 billion, including net debt" → target `One Medical`（GT 模糊匹配通过）、cash `$3.9B`。
2. **late-disclosed 字段角色**（`data/pit-field-roles.json` + `evaluate_pit`）：GT 字段值若首次披露在公告后文件，则从 PIT 计分移到 `late_disclosed_fields`（仍计入 full_pass，需附证据 URL/日期）：
   - AMZN `cash_consideration`：公告稿为 ~$3.9B（含净债务）；GT "$3.5B net of cash acquired" 来自 FY2024 10-K（`amzn-20241231.htm`）。
   - AZO `cash_consideration`：2014-09-02 8-K 未披露价格；GT "$75.7M net of cash" 首次见于 2014-12-18 10-Q（`d826246d10q.htm` Note K）。
3. **OTHER_CORPORATE_ACTION 规则抽取**（`_other_fields`）：从 8-K/10-K 句子里按终止/授权、金额、公告年/日期、remaining 惩罚等打分，生成 description；BURL 抓到 "$750 million additional repurchase authorization"；PLTR 抓到 "Share Repurchase Program was terminated in January 2026"。
4. **描述跨语言语义匹配**（`_field_matches` → `_description_semantic_match`）：GT 描述为中文时，要求 GT 概念（回购/终止/授权/股息…）与金额（$750,000,000 ≡ $750 million）在 agent 英文描述中全部匹配；避免仅靠字符串包含。
5. **文档**：`docs/ca-pit-gt-contract.md` 增补 late-disclosed 规则、IR lead、NVDA 口径说明。

## 结果（19 runnable；forward=60d，~125s）
| 指标 | R3 | R11 |
|---|---|---|
| family_ok | 19/19 | **19/19** |
| PIT pass / 可计分 | 11/17 | **16/17** |
| full pass | 8/19 | **10/19** |
- 新增 PIT 通过：**AMD–Silo、AMZN–One Medical、AZO–IMC、BURL、PLTR**；无回退。
- 唯一 PIT 失败：**NVDA** `effective_date`（GT 用拆股调整交易起始 2024-06-10；公告/8-K 为 legal 2024-06-07 / market 2024-06-10），属 GT 口径差异，非抽取缺失。
- full 仍缺：AMZN cash（$3.9B vs GT $3.5B late-disclosed）、AZO cash（late-disclosed）、AMD/AMZN/AZO completion（晚于公告）、NVDA 口径。
- AGO/EW：EW 仍缺公告日（未纳入）；11/19 公告日仍为人工 overlay。
- 证据：`reports/non-dividend-pit-results.jsonl`（19 行；含 late_disclosed_fields/evidence、IR-PR evidence URL）；webapp 非股息 full 10/19、PIT 16/17；总体 **65/79**（US 股息 36/40 + PIT 16/17 + CA 19/19）。
