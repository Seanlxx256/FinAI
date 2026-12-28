# Webapp 数据刷新机制（2026-12-15）

## 问题
- full40_auto 完成后页面仍显示 `/tmp/full40final` 的旧指标（149s / 263 calls / 221k tokens / $0.65）。
- 根因：`build_data.py` 的 `RUN` 写死 + 手工重建步骤 + 运行产物在 /tmp + CI 只发布已提交静态文件 + 无 pre-push 检查/包装脚本。

## 现状（本次修复后）
- `webapp/build_data.py`：`RUN` 支持 `CA_RUN_DIR`，默认优先 `/tmp/full40_auto`；DIS 重复 case 映射到 `-2` 目录；`cache_bust` 覆盖 `export.js`。
- 新代码：`tools/refresh_webapp.py`、`tools/check_webapp_fresh.py`、`tools/push_webapp.sh`、`.githooks/pre-push`、`data/webapp-run.json`。
- `tools/run_incident_tasks.py`：全量 run（≥30 题）结束自动刷新 webapp，无需再手工 `build_data.py`。
- `.github/workflows/deploy-webapp.yml`：发布前校验 `data.js` 与 `data.json` 一致、rows 非空。
- 本地已执行 `git config core.hooksPath .githooks`；以后直接 `git push` 若 data 落后于最新 run 会被阻断；推荐直接用 `bash tools/push_webapp.sh`。

## 当前数据
- `/tmp/full40_auto`：36/40 PASS；avg 173.3s；calls 4.38/题（175）；tokens 156,373；成本 $0.42；非股息 17/20；overall 53/60。
- 指针：`data/webapp-run.json`；报告：`reports/full40-auto-2026-12-15.md`。
