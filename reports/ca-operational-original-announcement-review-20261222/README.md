本轮已实读原20条的官方原文，新增独立GT复核稿，未接入正在运行的回测。

本轮没有修改任何Agent、模型、提示、工具、运行配置或其他CA数据；没有启动Agent测试；没有切换冻结GT指针，也没有改写上一轮候选GT。所有新增仓库文件仅在本目录下，GT修订稿为gt-reviewed-20.json，父记录为parent-original-20.json，逐字段前后差异为changes.json。

20条原记录和原任务日全部保留，不增加新公告节点。其中19条支持原CA正例标签，1条LASE原公告仅为合规警告，退市正例标签不成立。不能把这1条当作字段未披露的B类退市成功案例；也没有用NOT_APPLICABLE豁免required。是否换一个真正退市事件补足20个正例，留待后续任务。

| 原退市记录 | 原公告直接披露最后交易日 | 原公告直接披露退市生效日 | 本次结论 |
|---|---|---|---|
| SSRM | 2025-04-04 | 2025-04-08 | 保留；原文时间表完整。受影响的是ASX CDI，非美国普通股 |
| INDV | 2025-07-24 | 2025-07-25，英国时间08:00 | 补入旧GT漏存的两项；都是2025-06-02原公告内容 |
| TCON | 未明示 | 未明示 | 6月13日是开盘停牌；旧6月12日最后交易日没有原文直接依据，撤出明示值 |
| SYRS | 未披露 | 预计约2025-03-20 | 保留生效日；1月6日是历史合规通知日 |
| HYZN | 未明示 | 只有相对规则 | 披露约3月4日计划提交Form 25、提交10天后退市；旧3月14日并非原文明示日期 |
| LASE | 不接受退市正例标签 | 不接受退市正例标签 | 只是10-Q逾期合规缺陷通知及整改期限，并未宣布退市 |
| UPLD | 预计约2026-12-24 | 预计约2026-12-28 | 两日期均原文明示；保留预计语义，不说已经实际发生 |
| GLBZ | 未明示 | 预计2026-01-01 | 12月22日是预计Form 25提交及停牌日，不是明示最后交易日 |
| SANW | 未披露 | 只有相对规则 | 旧8月4日是计划Form 15日期，不能当作退市日 |
| AFIB | 未明示 | 只有相对规则 | 5月9日是停牌/转OTC交易日；原文给出Form 25已于5月16日提交，提交10天后退市 |

这里的“未明示”指原公告没有直接写出该字段对应的日历日期，不代表不能按另外约定的规则推导，更不代表永久不会披露。

相对规则单独保留：HYZN、SANW、AFIB的原公告都不是完全没有时间信息。前两条的Form 25基准是计划日期，不能把推算日期当作已经确定的实际生效日。AFIB的基准提交日期已披露，5月16日加10个日历日可以得到5月26日；修订稿已将2024-05-26存为DERIVED候选，尚未作为明示日期接受。这个口径需与后续两类CA日期推导合同统一，不在本轮改Agent。原有错值和依据永久保存在parent-original-20.json及changes.json。

| 原停牌记录 | 原公告停牌开始时间（ET） | 原暂停令到期时间（ET） | 实际复牌日 |
|---|---|---|---|
| MGN | 2026-12-14 20:00 | 2026-12-28 19:59 | 原公告未披露 |
| TJGC | 2026-10-15 04:00 | 2026-10-28 23:59 | 原公告未披露 |
| HCHL | 2026-06-12 04:00 | 2026-06-26 23:59 | 原公告未披露 |
| TCGL | 2026-02-02 04:00 | 2026-02-02 23:59 | 原公告未披露 |
| JMG | 2026-01-15 04:00 | 2026-01-29 23:59 | 原公告未披露 |
| MAGH | 2025-12-05 04:00 | 2025-12-18 23:59 | 原公告未披露 |
| MAMK | 2025-11-17 04:00 | 2025-12-01 23:59 | 原公告未披露 |
| MCTA | 2025-11-12 04:00 | 2025-11-25 23:59 | 原公告未披露 |
| LAWR | 2025-10-23 04:00 | 2025-11-05 23:59 | 原公告未披露 |
| PC | 2025-10-17 04:00 | 2025-10-30 23:59 | 原公告未披露 |

10条已完整核对SEC原始命令及同期摘要，实际复牌日从UNRESOLVED改为NOT_DISCLOSED_AT_ANNOUNCEMENT。这是原公告范围内的缺失结论，不是永久缺失，也不采用暂停令次日自动复牌的推断。10条补充了原文明确的CIK、时刻和上市交易所；SEC命令的受影响市场范围与背景中的上市交易所分别保存。MAMK旧开始日2025-11-14是公告日，原文实际开始日是2025-11-17，本次修正。TCGL原文确实为同日开始和结束；MGN原文明示20:00至次两周19:59，没有套用04:00/23:59的常见默认值。

