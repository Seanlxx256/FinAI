# CA Evidence 多市场规则与 AI 协作实施交接

当前实施入口是[长期公司行动研究系统实施指南](operating_guide/README.md)。从美国普通股现金派息的唯一发布事务开始，依次推进人工结案、修订传播和长期监控。每包按指南列出的失败样例与可复现证据验收。

## 历史计划和评审记录

2026 年 12 月 1 日的 [系统方案](01_SYSTEM_PLAN.md)、[工作包](02_WORK_PACKAGES.md) 和[验收协议](03_ACCEPTANCE.md)记录当时的采集和 AI 试点。实施记录见 [04_IMPLEMENTATION_LOG.md](04_IMPLEMENTATION_LOG.md)，独立复核可参考 [05_REVIEW_PROTOCOL.md](05_REVIEW_PROTOCOL.md) 和 [06_REVIEW_REPORT.md](06_REVIEW_REPORT.md)。后续工作按新指南的依赖顺序执行。

## 工作范围与记录规则

实施代码应放入仓库现有模块或合理的新模块，本目录保存计划、记录及评估报告。新增评估结果建议放到 `runs/hybrid/<run_id>/`，原有 snapshots 和已冻结结果不得覆盖。测试在临时目录生成缓存和报告。

计划可因事实调整，但必须在实施记录中写明理由、影响和替代验收方式。实施 AI 不得以修改验收文字来消除已发现的失败。文档描述、代码存在、离线通过、真实模型通过、人工验收是不同交付状态。

本交接不启动后台任务，也不自动通知评估 AI。实施完成后，用户在本聊天告知“按 implementation_handoff 评估实际实现”，评估 AI 再读取当前文件、差异和结果。
