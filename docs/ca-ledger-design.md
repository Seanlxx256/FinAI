# CA 证据账本（Phase 0）设计

## 分层
1. `documents`（不可变原始档案）：内容寻址 blob（`blobs/<sha[:2]>/<sha>.txt.gz`）+ 元数据（url/form/filed/accession/items/channel/bytes）；只追加。
2. `observations`（不可变观察）：每次运行对每个字段写入 `value + quote + doc_sha/url + observed_at + run_id + method + model_id + phase + authority`；唯一键 `(run_id, event_key, field, value, doc_sha)` 保证幂等。
3. `events`：稳定 `event_key = ticker|anchor_date` + ticker/family/anchor/status/aliases/gt_event_id/current_version。
4. `event_versions`：仅在派生状态变化时追加新版本（fields + field_meta）。
5. `changes`（CDC）：`event.created / field.added / field.updated / status.transitioned / field.conflict`。
6. `conflicts`：低权威度、不同值的观察保留在 observations(status=conflict) 并记冲突；不覆盖当前状态。
7. `runs` / `checkpoints`：批次与增量水位（checkpoint 供每日增量使用）。

## 权威度与更新规则
- `authority`：human(5) > rule+llm_confirmed / llm_verified(4) > rule(3) > llm(2)。
- 当前值 = 每字段按 `(authority, observed_at, obs_id)` 取最高；低权威的新观察若值不同 → 记 conflict、不覆盖。
- 新信息永远生成新 observation；状态变化才生成新 event_version + changes；原始文档/观察永不改写。
- `as_of(known_at)` 从 observations 在 `observed_at <= known_at` 上重建"当时知道什么"；`current_state()` 读取最新版本。
- 字段 phase：`announced` vs `confirmation`（见 `d2d/pit_contract.py`）；PIT 评测只用 announced 字段。

## 接口
- `d2d/ledger.py`：`connect`, `run_start/run_finish`, `save_documents`, `record_event`, `current_state`, `as_of`, `change_log`。
- `tools/ca_ledger.py`：`state / as-of <known_at> / changes [--since] [--event] / event <key>`。
- PIT runner：`--ledger data/ca_ledger/ledger.sqlite` 自动归档文档、写 observations/versions/changes/run。

## 已验证
- 单测 `tests/test_ledger.py`：版本追加、as-of 回溯、低权威不覆盖、冲突记录、幂等、变更日志。
- 首次全量 PIT 跑（19 题）：209 篇文档归档、66 条观察、19 个事件版本、19 条 event.created；`runs` 记录批次。
- 下一步：每日增量（checkpoint + SEC submissions 增量/IR feed）、keyword-snippet family 分类、announce-time 文档选择、holdout 验证、webapp 变更时间线。
