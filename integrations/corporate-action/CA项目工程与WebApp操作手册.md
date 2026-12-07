# CA 项目工程与 Web App 操作手册

本册负责实现、存储、命令和页面。日常入口见 [README](README.md)，目录见 [仓库架构与交接说明](CA项目仓库架构与交接说明.md)，业务判断见 [AI 网页补检操作手册](CA项目AI网页补检操作手册.md)。

## 当前每日运行

当前 JGLO 票池为 46 只美国股票，跟踪 5 类事件，业务报表取美东上一交易日。日常命令使用 30 个日历日的滚动窗口，并保留已知未来日期。今天无新公告时，旧公告中的到期节点仍会入报。

~~~powershell
$PY = (Get-Command python -ErrorAction Stop).Source
& $PY daily_matrix.py --t1 --history-days 30 --contact '<组织名和实际联系邮箱>' --database data/stage3.sqlite3
& $PY app.py --port 8051
~~~

每日运行先抓取官方增量并索引，再按公司 × 事件类型产出检索矩阵与事件快照，最后从快照生成业务日报。AI 网页搜索需要实际配置或导入真实交互检索回执，定时启动由运行环境配置。核验队列按事件列出缺项，源访问失败在检索矩阵保留。将已核证的修订、取消或完成披露写入 `data/ca-revisions/*.json`，记录原事件 ID、公开日期、同日顺序、动作、官方链接、原文定位及说明。修订可填 `dates`、`terms`，执行确认还需 `role` 和 `date`。

| 批次文件 | 用途 |
|---|---|
| `run_manifest.json`、`source-run.json` | 运行范围、官方披露截止日期、逐来源状态、HTTP 结果及起止时间。 |
| `matrix.json`、`metrics.json`、`attempts.json` | 逐公司逐事件类型结果、覆盖计数、查询轨迹和 token 计量。 |
| `timing.json` | 主流程、联网采集和索引耗时。逐股爬虫跨度可按来源回执的首次开始和末次完成计算。 |
| `ca_activity.json`、`ca_lifecycle.json` | 近期事件、逐公司最近一次、目标日业务节点、未来待办和核验字段。 |

