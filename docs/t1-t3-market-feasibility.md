# T1–T3 每个市场怎么走得通（25 市场证据分层规划）— 2026-12-16

> 目的：在扩到 25 个市场前，先把"每个市场用哪一层证据、哪条路径、如何验收"定清楚。配套表：`data/markets/t1-t3-playbook.csv`（25 行逐市场）、`data/markets/t1-t3-source-health.json`（端点/探测状态）。
> 依据：2026-12-16 的轻量 live probes（robots 合规、无绕过、不执行 JS）：AU/HK 试点（root）、UK 专探、EU-13 专探、APAC-7 专探；以及既有 `source-health.json`、`english-pilot-source-health.json`。端点/状态可能随站点改版变化，建 adapter 时需复核。

## 0. 先把"T1"拆开：T1-F vs T1-D（关键）
| 层 | 定义 | 例子 | 在评测中的角色 |
|---|---|---|---|
| **T1-F（filing / 公告）** | 交易所/监管的正式披露文件或公告（PDF/HTML/XBRL/结构化表单） | ASX Appendix 3A.1、HKEX EF001/EF002、SEC 6-K/8-K、FCA NSM/LSE RNS、Euronext OAM、1info、CNMV、DART/OpenDART、TWSE material announcements | **主证据**：从披露文件抽取，必须 URL+原文 quote |
| **T1-D（exchange structured data）** | 交易所官方结构化股息/公司行动表或 OpenAPI（直接列 amount/ex/record/pay/type） | ASX official dividends table、Borsa Italiana per-ISIN dividend table、NZX dividends table、TWSE OpenAPI dividend/ex-rights | **结构化交叉/补充**；行为接近"答案表"，**不能冒充 filing 抽取**；单独报指标 |
| **T2（quote / market data）** | 行情/当前股息提示（quote, dividend amount/pay/ex hint） | TMX GraphQL（CA，已验证）；其他市场多为授权数据 | **可选增强**；默认关闭；必须与 T1/T3-only 分开报（加拿大 no-TMX 消融：37/37→25/37） |
| **T3（issuer IR / Q4 / lead）** | 发行人 IR 页、Q4 feed、官方 lead 表 | CBA/WBC IR、HSBC IR、China Mobile IR、SHKP IR；加拿大 IR/Q4/leads | **兜底/佐证**：T1-F 不可得时作主源，但必须标 T3 并记录"T1-F blocked" |

**"T1–T3 走得通"的验收门（每市场至少 3 家种子）**
- **G1 发现**：给定 RIC+ticker/日期，官方渠道能定位到该笔股息公告/表单（无需 GT 提示）。
- **G2 合规访问**：robots/条款允许、无 WAF 绕过；TLS/API key/表单 POST 可用。
- **G3 解析**：抽到 amount/currency/ex/record/pay（+announcement/period/frequency/approval/status），且**原文 quote 精确匹配**。
- **G4 交叉**：第二个独立来源（T1-F↔T3 或 T1-F↔T1-D/T2）一致；差异/例外可解释（book close、多币种、AGM）。
- **G5 固化**：GT v2 + runner + 消融 + 测试 + 报告；不把 T3 伪装成 T1-F、不把 T1-D 伪装成 filing。

**路径分类**
- **A（T1-F first）**：T1-F 可合规发现+抽取；T1-D/T3 佐证。
- **A-key**：T1-F 可走，但需要免费监管 API key（如 OpenDART）。
- **B（T1-F 部分 / T1-D / T3 组合）**：T1-F 受 terms/TLS/JS/POST 限制；用 T1-D 或 T3 补足，或需授权解锁 T1-F。
- **C（T3-first，T1-F 阻断/付费）**：T1-F 不可公开合规获得；先用发行人 IR/Q4，标"T1-F blocked"；若后续付费/授权再升级。

