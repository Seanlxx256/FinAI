# 多市场公司行动扩展计划（Foundation → 25 个市场）

> 输入清单：用户提供表格（`IMG_1592.HEIC`）：25 个 Country/market、Exchange/venue、RIC suffix。
> 深度研究与每市场差异/playbook：`docs/market-reuse-deep-research.md`、`data/markets/market-playbooks.csv`。
> 基础工作产物：`data/markets/markets.json` / `.csv`、`seed-universe.csv`、`expansion-tracker.csv`、`source-health.json`、`ca-gt.schema.json`、`tools/market_registry.py`、`tools/probe_market_sources.py`、`tests/test_markets.py`、报告 `reports/market-expansion-foundation-2026-12-16.md`、`reports/market-source-health-2026-12-16.md`。

## 1. 范围（严格对应图片 25 个市场）
| 市场 | 代码 | 交易所 / 场所 | RIC suffix | 币种 | 时区 | 语言 | Wave |
|---|---|---|---|---|---|---|---|
| Australia | AU | ASX | .AX | AUD | Australia/Sydney | en | 1 |
| Austria | AT | Vienna | .VI | EUR | Europe/Vienna | de | 2 |
| Belgium | BE | Euronext Brussels | .BR | EUR | Europe/Brussels | nl/fr/de | 2 |
| Canada | CA | Toronto / TSX | .TO | CAD | America/Toronto | en/fr | 0 (pilot) |
| Denmark | DK | Nasdaq Copenhagen | .CO | DKK | Europe/Copenhagen | da | 2 |
| Finland | FI | Nasdaq Helsinki | .HE | EUR | Europe/Helsinki | fi/sv | 2 |
| France | FR | Euronext Paris | .PA | EUR | Europe/Paris | fr | 2 |
| Germany | DE | Xetra / Frankfurt | .DE | EUR | Europe/Berlin | de | 2 |
| Hong Kong | HK | HKEX | .HK | HKD | Asia/Hong_Kong | zh/en | 1 |
| Ireland | IE | Euronext Dublin | .I | EUR | Europe/Dublin | en/ga | 1 |
| Italy | IT | Borsa Italiana | .MI | EUR | Europe/Rome | it | 2 |
| Japan | JP | Tokyo; Fukuoka | .T; .FU | JPY | Asia/Tokyo | ja | 3 |
| Netherlands | NL | Euronext Amsterdam | .AS | EUR | Europe/Amsterdam | nl/en | 2 |
| New Zealand | NZ | NZX | .NZ | NZD | Pacific/Auckland | en/mi | 1 |
| Norway | NO | Oslo Børs | .OL | NOK | Europe/Oslo | no | 2 |
| Portugal | PT | Euronext Lisbon | .LS | EUR | Europe/Lisbon | pt | 2 |
| Singapore | SG | SGX | .SI | SGD | Asia/Singapore | en | 1 |
| South Africa | ZA | JSE | .J | ZAR | Africa/Johannesburg | en/af | 1 |
| South Korea | KR | KRX | .KS | KRW | Asia/Seoul | ko | 3 |
| Spain | ES | BME Madrid | .MC | EUR | Europe/Madrid | es | 2 |
| Sweden | SE | Nasdaq Stockholm | .ST | SEK | Europe/Stockholm | sv | 2 |
| Switzerland | CH | SIX | .S | CHF | Europe/Zurich | de/fr/it/en | 2 |
| Taiwan | TW | TWSE | .TW | TWD | Asia/Taipei | zh | 3 |
| United Kingdom | GB | LSE | .L | GBP | Europe/London | en | 1 |
| United States | US | NYSE; Nasdaq; OTC Pink | .N; .OQ; .PK | USD | America/New_York | en | 0 (pilot) |

> 备注：RIC suffix 严格按图片；US/JP 为多场所/多 suffix；IE MIC 待核（图片只给 exchange/suffix）。货币为市场主币种，个别发行人（USD 宣告如 WCN/ABX 等）需在 GT 用声明币种而非市场主币种。

