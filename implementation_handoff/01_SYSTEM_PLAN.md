# CA Evidence 规则与 AI 协作系统方案

## 目标与当前事实

规则承担常规检索、标准提取、精确计算和最终验证；AI 承担复杂文档选择、语义提取及异常解释。先聚焦现金分红，不同时扩展拆股、配股、并购等事件。AI 输出为待验证候选事实，不能直接设置 VERIFIED。

交接时 README §0 报告 91 个案例、841 份快照、180 项测试；这些是仓库文档声明，本次交接未重新运行测试。23 个真实 payer 案例的 candidate 放行率为 52.17%，并非准确率；人工复核为零；既有数据划分均受规则调优影响。新实验不能把这批案例当作干净的泛化样本。

## 现有失效入口

| 入口 | 代码依据 | 实施方向 |
|---|---|---|
| 文档发现遗漏 | d2d/sources/issuer.py 的 _BAD 排除 .pdf，_GOOD 主要为英文词 | 支持 PDF 候选、语言扩展和公告索引 |
| 固定检索范围 | d2d/router.py 候选数量与日期窗口受限 | 按缺口分类扩展，并共享总预算 |
| 内容损坏 | d2d/net.py 的 _decode 固定 UTF-8 解码 | 保存字节、识别编码和格式、记录解析质量 |
| 事件匹配脆弱 | d2d/verify.py 的 _same_event 主要使用日期并允许部分三天差异 | 证券、事件组成和日期联合匹配；保持歧义 |
| 字段齐全即停止 | d2d/router.py 的 _covered | 区分覆盖、独立佐证、修订检查三类完成条件 |
| 负面记忆固化 | issuer_unproductive 可跳过整个来源 | 按失败类型设置 TTL 和受控重探 |
| 美国假设耦合 | ticker 到 CIK、裸美元符号到 USD、美国日历 | 引入市场与上市地点上下文 |

上述为代码观察和风险判断，并不意味着每个入口都已导致当前案例误判。先用 P0 的失败分类与样本验证影响。

## 目标处理链路

证券与市场身份解析 → 文档发现 → 受控抓取 → 内容质量检查 → 结构化解析 → 规则提取 → 必要时 AI 提取 → 统一候选事实 → 事件匹配 → 证据与市场规则验证 → 业务结论与诊断。

抓取失败、内容解析失败、无相关事件、提取歧义、事件身份不明、证据冲突必须分别记录，不能统称没有证据。保留现有业务状态，增加诊断字段即可；预算用尽属于运行诊断，不能被解释为分红不存在。

## AI 介入与边界

第一轮仅实现提取后备路径，并以 shadow 模式运行。触发条件包括相关内容存在但字段缺失、多金额或多事件、无法处理的语言或版式。对于源站不可访问，不发送空页面给模型反复尝试；先解决来源或转人工。

AI 输入包含文档 ID、相关片段、表头脚注、来源位置、证券与市场上下文、输出 schema。事实提取阶段默认不提供待核验金额和日期；先独立提取事件再比较 claim。检索排序可使用 claim 的线索，但不能把线索当成事实证明。

AI 为每个事件返回候选字段，最少包含：security_reference、event_component、declaration_status、amount_raw、currency_raw、date_roles、quote、doc_id、chunk_id、span、ambiguities。每个非空字段需要自己的证据定位；缺失字段返回 null，不能补猜。

规范化交给可审计代码：保留原文金额，使用 Decimal；日期歧义不按模型偏好消解；裸 $ 不跨市场默认 USD；pence 与 pounds、分红币种与交易币种分别处理。

统一验证器检查 schema、引文存在、位置对应、引文对字段的支持、证券与事件绑定、来源权威性、时点可用性、修订关系和适用规则。逐字引文存在不能证明整条记录语义正确。冲突保持 unresolved，或发起有预算的补证；不能用模型置信度或多数投票覆盖冲突。

模型不能直接访问任意网络、调用 shell、改写快照、修改规则或给自己授权。网页和 PDF 内的指令作为不可信内容。候选 URL 由抓取器验证协议、允许域和目标地址，禁止本机及内网目标；重定向也要检查。保留 robots、限流、拒绝访问及断路逻辑。

## 文档解析与来源血缘

原始快照字节不可变；解析输出单独保存，并包含 parser_version、content_hash、encoding、content_type、quality_status。压缩解码和字符解码分阶段处理，扩展缓存元数据时兼容旧记录。