## 1. 25 市场路径总表（详细见 CSV）
| 市场 | Wave | 路径 | T1-F（filing/公告） | T1-D / T2 | T3（发行人） | 下一步 gate |
|---|---|---|---|---|---|---|
| US | 0 | **A** | SEC EDGAR 8-K/6-K + IR（已验证） | T2 无（交易所规则）；T1-D 无 | IR/Q4/SEC 6-K（强） | 维持；补 currency/frequency |
| CA | 0 | **A** | SEC 6-K/40-F（已验证）；SEDAR+ blocked | **T2 TMX 已验证**；T1-D 无 | IR/Q4/leads（46/46 强） | 扩到 40 家；T2 分报 |
| AU | 1 | **B（T1-D+T3）** | ASX 3A.1 PDF **terms-gated**；公告元数据可读 | **T1-D ASX 官方股息表**（已验证） | CBA/WBC IR 可读；BHP IR 403→SEC | 决定 ASX 授权（纯 T1-F）vs 接受 T1-D/T3 口径 |
| HK | 1 | **A** | HKEXnews 搜索 + EF001/EF002（已验证 3/3） | T1-D/T2 无 | HSBC/CM/SHK IR（强） | 扩到 10+ 家；中文/人民币柜台 |
| GB | 1 | **B（T1-F restricted+T3）** | **FCA NSM artefacts** 可读（搜索 API 受限，UI/CSV）；**LSE RNS 文章页**可达（TLS 修复+条款审核） | T1-D/T2 无（apidata 403） | HSBC/Shell IR 可读；Unilever IR 403 | 修 CA bundle；UK 试点（Shell/HSBC；Unilever blocked） |
| IE | 1 | **A** | **Euronext Dublin OAM API**（JSON 列表+PDF；免费无 key；已验证出公告） | T1-D/T2 授权 | AIB 403、BIRG 不可达、KRZ 200（部分） | 建 OAM adapter + 3 seed GT（**最快 T1-F 新战场**） |
| NZ | 1 | **B（T1-D+T3）** | NZX 公告仅 last-200/detail；附件 PDF 在 api.nzx.com（robots disallow） | **T1-D NZX dividends table**（已验证） | FBU/MEL/SPK IR 3/3 | 建 NZX 股息表+T3 试点；申请附件权限 |
| SG | 1 | **C（T3-first）** | SGXNet 发现页 JS shell；api.sgx.com 403；detail links.sgx.com 结构化但需已知 key | 无免费；SGXNews 授权 | DBS/Singtel IR 可读；OCBC 403 | T3-first D05/Z74（O39 blocked）；决定 SGX 授权 |
| ZA | 1 | **C（T3-first）** | JSE SENS/Cloudflare 403；sens.jse.co.za auth；无公开 API | 无免费；JSE CA 授权 | Naspers/Sasol IR 可读；FSR WAF | T3-first NPN/SOL；决定 JSE 授权或标 T1 blocked |
| FR | 2 | **A** | **AMF OAM API**（info-financiere.gouv.fr ODS v2.0；免费无 key；含 PDF/ISIN/LEI/标题/日期） | T1-D/T2 授权；Euronext cash-notices WAF | SAN 200；TTE/BNP blocked | 建 AMF adapter + Euronext per-ISIN；3 seeds |
| NL | 2 | **B（T1-F list+T3）** | Euronext Amsterdam company-news/per-ISIN 列表（200；需过滤股息） | T1-D/T2 授权 | SHEL 200；ASML 403；ING 404 | 建 Euronext per-ISIN；3 seeds |
| BE | 2 | **B（T1-F list+T3）** | Euronext Brussels company-news/per-ISIN（200） | T1-D/T2 授权 | ABI/KBC/UCB 3/3 | 建 Euronext per-ISIN + T3；3 seeds |
| DE | 2 | **B（T1-F partial+T3）** | live.deutsche-boerse 公告 feed（EQS；200）+ Bundesanzeiger（AGM，JS/session）+ BaFin | T1-D/T2 授权（Xetra CA） | SIE/BAS 200；ALV 403 | 建 DB 公告 adapter + T3；验证股息过滤 |
| AT | 2 | **C（T3-first）** | Wiener Börse disclosures/news 404、robots 不稳；FMA Cloudflare 403 | 无免费股息表 | OMV/EBS/VOE 3/3 | T3-first（3/3）；后续重查 Wiener |
| CH | 2 | **C（T3-first，T1-F sparse）** | SIX Official Notices RSS（当前 0 股息项）；Equity Issuer News JS；SIX 说完整新闻在发行人 | 授权；无免费表 | ROG/ZURN 200；NESN 403 | T3-first + SIX notices 交叉；NESN blocked |
| IT | 2 | **B（T1-D+T3）** | 1info（JS/POST）+ Borsa 文档 + CONSOB | **T1-D Borsa per-ISIN 股息表**（免费、robots 允许；Div.Cda/Div.Ass.） | ENEL/ENI/ISP 3/3 | 建 Borsa T1-D + 1info/T3；**EU 最快 T1-D 试点** |
| ES | 2 | **B（T1-F POST+T3）** | CNMV hechos relevantes（ASP.NET POST/__VIEWSTATE）+ BME | BME bulletins/API robots-disallowed（不用） | SAN/ITX 200；IBE 403 | 建 CNMV 表单 adapter；处理 scrip；3 seeds |
| PT | 2 | **B（T1-F list+T3）** | Euronext Lisbon company-news/per-ISIN（200）；CMVM SPA | 授权 | EDP/GALP/JMT 3/3 | 建 Euronext per-ISIN + T3；3 seeds |
| SE | 2 | **C（T3-first）** | Nasdaq Nordic robots redirect（deny）；FI 仅监管 | 授权 | VOLV-B 200；ATCO-A 超时；ERIC-B 403 | T3-first；修 ATCO-A/ERIC-B 或授权 Nasdaq |
| DK | 2 | **C（T3-first）** | Nasdaq Copenhagen/Finanstilsynet blocked | 授权 | NOVO-B/DANSKE 200；ORSTED 403 | T3-first；ORSTED blocked；决定 Nasdaq 授权 |
| FI | 2 | **C（T3-first）** | Nasdaq Helsinki blocked；FIN-FSA 仅监管 | 授权 | FORTUM/UPM 200；NOKIA 403 | T3-first；NOKIA blocked；决定 Nasdaq 授权 |
| NO | 2 | **B（T1-F list+T3）** | Euronext Oslo company-news/per-ISIN（200）；Oslo Børs/NewsWeb robots soft-404 | 授权 | EQNR/TEL 200；DNB block | 建 Euronext Oslo per-ISIN + T3；3 seeds |
| JP | 3 | **C（T3-first / paid）** | TDnet robots `Disallow:/`（不抓）；合规 T1 = **付费 TDnet API**（JPY 70k/月~）或 J-Quants Pro；EDINET key 仅法定报告 | 授权；无免费 CA 表 | Toyota/MUFG/NTT 3/3 | T3-first 3 seeds；决定是否买 TDnet/J-Quants |
| KR | 3 | **A-key** | **OpenDART API**（免费 key；list/document/alotMatter；API 合约已验证；viewer/download robots-disallow） | KRX Open API 仅行情（无 CA） | Samsung/Shinhan 200；SK hynix newsroom | 申请免费 OpenDART key；建 T1-F adapter；3 seeds |
| TW | 3 | **B（T1-D+T3）** | MOPS blocked；**TWSE OpenAPI** material announcements（t187ap04_L）+ dividend（t187ap45_L）+ ex-rights（TWT48U_ALL/TWT49U） | **T1-D/T2 免费**（无 issuer/date 过滤，拉全表本地筛；pay date 需 material/IR） | CHT/FPG 200；TSMC 403 | 建 TWSE OpenAPI adapter + material/IR 补 pay date；3 seeds |
| US OTC Pink（备注） | — | 特殊 | 仅 SEC filer 有 T1-F；OTC Markets 披露 T3 | 无 | 发行人不一 | 初始不纳入；用 SEC/OTC Markets 并标 T3 |