## 2. 统一架构（目标：共享内核 + 可插拔市场适配器 + 两种发现模式）
```
Market registry (data/markets) ─ RIC / currency / timezone / language / sources
        ↓
Discovery adapter (per market; tiered)
  T1 交易所/监管披露（ASX announcements, HKEXnews, TDnet/EDINET, DART, MOPS, SENS, RNS, SEC EDGAR, SEDAR+…）
  T2 交易所行情/公司行动（可选；加拿大 TMX 已验证；他市场需官方/授权数据）
  T3 发行人 IR/Q4（官方页；robots 合规；lead 表/标签块）
        ↓
Evidence normalization → canonical doc model (url, form, filed, language, text, tier, robots_ok)
        ↓
Shared extraction core
  - family（现金股息/拆股/并购/分拆/其他）
  - 字段抽取（金额/币种/日期/frequency；多语言规范化；cents/小数/月份）
  - 规则先验 + LLM 分类/核实（quote-role 守门；429 可降级并标记）
        ↓
Multi-market GT contract + scoring（announced vs confirmation vs late-disclosed；currency/frequency）
        ↓
Runner → ledger → webapp/ops/快照/回归
```
- **两种发现模式**沿用现状：有界发现（ticker+日期/window；PIT/Canada/watcher）与开放发现（research agent；US 股息）。扩展市场先做有界模式；低覆盖市场可回退/并存 agent 模式。
- **所有市场统一的硬规则**：只用 T1/T2/T3 首方；robots/WAF 不绕过（阻断如实标记）；每条字段 URL+quote；GT 可追溯；不编造；语言/币种显式化。

## 3. 基础工作（已完成，P0）
1. **市场注册表**：25 市场 ×（国家/ISO3/区域/交易所+MIC/多 RIC suffix/主币种/时区/语言/监管/来源清单/波次/既有资产）。`data/markets/markets.json`（机器）、`markets.csv`（人读）。
2. **RIC/代码工具**：`tools/market_registry.py`：`ric_for` / `parse_ric` / `market` / `validate_gt_event`；处理多场所（US 必须给 exchange；JP 默认 .T、可 .FU；多 suffix 解析最长优先）。
3. **种子股票池**：`data/markets/seed-universe.csv`：25 市场 × 3 家大型股息公司 = **75** 个候选（RIC/本地代码/公司/币种/待验证标记；明确列出 dual-listed/USD 宣告等待核事项）。
4. **GT Schema**：`data/markets/ca-gt.schema.json`：多市场事件字段（market_id/exchange/MIC/RIC/ISIN/company/family/currency/language/announcement/ex/record/payment/amount/frequency/source_tier/evidence_url/quote/as_of/verification_status/robots_ok/extraction_method），并把 WCN 这类“市场主币种≠声明币种”纳入校验（warning）。
5. **来源可达性探测**：`tools/probe_market_sources.py`（robots 合规 Fetcher GET；不绕过）→ `data/markets/source-health.json` + `reports/market-source-health-2026-12-16.md`。
   - 首轮：67 probes；**T1 可达 21/25 市场**；**DK/FI/GB/TW 0 个可达 T1**（Nasdaq Nordic/LSE/FCA/TWSE/MOPS/FSC 均 robots/TLS 阻断）；若干候选 URL 需修正（ASX announcements 404、HKEX 302、Bundesanzeiger 302、CNMV 302、NZ FMA 403、JSE 403）。
   - `pilot_verified`：CA TMX GraphQL（T2，POST 已验）、CA 发行人 IR/Q4/lead、US/CA 既有产物。
6. **扩展 tracker**：`data/markets/expansion-tracker.csv`：每市场波次、来源可达性、种子数、下一步动作（可直接当 backlog）。
7. **测试**：`tests/test_markets.py`（25 市场/28 suffix、RIC 解析与构造、75 种子、GT 校验、时区合法、来源/币种/语言完整性）。

## 4. 波次与优先级（按可达性 × 语言 × 已有基础）
- **Wave 0（已完成试点）**：US、CA。
- **Wave 1（英语/双语披露 + 有可达 T1；优先）**：GB、AU、NZ、SG、ZA、IE、HK。
  - 注意：GB 当前 robots 阻断（LSE/FCA）→ 先找官方替代（RNS 官方分发/发行人 IR/FCA NSM）或标 blocked；AU ASX announcements 404 需改 URL（ASX 公告 API/页面）；HK HKEXnews 可达。
- **Wave 2（欧洲，本地语言；T1 多数可达）**：FR、NL、BE、DE、AT、CH、SE、DK、FI、NO、ES、PT、IT。
  - DK/FI/NO/SE 共享 Nasdaq Nordic/监管源；部分 robots 阻断，需逐个找官方替代。
