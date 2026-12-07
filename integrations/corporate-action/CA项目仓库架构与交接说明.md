# CA 项目仓库架构与交接说明

日常启动、联网更新和页面入口见 [README](README.md)。当前维护对象为 46 只 JGLO 美国股票、5 类 CA、滚动 30 个日历日的事件索引与 T−1 报表。

~~~mermaid
flowchart LR
  Universe["股票池与来源配置"] --> Fetch["SEC 与发行人原文采集"]
  Fetch --> Index["原文归档与事件索引"]
  Index --> Matrix["公司 × CA 类型检查"]
  Matrix --> AI["缺口补检与人工裁决"]
  Index --> Events["带证据的事件快照"]
  AI --> Events
  Events --> Report["T−1 日报和未来待办"]
  Events --> Web["本地 Dashboard"]
  Report --> Web
~~~

## 程序入口

| 文件 | 用途 |
|---|---|
| `daily_matrix.py` | 每日入口。执行采集、索引、矩阵检查和可选 AI，保存同批次的活动视图和日报。 |
| `stage3_collect.py`、`fetch.py` | 官方来源请求、限流、条件请求和证据归档。 |
| `stage3.py`、`baseline.py`、`multi_event.py` | 事件索引、精选证据回放和字段核验。日常入口使用其中的归档读取和重放逻辑。 |
| `ca_overview.py`、`ca_lifecycle.py` | 近期与逐公司视图、事件版本、未来待办及按业务日期生成的 T−1 日报。 |
| `ai_batch_provider.py`、`ai_batch.py`、`acquisition_audit.py`、`stage5.py` | 模型调用、候选归档、历史补检及复核。每日入口会导入其中的模型与证据工具。 |
| `app.py`、`templates/`、`static/` | 本地 Dashboard 与复核入口。 |

## 配置、原始证据和运行产物

| 路径 | 内容与用途 |
|---|---|
| `cases/stage3-universe.json` | 票池、CIK、发行人入口。其它 `cases/` 文件供历史证据回放、定向补检或检索评测读取。 |
| `data/stage3/`、`data/snapshots/`、`data/ai-batch/`、`data/stage5/` | 官方原文、哈希定位、访问清单和历史版本。用于审计、回放和故障恢复。 |
| `data/ca-overview/` | 经人工或工具查阅的补充官方条款。每条记录保留来源、定位和日期。 |
| `data/ca-revisions/` | 有明确原事件 ID 与证据的修订、取消和执行确认。首次有记录时创建。 |
| `data/stage3.sqlite3`、`data/reviews.sqlite3` | Dashboard 默认事件索引与独立的人工作业记录。交接时分别备份。 |
| `runs/daily-matrix/` | 每日检查矩阵及业务日报。保留各日、各批次及其最新指针。 |
| `runs/month-baseline/2026-12-04/` | 首次 30 天实跑的独立 SQLite、逐股计时和报告。 |
| `runs/stage1/`、`runs/stage2/`、`runs/stage3/`、`runs/stage5/`、`runs/ai-batch/` | 历史案例、默认事件索引输入、证据试点与复核报告。部分文件由日常入口或 Dashboard 读取。 |
| `runs/jglo-us/`、`runs/jglo-2026-07-31/`、`runs/online-acceptance/` | 历史采集回执、票池来源和验收产物。 |
| `archive/initial-design/` | 早期方案、路线图与设计原稿。 |
| `archive/legacy-web/` | 旧静态站点、导出脚本和分享产物的存档。日常入口使用本地 Flask。 |

## 审计与恢复

从目标日的 `run_manifest.json` 确认范围和截止时点。按 `source-run.json` 检查来源及时长，在 `matrix.json` 和 `attempts.json` 查看检索轨迹，再用 `ca_activity.json` 和 `ca_lifecycle.json` 追踪字段与状态。原文按哈希在证据归档回查。重放使用同一批次及官方版本，恢复数据库时一并保留人工复核库。详细命令和状态解释见 [工程操作手册](CA项目工程与WebApp操作手册.md)。
