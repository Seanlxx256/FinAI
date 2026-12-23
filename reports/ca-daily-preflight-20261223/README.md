# Daily 预检与隔离进展（2026-12-23）

## 本轮范围

只对 daily 增加独立预检与验证，不修改主流程默认路径、不修改冻结 GT、不修改模型提示，也没有启动 live daily 或 229 条主流程测试。主流程 229 条正在另一个代码快照中运行；本轮没有触碰它。

## 新增内容

- `d2d/ca_daily_preflight.py`
  - 检查 Python、HTML 解析、PDF 解析、TLS/curl 传输、daily 配置、模型配置、来源基线指纹。
  - 可选 `--network` 做只读连通性探针；可选 `--model-probe` 做一次小模型请求（使用临时 usage 账本）。
  - 报告中对 API Key 只输出 `<present>`，不写凭据。
- `tools/preflight_ca_daily.py`
  - 日常预检入口；默认离线，不调用网络或模型。
- `tests/test_ca_daily_preflight.py`
  - 7 项测试，覆盖 HTML/PDF 解析、凭据脱敏、模型配置不一致、来源缺口、基线漂移、默认不联网、探针参数。
- `source-snapshot/`
  - 当前 daily 相关代码与配置的只读快照及 SHA256 manifest。
- `shared-core-validation.json` 及其日志
  - 现有无网络验证与固定 BGSF 官方文档回放结果。

## 本轮机检结果

离线预检结果：**PASS**，2 条警告，0 失败。

- 模型配置可用：
  - model `deepseek-v4.1-flash`，transport `windows_curl`，host `dashscope.aliyuncs.com`；
  - 未发起模型请求，未写共享 usage 账本。
- HTML 解析 PASS；PDF 内置解析 PASS（简单 PDF 正文非空）。
- `pypdf` 未安装，使用内置 fallback：**WARN**。如果实际 daily 文档包含复杂字体或扫描 PDF，仍可能解析为空。等 229 条主流程结束后再评估是否安装/启用 pypdf，避免改变正在运行的 Python 环境。
- 原生 curl 存在；Python TLS 为 OpenSSL 3.5.7。
- 来源基线与 `reports/ca-daily-status-20261223/source-audit.json` 的 12 个文件哈希全部一致。
- `ABIO`、`BGSF`、`FF` 没有预登记的 `approved_hosts`：**WARN**。这不等于自动发现一定失败，但确实对应上一轮 daily 发行人官方来源覆盖缺口。
- `--network` 未执行，因此本轮没有判断 SEC submissions、SEC robots、发行人官方入口当前是否可达；这是下一步在主流程之外要做的预检，不应把上一轮的 `ROBOTS_DISALLOWED`/`submissions_unavailable` 直接解释为永久来源缺失。

## 账本核心验证

`tools/validate_ca_shared_core.py` 运行结果：

- 131 项测试通过，3 项跳过，0 失败，0 错误。
- 固定 BGSF 官方文档回放：公告组为 B/A；历史快照隔离通过。
- 模型调用 0 次，token 0。
- 输出：[shared-core-validation.json](shared-core-validation.json)。

因此当前没有把“daily 已经能真实连续跟踪”当作结论；它只证明核心账本、官方文档回放和历史快照隔离仍然通过。

## 下一步（按状态说明的顺序）

1. 等主流程 229 条结束，或确认不影响它之后，运行：

   ```powershell
   python tools/preflight_ca_daily.py --out reports/ca-daily-preflight-live --network --model-probe --snapshot
   ```

   重点看 SEC submissions、SEC robots 和发行人官方入口的真实可达性，而不是只看代码配置。
2. 若网络预检也复现 `ROBOTS_DISALLOWED`/`submissions_unavailable`，先修 daily 专属的访问失败记录/重试策略；不要改动主流程的默认搜索、停止条件或评分。
3. 用原窗口、新运行目录重跑 BGSF/FF/ABIO 的 3 条 daily 原例；不要在旧目录上覆盖，也不要改变原窗口来掩盖 T 日失败。
4. 之后才进入历史发行人官方入口增强、SEC T+1 补收、数值修订接受和 56 条候选扩样。

## 文件

- 预检 JSON：[preflight.json](preflight.json)
- 预检摘要：[preflight.md](preflight.md)
- 代码快照：[source-snapshot/manifest.json](source-snapshot/manifest.json)
- 共享核心验证：[shared-core-validation.json](shared-core-validation.json)
- 状态说明：[reports/ca-daily-status-20261223/README.md](../ca-daily-status-20261223/README.md)
