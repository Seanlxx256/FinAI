# 英语市场首批试点：AU + HK 端到端（GT v2、T1/T3-only、6 事件）— 2026-12-16

> 目标：按"先英语市场"推进，用 **T1/T3-only（无 T2 行情提示）** 打通澳大利亚 + 香港的"GT → 证据 → 规则抽取 → runner → 消融"闭环；并区分 **T1-F（filing/公告文件）**、**T1-D（交易所结构化股息表）**、**T2（行情/提示）**、**T3（发行人 IR/Q4）**（见 §0）。，验证多市场复用设计（ex/record 规则、AGM 生命周期、币种/报价单位、双上市/ADR、语言、来源可得性）。
> 产物：GT `data/markets/english-pilot-gt.json`（6 事件）；证据 `data/markets/english-pilot-evidence.jsonl`；runner 结果/报告 `reports/english-pilot-runner-results.jsonl`、`reports/english-pilot-runner-2026-12-16.md`；消融 `reports/english-pilot-2026-12-16/`；引用核验 `data/markets/english-pilot-quote-check.json` + `reports/english-pilot-gt-verification-2026-12-16.md`；模块 `tools/english_market_evidence.py` + `tools/run_english_dividends.py` + `tools/verify_english_gt.py`；测试 `tests/test_english_markets.py`。

## 0. 口径修正：T1 不是一种东西（T1-F vs T1-D）
- **T1-F（filing/公告）**：交易所/监管正式文件（ASX Appendix 3A.1、HKEX EF001/EF002、SEC 6-K/8-K、FCA NSM/LSE RNS、Euronext/DART/EDINET 等）。是"从披露文件抽取"的主目标。
- **T1-D（交易所结构化数据表）**：交易所官方股息/公司行动表/API，直接给出 amount/ex/record/pay（本试点：**ASX official dividends table**）。它虽是 T1 来源，但行为像"结构化答案表"，**不能当作纯 filing 抽取**；在报告中单列。
- **T2（行情/提示）**：TMX GraphQL 式报价/金额提示（本试点**未使用**）。
- **T3（发行人）**：发行人 IR/Q4/官方 lead（本试点：CBA/WBC/HSBC/China Mobile/SHK IR）。
→ 上一版把 ASX 股息表记作 T1_EXCHANGE 会夸大"纯 T1-F"能力；本版已拆为 `T1_EXCHANGE_DATA`（T1-D）并重跑消融：**纯 T1-F 4/6（BHP+HK3）；T1-F+T1-D 6/6；T1-F+T3 6/6；T3-only 2/6**。AU 的 CBA/WBC 纯 T1-F 受 ASX 3A.1 terms gate 限制，需要"授权 ASX 访问"或接受 T1-D/T3 口径。这一区分是接下来 25 市场 T1–T3 规划的基础。

## 1. 结果速览
| 指标 | 结果 |
|---|---|
| 事件 | **6**：AU 3（BHP.AX、CBA.AX、WBC.AX）+ HK 3（0005.HK、0941.HK、0016.HK），均为 2026 年最新现金股息 |
| GT 校验 | GT v2 全部通过（0 errors / 0 warnings）；**26/26 条证据引用为源文档精确子串**（`quote-check failures=0`） |
| Runner（full T1-F+T1-D+T3，rules-only） | **core PASS 6/6**（amount/record/pay）· **5-field all PASS 6/6**（+announcement/ex）· **v2 lifecycle PASS 6/6**（currency/period/frequency/approval/status）|
| 消融 | **T1-F+T1-D（无 T2/T3）6/6**；**T1-F+T3（无 T1-D/T2）6/6**；**纯 T1-F 4/6**（BHP+HK3；CBA/WBC 的 3A.1 被 ASX terms 拦截）；**T3-only 2/6**（CBA/WBC） |
| T2 使用 | **无**（无任何交易所行情/金额提示；不依赖 TMX 式 hint） |
| LLM | 未使用（15:05 探测 mini/sol 仍 429）；全部规则/结构化解析；无 LLM 调用 |
| 平均耗时 | full ~10.0s/事件；T1-only ~5.7s；T1_EXCHANGE-only ~5.2s；T3-only ~6.7s（含缓存命中/首次抓取差异） |
| 来源层级 | T1_EXCHANGE 覆盖 6/6（ASX 官方股息表 + 公告元数据；HKEXnews EF001/EF002）；T1_SEC 仅 BHP；T3 佐证 2/6（CBA/WBC；HK IR 另供佐证） |

