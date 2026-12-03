# 美国现金派息一小时验收记录

2026-12-03，北京时间 10:42–11:42。范围为美国普通股现金派息，从供应商提醒与主动查公告，到证据核验、异常恢复、人工签核、交付和独立评分。下表把每个分母和证据放在一起。美国其他公司行动、加拿大、欧洲和通用市场规则包均在本轮范围之外。

| 本轮问题 | 观察结果 | 可以得出的结论 |
|---|---|---|
| 规则能从已知公告中提全多少事件 | 36 份历史公告、16 笔参考事件，当前规则完整命中 6 笔。复用已归档模型候选重评分，风险 AI 和全量 AI 均为 16/16，负例误报 0 | 在这批调试过的公告上，风险路线历史用量 5,840 token，全量 12,790，少 54.3%。本轮模型新调用为 0。[提取回归](../../runs/module-acceptance/us-hour-20261203/extraction-regression.json) |
| 从公司名单出发，能否独立找到公告 | 36 家发行人 × 两个已结束的窗口，72/72 执行结束。早窗口读取 CMI、COP 两份候选，晚窗口 0。70 窗有明确来源缺口，ACN 的两个窗口完整性未证 | 已签核 0/72。发现召回率无值。CMI 是对新增候选公告的计数，每份公告是否含合格的新分派仍待复核。[逐窗评分](../../runs/module-acceptance/us-hour-20261203/acceptance-windows/coverage.json) |
| 给一条真实供应商申报，系统会发什么状态 | 12 只证券的公开历史快照产生 10 个可核验申报，另 2 只没有可用申报。主控发布 1 个 VERIFIED、7 个 PENDING_EVIDENCE、2 个 REVIEW_REQUIRED | 10 个版本已冻结待盲审。真实误放率和不必要的冻结率均无独立分母。[申报回放](../../runs/module-acceptance/us-hour-20261203/operational-claims/results.json) · [盲评](../../runs/module-acceptance/us-hour-20261203/operational-claims/claim-score.json) |
| 能否持续处理积压并防止重复投递 | 1,000 个模拟证券 × 2 天。作业启动后强制退出自建工作进程，重启后处理了全部 2,000 个窗口，重复窗口 0。另在消费端落库与发送确认之间注入中断 | 验证了单机调度、持久化和重投。该演练使用模拟来源，真实 1,000 只证券的访问时间、限流、token 及人工工作量仍待测。[故障演练记录](../../runs/module-acceptance/us-hour-20261203/operations-drill.json) |

## 逐模块交付

