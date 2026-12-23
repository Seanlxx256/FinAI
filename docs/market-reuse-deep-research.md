# 多市场复用深度研究：25 个市场怎么做、差异在哪（2026-12-16）

> 范围：用户提供的 25 个市场表（`IMG_1592.HEIC`）。方法：① 用现有加拿大 40 家试点与来源探测（`data/markets/source-health.json`）做基线；② 查交易所/监管/发行人一手规则与公告，核对关键日期语义、审批流程、结算周期与披露渠道；③ 把可复用内核 vs 市场差异拆开，形成每市场 playbook（`data/markets/market-playbooks.csv`）与改造方案。
> 结论先行：**CAS（加拿大）这套"证据发现 → 规则抽取 → LLM 核实 → 角色守门 → GT/账本/网页"的骨架可复用；但"默认 ex=record、公告即最终、TMX 交叉校验、单一语言、季度节奏"这五个隐含假设在其他市场大多不成立，必须参数化。**

## 0. 十条关键结论
1. **可复用的是"骨架"**：证据 URL+quote、GT 口径（公告时 vs 确认/晚披露）、规则先验+LLM 核实、quote-role 守门、账本、webapp/ops/回归；这些与市场无关。
2. **不可直接搬的是"市场假设"**：ex-date/record-date 相对关系、股利审批生命周期（board vs AGM、proposed vs final）、股息频率/期间、币种/报价单位（GBp/pence、USD 宣告）、语言/数字格式、披露门户与可访问性、T2 行情可得性。
3. **ex-date ≠ record-date 是常态**：仅 T+1 市场（US、CA）通常同一天；T+2 市场多数是 record−1 个营业日；**ZA、TW、KR（年末/簿闭）是 record−2 个营业日**。把加拿大的"ex=record"当默认会错一大片。
4. **大量市场有"董事会提案 → 股东大会批准 → 除权/登记 → 派息"生命周期**：UK/IE final、EU annual、JP/KR/TW、HK/SG final 等；"announcement_date"必须定义为"首次公开披露（提案/董事会决议）"，同时单独记 `approval_date`（AGM）与 `amount_proposed` vs `amount_final`；不能把 AGM 日、technical record date、除权日、登记日混用。
5. **"final dividend"与"interim dividend"是两种事件**：UK/EU/Asia 很常见；同一财年可能两笔（interim+final），GT 要带 `period_type`（interim/final/special/annual）与 `frequency`，不能只按季度切窗口。
6. **币种与单位不是市场主币种这么简单**：GBp（pence）报价与 pence 宣告（1 GBP=100p）；USD 宣告的非美公司（BHP、SHEL、HSBA、EQNR、WCN 等）；JPY/KRW 整数；多币种选择（USD/GBP/HKD/EUR）；ADR 有 ratio/fees；税率/预提/归集抵免（franking/imputation）不影响"毛宣告额"但会影响"到手额"——GT 必须明确用毛宣告额并记录币种。
7. **多上市/ADR/股份类别会改变日期和币种**：BHP.AX/BHP.L、SHEL.L/SHEL.AS、HSBA.L/0005.HK、RY.TO/RY.N、TSM.N/2330.TW、NPN.J/Prosus、VOLV-B.ST、NOVO-B.CO；同一经济事件在不同上市地有不同 ex/record/pay 时间表与币种；必须按 RIC/venue 建 listing-level 事件，再按 ISIN/LEI 归组，避免重复计数或拿一个市场的日期套另一个市场。
8. **来源可得性/形态差异大**：首轮 robots 探测 21/25 市场有可达 T1；DK/FI/GB/TW 为 0；即使可达，有的是监管主页（不直接给公告列表），有的是 JS/PDF/本地语言；因此"每市场一个发现适配器 + 发行人 IR/Q4 兜底"是必须的，不能靠一个通用爬虫。
9. **T2（交易所行情/金额交叉校验）目前只有加拿大 TMX 验证**：加拿大消融显示关闭 TMX hint 后 37/37→25/37（67.6%）；其他市场若没有 T2，必须把"T1/T3-only"和"T2-assisted"两套口径分开报，避免把类答案信号当纯文本能力。
10. **建议先做 Wave 1 的 AU+HK（或 UK+AU）端到端模板**：把 AGM 生命周期、ex-record 规则、来源适配器、语言/单位处理、GT schema v2、runner 指标一次跑通；再批量复制到欧洲/亚洲。不要 25 个市场同时铺开。