- **Wave 3（亚洲本地语言）**：JP（TDnet/EDINET 可达候选）、KR（DART/FSC 可达）、TW（TWSE/MOPS/FSC robots 阻断 → 官方替代/发行人 IR/Q4）。
- 每市场验收门槛（建议）：
  1. 3 家种子发行人当前期现金股息 GT（T1/T3 证据 URL+quote；币种/频率/公告日/record/pay；不能确认标 blocked）；
  2. 10+ 家 pilot 覆盖、runner 核心字段准确率与来源覆盖率、成本/延迟；
  3. 语言/币种/日期规范通过；robots/失败记录完整；
  4. 进入 webapp 前完成独立复核（至少 1 名人工/独立脚本）。

## 5. 待决策/下一步（P1）
1. **来源修正与替代**：修复 6 个 http_error URL；对 4 个 0 可达市场找官方替代（发行人 IR/Q4/监管替代 host/许可 API）；更新 tracker。
2. **每市场 T1 适配器**：优先 Wave 1（AU/NZ/SG/ZA/IE/HK + GB 替代）；统一 adapter 接口（list filings → fetch doc → 抽取证据 → GT 草稿）。
3. **多语言**：先 EN/FR（CA 已有英/法文件；IE/CH/BE 多语言）；日期/小数/货币归一；LLM 抽取+原文 quote 守门；后再 DE/JP/KR/TW/PT/ES/IT。
4. **T2 行情/交叉校验**：加拿大 TMX 是唯一已验证；他市场需要官方或授权源；若没有，指标拆成“T1/T3-only”与“T2-assisted”两套口径（避免把 TMX 类答案信号当纯文本能力）。
5. **运行顺序建议**：先 Wave 1 做 2 个市场端到端（如 AU + HK），形成可复用模板后再批量跑 Wave 2/3；先做现金股息，拆股/并购/分拆按市场成熟度扩展。
6. **语言/币种进入 GT**：当前 Canada 无 currency/frequency 列（WCN/ABX 等 USD 已确认），新市场 schema 必须带；webapp 后续增加 currency/frequency 显示。

## 6. P1 进展（2026-12-16）
- **AU + HK 首批试点已完成**：6 事件（BHP.AX/CBA.AX/WBC.AX；0005.HK/0941.HK/0016.HK）GT v2 + 证据 + runner；T1/T3-only（无 T2、无 LLM）**core/all/v2 6/6**；按来源层级拆分：**纯 T1-F 4/6、T1-F+T1-D 6/6、T1-F+T3 6/6、T3-only 2/6**；26/26 引用为源文档精确子串。详见 `reports/english-markets-pilot-2026-12-16.md`。
- 已修复/更新：HK book-close ex/record 例外；ASX 官方股息表作为 T1；ASX 3A.1 terms gate 合规边界；HK PDFKit fallback；GB 源探测修正（TLS 问题而非 robots；FCA NSM/LSE RNS/IR 状态）。
- 下一步：扩 AU+HK 至 10+ 家/市场；UK 试点（修 CA bundle + FCA NSM 人工辅助 + HSBC/Shell IR，Unilever 标 blocked）；随后 NZ/IE/SG/ZA。

## 7. T1–T3 逐市场路径（2026-12-16 更新）
- 见 `docs/t1-t3-market-feasibility.md` 与 `data/markets/t1-t3-playbook.csv`：25 市场按 A（T1-F 可走：US/CA/HK/IE/FR）、A-key（KR OpenDART）、B（T1-F 部分/受限或 T1-D/T3 组合：AU/GB/NL/BE/DE/IT/ES/PT/NO/NZ/TW）、C（T3-first/T1-F 阻断或付费：AT/CH/SE/DK/FI/SG/ZA/JP）分类；每市场给出端点、状态、T3 种子 IR、gate 下一步。
- 关键修正：TW 可用 TWSE OpenAPI（T1-D/T1-F-lite）；IE 有 Euronext Dublin OAM T1-F API；GB 为 TLS 非 robots；NZ 有 NZX 股息表（T1-D）；KR 走 OpenDART 免费 key；JP TDnet robots Disallow/付费 API；AT/SE/DK/FI/SG/ZA 公开 T1-F 阻断 → T3-first 或授权。