JSON保存原文ET时区及America/New_York归一化时间，夏令时按对应日期保存UTC偏移。该独立候选稿比旧GT具有更细的时间精度；尚未切换现有评分器，不能把当前原链路的日精度输出误当作已经通过这些新时刻要求。

本次GT状态：

- 原记录20条：退市10＋停牌10；有效正例19＋待改标1。
- 有效退市9条：3条明示required完整（SSRM、INDV、UPLD）；6条仍缺至少一项明示日期，其中HYZN、SANW、AFIB保留了相对生效规则，日期决议状态为UNRESOLVED。
- 有效停牌10条：开始时刻、身份和市场信息均已核对；10条实际复牌日均为原公告未披露。
- 没有原文抓取失败后冒充未披露的案例；本轮用于下结论的20份原始材料及10份配套SEC命令均成功实读。HYZN/SANW/GLBZ还检查了同一accession的8-K正文。
- 51项value/status差异包含名称/CIK补充、精度升级、缺失状态核实和旧值撤下，不等于51项错误修复，也不是Agent能力提升。

逐条来源：

- SSRM：[CA-delisting-01](https://www.sec.gov/Archives/edgar/data/921638/000092163825000049/ssrminingtovoluntarilydeli.htm)
- INDV：[CA-delisting-02](https://www.sec.gov/Archives/edgar/data/1625297/000162529725000035/ex991pressreleaseintention.htm)
- TCON：[CA-delisting-03](https://www.sec.gov/Archives/edgar/data/1394319/000095017024072265/tcon-20240611.htm)
- SYRS：[CA-delisting-04](https://www.sec.gov/Archives/edgar/data/1556263/000119312525042498/d926755dex991.htm)
- HYZN：[CA-delisting-05](https://www.sec.gov/Archives/edgar/data/1716583/000171658325000026/a02_20x2025xexhibit991.htm)
- LASE：[CA-delisting-06](https://www.sec.gov/Archives/edgar/data/1807887/000149315224033913/form8-k.htm)
- UPLD：[CA-delisting-07](https://www.sec.gov/Archives/edgar/data/1505155/000150515526000089/pressreleasedecember82026-.htm)
- GLBZ：[CA-delisting-08](https://www.sec.gov/Archives/edgar/data/890066/000155278125000461/e25456_ex99-1.htm)
- SANW：[CA-delisting-09](https://www.sec.gov/Archives/edgar/data/1477246/000164117225019525/ex99-1.htm)
- AFIB：[CA-delisting-10](https://www.sec.gov/Archives/edgar/data/1522860/000162828024024029/afib-20240517.htm)
- MGN：[CA-suspension-01](https://www.sec.gov/files/litigation/suspensions/2026/34-107167-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2026/34-107167.pdf)
- TJGC：[CA-suspension-02](https://www.sec.gov/files/litigation/suspensions/2026/34-106668-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2026/34-106668.pdf)
- HCHL：[CA-suspension-03](https://www.sec.gov/files/litigation/suspensions/2026/34-105675-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2026/34-105675.pdf)
- TCGL：[CA-suspension-04](https://www.sec.gov/files/litigation/suspensions/2026/34-104763-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2026/34-104763.pdf)
- JMG：[CA-suspension-05](https://www.sec.gov/files/litigation/suspensions/2026/34-104613-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2026/34-104613.pdf)
- MAGH：[CA-suspension-06](https://www.sec.gov/files/litigation/suspensions/2025/34-104317-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2025/34-104317.pdf)
- MAMK：[CA-suspension-07](https://www.sec.gov/files/litigation/suspensions/2025/34-104180-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2025/34-104180.pdf)
- MCTA：[CA-suspension-08](https://www.sec.gov/files/litigation/suspensions/2025/34-104176-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2025/34-104176.pdf)
- LAWR：[CA-suspension-09](https://www.sec.gov/files/litigation/suspensions/2025/34-104169-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2025/34-104169.pdf)
- PC：[CA-suspension-10](https://www.sec.gov/files/litigation/suspensions/2025/34-104168-ts.pdf)；[原始命令](https://www.sec.gov/files/litigation/suspensions/2025/34-104168.pdf)

证据保存说明：field-evidence.json逐字段保存来源和核验说明；sec-retrieval-3/4/5/6.txt为SEC命令与摘要的浏览器检索记录。没有把搜索摘要作为最终证据，没有声称这些浏览器文本的哈希就是原PDF字节哈希。原公告中的预计日期仍是当时已知的计划，不使用之后是否实际执行的信息倒改历史。

validation.json核对20个原ID、required结构、19个有效正例、3条明示完整记录、10条复牌缺失结论以及共享父GT哈希不变。未修改原有代码或冻结数据，未发布Webapp分数。本次只完成GT原文复核；没有进行Agent能力测试。
