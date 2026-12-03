# 美国普通股公司行动历史与搜索验收

本轮固定 JGLO 的 46 只美国股票。持仓快照只决定研究名单。查询日期使用纽约时间。报告使用 2026 年 12 月 3 日凌晨的来源，当天交易时段尚未开始。原始日报及其截止时间保持不变。

## 一张表如何读

打开项目的 `outputs/jglo-latest-20261203/CA-history-46.xlsx`。每行是一只证券。最近披露日按已收录的官方来源排序，同一天的不同事件并列。供应商裁决针对另一列列出的派息期次。微软的旧期次得到 VERIFIED，12 月 2 日的派息仍是独立发现的研究记录。SEC Item 5.07 股东表决结果、开会时间和提案截止日可在治理范围查询，不计入普通股 CA 统计。登记、支付和除息使用各自的日期，只有来源明确给出才录入。计划支付日不能证明资金已到账。

## 查询

在仓库根目录运行以下命令。研究数据保存在本地 SQLite，查询只读，不调用模型。今天和过去七天以查询当时的市场日为准。固定日期用于复现这份报告。

```sh
python3 cli.py ca-history --latest
python3 cli.py ca-history --ticker MA --latest
python3 cli.py ca-history --today --on disclosed
python3 cli.py ca-history --last-days 7 --on disclosed
python3 cli.py ca-history --start 2026-11-27 --end 2026-12-03 --type cash_dividend
python3 cli.py ca-history --start 2026-12-01 --end 2026-12-10 --on pay_date
python3 cli.py ca-history --start 2026-12-03 --end 2026-12-03 --on occurs --scope governance
python3 cli.py ca-history --ticker MSFT --published-through 2026-12-03 --latest
python3 cli.py ca-history --known-at 2026-12-03T06:30:00Z --latest
```

`--on occurs` 搜索已记录的登记、除息、支付、交易、生效等不同角色，返回匹配角色和日期。`--latest` 在符合筛选条件的记录中按披露日期取各证券的最新值，保留并列。`--published-through` 查该日期以前披露、现在库中可见的资料。`--known-at` 重现系统在那个时点已经收录的版本。回填不能倒填为数月前就已知。查询不到只说明这份数据里没有匹配。已撤回版本默认不参与日程，可用 `--include-withdrawn --on disclosed` 查看最新撤回披露。

换一台机器后可以离线恢复此次冻结的数据，保留原观察时间和每条记录的 SHA-256。重复恢复相同版本不会增加记录。

```sh
python3 tools/history_archive.py restore reports/jglo-us-46/latest-2026-12-03/history.json
```

## 如何增量维护

1. 固定票池清单记录证券代码、CIK 和清单哈希。供应商最新派息行提供待核查的 claim。供应商缺行也照常扫描官方目录。
2. 使用现有 `us-monitor` 对已结束的美国日期窗口轮询。游标、失败尝试、候选公告、原件和待签核队列保存在指定的监控根目录。下面是一轮示例，日期应改为实际需要补查的已结束窗口。指定 `--interval 900` 后进程每 15 分钟处理一批。本次没有启动常驻进程。
3. 审核员对原文签核后，再通过 `--signed-store` 查询该监控目录的 `events.sqlite`。查询直接读取现行正式版本及逐字段引文，不需重新索引，不会把尚未签核的研究补录计为正式事件。新的未签核版本取代旧版本时，签核视图暂时不返回旧结论。发行人正式事件签核和第三方 claim 的 VERIFIED 裁决是两种不同对象。
4. 更多官方研究结果可以通过 `tools/update_watchlist_history.py` 从受信任的本地研究清单和已保存的 SEC 目录批量导入。使用原始的 `--research-observed-at`，仅在新证据改变记录时写入新版本。修订沿用稳定事件 ID。同股同日同类的普通与特别派息必须使用独立 ID，不能只用公告日作为事件键。重复导入时不能将当前系统时间当作较早批次的原始观察时间。
5. 独立发现、原文 SHA-256、解析质量、每次网络尝试和裁决分别留痕。补充检索与自动发现分别计数。自动候选只进入队列。AI 分歧或必查项目未完成时由现有主控持有案件，研究库不能自行发布裁决。

