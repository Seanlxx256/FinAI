# 同批诊断和逐股明细

按项目真实回执统计。表中 token 栏顺序为调用次数、输入、输出。参照匹配栏依次为同一原文 URL、同一发布日且金额和两项日期一致、在此基础上币种也得到明确证据支持。不能从这三个数推算全市场准确率。

| 试验 | 股票 | 找到候选的股票 / 公告数 | 候选原文与参照匹配 | 真实调用 / 输入 / 输出 | 墙钟时间 |
|---|---:|---:|---|---:|---|
| 冷启动初查 | 46 | 1 / 1 | 1/34 · 0/34 · 0/34 | 0 / 0 / 0 | 11分13秒 |
| 早期策略，冷启动全量 | 46 | 1 / 1 | 1/34 · 1/34 · 0/34 | 26 / 12,232 / 335 | 31分31秒 采集及首批处理；含补评的 token |
| 修复后，同一份已封存初查继续搜索 | 46 | 7 / 8 | 7/34 · 3/34 · 0/34 | 24 / 14,564 / 325 | 13分10秒 搜索 + 0.8秒 评估 |
| 只给全池代码，使用项目取得的固定原始快照从头执行 | 46 | 7 / 8 | 7/34 · 3/34 · 0/34 | 27 / 12,838 / 745 | 1分10秒 |
| 修复后，股池每隔八只取一只，只给代码、空缓存 | 6 | 3 / 3 | 3/5 · 0/5 · 0/5 | 15 / 7,906 / 539 | 5分25秒 |
| 名单外，两只代码、空缓存 | 2 | 1 / 1 | 无独立标签 | 3 / 1,892 / 85 | 1分07秒 |

全部为本机模型，无外部 API 费。独立实跑和后续复读分别记账。46 股补搜使用了 136 个后续动作，20 次由模型成功选路，起始 1 份，新增 7 份。案件状态为 7 human_review_required、39 needs_evidence。正式 claim 裁决为 0。

46 股补搜复用了项目自己取得、按已请求 URL 查找的公开快照，也访问了缺失的新 URL。全池从头复演只带入股票代码、证券登记资料、294 个已捕获 URL 的原始字节和 49 份站点政策记录；没有导入逐股候选、行动路线或已有结论。六只股票是同一开发池的空缓存联网抽查。三个口径不可互换。

同条件选路对照中，规则和模型面对同一批冻结原件，执行相同数量的 138 个动作，分别找到相同的 7 家、8 份文档。两边各有 19 次请求没有对应快照。模型组选路 17 次；加入文档复核后实际调用 27 次，共 13,718 token，未观测到更多原文或严格匹配。该结论仅适用于这批可重放材料。

## 46 只股票逐项结果

| 代码 | 本窗候选原文及发布日期 | 当前状态 | 真实模型调用 | 输入 / 输出 token | 暂定正例 / 四项匹配 |
|---|---|---|---:|---:|---:|
| NVDA | [2026-11-17](https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-third-quarter-fiscal-2027) | 待人工 | 2 | 869 / 12 | 1 / 0 |
| MSFT | 未取得合格原文 | 待取证 | 2 | 1169 / 12 | 1 / 0 |
| AMZN | 未取得合格原文 | 待取证 | 3 | 1648 / 61 | 0 / 0 |
| GOOGL | 未取得合格原文 | 待取证 | 2 | 1328 / 12 | 1 / 0 |
| MA | 未取得合格原文 | 待取证 | 2 | 1221 / 12 | 2 / 0 |
| AAPL | 未取得合格原文 | 待取证 | 2 | 692 / 12 | 1 / 0 |
| JNJ | 未取得合格原文 | 待取证 | 2 | 1242 / 12 | 1 / 0 |
| NEE | 未取得合格原文 | 待取证 | 3 | 2611 / 37 | 1 / 0 |
| META | [2026-09-10](https://investor.atmeta.com/investor-news/press-release-details/2026/Meta-Announces-Quarterly-Cash-Dividend-bf2dec2b8/default.aspx) | 待人工 | 3 | 1833 / 45 | 1 / 0 |
| UNH | [2026-11-04](https://www.unitedhealthgroup.com/newsroom/2026/2026-11-04-uhg-authorizes-payment-quarterly-dividend.html) | 待人工 | 3 | 1951 / 110 | 1 / 0 |
| BAC | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| LOW | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| VTR | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| DIS | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| ABBV | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| MMM | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| BKR | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| AVGO | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| YUM | [2026-11-13](https://investors.yum.com/news-events/financial-releases/news-details/2026/Yum-Brands-Inc--Declares-Quarterly-Dividend-of-0-75-Per-Share-0bee54233/default.aspx) | 待人工 | 0 | 0 / 0 | 1 / 0 |
| AXP | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| MCD | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| AZO | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| SYK | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| BMY | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| SCHW | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| URI | [2026-10-21](https://investors.unitedrentals.com/press-releases/press-releases-details/2026/United-Rentals-Declares-Quarterly-Cash-Dividend-e700772a0/default.aspx)、[2026-10-21](https://investors.unitedrentals.com/press-releases/press-releases-details/2026/United-Rentals-Announces-Record-Third-Quarter-Results-and-Raises-Full-Year-2026-Guidance/default.aspx) | 待人工 | 0 | 0 / 0 | 1 / 0 |
| MS | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| WFC | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| USB | [2026-09-08](https://ir.usbank.com/news-events/news/news-details/2026/U-S--Bancorp-Announces-Quarterly-Dividends-d0de6f7ae/default.aspx) | 待人工 | 0 | 0 / 0 | 1 / 0 |
| DOV | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| ECL | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| YUMC | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| APH | [2026-10-28](https://investors.amphenol.com/news-and-events/news-details/2026/Amphenol-Reports-Record-Third-Quarter-2026-Results-and-Announces-Dividend-Increase-and-New-Stock-Repurchase-Program/default.aspx) | 待人工 | 0 | 0 / 0 | 1 / 0 |
| AMD | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| MAR | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| PLTR | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| ANET | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| EW | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| BURL | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| MU | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| CRWD | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| HPE | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| XOM | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| TSLA | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |
| WDC | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 1 / 0 |
| INTC | 未取得合格原文 | 待取证 | 0 | 0 / 0 | 0 / 0 |

零参照表示教师资料没有这只股票的合格正例，不能视为真负例。每个研究案件均保留唯一的可查询当前状态及历史版本。

## 项目模型总用量

本次所有列明的开发对照、调研和补评共记录 130 次本机推理，输入 67,690、输出 3,105，合计 70,795 token。外部 API 估算费用为零，本机运算仍有成本。这里不包含 Codex 编写代码的用量。详见[逐试验、逐股、逐日和逐任务对账](usage-total.json)。