## 2. 事件 GT（listing-level + issuer_event_id）
| 事件 / RIC | 公告日（首次披露） | 金额（宣告币种） | Ex | Record | Pay | 期间/频率 | 审批 | 状态（as_of 2026-12-16） | GT 来源 |
|---|---|---|---|---|---|---|---|---|---|
| AU-BHP.AX-2026-08-18 | 2026-08-18 | **USD 0.99** | 2026-09-03 | 2026-09-04 | 2026-09-23 | final / semi_annual | board；无需 AGM | paid | **T1-F** SEC 6-K/20-F + **T1-F** ASX 元数据 + **T1-D** ASX 官方股息表 |
| AU-CBA.AX-2026-08-12 | 2026-08-12 | **AUD 2.70** | 2026-08-19 | 2026-08-20 | 2026-09-29 | final / semi_annual | board；无需 AGM | paid | **T1-D** ASX 官方股息表 + **T1-F** ASX 元数据；**T3** CBA IR/3A.1 佐证（T1-F 3A.1 terms-gated）|
| AU-WBC.AX-2026-11-02 | 2026-11-02 | **AUD 0.77** | 2026-11-05 | 2026-11-06 | 2026-12-21 | final / semi_annual | board；无需 AGM | approved（尚未派发） | **T1-D** ASX 官方股息表 + **T1-F** ASX 元数据；**T3** WBC IR/media 佐证（T1-F 3A.1 terms-gated）|
| HK-0005.HK-2026-10-27 | 2026-10-27 | **USD 0.10**（HKD 0.783194 / GBP 0.076926） | 2026-11-05 | 2026-11-06 | 2026-12-17 | 3rd interim / quarterly | Directors；无需 AGM | approved（尚未派发） | **T1-F** HKEXnews EF002 + 7 Dec 汇率更新；**T3** HSBC IR 佐证 |
| HK-0941.HK-2026-08-13 | 2026-08-13 | **RMB 2.51**（HKD 2.9003） | 2026-08-25 | 2026-08-31 | 2026-09-30 | interim / semi_annual | Board；无需 AGM | paid | **T1-F** HKEXnews EF001（+14 Aug updated form）；**T3** 中移动 IR 佐证 |
| HK-0016.HK-2026-09-10 | 2026-09-10 | **HKD 2.93** | 2026-11-10 | 2026-11-12 | 2026-11-19 | final / semi_annual | **AGM 2026-11-05 批准** | paid | **T1-F** HKEXnews EF001 + 年报 + AGM poll；**T3** SHKP IR |

- 每个事件带 `issuer_event_id`（如 `BHP-ISIN-AU000000BHP4-FY2026-FINAL`、`HSBC-ISIN-GB0005405286-2026-3RD-INTERIM`）；HSBC 标 `listing_role: dual_primary`（0005.HK 与 HSBA.L）；BHP 标注 ASX/NYSE/JSE 不同 ex 日。
- GT v2 新增/启用的字段：`issuer_event_id`、`listing_role`、`announcement_type`、`announcement_status`、`approval_required/date/body`、`event_status`、`period_type`、`alternate_currency_amounts`、`book_close_period`、`ex_date_rule`、`ex_record_exception`、`ex_date_derived`、`supporting_evidence`。校验器会检查 RIC/市场、日期顺序、AGM/状态一致性、ex/record 偏移是否偏离市场默认（偏离须显式 `ex_record_exception`）。

## 3. 关键差异在真实数据上的验证
### 3.1 Ex-date 不是 record-date 的函数
- **AU**：BHP ex 2026-09-03 / record 2026-09-04；CBA 08-19 / 08-20；WBC 11-05 / 11-06 —— 均为 T+2 `ex=record−1bd`，ASX 官方股息表/3A.1 直接给出 ex-date。
- **HK**：仅 HSBC 是 `ex=record−1bd`（11-05 / 11-06，book close Not applicable）；**China Mobile ex 08-25 / record 08-31（4 个营业日差，book close 08-27..31）**；**SHK ex 11-10 / record 11-12（2 个营业日差，book close 11-12）**。→ 香港**必须用公告的 ex-date，不能从 record 反推**；GT 设 `ex_record_exception=true`，校验器仅告警不误报。
- 这验证了深度研究中的"ex/record 偏移表"需带例外机制；也直接反驳"ex=record 是普适"的加拿大经验。