## 1. 可复用内核 vs 必须参数化
| 层 | 可复用（保持稳定） | 市场特定（参数/插件） |
|---|---|---|
| 市场/标的 | RIC 构造/解析、market_id、currency、timezone、上市地/ISIN | 结算周期、ex/record 规则、审批制度、频率、报价单位、财年、股份类别/ADR |
| 发现 | robots 合规、来源分级 T1/T2/T3、窗口/去重、证据文档模型 | 交易所/监管适配器、搜索 API/HTML/PDF/XBRL、语言、发行人 IR/Q4、反爬/阻断替代 |
| 抽取 | URL+quote 绑定、金额/日期/角色校验、stale/冲突守门 | 语言词表/日期数字格式、pence/cents、AGM/提案/最终、interim/final、多币种、ADR/dual-listing |
| 分类/核实 | LLM 分类仲裁、全局核实、quote-role 守门、mini/sol 策略 | 非英语/AGM 长文档下 LLM 占比提高；本地语言 prompt/输出规范；翻译仅用于展示/校验 |
| GT/评测 | 公告时 vs 确认/晚披露、字段级评分、provenance、holdout | 事件生命周期、proposed/final、listing vs issuer、frequency/period、ex-date 规则校验、双语/多市场分桶 |
| 运行 | 账本、快照、webapp/ops、回归、成本/token | 每市场来源健康、T2 有无、语言/币种、波次与优先级 |