| 模块 | 实现和实测 | 尚未通过的业务验收 |
|---|---|---|
| 证券池与窗口 | 批次绑定证券代码、CIK、窗口和登记文件哈希。另登记 CHD、CLX、DOV、SWK 四个发行人及各自官方新闻目录，窗口为 12 月 4–10 日、11–17 日，共 8 窗。预登记批次会拒绝在纽约当地窗口结束前执行。[新证券池](../us_forward_discovery/december-holdout/cohort.json) · [开窗门槛演练](../../runs/module-acceptance/us-hour-20261203/future-registration.json) | 两组真实窗口须分别在纽约当地 12 月 11 日、18 日起采集、独立枚举和计分。本次没有设置周期调度 |
| 供应商提醒与接入 | Stock Analysis 表格解析同时保留原始单元格和归一化字段，记录真实取得时间、来源和 SHA。重名列、同日多条难以区分的记录、范围金额、可能覆盖最新申报的坏行会停止单案选择。运营读取与研究缓存分开写入。[供应商适配器](../../d2d/sources/vendor.py) | 商业供应商数据授权、实际交付接口、供应商稳定事件 ID、撤回和更正规约仍待对接。公开表缺少稳定 ID 时，不能凭日期自动关联改期 |
| 主动查官方披露 | 不依赖供应商触发。规则跟随同发行人 HTTPS 分页，每次保留目录哈希、下一页、预算和停止原因；按同一条新闻的日期匹配窗口。ALL、CMI、COP、NEE 均读到了三页。CMI 的 11 月 5 日日期由公告机器可读时间与正文发布日期交叉支持。[发现批次](../../runs/module-acceptance/us-hour-20261203/acceptance-windows/batches.json) | SEC 申报级原件和发行人完整历史目录仍有缺口。分页耗尽、读到零候选、日期缺失都需要保留其具体原因 |
| 有限补采与故障隔离 | 两轮从经过审计的暂缓地址出发，实际尝试 32＋8 个，取得 14＋8 份可读快照。首轮另有 12 个拒绝访问、5 个访问政策不可用、1 个 HTTP 302。首轮旧日志把该 302 的结果写作 OK，HTTP 状态保留了原始事实；已修订分类。第二轮继承已尝试 URL 和停用主机。429 保留限流信息，本轮停止该主机。[首轮](../../runs/module-acceptance/us-hour-20261203/first-replay/refill-results.json) · [增量](../../runs/module-acceptance/us-hour-20261203/dated-archive/refill-results.json) | SEC 返回 403，EOG 的 robots 请求重定向，继续通过已授权来源或发行人入口补齐。未经批准的跳转和挑战页保持停用 |
| 快照、解析与留存 | 运营采集原件按 URL 和内容哈希保留版本，更新时使用文件锁和原子替换。审核可重新读取旧版本。错误页面和不可用正文不参与比较。BLK 公告的安全策略标签曾被误判为挑战页，现已单独处理。已登记过期版本可检查指定原件库及当前解析器缓存中的残留副本。事件库正文清理保留文档哈希和关联。[快照](../../d2d/snapshots.py) · [留存](../../d2d/us_store.py) | 各来源留存期限、镜像、旧解析器副本、备份和下游数据库的统一生命周期仍需部署侧清单与执行记录 |
| 扫描 PDF 与动态网页 | Apple Vision 在一页无文本层测试 PDF 上读出 USD 0.42、支付日期、页码和文字位置。EOG 官方 PDF 在带 pypdf 的运行环境读出 29 页、28,310 字符；系统 Python 的内置读取器将其标记为不可处理。离线 Chromium 实测了内嵌脚本和两份官方目录。GILD、BLK 仅得到导航入口，各自可用于补采的公告链接为 0。[OCR](../../runs/module-acceptance/us-hour-20261203/reader-results/scanned-fixture.json) · [EOG](../../runs/module-acceptance/us-hour-20261203/reader-results/eog-text-layer-bundled.json) · [GILD](../../runs/module-acceptance/us-hour-20261203/reader-results/official-shell-investors.gilead.com.json) · [BLK](../../runs/module-acceptance/us-hour-20261203/reader-results/official-shell-ir.blackrock.com.json) | 离线衍生文本只供复核。依赖外部脚本或接口加载的完整目录、跨机 OCR 可用性和真实扫描件字段准确率仍待验收 |
| 规则、AI 与唯一裁决 | 官方可比证据是裁决前提。对符合条件的 VERIFIED 按稳定申报键分入十桶、抽一桶复核。有据异议或必需复核不足可升人工。抽查需同一份官方材料上可比较的金额和日期。已启用的定向复核策略要求看到对应文档的复核证据。书写金额与数字不符也会保留冲突并交人处理。[主控](../../d2d/coordinator.py) · [确定性核验](../../d2d/verify.py) | 本轮环境缺少可调用的模型凭据；新版本的真实模型端到端复核、人工结案耗时及误放率仍待测 |
| 经验复用与升级 | 运营系统只从已提交、当前仍有效的 VERIFIED 版本读取同证券和 CIK 的来源顺序提示，保留版本和证据哈希。后续更正使旧提示失效。另在历史校准集中检查 14 份文档，跳过另外 22 份，核实 37 次字段读取；4 次未通过原文位置检查。发现 4 个重复模式、共 11 次规则已取得的字段读取，输出提案，自动启用 0 项。[经验提案](../../runs/module-acceptance/us-hour-20261203/experience-candidates.json) | 逐条提案在独立发行人上检查错配和漏提，再评估减少了多少整次模型请求。重复字段数不能直接换算为省下的 token |
| 人工签核与独立评分 | 正式事件签核校验本机审核名册，重放也要验身份。证据包检查引文、跨度、金额及明确写出的日期角色、币种或分派类别。窗口独立参考完整时，机器因缺源或未跑而漏掉的事件计入端到端分母。申报盲评按已冻结的具体版本统计混淆矩阵、误放和冻结。[窗口评分器](../../d2d/forward_coverage.py) · [申报评分器](../../d2d/decision_assurance.py) | 实际独立签核尚为零。审核人的业务独立性、供应商授权和可接受误差阈值须由业务方落实 |
| 后台、交付和 Web | 增加积压、最老窗口、最近耗时分位、重启与模型预留用量。新本地消费端按申报键、版本和内容归档，落库后才确认，可恢复已确认的缺失副本。历史申报回放实际交付 10 个版本，重复交付新增 0 个；本地 Web 可从当前决定查看原申报、字段、证据和复核原因，实测 10 个详情页返回 HTTP 200。[交付](../../d2d/delivery.py) · [Web 实测](../../runs/module-acceptance/us-hour-20261203/dashboard-smoke.json) | 真实业务下游、生产部署、连续跨日采集、实际积压和故障响应指标仍待联调 |