从 `runs/daily-matrix/latest.json` 找批次目录，可用 `python ca_lifecycle.py <批次目录>` 仅重生成该批业务日报。正式核验与执行确认各有自己的状态。证据不足时可显示已公布的业务日期，付款凭证只用于确认实际入账。[T−1 生效日报](http://127.0.0.1:8051/ca-t1) · [真实运行报告](runs/month-baseline/2026-12-04/一个月基线与每日增量报告.md)

以下编号章节保留原历史回放与工程细节。涉及 50 只证券的数字取旧试点批次，阶段 4 是当时的 Web App 交付。

- [工程工作流](#1-工程工作流)
- [阶段 1 和 2 字段核验](#2-阶段-1-和-2-字段核验)
- [阶段 3 历史回填与增量](#3-阶段-3-历史回填与增量)
- [阶段 5 AI 补检索](#4-阶段-5-ai-补检索)
- [文件和数据格式](#5-文件和数据格式)
- [Web App 操作](#6-web-app-操作)
- [运行、排障和审计](#7-运行排障和审计)
- [指标与后续接入](#8-指标与后续接入)

## 1 工程工作流

项目解决三个问题。先定位发行人、SEC 或适用的交易所官方材料，再从材料提取可引用的字段，最后让人工能重现同一结论。可计算的候选筛选、表格解析、字段校验和版本管理由 Python 执行。AI 试点只在已知证据缺口上建议官方入口，成果由同一套归档和证据规则重新检查。

~~~text
案例配置 / 50 只证券清单
  ├─ 精选案例抓取 → 原文快照 → 阶段 1、2 按事件核验 → 案例回放
  └─ SEC、IR 批量采集 → 源清单及原文 → 阶段 3 整理
                                           ├─ SEC/IR 文件候选
                                           ├─ 季度分红信号
                                           ├─ 历史表与公告形成的事件记录
                                           └─ 合并阶段 2 的时点核验结果
                                             ↓
                                     SQLite、FTS 与 JSON 报告
                                             ↓
                                     本地 Web App → 人工决策库

阶段 3 实际缺口 → 规则择源与交互式 AI 候选 → 阶段 5 独立归档和核验
                                         → 对照报告与已验证路径 → 本地 AI retrieval 页面
~~~

### 日期和状态的语义

| 术语 | 使用规则 |
|---|---|
| `as_of` | 历史回放的证据截止日，按日粒度判断。发布、申报或可用日期晚于截止日的文件排除，抓取日期单独记录。 |
| 日期基准 | 当前没有持久化 `date_basis` 字段，也没有统一转换为 ET 或 UTC 的业务日期。SEC 使用来源的申报日，发行人使用公告明示的民用日历日，转换成 `YYYY-MM-DD` 与 `as_of` 比较。抓取和复核时间戳用 UTC，供审计。跨时区或盘前盘后的回放须另有公开时间和时区，目前仅支持日级。 |
| `effective_anchor` | 阶段 3 事件的排序和窗口锚点。精选结果按除息日、事件生效日、市场生效日、完成日、登记日、公告日取第一个存在的日期。多笔分配用最早一笔除息日。历史表优先取除息日，缺失时用登记日。拆股公告用公告日。页面会显示具体角色。 |
| `VERIFIED` | 对应事件路由的必填字段已具备可用证据，并通过已实现的冲突检查。该路由之外的法律日期、币种或文件仍可能出现在 `review_fields`。 |
| `BLOCKED` | 必填字段缺失、出现冲突或触发已实现的日期一致性规则。保留已提取字段、原文和具体原因。 |
| `INDICATIVE` | 有历史表记录或公告条款，历史时点可用性或实际完成证据尚未满足核验要求。 |
| `CANDIDATE_ONLY` | 季度 XBRL 信号。可用来决定后续查什么，保存在信号表。 |
| `SUPPORTED` / `ABSTAINED` | 阶段 5 指定缺口的补证结果或弃答结果。阶段 3 的事件状态在事件库中按原有版本生成流程维护。 |

`status` 回答证据核验问题，来源抓取状态回答请求是否成功，人工决定回答某个证据版本如何处置。AMC 的匹配状态要等真实输入接入才有定义和输出。

## 2 阶段 1 和 2 字段核验

### 阶段 1 两案

1. `cases/us-dist.json` 指定证券、发行人、`as_of` 和带角色的官方 URL。金额、币种和日期由规则读取原文。
2. `fetch.py` 检查 HTTPS 域名白名单和重定向，按角色抓取，限制为 HTML/JSON、单份 8 MiB，保存原始字节与 SHA-256。网络或 HTTP 失败写 `<role>.attempt.json`。已有原文仍可用于回放。
3. `baseline.py` 读角色清单、核对 URL 和哈希，按角色抽取字段。MSFT 使用公告加同季度、同金额、截止日前已申报的 SEC XBRL 单位为 USD 提供旁证。AAPL 美国版公告与澳洲版用金额、登记日和付款日锚定同一事件，澳洲版的明确美元标记用于币种。
4. 对必填项和日期顺序逐项记录 `checks`。MSFT 的公告日、金额、币种、除息日、登记日和付款日通过核验。AAPL 缺明确除息日证据，保存其余字段并置为 `BLOCKED`。多来源同值追加证据，异值记录在 `other_values` 和 `conflicts`。
5. 生成 `runs/stage1/results.json`，并把完整结果写入 `data/ca.sqlite3` 的 `case_results`。同一规则、时点和结论摘要重复回放时去重。

### 阶段 2 多事件

`multi_event.py` 先回放阶段 1 两案，再跑 `cases/multi-event.json` 的五个事件，并额外运行 SPLK 的提前截止日对照。输出 7 只证券的 8 条历史核验结果。算法用经过适配的公告版式读取发布日期、事件身份和明确条款。股份比例由整数对保存，现金金额保留十进制字符串。

| 案例 | 工程逻辑 | 未决或分支 |
|---|---|---|
| NVDA 正向拆股 | 普通股 `new_per_old={new:10,old:1}`，完成日 2024-06-07，预计按新比例交易日 2024-06-10。 | 公告里的分红保存在 `separate_dividend_candidate`，保留拆股后每股口径并设置标记。 |
| LCID 反向拆股 | Nasdaq 市场通知支持普通股 `1:10`、市场生效日 2025-09-02 和新 CUSIP。 | 当前基线将法律生效日列入 `review_fields`。发行人刊载的 8-K 另证实法律生效为 2025-08-29 17:00 ET，属于可补入归档的线索。[发行人披露的 8-K](https://ir.lucidmotors.com/static-files/235b4943-b954-4432-8819-bb36db01b49d#page=2) |
| GE 分拆 | 绑定母公司 GE、子公司 GEV、每 4 股 GE 分得 1 股 GEV、登记日 2024-03-19 和完成日 2024-04-02。 | 完成日、发布完成报告的日期和登记日各自保留。 |
| SPLK 现金并购 | 对价方案和完成条款分字段保存。2024-03-18 已完成，公告写明每股现金 `$157`。 | 2024-03-17 对照时点保留拟议条款，完成字段阻断。两处 Cisco 发布入口归入同一声明组。ISO 币种和股票转换文件待复核。 |
| MAIN 普通及补充分红 | 三笔普通月度分红和一笔补充分红逐笔保存日期、金额、分类及证据。 | 原文的 `$` 单独保留，必填 ISO 币种缺证导致 `BLOCKED`。本案是多笔分配共用公告。现金或股票可选、要约选项和选举截止日仍待事件适配。 |

文件发布日期无法可靠抽取时记录 `PUBLICATION_DATE_UNVERIFIED`。晚于截止日记 `AFTER_CUTOFF`，日期已取到但条款未解析记 `UNPARSED`。按路由检查完成证据、比例方向和分红各日期关系等条件，结果写 `runs/stage2/results.json` 与 SQLite 的 `event_replays`。每个阶段 2 案例的时点结论可独立审计。

## 3 阶段 3 历史回填与增量

### 3.1 采集范围和次序

证券清单由 `cases/stage3-universe.json` 冻结。每条至少有 `ticker`、十位带前导零的 `cik`、`segment`，按需要指定官方 `ir`、`historical`、`successor_cik` 和 `history_source`。历史窗口为 2023-12-01 至 2026-12-01。索引上界为窗口结束日与 `as_of_date` 的较早值。更新数据时可以在同一窗口补缺。需覆盖更新日期时，应显式调整窗口和截止日，再重新索引。

1. **基础来源。** 按 CIK 抓 SEC submissions 和 `CommonStockDividendsPerShareDeclared` 概念数据，另抓配置的发行人官网，有后继 CIK 时补后继 submissions。
2. **历史分片。** 从 submissions 的 `filings.files` 筛选与窗口相交的分片，检查分片文件名对应 CIK，并记录所需与实际归档的分片。当前股票要求 SEC 元数据确认 ticker。历史映射按冻结清单保留旧身份。
3. **正文跟进。** 每批预算最多 12 份，发行人路径最多占 6 份，允许 SEC 填补余量。SEC 先按证券从主 submissions 选分数至少 8 的首选项，再跨证券排优先级。IR 从已抓官网提取同域、HTTPS、含相关关键词的链接，排除自链和 PDF，按配置页面挑选。评测目标 accession 专供事后评分。
4. **重复运行。** `--finish-backfill` 依次执行基础、分片和跟进。回填遇到已有且 URL 一致的原文用 `CACHE`，增量按 ETag 或 Last-Modified 发条件请求。普通 `--mode incremental` 刷新基础来源，分片和跟进分别用 `--shards` 或 `--discover`。抓取完成后运行 `stage3.py` 更新查询库与报告。

阶段 3 每批最多 4 个采集任务并发，SEC 请求间隔至少 0.65 秒。单次请求超时参数为 15 秒，可重试的失败最多再试一次。SEC 返回 429 时暂停该采集批次内的后续 SEC 请求。文件清单、内容和版本分别归档，单文件写入使用临时文件替换。

| 情况 | 持久化结果与处理 |
|---|---|
| 新原文或内容变化 | `ARCHIVED`，写正文哈希、版本清单和最新来源清单。 |
| HTTP 304 或新响应字节相同 | `UNCHANGED`，使用原正文并保留原抓到时间。 |
| 回填发现已有同 URL 的原文 | 批次日志记 `CACHE`，原来源清单维持此前状态。 |
| HTTP 403 或连接、TLS、读取异常 | 分别记 `ACCESS_DENIED` 或 `NETWORK_ERROR`。存在旧快照时保留可用副本。一次请求状态反映当次采集，浏览器访问可能有不同结果。 |
| HTTP 404、429、回包类型或大小异常 | 分别记 `NOT_FOUND`、`SOURCE_RATE_LIMITED` 或 `CONTENT_ERROR`。回填对已报 404 的 XBRL 概念端点会跳过，增量可以再检查。其他 HTTP 错误可见 `HTTP_ERROR`。 |
| 缺清单、证券身份不符、校验失败 | 无清单按 `NOT_RUN`。submissions CIK 或 ticker 不符会记录 `IDENTITY_MISMATCH` 或 `TICKER_NOT_CONFIRMED` 并跳过。哈希不符、损坏数据或 XBRL 身份错误可能让索引报错退出。 |

### 3.2 索引与结构化

| 记录类型 | 生成规则 | 用途 |
|---|---|---|
| SEC/IR 文件候选 | SEC 按 filing date 和候选表单筛选，主索引与历史分片按证券和 accession 去重。IR 从已配官网提取相关链接。 | 指向待查官方材料。SEC 候选含索引来源、评分、主文 URL 和申报号。 |
| 季度分红信号 | 读取季度跨度 75 至 105 天的结构化事实，以证券、期间和单位分组，保留所有命中观察值和 JSON Pointer。 | 缩小查找季度及币种候选。单次除息日仍须有显式证据。 |
| 事件记录 | 合并阶段 2 时点结论、发行人当前历史表中可识别的行，以及已适配的拆股公告。 | 给 Dashboard 的事件库、证据下钻和人工复核使用。 |

发行人历史表要求可识别的金额、登记日和付款日列。下载器归档原始字节，随后 `stage3.py` 在**正常解析、入库前**统一日期中逗号两侧的空白，再按字段分别解析。只要金额、登记日和付款日有效且顺序成立，可选日期格式异常时仍保留整笔分红。

| 解析情况 | 日常处理和审计位置 |
|---|---|
| 可纠正的空白格式，如 `February 1 ,2024` | 规范化为 `February 1, 2024` 再解析。事件证据保留原始表格行。 |
| 公告日或除息日缺失 | 保留已确定条款，该字段列入事件的 `missing`。除息日没有有效值时，事件用登记日作为窗口与排序锚点，角色仍为登记日。 |
| 公告日或除息日有原文但无法解析 | 该字段继续列入 `missing`，事件 `checks` 额外记录 `field`、`DATE_PARSE_ERROR` 和 `raw_value`。 |
| 可识别金额所在行的登记日、付款日缺失、解析失败，或登记日晚于付款日 | 该行暂不入库。原始单元格、来源、快照哈希、行位置和诊断写入 `coverage.json` 对应来源的 `issuer_row_rejections`。 |
| 金额无法识别、表头不适配或事件锚点不在窗口 | 该行不产生事件。独立采集复检可检查历史表和源覆盖是否有遗漏。 |

历史行按证券、登记日、付款日、明确分配类型生成事件身份。与精选分红按证券、登记日、付款日和金额精确相合时，历史行作为 `retrospective_evidence` 附加。日期等身份条件无法对齐时，可保留另一条历史候选。目前没有通用修订合并器，对同一个历史身份只保留当前处理过程中先遇到的行。

SEC 候选排名按证券独立计算。`25`、`25-NSE`、`DEFM14A` 基础加 12 分。每命中一个公司行动事项代码 `1.01`、`2.01`、`3.01`、`3.03`、`5.03` 加 4 分。描述命中 CA 关键词再加 4 分。评测按分数、申报日期、accession 依次降序。WMT 的第 57 名是拆股公告标注文件，阶段 5 补查完成条款用的是另一份 10-K。

### 3.3 本地索引、版本与刷新

阶段 3 写入 SQLite 并同步生成 JSON 报告。事件版本 ID 由事件 ID 和序列化后的事件内容计算，字段证据一起参与计算。重建时重新填候选、季度信号、当前事件指针和 FTS，保留已有历史事件版本。当前来源覆盖按证券更新。若从清单删掉证券，旧 `source_coverage` 数据库行可能仍在，页面覆盖使用当次的 `coverage.json`。文件级报告逐个替换，适合安排单写入者顺序执行，避免索引进行中拿不同时间的报表作对照。

本地 FTS5 包含官方网页提取文本、已取得的候选正文文本、候选元数据和事件字段。命令 `python stage3.py --search "stock split" --ticker WMT` 把词条用 AND 连接，按 BM25 排序，最多返回 25 条。Dashboard 的事件列表和 SEC 文件筛选使用自己的查询和过滤逻辑。两案试点读取阶段 3 报告与归档。后续批量入口 `ai_batch.py` 自动按任务查询 FTS，并可显式启用限额模型调用。

### 3.4 爬虫关键词、打分和实际抓取门槛

基础采集按证券清单里的 CIK 和官网 URL 发请求。SEC 历史分片按日期窗口选择。关键词用于已取得的 SEC 元数据和官网目录链接，基础请求本身不进行全网关键词搜索。

| 环节 | 匹配内容 | 命中后的动作 |
|---|---|---|
| SEC 元数据入候选 | 申报日在窗口内，表单是 `8-K`、`8-K/A`、`6-K`、`6-K/A`、`25`、`25-NSE`，或以 `10-K`、`10-Q`、`DEFM14A` 开头。 | 生成候选并打分。分数为 0 仍保留在索引。有资格进入索引的表单与获得表单加分的表单分别判断。 |
| SEC 描述加分 | 仅查 SEC 的 `primaryDocDescription`。大小写不敏感，按词边界匹配 `dividend`、`spin-off`、`spin off`、`stock split`、`merger`、`acquisition`、`distribution`。 | 命中任一词加 4 分，当行多个词总计仍只加 4 分。 |
| 公司官网链接发现 | 使用同一组词匹配可点击链接的显示文本。先把相对链接补全并去掉片段，再要求 HTTPS、与快照最终地址同域、同一页内不重复。 | 写入 `ISSUER_INDEX`。实际正文跟进再要求链接文本至少 24 字符，排除 URL 路径以 `.pdf` 结尾的链接及等于当前页面地址的链接，每个已配置的官网入口最多取第一条合格链接。 |
| 官网正文解析 | 分红表识别金额、登记日、付款日等表头，拆股公告解析明确的日期、证券和普通股比例。 | 提取限定版式的条款和证据。关键词命中的目录项仍需要走字段核验。 |

当前匹配式不做词干扩展。比如 `dividends`、`spin-off` 的复数 `spin-offs`、连写 `spinoff`、单独的 `reverse split`、`ex-date`、`tender offer` 都没有独立命中规则。`reverse stock split` 可以命中其中的 `stock split`。纯规则若漏掉资料，先看它是否还有表单或事项代码入口，再看官网链接显示文本或字段缺口。

**SEC 分数计算。** 初始为 0 分。表单完全等于 `25`、`25-NSE`、`DEFM14A` 时加 12 分。将 `items` 按逗号拆分、去空白和去重，每出现一个 `1.01`、`2.01`、`3.01`、`3.03`、`5.03` 加 4 分。描述命中上述关键词额外加 4 分。申报时间、来源可信程度、正文是否已下载、证据字段是否完整均不计入分数。申报日期仅用于同分排序。

| 排序场景 | 数据范围 | 排序及用途 |
|---|---|---|
| 正文跟进 `stage3_collect.py --discover` | SEC 只看证券的主 submissions 的 `filings.recent`，要求核对 CIK 和 ticker，已配置历史证券可保留历史身份。发现日期范围用 `window_start` 至 `as_of_date`。 | SEC 候选须 **至少 8 分**。每只证券按 `score → filed → accession` 均降序取 1 条，再跨证券按 `score → filed → ticker` 均降序分配剩余名额。全批最多 12 条，官网最多占前 6 个名额，未用掉的官网名额可以给 SEC。官网顺序来自证券清单、官网配置及页面链接顺序。 |
| 标注排名 `label_evaluation` | 已索引的 SEC 候选，含符合窗口的主索引、历史分片和适用的后继索引。 | 每只证券按 `score → filed → accession` 均降序，按标注 accession 取自 1 开始的位置。进入前 10 是离线评测指标，正文下载实际受上行的门槛和预算约束。 |
| 本地全文检索 `--search` | SQLite FTS5，覆盖已归档正文的提取文本、官网文本、候选元数据和事件字段。 | 用户输入的词按 AND 查询，用 BM25 排序再按 ticker，最多 25 条。与申报分数各自计算。 |
| Web App 的 SEC filings | 当前已索引的 SEC 候选。 | 按申报日期降序浏览，通过 ticker、accession 或描述文本和表单筛选。原始评分在 `candidates.json`，已标注目标的名次在 Run history。 |
| 阶段 5 AI 补检索 | 阶段 3 已有事件的两个真实缺口。 | 读取阶段 3 排名作基线对照。实际规则择源和 AI 查询按缺失字段、证券、日期和官方站点定向。AI 候选每案最多 2 条，再校验 URL、身份、来源、截止日及条款。该流程未按阶段 3 分数重排候选。 |

**真实样本。** SPLK 的已标注 `8-K` 命中 `2.01`、`3.01`、`3.03`、`5.03`，共 16 分，同证券第 1。WMT 的拆股公告 `8-K` 只有 `7.01,9.01`，描述为 `8-K`，所以 0 分，名列第 57。WMT 后续完成条款对应的 2024-03-15 `10-K` 描述为 `10-K`，也是 0 分。阶段 5 按缺口规则仍选中这份 10-K，SEC 请求失败后，AI 找到公司年报 PDF。这个案例说明了元数据分数和字段证据的关系。

**AI 查询的实际关键词。** WMT 两条使用公司名、已知预计分配日 `February 23, 2024`、`effected` 或 `completed`、`split` 或 `stock split`、`annual report`，定向到 `corporate.walmart.com` 或 `stock.walmart.com`。AAPL 两条使用公司名或 ticker、付款日 `May 12 2025` 或 `2025-05-12`、金额 `0.26` 和 `ex-dividend date` 或 `ex-dividend`，面向 Apple、SEC 或 Nasdaq 的官方域。付款日在搜索中作为识别同一笔分红的锚点。精确查询和候选见 [阶段 5 搜索计划](cases/stage5-ai-plan.json)，实际下载与核验见 [对照报告](runs/stage5/comparison.json)。

## 4 阶段 5 AI 补检索

本节记录现有入口、产物和实跑结果。触发、分类及人工裁决口径见 [AI 网页补检操作手册](CA项目AI网页补检操作手册.md)。

### 4.1 从缺口到结论

1. **准备问题。** `stage5.py --prepare` 从阶段 3 的真实结果取 WMT `completion_evidence` 和 AAPL `ex_date`，保留事件 ID、历史截止日期、已有条款及可用候选。WMT 从已归档公告再提取预计分配日，并确认快照哈希与事件引用一致。
2. **规则对照。** 固定排名保留阶段 3 的结论。WMT 的缺口规则选择拆股公告之后、截止日当天或之前最早申报的 10-K。AAPL 检查同一笔已归档的发行人分红历史有什么字段。
3. **实际搜索。** Codex 交互式搜索按证券、字段和官方域名定向查询。两案各两条查询，结果保存到 `cases/stage5-ai-plan.json`。WMT 给出两条候选。AAPL 记录查阅的官方入口和弃答理由。后续下载和回放读取此计划，CLI 运行不需要模型凭证。
4. **约束与归档。** 每案最多两个候选并检查重复。WMT HTML 镜像 URL 必须与 SEC accession、主文名称及批准的站点路径相符。PDF 仅接受试点批准的特定年报路径，并需同时归档官网发布公告。阶段 5 允许 HTML/PDF，单份 20 MiB，PDF 核验最多 150 页。AAPL 本次无候选获批自动落档。
5. **确定性验证。** 检查 SEC 归档索引的哈希、CIK、表单、accession 和申报日。对于发行人 PDF，另找发布日期和公告里指向该 PDF 的链接。核对发行人身份、完成措辞、比例、预计分配日、公开日与截止日。多个支持值互相冲突则留待复核。
6. **输出与复用。** 生成对照报告和成功路径。复验时重新检查归档哈希，按已保存页码和发行人身份页读取。相同版本使用 0 次模型调用、0 次新下载。哈希变化会被判为 `SOURCE_VERSION_CHANGED`，需要在完整验证流程中重新批准。

### 4.2 两案的实际分支

| 对象 | 过程 | 当前结果 |
|---|---|---|
| WMT | SEC 10-K 索引已找到，正文抓取 HTTP 403。AI 建议的发行人 10-K 镜像遭遇 TLS 证书校验失败。沃尔玛官方年报 PDF 和发布公告成功归档。 | PDF 第 99 页明确 3:1 拆股于 2024-02-23 生效。SEC 申报身份归档登记于 2024-03-15，该 PDF 的独立公开凭证日期为 2024-04-25。以 2024-02-23 作历史截止日时，PDF 结论为 `AFTER_CUTOFF`。当前窗口补证为 `SUPPORTED`。首次解析 100 页，复用同一哈希时解析 11 页。 |
| AAPL | 规则历史表和 AI 检查的发行人历史及 SEC 季报，未提供符合历史截止日与事件身份要求的明确除息日。 | AI 记 `ABSTAINED`，事件库保持 `BLOCKED`。登记日和付款日继续在事件详情展示。 |

候选尚未下载或请求失败记 `SOURCE_UNAVAILABLE`。有 PDF 但缺发布证据时记 `PUBLICATION_DATE_UNVERIFIED`。找到原文但缺明确完成条款时记 `COMPLETION_NOT_FOUND`。比例、日期和多个候选间的冲突分别写入对照结果。Token 计数为 `null`，因为交互工具没有提供实数。对照报告的 `verification_elapsed_seconds` 是本机核验时间，适用于比较全 PDF 扫描与已保存路径回放。

阶段 5 的结果独立存在 `runs/stage5/`。在 AI 页面点击 WMT 会回到原阶段 3 公告记录，因此在事件详情仍看到 `INDICATIVE` 和原缺口。两处显示的是阶段 3 的公告证据与阶段 5 的补证对照。补证纳入统一事件版本是后续工程项。

### 4.3 组合补检和 A/B/C 评测

`python ai_batch.py` 以冻结的阶段 3 报告和 SQLite 为输入，输出季度与事件族覆盖单元、待办、每任务最多三条本地 FTS 摘录、A/B/C 结果和尝试记录。历史两案对应的 AI 搜索轨迹独立标记，WMT 通过原文复核后追加到 `verified_increments.jsonl`，带父证据版本 ID 和截止日。通用模型建议进入人工复核，当前只有已有的 WMT 完成字段验证器能自动生成这类经过验证的补证。

运行目录通过 `runs/ai-batch/latest.json` 定位。2026-12-02 批次覆盖 50 只证券、3,250 个证券/季度/事件族单元。共 297 个待办：上下文 `CONTEXT` 2、字段缺口 `FIELD_GAP` 145、事件线索 `EVENT_LEAD` 8、来源缺口 `SOURCE_GAP` 114、覆盖缺口 `COVERAGE_GAP` 28。采集复检直接贡献 99 个来源缺口和 4 个事件线索，其余 194 个来自当前批次的常规队列。较早的 192 是另一批次，其字段缺口为 143。当前常规队列多出的两个字段缺口来自重建后入库的 Apple 历史分红。模型搜索沿用前期两案记录，独立标签及实际 API token 尚无数据。

**Acquisition audit** 把逐行比对与待补抓清单写入 `acquisition_audit.jsonl`。5 只证券有可比对表格，共 **95 条分红行**，其中 91 条匹配、4 条待核对可能匹配。另有 **45 条证券级覆盖记录**标为 `COVERAGE_UNKNOWN`，对应 45 只没有可比对表格的证券。SEC 子样本从 2,448 份符合过滤条件的低分未归档申报中选出 **99 份（4.04%）**，覆盖 50 只证券，按证券取最新现行报告和定期报告各至多一份。正文仍待补抓。该定向样本不能估计总体漏报率。

## 5 文件和数据格式

以下路径均相对于项目根目录。项目配置、报告和 SQLite 中的 `payload` 或 `result_json` 都使用 JSON。绝对日使用 `YYYY-MM-DD`，抓取时间、复核时间使用带时区的 ISO 8601 时间戳。JSON 里金额按十进制字符串表示，比例用整数对，未知字段按各路由使用省略或 `null`。

### 5.1 入口、配置和页面文件

#### 程序入口和内部模块

| 文件 | 入口 | 运行时机与职责 |
|---|---|---|
| `fetch.py` | CLI | 精选案例缺快照或需刷新时下载。 |
| `baseline.py` | CLI | 验收或精选分红规则变化后回放。 |
| `multi_event.py` | CLI | 精选多事件归档或规则变化后回放，更新阶段 3 的精选输入。 |
| `stage3_collect.py` | CLI | 初次回填或按需增量时抓基础来源、分片、候选正文。 |
| `stage3.py` | CLI | 原始快照、规则或阶段 2 结果变化后重建索引，也提供本地全文查询。 |
| `stage5.py` | CLI | 两案的定向补检、原文复验和路径复用。更新组合评测前先生成其报告。 |
| `ai_batch.py` | CLI | 阶段 3 或两案结果刷新后，生成组合队列、采集复检和 A/B/C 报告。 |
| `daily_matrix.py` | CLI | 按美东检查日联网刷新或读取当日来源回执，生成逐证券逐事件族的每日矩阵和补检任务。 |
| `acquisition_audit.py`、`ai_batch_provider.py` | 由批量程序调用 | 前者独立扫发行人分红表并抽查 SEC，后者执行可选模型调用、筛选提议与汇总用量。 |
| `app.py` | CLI | 启动本地 Flask，读取事件库和报告，人工决定写独立 SQLite。 |
| `ca_overview.py`、`ca_lifecycle.py` | CLI 和日常入口依赖 | 近期及逐公司事件视图、业务日期日报、待办及修订。 |

#### 界面文件

| 文件 | 用途 |
|---|---|
| `templates/base.html`、`_event_table.html`、`_proof.html` | 导航布局、通用事件列表、证据引文与链接。 |
| `templates/dashboard.html`、`events.html`、`event.html` | 概览、事件库和复核队列共用列表、单事件详情与人工操作。 |
| `templates/filings.html`、`coverage.html`、`runs.html`、`ai_retrieval.html`、`ai_batch.html` | SEC 候选、来源覆盖、运行历史、两案对照、批量评测及采集复检。 |
| `static/dashboard.css`、`static/published.js` | Dashboard 样式及历史静态导出的筛选脚本。 |

#### 配置和依赖

| 配置 | 数据形状 | 编辑用途 |
|---|---|---|
| `cases/us-dist.json` | 对象数组，含 `ticker`、`issuer`、`as_of`、`documents[{role,url}]`。 | 更新精选分红案例的来源，调整对应抽取规则时一并复验。 |
| `cases/multi-event.json` | 对象数组，基本字段外含 `id`、`route`，可含 `control_cutoff`。 | 配置精选多事件或提前时点对照。 |
| `cases/stage3-universe.json` | 窗口、截止日、证券对象数组。 | 冻结证券、身份、分组和官网入口。 |
| `cases/stage3-filing-labels.json` | 对象数组，含 `ticker`、`accession`、`event`、`source`。 | 定义评测要找的真实申报，对候选生成保持独立。 |
| `cases/stage5-ai-plan.json` | 对象，含搜索模式、工具、token 信息和 `case_plans[]`。逐案有 `case_id`、`queries[]`、`decision`、`candidates[]`，可含 `observed[]`、`reason`。 | 保存交互式搜索结果，供阶段 5 下载及确定性核验。 |
| `requirements-web.txt`、`requirements-stage5.txt` | pip 依赖清单。 | 安装 Flask 与 PDF 解析依赖。 |

### 5.2 原始字节、抓取清单和批次

| 位置 | 格式和记录内容 |
|---|---|
| `data/snapshots/<role>.json` | 精选来源清单。含 `url`、`final_url`、`retrieved_at`、`http_status`、`charset`、`content_type`、`sha256`。 |
| `data/snapshots/<role>.attempt.json` | 该角色的失败记录，含 URL、请求时间、HTTP 状态或异常。与成功清单可同时存在。 |
| `data/snapshots/<sha256>.html` 或 `.json` | 归档原文，文件名由原始字节计算。 |
| `data/stage3/sources/<ticker>-<role>.json` 和 `data/stage5/sources/<ticker>-<role>.json` | 最新抓取状态，含 `ticker`、`role`、`url`、`status`、`checked_at`、可选 `error` 和 `snapshot`。旧快照仍可用时，失败状态可与快照并存。快照对象还可含 HTTP 条件请求所需的 `etag` 和 `last_modified`。 |
| `data/stage3/versions/` 和 `data/stage5/versions/` | 以证券、角色、内容哈希命名的版本清单。用于定位历史原文。 |
| `data/stage3/blobs/<sha256>` 和 `data/stage5/blobs/<sha256>` | 原始字节，无扩展名。内容类型在快照清单记录。阶段 5 包含 PDF。 |
| `data/ai-batch/` | 启用组合联网下载时创建。沿用 `sources/`、`versions/`、`blobs/`。组合评测日志独立写在 `runs/ai-batch/`。 |
| `data/stage3/runs/<时间戳>.json` | 单次采集批次，含起止时间、模式、可选作用域开关和 `sources[{ticker,role,status}]`。批次级 `CACHE` 及采集尝试从这里追。 |
| `runs/ai-batch/dashboard.stdout.log`、`dashboard.stderr.log` | 最近一次后台启动选用的日志位置。更早的日志在 `runs/stage5/`，前台启动时看终端。 |

### 5.3 阶段报告与字段证据

| 文件 | 顶层与关键字段 | 审查问题 |
|---|---|---|
| `runs/stage1/results.json`、`runs/stage2/results.json` | 对象数组，`ticker`、`route`、`as_of`、`rule_version`、`status`、`fields`、`documents`、`checks`、`missing`、`conflicts`。阶段 2 额外可有 `case_id`、`verified_contract`、`review_fields`、`flags`。 | 哪个字段由哪份材料支持，什么时候可用，以及因何阻断。 |
| `runs/stage3/candidates.json` | 对象数组。SEC 行含 `id,ticker,source,filed,period,form,items,label,accession,url,score,index_url,index_sha256`。IR 行含链接、标签、来源和身份字段。 | 申报是否进入索引、评分多少、对应哪个 SEC 索引快照。 |
| `runs/stage3/dividend-signals.json` | 对象数组。含期间、单位、来源 URL、快照哈希及 `observations[{amount,filed,accession,locator}]`。 | 是哪一季度、哪种申报单位、原 JSON 的哪条记录。 |
| `runs/stage3/events.json` | 对象数组。`event_id,event_type,event_type_label,route,effective_anchor,time_basis,status,fields,missing` 为主要字段。按路由附历史时点、公告引文、核验记录或事后旁证。 | 当前事件库的明细、机器核验状态、显示日期的含义。 |
| `runs/stage3/coverage.json` | 每证券一项，含 `cik,segment,sources,gov_candidates,quarterly_signals,issuer_history_rows`。SEC 来源项可含分片及身份映射，官网来源项的 `issuer_row_rejections` 可含未入库原文和字段级诊断。 | 哪家发行人、哪个来源或分片缺证，哪些已抓行因必要日期无效而未入库。 |
| `runs/stage3/followups.json` | 对象数组，`ticker,url,status,has_snapshot,error`。 | 哪些候选实际尝试过正文采集。 |
| `runs/stage3/summary.json` | 对象。窗口、覆盖、候选计数、事件计数、批次摘要、`label_evaluation` 与 `metric_scope`。 | Dashboard 指标和排名如何计算，指标分母是什么。 |
| `runs/stage5/requests.json` | 对象，以 case ID 为键。字段缺口、已知参数、截止日、关联事件 ID，WMT 还带规则候选和预计分配证据。 | 向搜索提供了哪些上下文。 |
| `runs/stage5/comparison.json` | 对象，含模式、工具、token、查询数和 `cases[]`。逐案追 `fixed_rank,gap_rules,ai,cutoff_control,profile_replay`，其中 WMT 有后二者。 | 候选是 AI 提议还是规则得到、抓取是否成功、字段是否支持、是否能够复用。 |
| `runs/stage5/source-profile.json` | 对象，WMT 当前含 `ticker,scope,url_template,validated_accession,source_sha256,pdf_page`。未验证成功时为 `{}`。 | 保存的来源和页码是否对应当前归档原文。 |

精选案件中的字段对象形如 `fields.<name> = {value, evidence[]}`，冲突时另带 `other_values[]`。历史分红表和拆股公告使用简单字段值及事件级 `evidence`，读取者须按路由识别两类形状。证据通常有 `url`、`sha256`、`locator`、`quote` 或 `cells`、以及可选 `method`。常见定位方式如下。

- `normalized_html_chars` 指归一化文本的零基字符区间，右端点不含。查看原始 HTML 时先按 `PageText` 的文本抽取和空白归一规则处理。
- `table_index`、`row_index` 为解析后表和行的零基索引，`cells` 保留行内容。
- `json_pointer` 或信号的 `locator` 指原始 JSON 内路径。`USD~1shares` 中的 `~1` 表示路径键里的斜杠。
- `pdf_page` 是自 1 开始的 PDF 页，`normalized_page_chars` 为该页归一化文本的字符区间。
- 字符串引文若含同日完成或从公告补年份等派生逻辑，用 `method` 表明依据。定位和哈希一起使用才能回到准确版本。

下面摘取 WMT 同一次补检的两条真实记录。失败清单中 `snapshot: null` 表示该 SEC 正文没有可用归档。支持项中的 `proof.sha256` 对应 `data/stage5/blobs/` 下的文件名。

~~~json
{
  "ticker": "WMT",
  "role": "sec_rule_annual",
  "status": "ACCESS_DENIED",
  "error": "HTTP 403",
  "snapshot": null
}
~~~

~~~json
{
  "outcome": "SUPPORTED",
  "field": "completion_evidence",
  "effective_date": "2024-02-23",
  "new_per_old": {"new": 3, "old": 1},
  "proof": {
    "sha256": "68ac2d343b54d80ebde1bc900dcfd6fbee3bc855a18dd0959d37c9592a5144a8",
    "locator": {"pdf_page": 99, "normalized_page_chars": [1994, 2080]},
    "method": "DIRECT"
  }
}
~~~

### 5.4 SQLite 角色与写入边界

| 文件 | 表及主键 | 读写职责 |
|---|---|---|
| `data/ca.sqlite3` | `case_results` 主键 `(ticker,as_of,rule_version,lineage)`，`event_replays` 主键 `(case_id,as_of,rule_version,lineage)`。现有库还保留旧版 `event_results`。 | 阶段 1、2 回放历史。阶段 3 当前从阶段 2 JSON 输入事件，Dashboard 从自己的阶段 3 库查事件。 |
| `data/stage3.sqlite3` | `candidates(id)`、`dividend_signals(id)`、`event_versions(event_id,version_id)`、`current_events(event_id)`、`source_coverage(ticker)`、`official_fts`。 | `stage3.py` 写整理结果，Flask 只读。通过 `current_events` 与 `event_versions` 连表获取当前明细。 |
| `data/reviews.sqlite3` | `reviews(id,event_id,version_id,action,note,created_at)` 和 `ai_task_reviews(id,run_id,task_id,action,note,created_at)`。 | 事件复核按 `event_id + version_id`，组合复核按 `run_id + task_id`，都保留追加历史。 |

例如按当前事件的机器状态核对 Dashboard 概览，可用只读连接执行下列 SQL。

~~~sql
SELECT json_extract(v.payload, '$.status') AS status, count(*) AS events
FROM current_events AS c
JOIN event_versions AS v USING (event_id, version_id)
GROUP BY status;
~~~

## 6 Web App 操作

本地入口 [CA Evidence](http://127.0.0.1:8051/) 绑定当前电脑的 `127.0.0.1`。页面以英文显示事件类型与按钮，后端由 Flask 读取 SQLite 和预先生成的 JSON。浏览页面不会触发网页抓取、模型调用或索引重建。外部官方链接由浏览器打开。

### 6.1 页面、功能和数据来源

| 入口 | 如何操作 | 页面如何得出结果 |
|---|---|---|
| [Overview](http://127.0.0.1:8051/) | 点击覆盖、事件、已核验和待复核卡片下钻。查看核验分布、申报定位指标、正文归档率和最近 5 条按事件锚点排序的记录。 | 状态计数和评测取 `summary.json`，事件明细取当前事件视图，待复核计数结合当前人工动作现场计算。 |
| [Event library](http://127.0.0.1:8051/events) | 输入 ticker、发行人、英文事件名或日期，叠加 Event type 和 Verification 筛选。输入已存在的完整 ticker 时取精确证券。点行进入详情。 | 读取当前事件视图，按锚点降序，证券和事件 ID 用于同日排序。列表中的可读名称来自 `event_type_label`。 |
| Event detail `/events/<event_id>` | 查看显示日期角色、截止日、缺口、额外待查项、字段和文件。展开证据卡，打开原文或下载快照。MAIN 可展开逐笔分配。查看 Verification checks 和 Evidence versions。 | 查 SQLite 当前版本，`?version=<version_id>` 打开旧证据版本。来源位置来自字段级或事件级证据，人工历史取复核库。 |
| [SEC filings](http://127.0.0.1:8051/filings) | 按 ticker、accession、描述或 Form 筛选。点 **Primary filing** 看主文，点 **Filing index & exhibits** 找申报详情和附件。 | 读取 `candidates` 的 `SEC_INDEX` 行，并用 `followups.json` 为相同 URL 补充抓取状态。`INDEXED` 表示有索引而无该路径的正文跟进状态。列表按申报日期排序。评分对照在 Run history。 |
| [Review queue](http://127.0.0.1:8051/reviews) | 先查看 `BLOCKED`，进入详情确认缺口、证据和日期。填理由后保存人工决定。 | 当前机器状态低于已核验、或存在 `review_fields` 或 `flags` 时可进入队列，是否继续显示还取决于该版本的最新人工动作。 |
| [Source coverage](http://127.0.0.1:8051/coverage) | 按证券筛选。查看各来源最近状态和历史快照是否可用。点来源看官方入口，点 **Archived** 下载快照。 | 来自 `coverage.json`，顶部历史分片总数取 `summary.json`。逐分片哈希、日期区间和缺口在覆盖 JSON，页面显示总量和基础来源。 |
| [Run history](http://127.0.0.1:8051/runs) | 看采集批次、状态分布、样本的真实 accession 排名与 Top 10，以及跟进失败详情。 | 来自 `summary.json` 的批次和评测，加 `followups.json` 的正文获取清单。最细的批次按 ticker、role 到 `data/stage3/runs/` 查看。 |
| [AI retrieval](http://127.0.0.1:8051/ai-retrieval) | 对比固定排名、缺口规则、AI 和已保存路径。展开 Recorded search queries，依次看候选、错误、主张证据、发布日期和截止日对照。 | 读取 `runs/stage5/comparison.json`。本地存在报告时显示导航。有 SEC 申报身份链接、发行人 PDF 和发布日期证明，点击 ticker 回原事件。 |
| [Portfolio AI evaluation](http://127.0.0.1:8051/ai-retrieval/batch) | 按证券和任务类型筛选，查看采集复检、A/B/C、尝试日志及来源快照，按任务保存人工意见。 | 读取 `runs/ai-batch/latest.json` 指向的完整批次。意见写入 `ai_task_reviews`，按批次与任务关联。 |
| [Daily CA checks](http://127.0.0.1:8051/daily-ca) | 按美东日选择矩阵，点击格子查看已查入口、候选和 AI 网页记录。 | 读取 `runs/daily-matrix/` 运行产物。已归档且引文可定位的候选可写 `daily_ca_reviews`。 |
| **Export CSV** `/export/events.csv` | 从 Event library 导出当前筛选结果。包含 `ticker,event_type,event_type_label,date,status,missing,event_id`。 | 复用同一事件筛选。证据结构、版本详情和人工意见在事件页或数据库查阅。 |
| **Download snapshot** `/snapshots/<sha256>` | 下载支持字段的已归档内容。PDF 按 PDF 附件返回，HTML/JSON 按文本附件返回，适合检查原字节。 | 校验哈希格式、文件存在与实际 SHA-256。文件未找到返回 404，完整性校验不符返回 409。 |

### 6.2 人工复核怎么操作

1. 从 Review queue 打开事件，先核对证券、事件类别、日期角色和证据版本。
2. 逐个打开随字段保存的原文。需要核对政府文件时，可从 **Official documents → Browse SEC filings** 查看该证券，再按 accession 找附件。发现字段不一致时，在理由中写出分歧字段、官方文件及定位。
3. 选择人工动作并填写 1 至 2,000 字符的理由。页面提交当前证据版本 ID 和会话 CSRF token。会话过期或输入无效返回 400。提交期间证据版本已变化返回 409，重新加载后查看新证据。
4. 保存成功后页面回到 **Manual review**。决定和 UTC 时间见 **Review history**。旧版本可查看，只有当前版本可以提交。

| 英文按钮动作 | 键值 | 队列效果 |
|---|---|---|
| Confirm evidence | `CONFIRMED` | 当前版本退出待复核。机器核验状态与字段证据仍按证据记录展示。 |
| Flag discrepancy | `DISCREPANCY` | 当前版本退出待复核，理由与差异标记留在历史。当前页面没有单独的已标差异列表。 |
| Request more evidence | `NEEDS_EVIDENCE` | 若事件满足待复核条件，就继续留在队列。 |
| Reopen review | `REOPENED` | 若事件满足待复核条件，就重新进入队列。 |

人工提交是向复核库追加记录。业务值、机器状态和 AMC 匹配由各自流程负责。新证据产生新版本后，旧版本决定可追溯，新版本根据自身状态重新判断是否入队。当前为本机 Demo，防护包括只读事件库、独立写入库、CSRF、版本检查、参数化 SQL、请求体大小限制和浏览器响应头。多人账户、权限、审批及生产部署仍需接入。

## 7 运行排障和审计

### 7.1 从归档启动和刷新

在项目根目录打开 PowerShell，先选择当前机器上的 Python。下例从 PATH 解析，若已用虚拟环境或 Anaconda，先激活该环境。已验证解释器为 Python 3.14.6，需能使用 SQLite FTS5。安装依赖后，回放使用项目已有官方归档。

~~~powershell
$PY = (Get-Command python -ErrorAction Stop).Source
& $PY --version
& $PY -m pip install -r requirements-web.txt -r requirements-stage5.txt
& $PY baseline.py
& $PY multi_event.py
& $PY stage3.py
& $PY stage5.py
& $PY ai_batch.py
& $PY app.py --port 8051
~~~

已有最新归档、报告和 SQLite 时，演示只需最后一个命令。查看实际端口、响应和回放可分别执行以下命令。

~~~powershell
netstat -ano -p TCP | Select-String ':8051'
curl.exe --noproxy '*' -I http://127.0.0.1:8051/ai-retrieval
& $PY stage5.py --prepare
& $PY stage5.py --reuse
~~~

联网作业用 `--contact` 把实际组织名和联系邮箱写入 User-Agent。SEC 公布的 Fair Access 上限为每用户合计 10 请求/秒，阶段 3 Collector 对 SEC 请求保守地间隔至少 0.65 秒，并在本批首次遇到 SEC 429 后暂停该批 SEC 请求。避免并行启动多个采集进程，因为限流状态在各进程内。阶段 1、2 的精选来源下载独立于阶段 3 批量来源。[SEC EDGAR 访问政策](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)

~~~powershell
& $PY fetch.py --missing-only --contact '<组织名和实际联系邮箱>'
& $PY fetch.py --cases cases/multi-event.json --missing-only --contact '<组织名和实际联系邮箱>'
& $PY stage3_collect.py --finish-backfill --contact '<组织名和实际联系邮箱>'
& $PY stage3_collect.py --mode incremental --ticker WMT --contact '<组织名和实际联系邮箱>'
& $PY stage3.py
& $PY stage5.py --contact '<组织名和实际联系邮箱>'
& $PY ai_batch.py
~~~

阶段 2 报表更新后重建阶段 3，阶段 3 缺口上下文变化后再重跑阶段 5。给另一位同事复制本地回放环境时，带齐代码、`cases/`、相应 `data/` 原文及清单和所需报告。已有复核属于单独的业务记录，按交接授权处理。仅有索引或 Dashboard HTML 时，还原不到全部证据链。

### 7.2 常见故障

| 表现 | 排查和恢复 |
|---|---|
| 连接拒绝，所有本地页面都打不开 | 确认浏览器在启动服务的 Windows 电脑上，查 8051 监听和启动日志。没有监听时，在正确工作目录启动 `app.py --port 8051`。 |
| 首页正常，AI 页 404 或没有 AI 导航 | 先确认当前实例来自这份工作区。早期实例可继续返回首页但没有 AI 页面。看监听进程命令后关闭已确认的旧 Dashboard，再在同端口启动当前版。新版还需要 `runs/stage5/comparison.json`，可用 `python stage5.py` 生成。 |
| Overview、事件或报告相关页面返回 503 | 检查 `data/stage3.sqlite3` 或对应阶段 3 JSON。回放 `multi_event.py` 后运行 `stage3.py`，再用同一工作区启动。 |
| 官网手动能打开，采集记录是 403 或网络错误 | 浏览器和 Python 请求的环境可能不同。依据 `error` 判断 HTTP 拒绝、TLS 或读取错误，检查旧快照是否保留。可在合规官网路径内复试、查发行人入口或转人工。 |
| 有索引但没有原文、引文打不开或快照冲突 | 先检查是索引链接还是归档下载，再按哈希找清单和原始字节。冲突时用同一官方版本恢复并复跑校验，保留待处理证据缺口。 |
| 保存复核失败，或更新后旧案件重新入队 | 检查会话、理由和版本。重新加载当前事件后再提交。旧版本决定见 Review history，重跑后新版本按自身状态入队。 |

### 7.3 四条审计演练

| 演练 | 预期看到的证据或分支 |
|---|---|
| AAPL 除息日 | 从 Event library 查 AAPL，再打开精选历史时点的 `BLOCKED`。核对公告和日期字段，再到 AI retrieval 对照弃答。核验对象是同一个 `event_id`。 |
| WMT 拆股 | 从 AI retrieval 对照规则 403、镜像错误、年报 PDF 第 99 页和发布公告。确认 `cutoff_control` 排除了事后证据，`profile_replay` 复现相同字段、哈希和页码。 |
| MAIN 多笔分配 | 在事件详情逐笔核对三笔普通月度分红和一笔补充分红，检查所列日期、金额及 `currency` 缺口。 |
| SPLK 截止日变化 | 比较阶段 2 两条回放。2024-03-17 仅有拟议对价，后续核验才含完成证据。阶段 3 只导入具有窗口内可用锚点的结果，如需检查提前对照，从阶段 2 JSON 定位。 |

## 8 指标与后续接入

### 8.1 当前归档数据与口径

| 指标 | 归档结果 | 审查范围 |
|---|---|---|
| 基础采集覆盖 | 50 只证券有 SEC 候选，114 个基础来源中 105 个有可用快照，58/58 个窗口相关历史 SEC 分片已归档。 | `summary.json` 和逐证券 `coverage.json`。 |
| 文件候选和季度信号 | 2,527 条 SEC 候选、9 条发行人链接候选、329 条季度分红信号。 | 三类数据分别计数，信号与候选保存在各自的数据层。 |
| 当前事件记录 | 102 条，5 `VERIFIED`、2 `BLOCKED`、95 `INDICATIVE`。 | 94 条来自发行人历史表、7 条来自窗口内的阶段 2 精选回放（含阶段 1 两案）、1 条来自拆股公告。类型汇总中 96 条标签为 Cash Dividend；MAIN 组合分红另列。 |
| SEC 标注文件评测 | Top-10 命中 1/6（16.7%），同证券名次 57 / 20 / 38 / 1 / 40 / 20，中位数 29。 | 另有 6/6 可在索引找到。正文跟进另受至少 8 分、仅主索引近期条目和请求预算约束。6 条标注用于诊断排序，不能估计事件召回率。 |
| 正文跟进 | 14 条候选链接有跟进记录，1 条有归档。 | 抓取有结果与正文能支撑具体字段单独计算。 |
| AI 补检与复用 | 两个试点缺口，一个通过确定性核验，一个弃答。WMT 同版本复用时无新下载和模型调用。 | 定向试点统计。模型 token 为 `null`，暂缺批量命中率、稳定率与长期运行数据。 |

覆盖检查先看快照和分片，检索检查再看 accession 和排名，字段质量最后按事件契约查引文。运营级稳定率仍需在固定窗口重复采样。

### 8.2 尚待接入的工作

- **扩大证据覆盖。** 优先补官方可归档正文及更多版式。复杂分配应显式保留选项、默认选项、截止日、币种、限制条件和每项来源。缺字段、选项冲突或无法关联修订时保留人工分支。
- **AI 批量化。** 已有覆盖、待办、本地索引和限额调用入口。需要真实 API 配置与独立评测标签完成在线验收，并扩展各事件族的字段验证器与统一事件库版本回写。
- **真实 AMC 对账。** 取得获准的批次、字段、证券映射、数据范围与修订规则后，保留原始行及行号。按证券、事件族、日期角色、币种等字段关联，支持一对多、多候选、差异、缺证和人工待确认。只有明确批次覆盖含义，才判断某条官方事件在 AMC 是否缺失。
- **Ulysses 影子接入。** 取得真实接口契约后，先只读映射前后字段与日期，用一致的证券、价格、FX、税和持仓输入比较结果。按拆股比例、分配现金、对价、目标股数或估值定位差异。生产写入前仍需验证幂等、修订、回滚、重算、权限与运行监控。

相关设计继续见 [项目设计](archive/initial-design/CA多事件核验项目设计.md)、[详细工程设计](archive/initial-design/CA多事件核验详细工程设计.md) 和 [实施路线图](archive/initial-design/CA多事件核验实施路线图.md)。