> 路径计数：A=5（US/CA/HK/IE/FR）；A-key=1（KR）；B=11（AU/GB/NL/BE/DE/IT/ES/PT/NO/NZ/TW）；C=8（AT/CH/SE/DK/FI/SG/ZA/JP）。

## 2. 分区域说明（怎么做、为什么、坑）
### 北美（US/CA）
- **US**：T1-F=SEC EDGAR（8-K/6-K/10-Q/10-K）最成熟；T3=IR/Q4；T2 无/不需要。OTC Pink 例外：非 SEC 申报者无 T1-F，应单列。ADR/ADS 记 ratio/fees；T+1 ex=record。
- **CA**：SEC 6-K/40-F 覆盖跨市场申报者；SEDAR+ robots 阻断；T2 TMX 已验证（ex=record 因 T+1）；T3 IR/Q4/leads 强（非 SEC 公司主源）。继续扩 40 家；T2 消融分报。

### 英语市场（GB/IE/AU/NZ/SG/ZA + HK）
- **GB**：T1-F 不是没路，而是"**NSM artefacts + LSE RNS 文章页**"：FCA NSM 是官方监管档案（搜索 API 按 FAQ 不允许程序化，用 UI/CSV/预置 URL）；LSE 需修 CA 证书（TLS 失败非 robots）并过条款审核；T3 HSBC/Shell 可读、Unilever 403。**下一步 UK 试点**。
- **IE**：**T1-F 最快新战场**——Euronext Dublin OAM API 免费无 key，已探到 AIB/BIRG/KRZ 股息公告；OAM vs RIS 区分；final AGM、interim board；O39/IR 部分 blocked 由 OAM 补足。
- **AU**：T1-F 3A.1 被 ASX terms gate 拦；T1-D ASX 官方股息表可用（ex/record/pay/amount/franking）；BHP 有 SEC 6-K（T1-F）；CBA/WBC 靠 T1-D 或 T3。**需要你决定**：是否走 ASX 授权拿 3A.1（纯 T1-F），或接受 AU 用 T1-D/T3 口径并明确标注。
- **NZ**：T1-D NZX 股息表免费可用；T1-F 只有 last-200/detail，附件 PDF 在 api.nzx.com（robots disallow，不抓）；T3 3/3；先 T1-D+T3 试点，申请 NZX 附件许可。
- **HK**：T1-F 已验证（EF001/EF002 结构化表单）；book close 例外、AGM、USD/RMB 宣告；扩到中文版/人民币柜台/ADR。
- **SG**：T1-F 发现被 WAF/JS 挡；detail 页只有 key 才能定位；T3 2/3；要么 T3-first，要么买 SGXNet/SGXNews 授权。
- **ZA**：SENS/JSE Cloudflare/auth；T1-F 阻断；T3 NPN/SOL；要么 T3-first，要么买 JSE CA/SENS；注意 ex=record−2、20% 股息税、NPN/Prosus。

