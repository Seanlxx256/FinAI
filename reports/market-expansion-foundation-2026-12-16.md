# 多市场扩展：基础工作交付（2026-12-16）

> 依据用户提供的市场表（`/Users/slxx256/Downloads/IMG_1592.HEIC`：Country/market | Exchange/venue | RIC suffix）：**25 个市场、28 个 RIC suffix**。本轮先完成 **P0 基础工作**，未声称已完成各市场 GT/runner；下一步按波次落地。

## 1. 清单转录（25 市场）
| Market | Country | Exchange / venue | RIC suffix | Currency | TZ | Lang | Wave |
|---|---|---|---|---|---|---|---|
| AU | Australia | ASX | .AX | AUD | Australia/Sydney | en | 1 |
| AT | Austria | Vienna | .VI | EUR | Europe/Vienna | de | 2 |
| BE | Belgium | Euronext Brussels | .BR | EUR | Europe/Brussels | nl/fr/de | 2 |
| CA | Canada | Toronto / TSX | .TO | CAD | America/Toronto | en/fr | 0 pilot |
| DK | Denmark | Nasdaq Copenhagen | .CO | DKK | Europe/Copenhagen | da | 2 |
| FI | Finland | Nasdaq Helsinki | .HE | EUR | Europe/Helsinki | fi/sv | 2 |
| FR | France | Euronext Paris | .PA | EUR | Europe/Paris | fr | 2 |
| DE | Germany | Xetra / Frankfurt | .DE | EUR | Europe/Berlin | de | 2 |
| HK | Hong Kong | HKEX | .HK | HKD | Asia/Hong_Kong | zh/en | 1 |
| IE | Ireland | Euronext Dublin | .I | EUR | Europe/Dublin | en/ga | 1 |
| IT | Italy | Borsa Italiana | .MI | EUR | Europe/Rome | it | 2 |
| JP | Japan | Tokyo; Fukuoka | .T; .FU | JPY | Asia/Tokyo | ja | 3 |
| NL | Netherlands | Euronext Amsterdam | .AS | EUR | Europe/Amsterdam | nl/en | 2 |
| NZ | New Zealand | NZX | .NZ | NZD | Pacific/Auckland | en/mi | 1 |
| NO | Norway | Oslo Børs | .OL | NOK | Europe/Oslo | no | 2 |
| PT | Portugal | Euronext Lisbon | .LS | EUR | Europe/Lisbon | pt | 2 |
| SG | Singapore | SGX | .SI | SGD | Asia/Singapore | en | 1 |
| ZA | South Africa | JSE | .J | ZAR | Africa/Johannesburg | en/af | 1 |
| KR | South Korea | KRX | .KS | KRW | Asia/Seoul | ko | 3 |
| ES | Spain | BME Madrid | .MC | EUR | Europe/Madrid | es | 2 |
| SE | Sweden | Nasdaq Stockholm | .ST | SEK | Europe/Stockholm | sv | 2 |
| CH | Switzerland | SIX | .S | CHF | Europe/Zurich | de/fr/it/en | 2 |
| TW | Taiwan | TWSE | .TW | TWD | Asia/Taipei | zh | 3 |
| GB | United Kingdom | LSE | .L | GBP | Europe/London | en | 1 |
| US | United States | NYSE; Nasdaq; OTC Pink | .N; .OQ; .PK | USD | America/New_York | en | 0 pilot |

