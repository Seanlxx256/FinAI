# 币种和股类补证验收

## 项目实现

案件先从公告提取每股金额及两项日期，再在同证券的官方原文中核对币种。跨原文补证要求披露日、已确定的派息类型、金额、登记日和支付日一致。原币种文本、原文 URL、SHA-256 和字符区间单独保存。裸 `$` 无法支持 USD。币种证据相冲突时，关联原文进入人工复核。补证不能代替正式签核。

涉及多个普通股类别时，系统在 SEC 最新且距披露不超过 180 天的既有申报封面上，用同一表格行绑定证券名称、交易代码和交易所。只有公告明确包含该股类且登记行唯一时才解除股类歧义。SEC 封面读取失败时保留待证。解析测试覆盖不同证券、不同股类、过期或未来封面、来源冲突和裸金额签核。

## 46 股诊断回放

从既有官方快照重新运行，7 家、8 份候选，7 家待人工、39 家待取证。与暂定参照金额及两项日期一致的仍为 6/34，明确币种后的严格匹配为 0/34。正式裁决为零。金额字段旁的美元符号没有被推断为美元。

META 的官方公告涵盖 A 类及 B 类普通股。此前的 SEC 10-Q 封面把交易代码 META 列在 A 类普通股所在行。人可通过官方页面核对。项目从 SEC submissions 成功定位该份申报，原文采集被当前访问策略拦下，因此自动流程仍保留股类异议。两份官方证据分别用于事件条款和证券身份。 [Meta 派息公告](https://investor.atmeta.com/investor-news/press-release-details/2026/Meta-Announces-Quarterly-Cash-Dividend-bf2dec2b8/default.aspx) · [SEC 10-Q 封面](https://www.sec.gov/Archives/edgar/data/1326801/000162828026050705/meta-20260630.htm)

## 四只新增历史样本

代码选择及时间窗先固定，程序独立采集。封存输出之后，另外从发行人页面检查同窗普通股派息。下表是观测样本，未做独立完整签核。

| 股票 | 项目结果 | 人工检查到的官方证据 |
|---|---|---|
| CSCO | 找到公告，并读出每股 0.42、2027-01-04 登记、2027-01-20 支付。币种待证。 | [Cisco 2026-11-12 财报公告](https://investor.cisco.com/news/news-details/2026/CISCO-REPORTS-FIRST-QUARTER-EARNINGS/default.aspx) |
| DUK | 找到公告，并读出每股 1.085、2026-11-13 登记、2026-12-16 支付。币种待证。 | [Duke Energy 2026-10-01 派息公告](https://news.duke-energy.com/releases/duke-energy-announces-dividend-payments-to-shareholders-6928288)。同文还宣布优先股派息。 |
| CVX | 未找到候选，留在待取证。 | [Chevron 三季报公告](https://chevroncorp.gcs-web.com/news-releases/news-release-details/chevron-reports-third-quarter-2026-results)有每股 1.78、2026-11-18 登记、2026-12-10 支付。 |
| BRK-B | 未找到候选，留在待取证。 | [伯克希尔 2025 年报](https://www.berkshirehathaway.com/2025ar/2025ar.pdf#page=58)记录截至该报告时的历年派息情况。该报告无法证明整个 2026 年 9 月至 11 月窗口为负例。 |

共观察到三条官方正例，项目找到了两条并正确读取金额与两项日期。程序原件和人工证据里的币种未单独确认，无法计算总体准确率。采集和规则回放均未调用模型。

## 两份新公告的 GPT 复读

两笔真实 OpenAI 回执均成功，请求及返回模型均为 `gpt-6.1-sol`。输入 848、输出 52，合计 900 token。项目账本估算费用为 $0.002216，阅读阶段耗时 6.38 秒。读取记录引用的封存预测摘要与新四股回放一致。

| 股票 | 模型结果 | 相比规则的增量 |
|---|---|---|
| CSCO | 选中了当前普通股派息，金额 0.42，登记日 2027-01-04，支付日 2027-01-20。 | 三个字段相同，模型提出普通派息类别。币种待证。 |
| DUK | 选中了普通股派息，金额 1.085，登记日 2026-11-13，支付日 2026-12-16。 | 三个字段相同，模型提出普通派息类别。未把同文优先股派息带入候选。币种待证。 |

本次没有新增事件或明确币种。两笔均未达到完整证据要求，也没有正式发布。CVX 原件仍待补取。所有报告和回执保存在 `runs/model-local/benchmark-sol-20261203T090605Z/`。

## Chevron 备用来源与币种追查

原四股运行保持封存。对于 CVX，发行人站点和 SEC 正文依然无法由当前项目采集端读取。项目另抓取了 Nasdaq 发布的 Chevron 供稿页面，核对了发布日、供稿者、Business Wire 原发链接，以及 SEC 申报目录的证券身份。网页衍生文本将括号内的每股金额拆成带空格的格式，金额校验现可处理这种表示，保留原话和位置。

新取得的研究补证记录了 2026-10-30 的公告、每股 1.78、2026-11-18 登记及 2026-12-10 支付。供稿的美元符号没有确定币种。该路径由操作者提供已知转载入口，输出研究线索，不进入原有独立发现统计。Nasdaq 页面转载的是发行人供稿，和 SEC 附件具有共同出处，不计为两份独立证据。原始材料及原始运行的预测摘要见 `runs/model-local/evidence-followup-wire-probe/cvx-research.json`。 [Nasdaq 转载及供稿声明](https://www.nasdaq.com/press-release/chevron-reports-third-quarter-2026-results-2026-10-30) · [Chevron 的 SEC 申报附件](https://www.sec.gov/Archives/edgar/data/93410/000009341026000196/a09302026ex9918-k.htm)

| 币种补证检查 | 本次结果 |
|---|---|
| CSCO 发行人股息历史页 | 网页可下载，本次响应内没有该笔可绑定的币种字段。SEC 财报附件仍使用裸美元符号。 |
| DUK 发行人新闻中心 | 可下载，同时明确区分普通股和优先股。普通股每股金额仍仅使用裸美元符号。 |
| Nasdaq 两只证券的公开股息历史页 | 网页返回 HTTP 200，响应里没有这两笔的有效事件记录。 |
| 交易所和托管机构正式事件数据 | Nasdaq Daily List、NYSE Corporate Actions、DTCC CA 20022 可作为候选渠道。NYSE 规格包含 DividendCurrency。本轮没有取得订阅或具体事件记录。 |

正式核验通过零笔。本轮使用零模型调用，全部 472 项自动化测试通过。下一步先用现有合法授权取得逐事件币种和日期记录，再依照证券、事件以及日期做绑定。发行人财报记账币种、二级网站展示币种和支付币种要分别处理。 [Cisco SEC 附件](https://www.sec.gov/Archives/edgar/data/858877/000085887726000170/exhibit991pressrelease-q1f.htm) · [Duke Energy 新闻中心](https://news.duke-energy.com/releases/duke-energy-announces-dividend-payments-to-shareholders-6928288) · [Nasdaq Daily List](https://nasdaqtrader.com/Trader.aspx?id=DailyListPD) · [NYSE Corporate Actions 规格](https://beta.nyse.com/publicdocs/NYSE_Group_Corporate_Actions_Client_Specification.pdf) · [DTCC CA 20022](https://www.dtcc.com/products-and-services/data-services/corporate-actions-reference-data/ca-20022-service)