### 欧洲（EU-13）
- **T1-F 现成**：**FR（AMF OAM API，最强）**、**DE（live DB 公告 feed，部分；Bundesanzeiger 只 AGM）**、**ES（CNMV 表单 POST）**、**CH（仅 SIX notices RSS，金额仍需 T3）**、**Euronext 系（FR/NL/BE/PT/NO）per-ISIN press-release 列表**、**IT（1info JS/POST + Borsa 文档）**。
- **T1-D 免费现成**：**IT（Borsa per-ISIN 股息表：Div. Cda 提议 / Div. Ass. 批准 / currency / ex / pay）**——欧盟最干净的 T1-D 试点。
- **T2/T1-D 授权**：Euronext/DB/SIX/BME/Nasdaq 的 CA feed 均需授权；BME bulletins robots-disallowed（不可用）；Euronext cash-notices WAF 202（不可依赖）。
- **T3-first**：**AT**（Wiener 不稳/FMA Cloudflare）、**SE/DK/FI**（Nasdaq Nordic robots redirect/blocked）、部分 CH/NL/DE/ES 发行人 IR 被 Cloudflare/Akamai/robots 拦（TTE、ALV、ASML、BNP、NESN、IBE、ERIC-B、ORSTED、NOKIA、DNB）。
- **AGM 生命周期**：EU 年度股息普遍 AGM 批准（Borsa 的 Div. Cda/Div. Ass. 正是 proposed/approved）；interim 由董事会；T+2 ex=record−1；注意 DE 的 AGM technical record date 不是股息 record date。
- **建议顺序**：FR（T1-F API）→ IT（T1-D 表+T3 3/3）→ BE/PT/NL/NO（Euronext 列表+T3）→ ES（CNMV POST）→ DE（DB 公告+T3）→ CH/AT/SE/DK/FI（T3-first/授权）。

### 亚洲（JP/KR/TW + HK/SG）
- **KR**：**OpenDART 免费 key** 是 T1-F 正道（list/document/alotMatter；viewer/download robots disallow）；KRX Open API 只有行情；T3 补充；ex~record−2（年末）、AGM、优先股、15.4% 预提。**申请 key 即可推进**。
- **TW**：**TWSE OpenAPI 免费 T1-D/T1-F-lite**（t187ap45_L 股息、TWT48U_ALL ex、t187ap04_L 重大讯息）；MOPS 全文档 blocked；pay date 不在股息表→需 material/IR；民国日期、ex=record−2、现金+股票股利、AGM；TSMC IR 403；无 T2 hint（行情可作 T2 但不是股息提示）。
- **JP**：TDnet robots `Disallow:/`；合规 T1-F = **付费 TDnet API**（JPY 70k/月~）或 J-Quants Pro；EDINET 需 key 且仅法定报告；T3 3/3；先 T3-first，是否买 TDnet 需决策；日语、3 月财年、record 先于金额、ex-rights=record−1。
- **HK/SG** 见上（HK T1-F 已通；SG T3-first/授权）。

