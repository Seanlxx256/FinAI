# Daily 三例复测结果（2026-12-23）

本轮只调用现有的 daily 外层和原 `run_ca_blind_agent` 链路，未修改主流程代码、模型、提示、冻结 GT 或评分规则。使用原窗口、原 `config/ca-daily-small-v1`，输出到新目录 `runs/daily-retest-20261223`，没有覆盖旧结果。

## 总体对比

| 指标 | 上一轮 `daily-small-v10` | 本轮 `daily-retest-20261223` |
|---|---:|---:|
| 经济事件完成 | 0/3 | **1/3（33.3%）** |
| 后续公告检出 | 0/3 | **1/3** |
| 目标字段实际更新 | 0/4 | **1/4** |
| 关联确认 | 0 | **1** |
| 下游 READY | 0 | 0 |
| 来源覆盖 | 6 UNAVAILABLE / 13 PARTIAL | 6 UNAVAILABLE / 13 PARTIAL |
| 模型健康 | 4 HEALTHY / 15 NOT_REQUESTED | 7 HEALTHY / 12 NOT_REQUESTED |
| 模型调用 | 24（11 cached） | 23（3 cached） |
| Token | 18,081 in / 3,177 out | 17,934 in / 2,621 out |

复测运行耗时：BGSF 8.82 秒、ABIO 42.09 秒、FF 100.12 秒。

## 逐例结果

### FF：完成

- 原窗口 2024-03-14 至 2024-03-15，2 次检查。
- SEC 来源成功，窗口、分页、解析均完成；issuer_official 仍缺失，故覆盖为 PARTIAL。
- 初始字段：amount_per_share `2.50`、record_date `2024-03-26`、payment_date `2024-04-09`。
- 2024-03-15 从同日 SEC 8-K 取得 `ex_date=2024-04-10`，观察/应用日期均为 2024-03-15，延迟 0 天。
- 最终 required 完整、关联确认；但状态仍是 `PENDING_REVIEW`，`downstream_ready=false`。这里确认的是公告字段完成，不是生产签字或 READY。

### BGSF：来源阻塞

- 原窗口 2025-09-11 至 2025-09-16，6 次检查全部 `UNAVAILABLE`，0 个文档。
- 最后一次检查的 SEC 回执：`sec_submissions` 为 `ROBOTS_DISALLOWED`，原因是 `data.sec.gov` 的 `robots.txt unreachable; not assuming permission`；issuer_official 未检查。
- 同一窗口未能检出目标后续公告，`ex_date=2025-10-01` 未观察、未应用。
- 复测前的网络预检中 `data.sec.gov/robots.txt` 实际可达（404，按规则无限制），SEC submissions 也能返回；正式运行里的失败是运行时的瞬时来源错误后被 host 级锁定。这不是模型或抽取问题。

### ABIO：严格 T 日窗口未完成

- 原窗口 2024-08-16 至 2024-08-26，11 次检查，覆盖 PARTIAL。
- SEC 来源成功且窗口/分页/解析完成；issuer_official 缺失。
- 初始字段保留 amount_per_share `1.59`、record_date `2024-08-26`；最终仍为 `1.59`，`final_required_complete=false`，关联未确认。
- 期望更新 amount `1.613`、ex_date `2024-08-29` 在窗口内均未观察、未应用。
- 目标补充披露的 GT 公告日为 2024-08-26，但 SEC 备案日为 2024-08-27；严格原窗口不能把 8 月 27 日才公开的 SEC 文件提前用于 8 月 26 日。该问题属于 SEC 次工作日补收，不是本轮 strict daily 可以通过的项。

## 结论

三例可以不改主程序直接复测，调用现有 daily 外层即可。本轮结果从 0/3 到 1/3，改善来自 FF 的同日 SEC 文件读取；BGSF 仍被瞬时 robots 可达性阻塞，ABIO 仍受严格 T 日和 issuer 官方入口缺口限制。来源覆盖总量没有改变，不能据此宣称 daily 生产准确率已经达标。

## 下一步

1. 只在 daily 范围处理瞬时来源失败：区分 robots 可达性失败与真正被禁止，增加限次重试/不把一次瞬时失败长期锁死，并用新目录复跑 BGSF；不改主流程抓取默认行为。
2. 历史发行人官方入口：BGSF/FF/ABIO 的 `approved_hosts` 仍为空，issuer_official 来源缺失；需在 daily 独立实现中补官方入口发现/核验，不能手工填答案 URL。
3. ABIO 的 8 月 27 日补充披露走独立的 SEC T+1 补收评价，不回填 8 月 26 日窗口。
4. FF 仍是 `PENDING_REVIEW`，下游 READY 为 0；字段完成、关联确认、人工复核和生产放行继续分开。

## 文件

- 新结果：[result.json](result.json)
- 运行目录：`runs/daily-retest-20261223/`
- 运行前网络/模型预检：[preflight.json](../ca-daily-preflight-live-20261223/preflight.json)
- 主流程 229 条仍在独立代码快照中运行；本轮未改其代码、配置或输出。
- 本轮对 daily 预检工具自身的修改：模型探测上限/提示、robots 404 判定和一次网络重试；不涉及主程序。