```sh
python3 cli.py us-monitor --root runs/model-local/jglo-monitor --universe data/watchlists/jglo-us-46/universe.txt --cohort data/watchlists/jglo-us-46/watchlist.json --issuer-registry data/watchlists/jglo-us-46/ir.json --start 2026-12-02 --through 2026-12-02 --max-jobs 46
python3 cli.py ca-history --signed-store runs/model-local/jglo-monitor/events.sqlite --latest
```

## 本轮实际运行的实验

* 每只股票取最近 90 个含首尾的日历日，从 9 月 5 日至 12 月 3 日截面。现有派息发现器独立轮询 IR 并回放 SEC 已存快照。每只最多选三份申报、每份两份文件，IR 最多两页、三个链接。完整结果在 `runs/model-local/jglo-independent-90d`。自动提议的六份文件包括一个较早的 LOW 派息和一份 MS 优先股公告。不得把六份文件当作六个命中的普通股事件。
* 使用 Codex 网页研究补查发行人公告、SEC 原文、官方历史表。清单保存在本目录的 `issuer-observations.json`。项目采集器随后尝试保存这些独立已定位的网址。网页可被检索不代表本地程序取得了可读原件。原件获取失败、页面只返回模板和 PDF 未解析都保留在 `runs/model-local/jglo-history-captures/logs`。52 个不同 URL 的最终尝试中，30 个下载成功，19 个由解析器判定可读。正式核验只接收范围内且通过哈希和解析检查的资料。
* 38 条 Stock Analysis 待查派息行先由原系统回放，再加入确实可读的官方文档重跑。同一 claim 的当前裁决取自 `runs/model-local/jglo-latest-enriched/<ticker>/decisions.sqlite`。另外 8 只没有可提交的供应商派息行。固定名单之外和非普通股的派息不能混入。
* 这份研究库有 60 条普通股相关 CA 研究记录及 48 条独立列示的治理记录。在 33 条过去 90 天的各股票最近已知派息中，自动发现对上金额和支付日 4 条，其中另对上登记日 3 条。只在同一份候选文件中比较，且要求该字段唯一。这是本轮正例参考集的抽查，无法据此估计全市场准确率或全部 CA 召回率。
* 真实 API 测试命令为 `tools/review_latest_ca.zsh AAPL`，只在终端隐式输入 key。只允许一次真实请求、零重试，并限定为对应 Apple 公告。结果回到同一案件日志，未解决的人工工单继续保持打开。日志文件中无需包含密钥。脚本按任务、日期和股票重新检查账本，并更新 JSON 和 Excel。失败、无回执或费用未知保留原状态。网页调研的 Codex 会话 token 不在项目 API 账本内。
* 逐笔与汇总结果在 `results.json`。时间指标包括独立发现墙钟、三轮指定原文取证累计墙钟和全票池规则重跑墙钟。它们是可复现的阶段耗时，不包括人工独立签核等待。初始票池和旧日报的采集耗时未重复计入。

## 下一轮验收

先针对 38 个 IR 入口缺口及 13 个 SEC 选档达到上限的发行人，按访问策略和可用官方替代链接分组。将本轮已找到的链接留作对照，用新的未参与调试的公告做盲测。随后抽取可核原文的成功样本、冲突样本和无新公告的对照样本，在各股限额和全局限额下运行真实模型。对照独立签核后再报告发现召回率、事件字段正确率、错误放行数和每个新增正确事件的成本。

查询层已容纳拆股、回购、认股权、普通股发行、并购协议及终止。美国其他 CA 的常态化发现、逐类核验和 AI 复核仍需建设。加拿大和欧洲可以使用相同的事件与版本查询，但尚未启用自动采集或裁决。扩展时先注册市场、交易场所、证券及股类身份、官方来源与市场时区，再添加该 CA 的条款、日期角色和独立签核基准。跨市场同名证券、双重上市、股份类别和币种必须分别核对。每个市场和事件类型单独验收后才能启用正式裁决。