### 3.2 AGM 生命周期与"公告日=首次公开披露"
- **SHK（0016.HK）**：2026-09-10 年度业绩**建议/推荐** final HKD 2.93（`announcement_type=results_proposal`，`announcement_status=proposed`，`approval_required=true`）→ **2026-11-05 AGM 通过**（poll results，`approval_date`）→ ex 11-10 → record 11-12 → pay 11-19 → `event_status=paid`。公告日=09-10（首次披露），批准日另记。
- **HSBC / China Mobile**：HKEX 表单 `Date of shareholders' approval = Not applicable`（董事会/董事批准）；China Mobile 的 5 月 AGM 仅授权董事会决定中期分配；公告日=董事会宣告日。US/CA/AU 也为 board-declared —— 验证"首次披露 + 另记 approval/status"的统一口径。
- 陷阱已验证：HSBC 7 Dec 汇率更新、China Mobile 14 Aug updated form 都**保留原公告日**（27 Oct / 13 Aug）；不能把更新日当公告日。

### 3.3 币种：宣告币种 ≠ 支付币种
- **BHP.AX**：宣告 **USD 0.99**；ASX 官方股息表 `Div Amount` 显示 `99c`，但 `Further Information` 为 `USD 0.99`——**99c 不是 AUD**（AUD 等值约 1.3798871/股，不用于 GT；若当成 AUD 会把金额/币种都记错）。这正是我们之前 WCN/ABX 类问题的延伸。
- **HSBC 0005.HK**：宣告 USD 0.10；HK 登记册默认 HKD 0.783194；可选 GBP 0.076926；ADS 1:5=USD 0.50（ADS ex 11-06，比 HK/UK 晚一天）。
- **China Mobile 0941.HK**：宣告 **RMB 2.51**（ISO 记 CNY）；HK 股默认 HKD 2.9003（RMB1:HKD1.1555），可选举 RMB；10% 非居民企业预提税（毛额记录）。
- **SHK / CBA / WBC**：HKD/AUD 宣告=支付；CBA/WBC 100% franked、有 DRP；WBC 的 NZ imputation “NZD 0.06 cents”为公告笔误（实为 6 NZ cents），不进 GT 金额。
- 验证：`currency` 记录宣告币种、`alternate_currency_amounts` 记支付币种换算；`declared_unit=major`。

### 3.4 双上市 / 多场所：必须 listing-level
- **BHP**：ASX/LSE ex **2026-09-03**；JSE ex 2026-09-01；NYSE ADR ex=record **2026-09-04**（T+1）；同一 `issuer_event_id`，不同 listing 日期不同。GT 以 `BHP.AX` 为准并注明其他场所。
- **HSBC**：0005.HK（HKD 柜台，ex 11-05）与 HSBA.L（GBp 报价，ex 11-05）为 dual-primary；ADS ex 11-06。`listing_role=dual_primary` + `issuer_event_id` 统一分组。
- 结论：listing-level 事件 + issuer_event_id 去重双轨在真实数据上可行且必要。

### 3.5 来源可得性与 T1/T3 分层
- **AU**：
  * `ASX announcements` legacy endpoint（`/asx/v2/statistics/announcements.do`）可读元数据（日期/标题/idsId）；新 `asx.api.markitdigital.com` API 只返回最近 5 条，不适合发现。
  * **ASX 官方股息表** `/asx/v2/markets/dividends.do?asxCodes=...` 可读，直接给出 ex/record/pay/type/franking/Further info → 作为 **T1-D（T1_EXCHANGE_DATA）** 主证据（交易所结构化表，不是 filing）；ASX 元数据给公告日。
  * ASX Appendix 3A.1 PDF 被 **terms interstitial** 拦截（"commercial use requires ASX written authority"）——**未自动接受条款**；改用 ASX 股息表 + 发行人 IR/CBA 托管的 3A.1（T3）。这是明确的合规边界。
  * BHP IR 被 Akamai 403/robots 阻断（不绕过）→ 用 SEC 6-K/20-F（T1_SEC）+ ASX 股息表；CBA/WBC IR 页面与 PDF 可读（T3），CBA 的 ASX 列表后端 `yourir.info/api` 被 robots 禁止（未用）。