## 2. 七个结构性差异（含一手依据）
### 2.1 结算周期与 ex/record 相对关系（最容易被忽略）
| 类型 | 市场 | ex 相对 record | 依据 |
|---|---|---|---|
| **T+1，ex=record** | US、CA | 0（同日） | FINRA Rule 11140（T+1 下 ex-dividend date = record date，若 record 为营业日）[FINRA 24-04](https://www.finra.org/rules-guidance/notices/24-04)；TSX/TMX 2024-05 T+1 后 ex-date 与 record 同日（TMX 通知；加拿大试点 19/19 TMX ex=record 实证） |
| **T+2，ex=record−1 个营业日** | AU、NZ、HK、SG、JP、UK（2027-10-11 前）、IE、FR、NL、BE、PT、NO、DE、AT、CH、IT、ES、SE、DK、FI | −1 | ASX Appendix 3A（ex = record 前 1 营业日）[ASX App 3A](https://www.asx.com.au/content/dam/asx/rules-guidance-notes-waivers/asx-listing-rules/appendices/Appendix_03A.pdf)；NZX 公告（record 前 1 营业日）；HKEX 2024 指引（T+2 下一般 record 前 1 营业日除净）[HKEX](https://www.hkex.com.hk/-/media/HKEX-Market/Listing/Rules-and-Guidance/Archive/Other-Guidance-Materials-for-Listed-Issuers/f_div_20240510_c.pdf)；日本 権利落ち日=基準日 1 営業日前[日本金融財政事情研究会](https://www.j-flec.go.jp/links/jikan/word/048.html) & [TSE 规则](http://www.tse.or.jp/english/rules/regulations/b7gje600000044tu-att/enforcement_rules_for_business_regulations.pdf)；LSE 2027 股息时间表（T+2 ex=record−1；**2027-10-11 起 T+1 后 ex=record 同日**）[LSE](https://docs.londonstockexchange.com/sites/default/files/documents/dividend-procedure-timetable-2027.pdf)；Euronext Vade Mecum（T+2，record=ex+1 营业日）[Euronext](https://www.euronext.com/sites/default/files/2026-04/vade-mecum_2026.pdf)；SIX（通常 ex 为 record 前 1 交易日）[SIX](https://www.six-group.com/de/investing/education/investment-knowledge/articles/dividends.html)；SGX T+2 ex=record 前 1 市场日 |
| **T+2，ex=record−2 个营业日** | ZA、TW、KR（年末/簿闭） | −2 | JSE 公司行动时间表（D−2 除权、D 登记）[JSE](https://www.jse.co.za/sites/default/files/media/documents/2019-09/Schedule%202%20Form%20H.pdf)；TWSE 投资人教育（停止过户首日往前 2 营业日为除权息交易日）[TWSE](https://investoredu.twse.com.tw/pages/TWSE_InvestmentQA.aspx)；KRX 年终（book closure 前）与 2026 年 12/29 除息示例[KRX](https://global.krx.co.kr/contents/GLB/06/0602/0602010204/GLB0602010204T1.jsp) |
- 例外/边界：HK book close 可导致"两个除净日/特别安排"；KR 年末/簿闭特殊；UK 2027-10 切换 T+1；EU/CH 也在讨论 T+1（需按生效日参数化）；US OTC Pink 无交易所统一规则；ADR 的 ex-date 由交易所/存托行规则决定。
- **对系统的影响**：校验器应比较 ex/record 差值 vs 市场期望（允许 per-notice 例外）；不能再用加拿大观察"ex=record"去反推 record；GT 要同时存 ex、record、来源与规则类型。

### 2.2 审批生命周期："公告"不等于"最终"
- **board-declared 为主**：US、CA、AU/NZ（通常董事会宣告；AU 需留意 final 是否需批准）、部分 ZA。宣布日=董事会决议/新闻稿，金额、record、pay 同期给出。
- **AGM 批准为主**：UK/IE 的 final（interim 由董事会）、EU 的年度股息（interim 可由董事会/授权）、JP（final 经 AGM，interim 董事会/章程）、KR（AGM）、TW（AGM）、HK/SG 的 final（interim 董事会）。
- **一手例子**：UK FCA NSM：`final dividend ... subject to approval by shareholders at the AGM on 23 July 2026 ... paid 14 August 2026 to shareholders on register at 10 July 2026`（final 与 AGM 绑定）[FCA NSM](https://data.fca.org.uk/artefacts/NSM/RNS/c97c8495-94d5-4bdf-9821-dbc0621c54b6.html)；France ARGAN：按 2026-11-20 股东大会第二号决议派发 €11 特别分配，ex-date 2026-12-14；Japan F-1：year-end/interim record dates 为 3/31、9/30，且"record date precedes the date of determination of the amount"；Germany Hamborner AGM 6/3，**technical record date 5/27 是参会登记日、不是股息 record date**，派息 6/8。
- **对系统的影响**：
  * GT 事件应有 `announcement_date`（首次公开披露）、`approval_date`（AGM/董事会最终批准）、`amount_proposed`/`amount_final`、`period_type`（interim/final/special/annual）、`approval_required`、`status`（proposed/approved/paid）。
  * 评测应分两层：公告时可知（提案/宣告）vs 确认/最终（AGM 批准后），类似现有 PIT 的"公告字段 vs 确认字段"；否则会把"后来才定/才批"的字段当成公告时答案，造成假难度或假高分。
  * 抽取要识别 `proposed`, `subject to approval`, `approved by shareholders`, `AGM`, `interim`, `final`, `technical record date`；不要把 AGM 参会登记日当股息 record date。

### 2.3 股息频率/期间：**发行人和期间属性，不是市场常数**
- 典型：US/CA 多为季度（REITs 月度、特殊股息）；UK/IE 多为半年度（interim+final，部分大公司季度）；AU/NZ 半年度（部分季度）；EU 多为年度（部分 interim/季度）；Nordics 年度/季度混合；JP 年度+中期（部分季度）；KR 年度+中期；TW 年度（部分中期/半年）；HK 半年（interim+final，部分季度）；SG 半年/季度；ZA 年度+中期。
- 财年差异：US/CA 各异；UK 常见 3 月/12 月；EU 12 月；JP 3 月（部分 12 月）；KR/TW 12 月；AU 6 月（银行 9 月）；NZ 3/6 月；HK 12/3 月；SG 12 月；ZA 2/9 月。
- **对系统的影响**：窗口与 task 设计不能用固定"季度"；GT 要 `frequency`+`period_type`+`fiscal_year_end`；同一公司一年可能 2–4 笔（UK interim+final；JP interim+year-end）；"current-period" 需明确指下一笔/最近一笔/某财年。

### 2.4 币种、报价单位、金额口径
- **GBp/pence**：LSE 报价常以 GBp（便士）计，股息可能以 pence 宣告（如 "10.5p"）或 USD 宣告；系统必须区分 `GBP` vs `GBp` 并归一（1 GBP = 100p）。
- **USD 宣告的非美公司**：BHP（USD）、Shell（USD，可选 GBP/EUR/HKD 等）、HSBC（USD/GBP/HKD）、Equinor（常 USD）、WCN（USD）；GT `currency` 必须是**宣告币种**，不是市场主币种（我们已在 WCN/ABX/AEM/NTR/TFII/WPM/… 发现并修正）。
- **整数货币**：JPY、KRW（无小数）；TWD 可能两位小数；HKD/SGD/ZAR/CHF/EUR/GBP/CAD/AUD/NZD 有小数；cents/pence/¢ 措辞需解析。
- **毛 vs 净**：GT 应记录毛宣告额；预提税（US/CA/EU/JP/KR/TW/ZA 等）、franking/imputation credits（AU/NZ）、ADR 费用/ratio（TSM 等）另列，不得混入 amount。
- **多币种选择/DRIP/scrip**：Shell/HSBC 等可多币种；ES 银行/公用事业常见 scrip；HK/JP 可能以股代息/股票股利；需要 `payment_form`（cash/stock/scrip/DRIP）与 `election_currency`。

### 2.5 多上市、ADR、股份类别：按 listing 建事件，按 issuer 归组
- 例：BHP.AX / BHP.L（dual-listed；USD 股息；各地 ex/record/pay 时间表独立）；SHEL.L / SHEL.AS（GBp vs EUR 报价，USD 股息）；HSBA.L / 0005.HK（GBp vs HKD，USD 股息，香港另有除净/簿闭安排）；RY.TO / RY.N（同一 CAD 股息，NYSE 以 USD 支付/换算）；TSM.N ADR vs 2330.TW（ADR ratio 1:5，费用；TWD vs USD，ex/record 不同）；NPN.J / Prosus（分拆后独立上市）。
- 股份类别：VOLV-B.ST、ATCO-A.ST、NOVO-B.CO、KR 优先股（005935.KS）、IT 储蓄股、HK 不同股票代码/人民币柜台。
- **对系统的影响**：`event_id` 同时带 `issuer_id`（ISIN/LEI）和 `listing_id`（RIC/venue）；同一经济事件可生成多个 listing 事件（各币种/日期/来源），但评测与计数按 issuer 去重；ADR 需 `ratio`/`fees`/`underlying_ric`；任务输入应明确"RIC/上市地"还是"发行人"。

### 2.6 语言、文档形态与日期/数字格式
- 语言：JP（ja）、KR（ko）、TW（zh）、HK（zh/en）、FR（fr）、DE/AT（de）、CH（de/fr/it/en）、BE（nl/fr/de）、IT（it）、ES（es）、PT（pt）、SE（sv）、DK（da）、FI（fi/sv）、NO（no）；CA（en/fr）。
- 文档形态：交易所公告 HTML/PDF、监管 XBRL/iXBRL（US/CA/EU ESEF/JP EDINET/KR DART/TW MOPS）、AGM 通知、年度报告；文本常在 PDF 表格/栏中（BN/GWO/TOU 已有先例需结构化 lead）。
- 日期/数字：欧洲 `dd/mm/yyyy`、`1.234,56`、`1,47 €`；日本 `2026年11月4日`、`1株当たり`；韩国 `주당`、`원`；中文 `每股`、`港元`；英文 `1,234.56`。
- **对系统的影响**：不能靠英文 regex + 英文日期/数字；需要 locale normalizer 或 LLM-first + 结构化 schema；quote 保留原文，另存 canonical 值/翻译。

### 2.7 来源可得性、格式与 T2
- 首轮 robots 探测：21/25 市场有可达 T1；**DK/FI/GB/TW 无**（Nasdaq Nordic/LSE/FCA/TWSE/MOPS/FSC 阻断）；6 个候选 URL 需修正（ASX 404、HKEX 302、Bundesanzeiger 302、CNMV 302、NZ FMA 403、JSE 403）；部分"可达"只是监管主页（AT/AU/KR/SG/ZA/SE/NL）。
- 重要来源形态：ASX Appendix 3A.1（结构化的股息公告表）；HKEXnews（公告检索/PDF）；NZX 公告；DART（韩国披露）；EDINET/JPX（日本）；Euronext/Borsa/BME/SIX/Deutsche Börse；发行人 IR/Q4（多平台）作为 T3 兜底；RNS（UK）需找官方替代（FCA NSM data / 发行人 IR）。
- **T2**：目前只有加拿大 TMX；其他市场要么接入官方/授权行情或公司行动日历，要么只用 T1/T3 + 市场规则校验；指标必须两份：**带 T2 / 不带 T2**（加拿大 no-TMX 消融 25/37 vs 37/37 是警示）。

### 2.8 其他公司行动（后续扩展）
- 并购/要约：US SEC 8-K/Proxy/Form 10；UK Takeover Code Rule 2.7/scheme of arrangement；EU MAR/merged documents；JP TOB/EDINET；KR DART/KRX；TW MOPS/公開收購；HK Takeovers Code；AU ASX/schemes；ZA JSE schemes。
- 拆股/分拆/供股/回购：US/CA 8-K/6-K；UK RNS/circular；EU/Asia 需本地公告 + AGM 批准；ex-date 规则同股息逻辑（T+1/T+2 影响除权日）；股票股利在 TW/HK 常见。
- 建议：先以现金股息为统一跨市场任务，再按"事件生命周期/审批/除权规则"复用同一套市场适配器。

## 3. 每市场怎么做（playbook）
完整表见 `data/markets/market-playbooks.csv`（25 行，含 settlement、ex-record offset、approval、typical frequency、sources、T1 探测状态、quote unit、traps、adapter、priority）；`data/markets/markets.json` 已同步这些字段。
| 市场 | ex/record | 审批 | 典型频率 | 首选来源 | 关键陷阱 | 优先级 |
|---|---|---|---|---|---|---|
| US | 0 (T+1) | board | 季度 | SEC EDGAR + 交易所规则 | ADR/OTC、special、T+1 | pilot |
| CA | 0 (T+1) | board | 季度 | SEC + TMX + IR/Q4 | ex=record（T+1）、USD 宣告、双语 | pilot |
| GB | −1（2027-10 后 0） | final AGM / interim board | 半年度 | 发行人 IR/RNS + FCA NSM | GBp/pence、AGM、dual listing、LSE 阻断 | 1 |
| AU | −1 | board（verify） | 半年度 | ASX 3A.1 + IR | ASX URL、USD（BHP）、franking、dual | 1 |
| HK | −1 | final AGM / interim board | 半年度 | HKEXnews + IR | 中文/英文、book close、USD/CNY、dual counter | 1 |
| NZ | −1 | board | 半年度 | NZX + IR | 小市场、imputation | 1 |
| IE | −1 | final AGM / interim board | 半年度 | Euronext Dublin + IR | MIC、AGM | 1 |
| SG | −1 | final AGM / interim board | 半年度/季度 | 发行人 IR/Q4（SGXNet 阻断） | SGXNet 阻断、CDP | 1 |
| ZA | −2 | board（verify） | 年度/中期 | 发行人 IR/SENS | JSE 403、ex=D−2、dividend tax | 1 |
| FR | −1 | AGM / interim board | 年度+中期 | Euronext/AMF + IR | AGM、proposed vs final、法语 | 2 |
| DE | −1 | AGM | 年度 | DB/BaFin + IR | technical record ≠ dividend record、德语 | 2 |
| AT | −1 | AGM | 年度 | FMA + IR（Wiener 阻断） | 德语、AGM | 2 |
| CH | −1 | AGM | 年度 | SIX/FINMA + IR | 多语言、CHF、withholding | 2 |
| BE | −1 | AGM / interim board | 年度+中期 | Euronext Brussels + IR | NL/FR、coupon | 2 |
| NL | −1 | AGM / interim board | 年度+中期 | Euronext Amsterdam + IR | AFM 阻断、US 宣告 | 2 |
| IT | −1 | AGM / interim board | 年度+中期 | Borsa/1info + IR | 意大利语、储蓄股 | 2 |
| ES | −1 | AGM / interim board | 年度+中期 | BME + IR | scrip、西班牙语 | 2 |
| PT | −1 | AGM | 年度 | Euronext Lisbon/CMVM + IR | 葡语 | 2 |
| SE | −1 | AGM | 年度/季度 | 发行人 IR（Nasdaq Nordic 阻断） | A/B 类、瑞典语 | 2 |
| DK | −1 | AGM | 年度/半年/季度 | 发行人 IR/Q4 | 丹麦语、Nasdaq/监管阻断 | 2 |
| FI | −1 | AGM | 年度 | 发行人 IR/Q4 | 芬/瑞典语、阻断 | 2 |
| NO | −1 | AGM | 季度/年度 | Euronext Oslo + IR | 挪威语、USD（EQNR） | 2 |
| JP | −1 | AGM final / board interim | 年度+中期 | 发行人 IR/TDnet 替代/EDINET | 日语、record 先于金额、3 月财年、TDnet 阻断 | 3 |
| KR | −2（年末） | AGM | 年度+中期 | DART + IR | 韩语、12/31 record、ex~12/29、preferred | 3 |
| TW | −2 | AGM | 年度 | 发行人 IR（TWSE/MOPS 阻断） | 中文、cash+stock 捆绑、全部阻断 | 3 |

### 各波次策略
- **Wave 1（先做模板：AU + HK）**：
  * AU：修 ASX 公告 URL/接口 → 解析 Appendix 3A.1（金额/record/ex/pay/DRP/franking）→ 与 ASX 规则校验 ex=record−1；发行人 IR 兜底（BHP USD、franking）。
  * HK：HKEXnews 检索/公告解析（zh/en）→ 识别 interim/final/AGM、book close、ex=record−1、HKD/USD/CNY、dual counter；AGM 生命周期先用 issuer notice 确认。
  * 同步做 UK：RNS/FCA NSM 替代路径 + GBp/pence + AGM final；如 blocked 则 issuer IR + 标明来源受限。
- **Wave 2（欧洲）**：按语言分组（FR/NL/BE → DE/AT/CH → IT/ES/PT → Nordics），先做发行人有英文/双语公告的（大公司常见），用本地语言 LLM 抽取 + 原文 quote；AGM 生命周期标准化；Euroclear T+2 规则统一校验 ex=record−1。
- **Wave 3（亚洲）**：JP（EDINET/JPX + IR；日语，record/ex-rights，AGM/中期）、KR（DART + IR；韩语，12 月 record/ex）、TW（全阻断 → issuer IR/替代官方 API；中文，ex=record−2，AGM/股票股利）。
- **DK/FI/GB/TW 特殊**：先找官方替代（FCA NSM data、issuer IR/Q4、其他官方 API/公告镜像——仅官方/许可）；找不到就如实 blocked/partial，不用第三方新闻稿伪装 T1/T3。

## 4. 系统复用改造方案（建议）
### 4.1 市场注册表（已起步，继续扩展）
- 已有：`market_id`、exchanges/MIC、RIC suffixes、currency、timezone、languages、sources、settlement_cycle、ex_record_offset_business_days、approval_regime、typical_frequency、quote_unit_note、key_traps、adapter_strategy、priority。
- 建议再加：`fiscal_year_end_typical`、`withholding_tax`、`adr_supported`、`ex_date_rule`（rule ref/生效日）、`t1_probe_status`、`adapter_status`（not_started/in_progress/pilot/blocked）。

### 4.2 GT schema v2（在现有 `ca-gt.schema.json` 上扩展）
- 现有：market/RIC/ISIN/family/currency/language/announcement/ex/record/payment/amount/frequency/source_tier/evidence/quote/as_of/verification/robots/extraction_method。
- 新增建议：`issuer_id`（ISIN/LEI）、`listing_id`（venue/RIC）、`period_type`（interim/final/special/annual）、`approval_required`、`approval_date`、`amount_proposed`、`amount_final`、`declared_unit`（GBP/GBp/USD/JPY…）、`payment_form`（cash/stock/scrip/DRIP）、`election_currency`、`adr_ratio`/`adr_fee`、`ex_date_rule`（observed/expected offset）、`announcement_source`（board/AGM/exchange/issuer）、`source_quote_language`、`translation`、`event_status`（proposed/approved/paid）。
- 角色契约：把"公告时可知（proposed/first announcement）"与"确认（AGM approved/final amount/confirmation）"分开评分；ex-date/record/pay 按市场规则校验（允许簿闭例外）。

### 4.3 发现层：每市场一个 adapter（统一接口）
```python
class MarketAdapter:
    def list_documents(self, *, ric_or_issuer, date_from, date_to) -> list[DocRef]: ...
    def fetch_document(self, ref) -> EvidenceDoc: ...  # T1/T2/T3, language, published, url, raw text/PDF
```
- 首批实现：`SecEdgarAdapter`（US/CA cross-listed）、`AsxAdapter`（3A.1+announcements）、`HkexnewsAdapter`、`IssuerIrAdapter`（Q4/HTML/table/label，带 lead 配置）、`TmxQuoteAdapter`（CA T2）；后续 `NzxAdapter`、`LsegRnsAdapter/Issuer`、`EuronextAdapter`、`DartAdapter`、`EdinetJpxAdapter`、`TwseAlt/Issuer`。
- 每个 adapter 必须记录：robots_ok、http/status、语言、文档类型、发布时间、原文链接、提取器版本。
- T2 可选注入：有则交叉校验，无则只做 T1/T3 + 规则校验；报告中区分。

### 4.4 抽取/核实层
- **规则包**：每语言 `date/number/currency` 规范化；`declared/proposed/approved/interim/final/special`、`ex/record/pay`、`AGM`、`pence/cents/percentage`、`per share/per unit`、`subject to approval`、`technical record date` 词表；ex/record 偏移校验。
- **LLM**：非英语/AGM 市场以 LLM 抽取为主（结构化 schema + 原文 quote + 翻译仅展示/校验）；仍保留确定性校验（日期顺序、ex/record 规则、金额范围、币种一致性、同事件跨上市一致性）。输出 canonical 字段，quote 保留原语言。
- **实体/上市**：ISIN/LEI 归组；ADR ratio/fees；dual-listed 分别取各自 timetable；class 级别 RIC。

### 4.5 评测/运营
- 每市场指标：覆盖率（3 seed → 10+）、amount/currency/frequency/announcement/ex/record/pay/AGM 状态准确率、T2 有无、规则 vs LLM、语言/双上市/ADR/AGM 陷阱分桶、来源 tier 占比、blocked 率、成本/时延、LLM 纠正率。
- 验证设计：双语同一事件；proposed vs final；ex/record 规则；无 T2 消融；下一期前瞻 holdout；独立 GT 构造；禁止把同源解析当独立验证。

## 5. 风险与待决策
1. **T2 数据**：无授权行情时，接受"T1/T3-only 指标"还是采购交易所/数据商？决定每市场成本与准确率上限。
2. **GT 粒度**：listing-level（RIC/venue）还是 issuer-level（ISIN）为基准？建议双轨：listing 事件 + issuer 归组去重。
3. **"公告日"定义**：首次公开披露（董事会/业绩/AGM 通知）vs AGM 批准 vs 交易所公告；建议统一为"首次公开披露"，另记 approval/status。
4. **robots 阻断市场**：接受 issuer IR/Q4 为 T3 主源并标 blocked 的 T1，还是等官方 API/许可？不用第三方稿件冒充首方。
5. **语言投入**：先做英语/双语（AU/NZ/SG/ZA/IE/HK/UK/CA/US），还是直接上欧/日韩台？建议 Wave 1 后按收益排序。
6. **范围**：先现金股息，还是同步拆股/并购/分拆？后者审批/法律文件差异更大，建议分阶段。
7. **合规/ToS**：交易所页面 robots/条款、PDF 抓取、数据再分发；需逐市场确认。

## 6. 建议下一步（P1）
1. 按 playbook 实施 **AU + HK** 模板（发现 adapter → 3 家种子 GT → runner → 指标/消融/双语）；同时做 **UK** 替代来源探测（FCA NSM data/issuer IR）。
2. 把 `ca-gt.schema.json` 升级 v2（proposed/final、period_type、listing/issuer、quote unit、ex-date rule）；改 GT 示例 & 测试。
3. 修复 6 个来源 URL + 寻找 DK/FI/GB/TW 官方替代；更新 source-health/tracker。
4. 以 playbook 为输入，逐市场填 GT（每市场 3 → 10+ 家），并按本报告 4.5 出 per-market 指标。
5. 继续记录"带 T2 / 无 T2"和"规则 / LLM"两套对比；在 webapp/ops 增加 market/currency/frequency/approval 维度。


## 8. 试点验证后的修正（2026-12-16，AU + HK 6 事件 + UK 源探测）
1. **HK ex/record 例外已验证**：默认 −1bd 只适用于无簿闭的 HSBC（ex 11-05 / record 11-06）；China Mobile 2026 interim 为 ex 08-25 / record 08-31（**4bd**，book close 08-27..31）；SHK final 为 ex 11-10 / record 11-12（**2bd**，book close 11-12）。必须用公告 ex-date，不能从 record 反推；GT 设 `ex_record_exception=true`，校验器仅告警。
2. **AU T1 可行**：ASX 官方股息表（`/asx/v2/markets/dividends.do`）可读并给出 ex/record/pay/type/franking/Further info；ASX 元数据给公告日；ASX Appendix 3A.1 PDF 被 terms interstitial 拦截（未自动接受）；BHP IR 被 Akamai 阻断 → SEC 6-K/20-F；**BHP 的 ASX "Div Amount 99c" 是 USD 宣告额，不是 AUD**。
3. **HK T1 可行**：HKEXnews `titleSearchServlet.do` + EF001/EF002 结构化股息表单，直接给宣告币种、ex/record/pay、AGM approval、book close、default/alternative currency；年度业绩/AGM poll PDF 需 PDFKit fallback（无 ToUnicode）。
4. **AGM 生命周期已验证**：SHK 2026-09-10 建议 → 2026-11-05 AGM 通过 → 11-19 派发；HSBC/China Mobile 为 board/directors 批准（HKEX form `Date of shareholders' approval: Not applicable`）→ "首次披露 + approval/status" 口径可行；更新/汇率公告保留原公告日（HSBC 7 Dec、CM 14 Aug）。
5. **币种**：HSBC 宣告 USD 0.10 / HK register HKD 0.783194 / GBP 0.076926 / ADS USD 0.50；China Mobile 宣告 RMB 2.51 / HK default HKD 2.9003；BHP USD 0.99；SHK HKD 2.93；CBA AUD 2.70；WBC AUD 0.77。
6. **T1/T3-only 结果**：full 6/6、T1-only 6/6、T1_EXCHANGE-only 6/6、T3-only 2/6（CBA/WBC）；无 T2、无 LLM（429）；6 事件为开发集，非 holdout。
7. **UK 修正**：之前 GB `robots_blocked` 实为 Python TLS 证书校验失败（Sectigo R46 缺失），不是 robots 政策；FCA NSM artefacts 可读（robots allow，但 FAQ 禁止程序化搜索 API，仅 UI/CSV）；LSE RNS 文章页可达（terms 审核；apidata 搜索 403）；HSBC IR 可读、Shell `.model.json` 可读、Unilever IR 403。GB 不是 0 可达 T1，应在修 CA bundle 后重探。

## 7. 主要参考
- FINRA Rule 11140 T+1 修订：[FINRA 24-04](https://www.finra.org/rules-guidance/notices/24-04)
- LSE Dividend Procedure Timetable 2027（T+2→T+1 生效日）：[PDF](https://docs.londonstockexchange.com/sites/default/files/documents/dividend-procedure-timetable-2027.pdf)
- Euronext Vade Mecum 2026（ex/record）：[PDF](https://www.euronext.com/sites/default/files/2026-04/vade-mecum_2026.pdf)
- ASX Appendix 3A（ex=record−1）与 3A.1（通知模板）：[3A](https://www.asx.com.au/content/dam/asx/rules-guidance-notes-waivers/asx-listing-rules/appendices/Appendix_03A.pdf)、[3A.1](https://www2.asx.com.au/content/dam/asx/about/regulations/public-consultations/2020/annexure-c-appendix-3a-1.pdf)；[ASX T+2 brochure](https://www.asx.com.au/documents/settlement/T2-brochure.pdf)
- HKEX 发行人分派指引（T+2 除净/记录）：[PDF](https://www.hkex.com.hk/-/media/HKEX-Market/Listing/Rules-and-Guidance/Archive/Other-Guidance-Materials-for-Listed-Issuers/f_div_20240510_c.pdf)
- JSE 公司行动时间表（D−2/D）：[PDF](https://www.jse.co.za/sites/default/files/media/documents/2019-09/Schedule%202%20Form%20H.pdf)
- SIX 股息日期说明：[SIX](https://www.six-group.com/de/investing/education/investment-knowledge/articles/dividends.html)
- TWSE 除权息问答：[TWSE](https://investoredu.twse.com.tw/pages/TWSE_InvestmentQA.aspx)
- 日本权利落ち日说明：[J-FLEC](https://www.j-flec.go.jp/links/jikan/word/048.html)；TSE 业务规则：[TSE](http://www.tse.or.jp/english/rules/regulations/b7gje600000044tu-att/enforcement_rules_for_business_regulations.pdf)
- KRX 除息说明：[KRX Global](https://global.krx.co.kr/contents/GLB/06/0602/0602010204/GLB0602010204T1.jsp)
- UK FCA NSM 示例（final 需 AGM）：[FCA NSM](https://data.fca.org.uk/artefacts/NSM/RNS/c97c8495-94d5-4bdf-9821-dbc0621c54b6.html)
- 日本 record date/AGM 说明（F-1 摘录）：[SEC F-1](https://content-archive.fast-edgar.com/20260212/A822QQ2CZZ2ROZZZ27922ZYMA8N9YZ22Z282/index.html#50)
- 德国 AGM technical record date 示例：[Hamborner REIT AGM PDF](https://www.hauptversammlung.de/fileadmin/public/user_upload/HAMBORNER_TO26.pdf)
- 新加坡 T+2 ex/record 说明（二级，待官方复核）：[Syfe](https://www.syfe.com/magazine/ex-dividend-and-record-dates-singapore/)

## 9. 全市场 T1–T3 可达性补充研究（2026-12-16，EU-13 + APAC-7 + UK）
> 完整规划与逐市场路径见 `docs/t1-t3-market-feasibility.md` 与 `data/markets/t1-t3-playbook.csv`。要点：
1. **T1 必须拆成 T1-F（filing）与 T1-D（exchange structured data）**：ASX 官方股息表、Borsa Italiana 股息表、NZX dividends table、TWSE OpenAPI 是 T1-D（行为近似答案表）；不能与 T1-F 混报。T2 仍仅 CA TMX 验证。
2. **新发现的可行 T1-F/T1-D**：IE Euronext Dublin OAM API（免费、无 key、已见股息公告）；FR AMF OAM API（无 key、含 PDF/ISIN/LEI）；IT Borsa per-ISIN 股息表（T1-D，Div. Cda/Div. Ass.）+ 1info；TW TWSE OpenAPI（T1-D/T1-F-lite；MOPS 仍 blocked；pay date 需 material/IR）；KR OpenDART 免费 key；NZ NZX dividends table（T1-D）。
3. **纠正**：TW 不是全阻断（TWSE OpenAPI 免费可用）；IE 有现成 T1-F API；GB 是 TLS 问题不是 robots；FCA NSM artefacts 可读但搜索 API 受限（UI/CSV only）；AT/SE/DK/FI/SG/ZA/JP 的公开 T1-F 发现被阻断/付费/robots 禁止 → T3-first 或采购授权（TDnet API/J-Quants Pro/SGXNet/JSE CA）。
4. **T3 阻断**：TTE、ALV、ASML、BNP、NESN、IBE、ERIC-B、ORSTED、NOKIA、DNB、AIB、OCBC、FSR、TSMC 等发行人的 IR 被 Cloudflare/Akamai/robots 拦截；BE/AT/IT/PT/NO（部分）/HK/JP/NZ 种子 IR 较可读。
5. **建议英文市场优先**：IE（T1-F OAM）→ GB（NSM/LSE+T3）→ AU（T1-D+T3，或申请 ASX 授权）→ NZ（T1-D+T3）→ SG/ZA（T3-first 或授权）；之后 FR（T1-F API）与 IT（T1-D+T3）作为欧洲模板，TW（T1-D OpenAPI）、KR（OpenDART key）、JP（T3/付费 TDnet）。
6. **主指标口径建议**：同时报 `T1-F-only`、`T1-F+T3`、`T1-F+T1-D`、`T3-only`，T2 默认关闭；对 T1-F blocked 市场明确标 T3-first，不把 T3 冒充 T1。
