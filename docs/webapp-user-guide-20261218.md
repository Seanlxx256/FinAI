# FinAI Corporate Actions Webapp 使用说明

版本日期：2026-12-18  
适用版本：`codex/combined-ca` 分支提交 `d14aaa4`  
文档语言：中文；页面展示语言：英文。

## 1. 页面用途与访问入口

FinAI Corporate Actions Evidence 用于查看公司行动测试结果、字段完整性、GT 与 Agent 对照、官方证据和运行信息。它展示已生成的数据快照，不会在打开网页时重新抓取公告或调用模型。

- 线上地址：[GitHub Pages](https://seanlxx256.github.io/FinAI/)。
- 当前本地预览：[1218 Webapp](http://127.0.0.1:8898/)，需要本机预览服务正在运行。
- 项目位置：`E:/work/_UBS/combined-ca-1218`。

当前页面共包含280条记录：200条11-CA盲测记录，以及80条Legacy记录。200条盲测参考归并为198个独立的 `(ticker, announcement_date)` 任务；一个任务可能对应多个事件分项，不能将任务数和记录数混为一谈。

## 2. 建议查看顺序

1. 在 **Dataset** 选择 **11-CA Blind Engine (200)**。
2. 查看顶部 **Accuracy**，确认主评分及分子分母。
3. 查看 **Required Field Completeness** 分类表，判断问题集中在哪类CA。
4. 使用 **CA type**、**Status** 或 **Search** 定位记录。
5. 展开该行详情，检查 **Required completeness group**、GT/Agent字段对照、原文证据和运行告警。
6. 添加 **Review note**，然后按需要导出CSV或Excel。

## 3. 数据集说明

| Dataset | 内容 | 使用方式 |
|---|---|---|
| 11-CA Blind Engine (200) | 11类美股CA；仅输入ticker与公告日；严格同日窗口 | 当前主要调优与评分对象 |
| Legacy | 40条美股股息、20条美股非股息PIT、20条加拿大股息试验记录 | 查看历史工作流；保留各自原有评分 |
| All / Combined（组合视图） | 两类数据合计280条 | 综合浏览；不将不同基准混成一个CA正确率 |

切换Dataset会改变当前明细数据集。Legacy的历史通过率、组合视图的Verified数量，与11-CA主正确率属于不同指标。

## 4. 主正确率：Accuracy

页面11-CA主正确率使用事件级完整性口径：

```text
Accuracy = (A + B) / (A + B + C)
```

| 分组 | 英文展示 | 定义 |
|---|---|---|
| A | All Applicable Correct | 事件已检出，全部适用required均有正确值；GT没有未披露项。合法不适用项不要求填值。 |
| B | All Available Correct | 事件已检出，公告当日可得required值已全部找对，其余required在GT中为未披露。 |
| C | Missing / Incorrect | 当日可得required存在漏提、错值，或事件未检出。 |
| D | Not Scored | 当前不参与引擎字段评分的退市和停牌记录，单列、不计分母。 |

“找全”要求值与GT匹配，不是只要求字段非空；Agent自己说未披露，也不能替代GT对未披露的判断。

当前历史快照：

```text
A = 69，B = 52，C = 59，D = 20
可评数量 = 180
正确率 = 121 / 180 = 67.2%
```

此评分沿用 **Contract** 口径，包含允许的规则推导值。例如合约允许的除息日或币种推导可以计为正确，但不等于原文显式披露。

**A/B不等于全部质量检查通过。** 当前121条可得字段全正确的记录中，6条仍有额外误填或状态错误，值与状态同时全通过的是115条。页面保留这两个数量，不能用A/B直接代替Verified、人工签核或生产READY。

## 5. Required Field Completeness 分类表

该表按CA类型展示总数、A/B/C/D，以及该类型的正确率。当前基线如下：

| CA类型 | 总数 | A | B | C | D | 正确率 |
|---|---:|---:|---:|---:|---:|---:|
| Stock Split / Rev | 20 | 8 | 0 | 12 | 0 | 40.0% |
| Buyback / Tender | 25 | 4 | 19 | 2 | 0 | 92.0% |
| Demerger / Spin-off | 11 | 0 | 8 | 3 | 0 | 72.7% |
| Special Cash Div | 20 | 2 | 13 | 5 | 0 | 75.0% |
| Stock / Bonus Div | 20 | 13 | 1 | 6 | 0 | 70.0% |
| Merger & Acq | 22 | 10 | 1 | 11 | 0 | 50.0% |
| Rights Issue | 11 | 0 | 0 | 11 | 0 | 0.0% |
| Return of Capital | 10 | 0 | 10 | 0 | 0 | 100.0% |
| Regular Cash Div | 41 | 32 | 0 | 9 | 0 | 78.0% |
| Delisting | 10 | 0 | 0 | 0 | 10 | N/A |
| Trading Suspension | 10 | 0 | 0 | 0 | 10 | N/A |
| 合计 | 200 | 69 | 52 | 59 | 20 | 67.2% |

这张分类表和顶部KPI是全套数据集汇总，**不会随下方明细筛选改变**。下方的 **Showing x / y** 表示当前明细筛选结果，不是主评分的新分母。页面目前没有独立的A/B/C筛选控件；单条分组在详情中查看。

C组59条中，7条事件未检出，52条已检出事件但字段未全对。更细审计中，前者分为4条未发现公告/来源和3条识别/路由问题；后者分为19条仅漏提、26条仅错值、7条两者并存。这是已归档结果的表现分类，具体抽取或合并根因需结合运行过程核查。

## 6. 其他KPI如何理解

| 页面指标 | 当前值 | 含义 |
|---|---|---|
| Event coverage | 200 | 本次参考记录数量，不能当作真实市场覆盖率 |
| Event recall | 193/200，96.5% | 检出的参考事件比例；检出不表示字段找全，也不衡量全部多报问题 |
| Value acc (Contract) | 529/633，83.6% | 633个有值可评字段中，正确字段的比例；允许指定推导 |
| Value acc (Explicit) | 497/633，78.5% | 使用现有严格显式证据口径的字段命中比例 |
| Status accuracy | 740/816，90.7% | 816个字段检查点的状态判断正确率 |
| Fabricated fields | 7 | GT为未披露或不适用，预测却填值的字段数 |
| Model & tokens | 759次调用 | 归档运行的调用与Token信息，不是打开页面产生的调用 |

主正确率67.2%按事件计数，字段值正确率83.6%按字段计数。一个事件即使只错一个required字段，也不能进入A/B，所以两者不同是正常现象。

## 7. 筛选与明细表

| 控件 | 功能 |
|---|---|
| Dataset | 切换数据集 |
| Region | 按市场筛选，如United States、Canada |
| CA type | 按公司行动类型筛选 |
| Status | 按Verified、Indicative、Blocked筛选 |
| Min confidence | 按最低置信度筛选 |
| Evidence source | 按证据来源筛选，包括无证据记录 |
| Search | 搜索ticker、事件类型、日期、备注等 |
| Reset | 清除筛选条件 |

明细表主要列：

- **Ticker / Market / Type**：证券代码、市场和CA类型。
- **Announcement**：本次GT任务采用的公告日；不一定是事件最终生效日。
- **Ex-date / Event**：除息/除权日期或相应事件日期，注意单元格中的日期角色说明。
- **Record / Pay**：登记日与支付日。
- **Amount / Term、Currency**：关键金额、比例或条款，以及币种。
- **Status、Conf.、Details**：展示状态、0–5分置信度和详情入口。

可点击带排序功能的表头排序。表格较宽时可横向滚动，或使用页面左右箭头。

## 8. Status、分组与置信度是三个概念

当前11-CA页面状态的实现：

- **Verified**：有值可评的事件中，可评字段值全部命中且无GT未披露/不适用误填；不保证所有状态都正确。已检出的零引擎评分字段事件也可能显示Verified。
- **Indicative**：事件已检出，但存在字段错值、漏提或误填。
- **Blocked**：本次评测未检出对应事件。

这些是当前快照页面的展示标签，不是完整的生产生命周期状态，也不等同于人工已审核。因此A/B数量不会必然等于Verified数量；D组显示Verified也不代表其业务字段已全面评测。

**Conf.** 是0–5分的启发式评分，主要由完整性、直接证据权威性和一致性组成，不能解释为统计概率。存在合约推导字段时，相关分数受到约束；详情中的Business confidence与direct evidence标记也应一起查看。

## 9. 展开详情：定位具体问题

**Field comparison · GT vs Agent**：查看每个字段的GT和Agent结果。GT为未披露/不适用时，要特别检查Agent是否仍填了值；日期要区分公告、生效、除权、登记和支付等角色。

**Required completeness group**：在运行指标区显示该条记录的A/B/C/D分组。

**Evidence text / URLs**：查看证据摘录、来源链接、文档信息和支持的字段。数字出现在原文不一定意味着字段含义正确，例如参考市价不一定是回购价格。

**Confidence breakdown**：查看完整性、权威性、一致性及除息日/币种的依据。推导依据不等于直接披露。

**Run metrics**：查看耗时、文档数量、发现通道、路由模式、抽取方式和case state。`human_review_required` 等运行状态提示需要复核，不能仅凭主评分通过将其忽略。

## 10. Review note、导出与邮件

### Review note

在详情中输入备注，系统保存在当前浏览器的localStorage，并用于相关导出。备注不会自动写回GitHub、修改GT或影响评分。同一浏览器的本地地址与线上地址属于不同站点，备注不会自动共享；换设备、换浏览器或清理站点数据也不会自动保留。

### Export CSV / Export Excel

导出当前筛选结果。需要导出全部记录时，先选择目标Dataset并清除其他筛选。CSV采用适合Excel打开的UTF-8 BOM格式；Excel按钮生成`.xlsx`。

导出包含格式化字段检查、来源信息及备注。当前导出模板并非816项字段审计原表，也不要假定它包含网页每一项KPI或A/B/C/D分类表；主评分以页面分类汇总及评测文件为准。

### Send email

打开邮件准备窗口，填写收件人、主题、正文并选择记录范围。GitHub Pages本身是静态站点；在没有可用邮件后端或本地辅助服务时，页面下载包含表格和附件的`.eml`未发送草稿，需要在邮件客户端打开后自行发送。下载草稿不代表邮件已发出。配置了后端/辅助服务时，行为以页面显示的发送结果为准。

## 11. 数据更新与版本

当前200条结果来自2026-12-17归档运行，2026-12-18增加完整性分组和英文展示。67.2%是对原有结果的新统计口径，不是模型重跑后的提升。

数据来源：

- GT：`data/ca-engine-groundtruth-v2.2-sameday.json`。
- 预测、评测和任务信息：`reports/ca-11-blind-snapshot/`。
- 页面打包文件：`webapp/data.json`、`webapp/data.js`。
- 评分实现：`d2d/ca_completeness.py`。
- 评分规范：[Required字段完整性设计](ca-required-completeness-scoring-20261218.md)。

新运行结果需要经过评测、快照发布与页面数据构建，再提交到GitHub并完成Pages部署，线上才会变化。浏览器刷新不会发起新一轮200条测试。发布后页面资源使用版本标记；仍看到旧内容时可强制刷新，并确认打开的是线上地址或正确的本地端口。

后续调优应同时对比：主正确率、A/B/C/D数量、修复与回退记录、误填/状态错误、事件发现表现和成本耗时。不同GT或样本范围的结果应分别注明，不能直接当作同一基线的提升。
