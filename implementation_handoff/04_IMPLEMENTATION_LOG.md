# 实施记录

实施 AI 在此记录实际工作。初始状态为尚未开始实施；本交接编写者仅新增说明文件。模板中的空项不能作为完成证据。

## 阶段总览

| 阶段 | 状态 | 证据入口 | 未完成项 |
|---|---|---|---|
| P0 | 工程完成 / 正确性待人工 | `runs/hybrid/r0-20261201/baseline/` | 人工签核 0 条；新发行人样本未采集 |
| P1 | 工程完成 / 效果待外部条件 | `runs/hybrid/r0-20261201/R1/`、`live/live_probe.json` | 语料内无 PDF 字节；两个 PDF 主机被 robots 拒绝；OCR/渲染 unavailable |
| P2 | 工程完成 / 真实模型未测试 | `runs/hybrid/r0-20261201/H1/`、`tests/test_ai_shadow.py` | 无 provider 凭据，真实调用 0 次；不得自动参与放行 |
| P3 | 后续 | 待填写 | 自适应检索 |
| P4 | 后续 | 待填写 | 市场规则抽离 |
| P5 | 后续 | 待填写 | 加拿大试点 |
| P6 | 后续 | 待填写 | 欧洲分市场试点 |

状态可用：未开始、进行中、工程完成、待外部条件、已验收。工程完成与业务已验收应分开记录。

---

## Delivery 1 — P0 / P1 / P2 (English entry; the Chinese template below is kept unchanged)

- **Date and timezone**: 2026-12-01, Asia/Shanghai (UTC+8).
- **Phase and tasks**: P0 baseline + failure taxonomy + review packets + frozen protocol;
  P1 content quality, staged decoding, PDF text, table mapping, typed failure memory with TTL;
  P2 model-client protocol, strict schema, shadow extraction, budget, versioned cache, cost ledger.
- **Starting commit and worktree diff**: HEAD `d848a021f726a7104a6f2adffde33166f02e2210`,
  equal to the handoff baseline. At start the only worktree entries were `.DS_Store` and the
  untracked `implementation_handoff/`.
- **Ending diff hash**: no commit was made. Tracked-file diff sha256
  `a441b198e694f619ba98b5f2fbd446d354ab5e6fce0881a79dec47e74f4fbe46`;
  code-tree sha256 `dbb384d583011cbcf4f73e6512d5541bb8abc0cace4c88c4fb869cc4aeca5b83`
  over 44 files. Full values in `baseline/manifest.json`.
- **Files changed and behaviour**:
  - New: `d2d/content/{decode,quality,pdf,tables,parse}.py`, `d2d/memory.py`,
    `d2d/ai/{schema,client,budget,cache,ledger,chunks,shadow}.py`,
    `d2d/hybrid/{baseline,taxonomy,review,protocol,experiment}.py`,
    `tests/test_content.py`, `tests/test_ai_shadow.py`.
  - Modified: `d2d/net.py` (opt-in `content_parse`, records Content-Encoding on new fetches),
    `d2d/model.py` (empty-by-default document diagnostics; new `MEMORY_CHECK` outcome),
    `d2d/sources/issuer.py` (opt-in `allow_pdf`, opt-in typed observations),
    `d2d/playbook.py` (typed memory fields + legacy migration on read),
    `d2d/router.py` (`P1_FLAGS`, all off by default; TTL-gated issuer suppression),
    `d2d/evaluate.py` (`MEMORY_CHECK` excluded from retrieval counts),
    `cli.py` (`hybrid-baseline`, `hybrid-eval`), `README.md` (test count 180 -> 268).
  - **Default behaviour is unchanged.** Every new capability is opt-in; `Router.DEFAULT_FLAGS`
    still has all frozen mechanisms on and contains none of the P1 switches.
- **Configuration and versions**: parser `content-parse-1`, schema `ai-extract-1`,
  prompt `ai-extract-prompt-1`, chunk selection `chunk-select-1`, budget `budget-1`,
  price table `none`, rule version `v3.3-frozen`, model id `none`.