## 两个会改变结论的实例

**COP 的旧公告挤掉新公告。** 首轮多取一页后，按关键词排名的旧公告占用了有限的文章读取次数，11 月 5 日的公告从早窗口消失。修复后只把同一新闻条目的日期绑定给其链接；相邻新闻、导航和跨站链接各自处理。最终早窗口恢复，晚窗口保持排除。这一例来自本次真实补采后的回放。[修复前](../../runs/module-acceptance/us-hour-20261203/after-refill/batches.json) · [最终回放](../../runs/module-acceptance/us-hour-20261203/acceptance-windows/batches.json)

**Chevron 从规则漏提到人工待复核。** 原公告同时用英文和括号数字写出每股 1.78 美元，并用过户名册说明登记日。旧规则只核对到支付日，给出 BLOCKED。现在规则要求两种金额写法相等，再读取登记日和支付日；该案规则达到 VERIFIED。主控检测到多金额风险，同时该案命中成功案件抽查。复核未完成，唯一可交付状态为 REVIEW_REQUIRED。两轮都保留了各自的结果。[初次回放](../../runs/module-acceptance/us-hour-20261203/claim-replay/results.json) · [最终回放](../../runs/module-acceptance/us-hour-20261203/operational-claims/results.json)

## 下一轮交付次序

1. **先签已有材料。** 72 窗未签核材料包含 309 条窗口内 SEC 申报，以及 102 个来源 URL 对应的 103 个快照版本。独立审核员先查看清单和原件，自行枚举正例、负例或明确缺口，再查看机器结果。对 10 条申报使用单独冻结的盲评范围。[独立材料](../../runs/module-acceptance/us-hour-20261203/independent-review/unsigned-inventory.json) · [申报登记索引](../../runs/module-acceptance/us-hour-20261203/operational-claims/blind-index.json)
2. **按缺口补原件。** 优先处理晚窗口 ALL、AXP、BDX、NOC 的申报级附件目录，以及 33 份 8-K 的主件或发行人认可的镜像。已有 29/33 张目录表的网页查阅记录。按官方 URL 在此次证据包可读取并重新计算哈希的 SEC 目录和主件各为 0/33；CMI 有可重验的发行人主件镜像 1 份。[按 accession 排序的 33 份申报补采清单](../../runs/module-acceptance/us-hour-20261203/filing-recovery-queue.json)。本轮补采成功项均来自公司站点。对 GILD、BLK 寻找发行人明确发布、可枚举且允许访问的目录或订阅源。每取得一份新原件，都保存 URL、SHA、日期、来源权限与发现轨迹。[基线缺口](09-window-coverage.md)
3. **按新窗口检验泛化。** 两个 12 月窗口结束后，使用冻结配置各跑一遍；同时提交独立答案。分别报告发现召回、字段准确、错误放行、过度冻结、真实模型调用和每笔新增正确事件的成本。
4. **接真实运行环境。** 配置已有模型服务的运行凭据、试点消费方和人工队列。在部署环境验证跨日、限流、实际更正、确认中断和补投，再决定证券池扩容。需要业务方确定放行阈值和响应时限。

最终回归在内置依赖环境通过 404/404 项；系统 Python 通过 403 项，缺少可选 pypdf 跳过 1 项。验收脚本另行复算了 72 个窗口的评分，检查了两个批次的审计链，并逐份重新读取 103 个快照版本核对原件哈希。[最终验证记录](../../runs/module-acceptance/us-hour-20261203/validation.json) · [验收证据与复跑命令](../../runs/module-acceptance/us-hour-20261203/README.md)