HTML 保留表格单元、表头和脚注关联；PDF 先提取文本，文本不足才进入 OCR。PDF 引用保留页码和可用的坐标；OCR 与原页建立映射。动态页面仅在检测为 shell 且允许访问时使用受控渲染；优先尝试允许的嵌入数据或接口。

SEC EX-99.1 和发行人网站的同一公告通常是同一来源的副本。记录 origin_class、origin_fingerprint 和副本关系；字段覆盖度、来源独立性、修订检查分别报告。不能把两个域名或两个模型当成独立证据。

## 成本与调度

结构化接口优先，其次规则，最后 AI。先用标题、结构、关键词和检索选片段，保留上下文并允许一次受控扩展，避免过滤阶段永久丢失证据。对规则成功案例随机审计，捕捉静默误判。

提取缓存键至少包含内容哈希、解析版本、片段选择版本、schema 版本、模型标识、提示版本、规范化上下文哈希及提取配置。缓存命中仍须重新执行当前验证规则。验证缓存另含规则版本、市场身份、核验时点和 claim 哈希。

每案例配置 max_requests、max_wall_time、max_ai_calls、max_input_tokens、max_output_tokens、max_retries 和可选金额预算。重试和模型升级共享预算，调用前预留输入及最大输出额度，调用后按实际 usage 对账。未知 usage 与估算分别标记，不能伪造实际消耗。

第一轮可用可配置起始值：最多 2 次 AI 调用，累计 6000 输入 token、2000 输出 token，AI 路径总时限 30 秒。这是待实测调优的实验值，不是性能承诺；需要预处理、请求超时和取消支持共同约束。

成本报告同时包含模型、网络、浏览器、OCR 和人工成本；只允许依据已配置价格表给出金额，注明币种、生效日和估算范围。目标是每个正确核验事件的总成本，而非调用次数最低。

## 多市场数据模型

Security 增加 issuer_id、instrument_id、ISIN（如可得）、share_class、listing_id、MIC、local_ticker、trading_currency、可选 depositary_ratio。发行人、证券和上市地点必须分开；CIK 是美国发行人标识之一，不能当全球证券主键。

DistributionEvent 增加事件 ID、来源事件 ID、普通或特别组成、原始金额、每股单位、币种、gross_or_net、公告与各业务日期、proposed 或 declared 等状态、supersedes 关系。

Document 和 Evidence 保留 published_at、first_observed_at、fetched_at 与 availability_basis。后来抓到的网页不能自动证明历史时点已存在。历史回放明确区分重建与严格时点核验。

MarketProfile 按上市交易地点及必要的结算上下文选择，包含来源适配器、语言数字格式、交易与结算日历、证据政策、除息及例外规则、effective_from、effective_to、rule_id、依据链接与复核状态。未知规则禁止套用美国默认值。结算周期本身不足以决定所有除息安排。

## 来源调研与市场推进

美国先保留 EDGAR 和发行人 IR。加拿大先做 TSX 普通股现金分红，覆盖 CAD 与 USD、英法文、交叉上市。欧洲分别做英国与一个 Euronext 市场，不能将欧洲视作单一数据源或规则。特别分红、选择性币种、股票替代、存托凭证可以先识别并拒绝自动放行，后续专项支持。

以下为调研入口，上线前须重新核实适用范围、版本、访问条件和许可：

- [SEC 官方 API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)：submissions 与 XBRL，不代表覆盖完整分红字段。
- [TSXV T+1 通知](https://www.tsx.com/en/resource/3163)：加拿大 2024 年 5 月 27 日切换，以及过渡日例外；不能替代逐交易所规则核验。
- [AMF 欧洲 T+1 说明](https://www.amf-france.org/en/news-publications/depth/settlement-cycle-t1)：相关欧盟交易计划于 2027 年 10 月 11 日切换。
- [LSE 股息时间表入口](https://www.londonstockexchange.com/en/resources/markets-products/rules-and-regulations/dividend-procedure-timetable)：按事件年份选版本。
- [CSA 电子文件说明](https://www.securities-administrators.ca/wp-content/uploads/2022/12/SEDAR-Privacy-Statement.pdf)：包括订阅式批量分发说明；不预设免费公开 API 或抓取许可。

规则继续承担大多数稳定工作可节省 token，但节省比例须实测。示例中 1000 个事件各 20000 输入 token 为 2000 万；若规则完成 75%，其余各用 3000，则为 75 万，减少 96.25%。该比例只是算术示例，不能作为项目成果。
