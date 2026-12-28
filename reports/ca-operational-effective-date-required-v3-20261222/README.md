退市业务required现仅为delisting_effective_date。last_trading_date、affected_exchange、issuer_identity保留为辅助/身份信息，不再进入此独立修订稿的退市required完整率计算。

这次只新增独立GT修订文件和说明，不改Agent、提示、模型、运行配置、冻结GT指针、其他CA数据或Webapp，不启动回测。上一版原文核验稿保持不变。

| 类型 | 原记录数 | Required有完整值 | Required缺值 | 原标签不成立 |
|---|---:|---:|---:|---:|
| 退市 | 10 | 5 | 4 | 1 |
| 停牌 | 10 | 0 | 10 | 0 |
| 总计 | 20 | 5 | 14 | 1 |

退市完整5条：SSRM 2025-04-08；INDV 2025-07-25；SYRS 2025-03-20；UPLD 2026-12-28；GLBZ 2026-01-01。日期保留原公告的预计/计划语义，不代表实际执行结果已确认。

退市缺值4条：

| 证券 | 为什么没有完整日期 |
|---|---|
| TCON | 原公告只披露停牌开始日期及后续Form 25退市程序，没有明确退市生效日，状态NOT_DISCLOSED_AT_ANNOUNCEMENT |
| HYZN | 原公告为预计约3月4日提交Form 25、提交10天后生效；相对规则保留，日历日期暂UNRESOLVED |
| SANW | 原公告为预计约7月24日提交Form 25、提交10天后生效；8月4日实际属于Form 15日期，相对规则保留，日历日期暂UNRESOLVED |
| AFIB | 原公告明确5月16日提交Form 25、10天后生效；可推导5月26日的候选保留，尚未作为已接受日历日期，暂UNRESOLVED |

LASE仍保留原ID，但原公告只是上市合规缺陷通知，不能当退市正例或B类成功样本。

停牌10条的原始命令和同期摘要都已核对：有开始时刻、命令到期时刻、证券身份和市场信息；没有披露实际复牌日。实际复牌字段保留required并标记NOT_DISCLOSED_AT_ANNOUNCEMENT；命令到期不能自动替代复牌。后续可能披露复牌，也可能继续停牌，本轮不引入任何后续公告。

公告级评分规则：如果Agent正确识别事件、找全原公告已披露的required字段，并对未披露的复牌字段保持空值，不编造，则归B，计入(A+B)/(A+B+C)的通过数。不是GT缺复牌日就自动给Agent B；如果事件没找到、已披露的开始时刻漏抽/取错，或把暂停令到期当复牌，仍不能通过。B只表示这次公告抽取成功，不结束持续跟踪。

GT有完整值与Agent成功类别不同：当前5条具备A类成功条件，11条具备B类成功条件（停牌10条＋TCON），另3条相对日期决议待确定，LASE1条标签无效。这些是GT条件分布，不是Agent成绩；本轮没有计算任何Agent通过率。

来源、逐字段证据和原文核验经过沿用上一版reports/ca-operational-original-announcement-review-20261222。新GT仍为SOURCE_REVIEWED_CANDIDATE_NOT_ACTIVATED，未切换到正在运行的其他CA复测。
