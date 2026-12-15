# CA Ops Runbook（最小可用监控）

## 一条命令
```bash
python3 tools/ca_ops_report.py           # 写 data/ops/latest.json (+ history.jsonl) 与 reports/ops-2026-12-16.md
bash tools/run_ops_report.sh --quiet     # cron 包装（返回非 0 表示执行失败）
```
只读取已提交/本地产物：`webapp/data.json`、`data/webapp-run.json`、`/tmp/full40_auto/results.json`（缺失时仅少 dividend 明细，不报错）、`reports/non-dividend-pit-results.jsonl`、`reports/canada-runner-results.jsonl`、`data/registries/ir_health.json`+`ir_review.json`+`ir_merge_manifest.json`、`data/ca_ledger/ledger.sqlite`、daily-watch demo ledger、`reports/run-snapshot-2026-12-16/manifest.json`。

## 报告覆盖
- **Benchmarks**：US 股息 36/40（4 失败均为 WAF/不可达）、US PIT 非股息（20 题：**full 12/20 / PIT 18/18 / family 20/20 / CLEAN 8/8 / overlay 12**；2 题 pit_na）、加拿大 **19/19**（+1 blocked ATD）。
- **成本/token/调用**：分节与合计；当前合计 **242 calls / 453,966 tokens / $0.7284（$0.0091/case）**（股息 $0.42、PIT $0.2723、加拿大 $0.0361）。
- **组合 provenance 与 429**：PIT 20 题当前为可审计组合（R11 全量 19 题 + R12 EW 规则单题 + NVDA alias 重评）；04:35–05:10 LLM provider HTTP 429 导致无法干净全量重跑。ops 会对此发出 warn；配额恢复后重跑 `tools/run_ca_pit.py` 并替换 `reports/non-dividend-pit-results.jsonl`、快照与 webapp。
- **源健康**：IR registry 46 家（ok 32 / robots_blocked 12 / http_error 1 / unreachable 1）、Q4 21、`last_verified_at` 46/46、lead-verified WFC/USB、review 8。
- **Ledger & daily watch**：主 ledger 文档/观察/事件/版本/变更/冲突计数；daily-watch checkpoints（主 ledger 0 vs demo 3 → 告警）。
- **Alerts**：⚠️/ℹ️ 逐条列出 + 建议动作（见 `data/ops/latest.json` 的 `alerts`）。
- **Versions & replay**：HEAD/branch/dirty、PIT contract、benchmark freeze、model-prices sha、快照 sha、webapp models、ledger pipeline versions、重放命令与 caveat（full40 需 /tmp 或快照结果）。

## 定时（示例）
```cron
# 工作日 07:05 每日 watcher；07:30 Ops 报告；每周一 08:00 IR 复验
5 7 * * 1-5 cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca && bash tools/run_daily_watch.sh
30 7 * * 1-5 cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca && bash tools/run_ops_report.sh --quiet
0 8 * * 1 cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca && python3 tools/revalidate_ir_registry.py --refresh
```
`--refresh` 全量约 10 分钟（46 家 robots + Q4 feed 探测）；可 `--only WFC,USB` 子集。

## 告警与阈值（当前）
- dividend 失败 >0 → warn（数据源 WAF；不绕过）。
- IR review >0 或 `last_verified_at` 覆盖不全 → warn。
- 主 ledger `daily_watch_checkpoints=0` → warn（cron 需把 `--ledger data/ca_ledger/ledger.sqlite` 指对）。
- ledger conflicts >0 → warn。
- 非股息 overlay>0 / 无未调参 holdout → warn/info（GT look-ahead 口径已在 webapp 注明）。

## 版本化与重放
- 版本记录：git HEAD、`data/benchmark-freeze.json`、PIT contract、`data/model-prices.json` sha、run snapshot sha256、webapp models、ledger `runs.pipeline_version`。
- 重放：股息 `bash tools/push_webapp.sh`/`refresh_webapp.py`；PIT `tools/run_ca_pit.py`；加拿大 `tools/run_canada_dividends.py`；IR `tools/revalidate_ir_registry.py`；每日 `tools/run_daily_watch.sh`。完整股息重跑依赖 `/tmp/full40_auto` 缓存或快照结果（快照不含原始文档）。