## 3. 英文市场优先推进顺序（结合"先英语市场"）
1. **IE（Euronext Dublin OAM API）**：免费无 key、T1-F 可发现→最快补强"纯 T1-F"路径；建议马上做 3 seed GT（AIB/BIRG/KRZ；OAM 已见公告）。
2. **GB**：修 CA bundle → NSM/LSE 条款审核 → Shell/HSBC 3 seed；Unilever 标 blocked；决定是否接受 NSM UI/CSV 辅助发现。
3. **AU**：做 T1-D+T3 扩展（10+ 家）；同时决定是否申请 ASX 3A.1 授权（拿纯 T1-F）。
4. **NZ**：NZX T1-D 表 + 3/3 IR 做 T1-D+T3 模板；申请附件权限。
5. **SG / ZA**：T3-first 试点（DBS/Singtel；Naspers/Sasol）或先谈 SGXNet/SENS 授权；若不授权，报告标"T1-F blocked"。
6. 之后：FR/IT 作为欧洲 T1-F/T1-D 模板；KR（OpenDART key）；TW（TWSE OpenAPI）；JP（T3-first 或买 TDnet）。

## 4. 需要你拍板的决策
1. **付费/授权 T1**：SG（SGXNet/SGXNews）、ZA（JSE SENS/CA）、JP（TDnet API JPY 70k/月 或 J-Quants Pro）、以及欧盟交易所 CA feed——买不买？不买则这些市场标 T3-first/T1-F blocked。
2. **免费 key**：KR OpenDART（建议申请）、JP EDINET（仅法定报告，价值有限）、KRX OpenAPI（仅行情）。
3. **条款/法律**：AU ASX 3A.1 条款（决定 AU 能否纯 T1-F）、LSE RNS/private-investor 条款、FCA NSM 搜索 API 许可（生产自动化）、Euronext OAM/列表使用条款。
4. **主指标口径**：报告 headline 用 **T1-F-only**（最严）还是 **T1-F+T1-D/T3**（覆盖优先）？建议同时报：`T1-F-only`、`T1-F+T3`、`T1-F+T1-D`、`T3-only`，并明确 T2 默认关闭。
5. **T1-F blocked 市场**：接受 T3-first（标 blocked）还是暂缓/只做 T3 明确标注的市场？
6. **T2**：继续坚持"默认关闭，仅 CA TMX 已验证；其余不采购/不掺入 headline"？

## 5. 参考/端点（节选，完整见 CSV 与 source-health JSON）
- 欧盟：AMF OAM API `https://www.info-financiere.gouv.fr/api/explore/v2.0/catalog/datasets/flux-amf-new-prod/records`；Euronext per-ISIN `https://live.euronext.com/en/listview/company-press-release/<ISIN>`；Borsa Italiana `https://www.borsaitaliana.it/borsa/quotazioni/azioni/elenco-completo-dividendi.html?isin=<ISIN>&mic=MTAA&lang=it`；CNMV `https://www.cnmv.es/portal/hr/busquedahr.aspx?lang=es`；SIX notices RSS `https://www.ser-ag.com/itf-data/official-notices/rss-en.xml`；Deutsche Börse `https://live.deutsche-boerse.com/nachrichten/announcements`。
- 英语/亚太：FCA NSM `https://data.fca.org.uk/artefacts/NSM/...`；LSE news `https://www.londonstockexchange.com/en/news`；IE OAM `https://direct.euronext.com/api/PublicAnnouncements/OAMs`；NZX dividends `https://www.nzx.com/markets/NZSX/dividends`；TWSE OpenAPI `https://openapi.twse.com.tw/v1/opendata/t187ap45_L`、`TWT48U_ALL`、`t187ap04_L`；OpenDART `https://opendart.fss.or.kr/api/list.json`（需 key）；TDnet API `https://www.jpx.co.jp/english/markets/paid-info-listing/tdnet/02.html`（付费）；SGX detail example `https://links.sgx.com/1.0.0/corporate-announcements/...`。
- 说明：EU/APAC 端点由研究子代理于 2026-12-16 轻量探测；本文件是路线图，不是已完成 GT；每市场建 adapter 前需二次复核 robots/条款/字段。