- **Exact reproduction commands** (working directory `/Users/slxx256/Desktop/QIS`):
  ```bash
  python3 cli.py hybrid-baseline --run-id r0-20261201   # offline; isolated checkout for the checks
  python3 cli.py hybrid-eval     --run-id r0-20261201   # offline replay; learning disabled
  python3 -m unittest discover -s tests -q              # offline
  python3 cli.py sentinel-check                         # offline
  python3 cli.py consistency                            # offline
  ```
  The live probe is separate and explicit: `d2d.hybrid.experiment.live_probe(root, urls, out_dir)`,
  output `runs/hybrid/r0-20261201/live/live_probe.json`, snapshots isolated under that directory.
- **Exit codes and result paths**: `hybrid-baseline` 0, `hybrid-eval` 0, unit tests 0 (268 tests),
  `sentinel-check` 0 (PASS), `consistency` 0 (38 claims PASS). Artefacts under
  `runs/hybrid/r0-20261201/{baseline,R0,R1,H1,live}/`.
- **Fixture and simulated results**: 268 tests pass — 180 frozen + 40 content/memory + 48 AI.
  All AI tests use `FixtureClient` and every response is labelled `simulated=True`.
  Real PDF smoke test: a genuine 53-page PDF read by `pypdf` (33,245 chars); a valid
  single-page PDF read identically by both adapters. The dependency-free decoder
  **refuses** the 53-page PDF (subset font, no ToUnicode) and reports
  `unreliable-no-tounicode` with 36,858 rejected characters rather than emitting nonsense.
- **Real network and real model results**: 4 live requests (2 URLs x 2 variants), all refused
  by the robots gate — `investors.pepsico.com` returns an HTML page instead of a policy,
  `s205.q4cdn.com` returns 401/403. **No bypass was attempted.** Real model calls: **0**;
  no provider credentials exist in this environment.
- **Human label source and review status**: 0 signed. `review_fields.csv` 119 rows,
  `review_events.csv` 197 rows, all verdict cells empty. Machine attestation (7) and
  constructed labels (45) are kept separate and are not human truth.
- **Token and request usage**: model input 0, output 0, real calls 0, estimated-usage calls 0.
  Live network requests 4, all denied before any body was read. No monetary amount is
  computable: no price table is configured.
- **Comparison with baseline and regressions**:

  | Variant | Cases | Release % | Coverage % | Real release % | Retrieval mean | CPU median | CPU P95 |
  |---|---|---|---|---|---|---|---|
  | R0 | 91 | 27.47 | 62.64 | 52.17 | 13.08 | 260 ms | 811 ms |
  | R1 | 91 | 27.47 | 62.64 | 52.17 | 13.08 | 618 ms | 2329 ms |
  | H1 | 91 | 27.47 | 62.64 | 52.17 | 13.08 | 627 ms | 1871 ms |

  - **No verdict changed**: 0 improved, 0 regressed, for both R1 and H1.
  - **Adverse**: replay CPU median 260 -> 618 ms (2.4x), P95 811 -> 2329 ms (2.9x).
    The parse layer runs on every fetched document. This is a real cost, not a measurement artefact.
  - **Retrieval behaviour changed on 12 cases** (PEP x10, ADP x2): PDF declarations now enter
    the candidate set and displace a lower-value link. Attempt counts are identical.
  - R0 here is re-measured on this machine and is not the frozen `runs/comparison.json` figure.
- **Acceptance clauses and evidence**:
  - A01 `git diff` over `data/`, `playbooks/` and every frozen `runs/*.json` is empty; new
    artefacts live under `runs/hybrid/` and `data/parsed/`.
  - A02 default flags unchanged; 180 frozen tests pass; the 12 behaviour differences are listed
    per case in `comparison.json`.
  - A03 AI candidates are converted to the same `RawExtraction` type and passed to the same
    `verify()`; `tests/test_ai_shadow.py::test_valid_candidate_goes_through_the_same_verifier`.
  - A04 every field carries quote, span, doc id and URL; schema rejects a quote that does not
    match the document characters.
  - A05 `no_bytes / http_error / access_challenge / error_page / js_shell / template_shell /
    parse_failed / binary_unhandled` are distinct; budget exhaustion and missing credentials
    are named skips.
  - A06 robots, throttling and the circuit breaker are untouched and are enforced at the single
    network entry point; the live probe was refused by them.
  - A07 AI is off by default and shadow-only; `promotion` states a verdict change cannot enable
    automatic release.
  - A08 credentials come from environment variables only, are redacted from errors, and the
    endpoint must be https on an allowlist; document text is delivered as untrusted data.
