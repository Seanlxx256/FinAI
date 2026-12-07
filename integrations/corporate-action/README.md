# JGLO 美国股票企业行动监测

当前股票池为 JGLO 持仓中的 **46 只美国股票**。跟踪现金分红、正向拆股、反向拆股、分拆及现金并购。历史基线按 30 个日历日维护，已知未来事项保留在待办。真实 AMC 和 Ulysses 接口待接入。

## 日常使用

在 `integrations/corporate-action` 目录打开 PowerShell。首次使用时先安装依赖，再运行下文的联网更新以生成事件库和日报。已有本地事件库时，可以直接启动 Dashboard。

~~~powershell
$PY = (Get-Command python -ErrorAction Stop).Source
& $PY -m pip install -r requirements-web.txt -r requirements-stage5.txt
~~~

执行每日联网更新。用实际组织名和联系邮箱替换参数值。

~~~powershell
$PY = (Get-Command python -ErrorAction Stop).Source
& $PY daily_matrix.py --t1 --history-days 30 --contact '<组织名和实际联系邮箱>' --database data/stage3.sqlite3
~~~

该命令收集配置内的 SEC 与发行人来源，更新默认 Dashboard 的事件索引，按美东上一 NYSE 交易日生成日报。2026–2028 休市日已配置。已知日期的离线重放使用 `--day`，并指定对应来源回执。批量 AI 网页搜索可追加 `--model '<已授权且支持网页搜索的模型>' --max-calls 40 --max-fetches 12`，运行进程需已设 `OPENAI_API_KEY`。人工操作的交互网页搜索可用 `--web-trace` 导入，实际 token 以调用方回执为准。

运行 `& $PY app.py --port 8051` 后，打开 [本地 Dashboard](http://127.0.0.1:8051/)。服务绑定本机，读取本地生成的事件库和日报。

## 查看结果

| 页面 | 用途 |
|---|---|
| [T−1 生效日报](http://127.0.0.1:8051/ca-t1) | 目标日业务节点、事件修订、未来待办和逐字段核验队列。 |
| [近期 CA](http://127.0.0.1:8051/ca-activity) | 按天或按本轮窗口查看公告、登记、除息、付款或交割。 |
| [各公司最近一次 CA](http://127.0.0.1:8051/ca-activity/latest) | 查看全部股票，含最近可证记录和未获证据的公司。 |
| [每日检查矩阵](http://127.0.0.1:8051/daily-ca) | 来源覆盖、AI 执行、查询明细、候选及人工核验记录。 |

报告保存在 `runs/daily-matrix/<美东目标日>/<批次 ID>/`，入口文件是 `ca_lifecycle.json`。按 `latest.json` 定位最近批次。`data/ca-overview/holdings-history.json` 随源码交付，保存附有来源的历史事件补充记录。数据库、抓取归档及试运行报告由各运行环境单独维护。

## 维护资料

- [架构与目录地图](CA项目仓库架构与交接说明.md)
- [工程、运行与 Web App 操作](CA项目工程与WebApp操作手册.md)
- [AI 补检、证据采纳与人工核验](CA项目AI网页补检操作手册.md)
- [早期项目设计](archive/initial-design/CA多事件核验项目设计.md)