- **HK**：
  * HKEXnews `titleSearchServlet.do` + `activestock_sehk_e.json` 可发现公告；EF001/EF002 **结构化股息公告 PDF** 可直接解析（宣告币种、ex/record/pay、approval、book close、default/alternative currency）→ 作为 **T1_EXCHANGE**，6/6。
  * 发行人 IR（HSBC/China Mobile/SHKC）可读，用于佐证（T3）；年度业绩/AGM poll PDF 无 ToUnicode CMap，内置解析器返回空 → 加 **macOS PDFKit fallback**（`tools/pdfkit_text.swift`）后 26/26 引用核验通过。
  * HKEXnews robots.txt 404（无规则→允许）；未遇到 WAF/403。
- **UK（来源探测修正，下一市场）**：
  * 此前 `GB 0 reachable T1` 是**误判**：LSE/FCA 的 robots 实际允许；失败是 Python 环境缺少 Sectigo R46 根证书导致 TLS 校验失败（curl 正常）。→ 应修正 source-health；GB 不是被 robots 封锁。
  * **FCA NSM artefacts**（`data.fca.org.uk/artefacts/NSM/...`）可读（HTML/PDF；robots `Allow: /`，`use=reference`）；但 FCA FAQ 明确"NSM 不允许程序化直接访问，只能通过网站 UI"→ 试点只能**人工辅助 UI/CSV 发现 + 预置 artefact URL**，生产自动化需申请许可。
  * **LSE RNS 文章页**可读（正文在 HTML 中；有 private-investor/terms 声明，使用前需法务确认）；LSE `apidata` 搜索端点 robots 403（不用）。
  * 发行人 IR：HSBC 可读且最佳；Shell 的 `.model.json` 可读（timetable fragment 间歇 503）；Unilever IR 403（Akamai，阻断，不绕过）。
  * UK 2026 候选（来自 NSM/IR，待做正式 GT）：Shell Q3（ann 29 Oct，US$0.3906，ex 12 Nov，record 13 Nov，pay 21 Dec）；HSBC 3rd interim（同 HK）；Unilever Q3（ann 28 Oct，宣告 **EUR 0.4664**，LSE GBP 等值 £0.3907/39.07p，ex 12 Nov，record 13 Nov，pay 18 Dec）——注意 GBp/pence 与 EUR/USD 宣告陷阱。
- 来源探测明细：`data/markets/english-pilot-source-health.json`（含 GB 修正）。

## 4. Runner 与消融
- **流程**：任务输入 `RIC + announcement_date` → 按市场适配器发现（AU：ASX 元数据 + ASX 股息表 + 发行人 IR；BHP 额外 SEC；HK：HKEXnews 搜索 + EF001/EF002）→ 规则解析/字段抽取 → 与 GT v2 对比（core 3 字段、5 字段 all、v2 生命周期）；不传 GT 字段、无 T2、无 LLM。
- **结果**：full **6/6** core / 5-field / v2；T1-only **6/6**；T1_EXCHANGE-only **6/6**；T3-only **2/6**（CBA/WBC；BHP IR 阻断、HK 仅实现 T1 路径）。
- **为什么能全中 / 各路径的含义**：HK 3 靠 **T1-F**（HKEX EF001/EF002 结构化表单）；BHP 靠 **T1-F**（SEC 6-K/20-F）+ **T1-D**（ASX 表，用于 ex/record/pay；纯 T1-F 也可由 record 经 ASX 规则推导 ex）；**CBA/WBC 纯 T1-F 不可行**（ASX 3A.1 被 terms gate 拦截），只能走 **T1-D + T1-F 元数据** 或 **T1-F 元数据 + T3 发行人 IR**。因此：
  - 纯 T1-F：**4/6**（BHP+HK3）；
  - T1-F + T1-D：**6/6**；
  - T1-F + T3：**6/6**（CBA/WBC 用发行人 IR/发行人托管 3A.1 补足）；
  - T3-only：**2/6**。
- **不需要 T2** 即可完成 6/6；但样本均为结构化表单/表格（HKEX EF001/EF002、ASX 股息表、ASX 元数据），不能外推到自由文本/本地语言市场。
- 逐字段：amount/currency/record/pay/ex/announcement/period/frequency/approval_required/approval_date/event_status/announcement_status 全部 6/6。

