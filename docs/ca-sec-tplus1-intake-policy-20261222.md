# SEC次工作日补收与严格当日检验

SEC通常在美东17:30之后接收、但到下一个工作日才公开8-K等非例外文件。接收时间、备案日期、公开时间与发行人公告日期分别保存，不将接收时间当公开时间。

依据：[SEC Filing Status](https://www.sec.gov/submit-filings/filer-support-resources/how-do-i-guides/determine-status-my-filing)、[Accessing EDGAR Data](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)。

| 证券 | 接收时间（美东） | 备案日 |
|---|---|---|
| BGSF | 2025-09-16 20:49:18 | 2025-09-17 |
| ABIO | 2024-08-26 19:51:15 | 2024-08-27 |

这两例不能只因前一天已被SEC接收，就认定前一天已经能从SEC公开检索。发行人自己的官方公告可能先于SEC公开，应独立核验其来源与发布时间。

建议保留两条评价轨道：

1. 严格T日：仅使用T日截止前可公开取得的证据，原A/B/C主评分不变。
2. SEC T+1补收：仅在SEC通道增加次工作日补收任务。公告业务日期仍可为T，实际可得/取得时间为T+1；评价补收检出率、补齐率和延迟，不回填T日历史。

T+1是SEC工作日，包含周末和联邦假日安排，不能简单加一个自然日。发行人通道的原T日证据窗口不随之放宽。

若只是扩展索引候选检索到T+1，仍必须在实读和抽取前按真实公开时间过滤；未来索引条目不能作为T日研究提示或字段证据。

当前状态：普通daily支持延长到次日，已有次日诊断；独立SEC-only补收模式尚未实现。没有将全局lookahead改为1，也没有修改冻结GT或原单日评分。落地时应作为外层独立任务接入，不改原搜索/模型链路。
