# 2026-12-11 公告日全量复跑

本目录保存按 iter-10-qwen35-paid 配置运行的完整产物。40 道公告日题，41 条参考事件。使用 qwen3.5-35b-a3b、Responses 网页搜索和 windows_curl。运行代码与题库取自当时工作树。原仓库运行前后的 Git 差异校验见 readonly-check.json。

- [运行报告](a/运行报告.md)
- [逐笔结果](a/逐笔结果.csv)
- [完整评分](a/score.json)
- [运行配置](a/run-summary.json)
- [逐题进度](a/progress.jsonl)
- [模型尝试记录](a/model_attempts.json)

a 下每题的同名 .log、用量 SQLite 和题目目录保留本次实际输出。题目目录包含请求记录、案件日志、原文快照和研究结果。文件中可能保留原运行的绝对路径，读取归档时使用本目录内对应的相对位置。

定位 40/41，原文 36/41，事件 36/41，字段全部通过 35/41。耗时 3207.89 秒，模型请求 88 次全部成功，输入 1794914、输出 76551 token，搜索工具回报 177 次调用。研究状态为 human_review_required 36 题、needs_evidence 3 题、awaiting_event_signoff 1 题。

import-manifest.json 记录复制前每个文件的 SHA-256、大小和相对路径，并已逐文件校验。归档不包含原项目 .env 文件。