## 5. 诚实定位与仍未验证
- **样本极小（6 事件）且是开发集**：规则/适配器是围绕这 3+3 个名字写的（虽然按市场通用模式：ASX 表、EF001/EF002 表单、定期报告），**不是 holdout**；下一步需扩到每市场 10+ 家并冻结规则下季度前瞻验证。
- **结构化表单红利**：HKEX EF001/EF002 和 ASX 股息表把字段直接列出；欧洲/日本/韩国/台湾的本地语言、AGM 提案、自由文本/PDF 表格会明显更难；不能把 6/6 外推为"其他市场也能 100%"。
- **LLM 仍未验证**：429 导致 rules-only；当前结构化任务不需要 LLM，但非结构化/多语言市场需要 LLM 抽取+核实，需配额恢复后补 A/B。
- **T2 缺位**：本试点无 T2；若未来接 T2（官方/授权行情），需与 T1/T3-only 分开报（加拿大 no-TMX 消融已警示）。
- **未覆盖**：中文版 HKEX 表格（本次用英文版）、HK 人民币柜台、ADR/ADS 独立 RIC（只作为同 issuer 备注）、BHP 的 LSE/JSE/NYSE listing 独立 GT、非现金/股票股利、AGM 提案金额与最终金额不同的案例、UK 正式 GT、NZ/IE/SG/ZA。
- **ASX terms gate**：未自动接受 ASX 条款；生产使用 ASX 3A.1 PDF 前需法务/授权确认（否则 AU 的纯 T1-F 只能覆盖 BHP 等 SEC 申报者，CBA/WBC 需 T1-D 或 T3 口径）。FCA NSM 搜索 API 同样受 FAQ 限制。
- **Webapp/ops**：本试点是 validation 层，尚未并入 80 行 webapp/ops；GT 文件与 runner 可独立复现。

## 6. 下一步
1. **扩大 AU+HK 至 10+ 家/市场**（加 interim 事件、更多行业；HK 中文版与人民币柜台；BHP LSE/JSE/NYSE listing-level 变体）。
2. **UK 正式试点**：修 CA 证书（certifi/Sectigo R46）；FCA NSM artefacts（人工辅助/预置 URL）+ LSE RNS 文章（terms 审核）+ HSBC/Shell IR；Unilever 标 blocked；先做 Shell/HSBC/Unilever 3 家；处理 GBp/pence 与 EUR/USD 宣告。
3. **Wave 1 其余**：NZ（NZX）、IE（Euronext Dublin）、SG（SGXNet 阻断→发行人 IR/Q4）、ZA（JSE 403→发行人 IR/SENS）。
4. **LLM 配额恢复后**：做多语言/自由文本市场的 LLM 抽取+核实；与 rules-only 对照。
5. **GT/统计**：扩展 v2 到更多 listing/ADR/多币种；把 `announcement_status/approval` 与金额分为"公告时提案"与"最终确认"评分；下一期前瞻 holdout。

## 7. 复现命令
```bash
cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca
# 全量 T1+T3（无 T2、无 LLM）
python3 tools/run_english_dividends.py
# 消融（T1-F=公告/元数据；T1-D=ASX 结构化股息表；T3=发行人 IR）
python3 tools/run_english_dividends.py --tiers T1_EXCHANGE,T1_SEC --out /tmp/en-t1f.jsonl --report /tmp/en-t1f.md --evidence-out /tmp/en-t1f-ev.jsonl
python3 tools/run_english_dividends.py --tiers T1_EXCHANGE,T1_SEC,T1_EXCHANGE_DATA --out /tmp/en-t1fd.jsonl --report /tmp/en-t1fd.md --evidence-out /tmp/en-t1fd-ev.jsonl
python3 tools/run_english_dividends.py --tiers T1_EXCHANGE,T1_SEC,T3_ISSUER_IR_LEAD --out /tmp/en-t1ft3.jsonl --report /tmp/en-t1ft3.md --evidence-out /tmp/en-t1ft3-ev.jsonl
python3 tools/run_english_dividends.py --tiers T3_ISSUER_IR_LEAD --out /tmp/en-t3.jsonl --report /tmp/en-t3.md --evidence-out /tmp/en-t3-ev.jsonl
# GT 引用核验 / GT v2 校验
python3 tools/verify_english_gt.py
python3 tools/market_registry.py --validate data/markets/english-pilot-gt.json --v2
```