- **Outstanding items and blockers**:
  1. The replay corpus contains **no PDF bytes**, because it was collected with the old
     extension filter. P1's discovery gain therefore cannot be converted into a verdict gain
     offline. A live warm pass is required, and the two PDF hosts found so far are robots-denied.
  2. No provider credentials: H1 measures integration only. It is **not** evidence of model quality.
  3. Human sign-off is still zero, so no correctness, false-verification or over-abstention
     figure can be computed for the new work.
  4. OCR and browser rendering are `unavailable` (no engine installed); never simulated.
  5. The 91 legacy cases remain regression-only; the pre-registered new-issuer sample is not collected.
  6. Acceptance thresholds in `eval_protocol.json` are deliberately `null`.
- **Plan deviations and reasons**:
  - H1 was run with the AI path enabled but no credentials, instead of with a fixture-driven
    "improvement" experiment. A fixture that echoes the document would manufacture a result.
    Alternative acceptance: report trigger frequency, skip reasons and zero verdict change,
    and keep fixture evidence in the test suite labelled simulated.
  - `MEMORY_CHECK` was added as a new outcome and excluded from retrieval counts, so a local
    memory decision cannot inflate or deflate the retrieval metric.
  - The dependency-free PDF decoder originally reported confident nonsense on a subset-font
    PDF. It now refuses such text. This was found by a real-PDF smoke test, not by a fixture.
  - This delivery entry is written in English to match the rest of the repository; the original
    Chinese template below is preserved verbatim.
- **Dependencies, configuration, migration and rollback**: no new required dependency. `pypdf`
  and `lxml` are optional and already present; without `pypdf` the builtin decoder is used and
  refuses unreadable fonts. Legacy playbooks migrate on read only. Rollback = leave the P1
  flags off (the default) and delete `d2d/{content,ai,hybrid}` and `d2d/memory.py`; no frozen
  artefact needs restoring because none was overwritten.
- **Next-phase entry point**: collect the pre-registered new-issuer sample, run a live warm
  pass into an isolated cache to obtain PDF and non-UTF-8 bytes, then re-run
  `hybrid-eval`. P3 adaptive retrieval should draw on `budget.py` and the typed failure memory.

---

## 单次交付模板

复制本节，每次交付追加一份，不删除前次记录。

- 日期与时区：
- 阶段及任务：
- 起始 commit 与工作区差异：
- 结束 commit 或交付 diff 哈希：
- 改动文件和行为变化：
- 使用配置及版本：
- 精确复现命令与工作目录：
- 命令退出码和结果路径：
- fixture 与模拟测试结果：
- 真实网络及真实模型测试结果：
- 人工标签来源及复核状态：
- token 与请求实际用量，估算项单列：
- 与基线对比及退化案例：
- 对应验收条款及证据：
- 未完成项与阻塞条件：
- 计划偏差及理由：
- 依赖、配置、迁移与回滚方式：
- 下一阶段入口：

## 评测 manifest 最低字段

实际 manifest 可为 JSON，应包含 run_id、started_at、finished_at、git_commit、dirty_diff_hash、dataset_hash、snapshot_manifest_hash、split_version、parser_version、rule_version、prompt_version、schema_version、model_id、sampling_parameters、feature_flags、budget_config、price_table_version、commands、environment、artifacts 和 labeling_status。无模型调用的字段明确填 null；不要填写虚构版本。

## 人工标签待办

人工复核尚未执行。实施者填写队列位置、事件总数、待复核数量、签核数量、复核者类型与争议处理方式。AI 自检、机器 attestation 和构造标签单列。

**Delivery 1 status (2026-12-01)**

- Queue location: `runs/hybrid/r0-20261201/baseline/review_fields.csv` (field level, 119 rows)
  and `review_events.csv` (event level, 197 rows); narrative in `review_dossier.md`.
- Real events in scope: 23. Rows pending review: 119 field rows / 197 event rows.
- Signed rows: **0**. Reviewer type: none yet.
- Dispute handling: a second reviewer re-reads the immutable snapshot; an unresolved
  disagreement stays unlabelled and is excluded from correctness denominators.
- Kept separate: machine attestation 7 cases, constructed labels 45 cases,
  scenario-unlabelled 23 cases. None of these is human truth.
- Import limitation: `cli.py review --import` accepts CASE-level sign-off only. Field-level
  import is not implemented, and these CSVs are never applied automatically.