## 2. 本轮交付（P0 基础工作，全部已入仓）
| 交付 | 文件 | 说明 |
|---|---|---|
| 市场注册表 | `data/markets/markets.json`、`markets.csv` | 25 市场：ISO3/区域/交易所+MIC/多 RIC suffix/币种/时区/语言/监管/来源/波次/既有资产 |
| 扩展 tracker | `data/markets/expansion-tracker.csv` | 每市场：种子数、T1 可达性、可达/阻断来源、下一步动作（可直接当 backlog）|
| 种子股票池 | `data/markets/seed-universe.csv` | 25 市场 × 3 = **75** 家大型股息候选（RIC/本地代码/公司/币种/待验证标注）|
| RIC & GT 工具 | `tools/market_registry.py` | `ric_for`/`parse_ric`/`market`/`validate_gt_event`；US 多场所必须指定 exchange（.N/.OQ/.PK）；JP 默认 .T、可 .FU；多 suffix 最长匹配 |
| 多市场 GT Schema | `data/markets/ca-gt.schema.json` | market/exchange/MIC/RIC/ISIN/family/currency/language/announcement/ex/record/payment/amount/frequency/source_tier/evidence_url/quote/as_of/verification/robots/extraction_method；声明币种≠市场币种只告警（如 WCN、ABX 等 USD 宣告）|
| 来源探测 | `tools/probe_market_sources.py`、`data/markets/source-health.json`、`reports/market-source-health-2026-12-16.md` | robots 合规 GET 探测，不绕过/不渲染 JS；67 probes |
| 基础测试 | `tests/test_markets.py` | 25 市场/28 suffix、RIC 解析/构造、75 种子、GT 校验、时区/来源完整性、tracker/health 一致性 |
| 计划 | `docs/market-expansion-plan.md` | 统一架构、波次、验收门槛、多语言/币种/robots、下一步 |

## 3. 来源可达性探测结果（首轮）
- **67 个来源**：ok **36**、robots_blocked **23**、http_error **6**、pilot_verified **2**（CA TMX GraphQL、CA IR/lead 本地制品）。
- **T1 可达 21/25 市场**；**0 个可达 T1：DK、FI、GB、TW**：
  - DK/FI：Nasdaq Nordic（robots unreachable）、当地监管（401/403 或 TLS robots 不可达）；
  - GB：LSE / LSE RNS / FCA 全部 robots/TLS 阻断；
  - TW：TWSE / MOPS / FSC robots/TLS 阻断。
- **6 个 http_error 候选 URL 需修正**：ASX announcements 404、HKEX 302、Bundesanzeiger 302、CNMV 302、NZ FMA 403、JSE 403。
- 部分市场“T1 可达”仅指监管主页/替代来源（如 AT 仅 FMA、AU 仅 ASIC、KR 仅 DART/FSC、SG 仅 MAS、ZA 仅 FSCA、SE 仅 FI、NL 仅 Euronext Amsterdam）→ 仍需**具体披露列表适配器**（每市场 P1）。
- T2 行情：仅加拿大 TMX GraphQL 已验证；其他市场无已验证 T2；后续要么找官方/授权行情源，要么把指标拆成“T1/T3-only”与“T2-assisted”两口径，避免把类答案信号当纯文本能力（加拿大消融：关 TMX hint 37/37→25/37）。

## 4. 波次与下一步（P1）
- **Wave 0**：US、CA（已有试点：US 40 股息 36/40 + 20 PIT；CA 40 家 37 GT verified + runner 37/37）。先做共享内核/currency/frequency/language 对齐，不破坏现有基准。
- **Wave 1（英语/双语 + T1 可达，优先）**：AU、NZ、SG、ZA、IE、HK + GB（GB 先找官方替代/发行人 IR；robots 阻断则如实 blocked）。建议先端到端打通 **AU + HK** 作为模板。
- **Wave 2（欧洲）**：FR/NL/BE/DE/AT/CH/SE/DK/FI/NO/ES/PT/IT；优先 T1 可达且语言规范易处理的（FR/NL/BE/DE/AT/CH/IT/ES/PT），Nordic 需找替代。
- **Wave 3（亚洲本地语言）**：JP（TDnet/EDINET 可达候选）、KR（DART/FSC 可达）、TW（robots 阻断，需替代）。
- 每市场验收：3 家种子当前期现金股息 GT（T1/T3 证据 URL+quote；currency/frequency/公告日/record/pay；不可确认标 blocked）→ 10+ 家覆盖 → runner 指标（带/不带 T2、规则/LLM）→ 独立复核 → 进 webapp/ops。
- 需用户确认的优先级：是否先做 **AU+HK**（英语/披露门户可达）或指定市场/公司；是否接受“无 T2 时只报 T1/T3-only 指标”。

## 5. 复现命令
```bash
cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca
python3 tools/market_registry.py --list
python3 tools/market_registry.py --ric BHP AU          # BHP.AX
python3 tools/market_registry.py --parse 7203.FU       # JP / Fukuoka
python3 tools/market_registry.py --validate data/markets/examples/gt-example.jsonl
python3 tools/probe_market_sources.py                  # 刷新 source-health（robots 合规）
python3 -m unittest tests.test_markets
```
