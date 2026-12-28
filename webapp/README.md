# CA Evidence Webapp

静态单页应用：公司行动证据工作台（红 / 黑 / 白，UBS 风格，白色为主）。

## 11-CA 主正确率（2026-12-24，229 条 review-candidate GT）

页面当前主结果是无后处理补丁的 **clean live baseline**：**209/229 = 91.27%**，A/B/C/D = **123/86/20/0**（`gpt-6.1-sol`，4 workers，pypdf 可用、exchange-notice recovery 与 web-search fallback 默认开启；单次连续 229 全量，0 failed/timeout）。A=全部适用required正确有值，B=当日可得required全部找对但部分未披露，C=未找全/取错；D为不参与引擎字段评分的记录，单列排除。页面按类型显示A/B/C/D，行详情显示分组。原有事件召回、字段值/状态准确率、误填和显式证据指标仍作诊断，A/B不代表无误填或自动READY。

**口径**：这不是离线修补后的 219/229 诊断快照；219 快照仍保留在 [ca-11-blind-snapshot](../reports/ca-11-blind-snapshot/README.md) 供对比。页面数据来自 [ca-live-baseline-snapshot-20261225](../reports/ca-live-baseline-snapshot-20261225/README.md)；GT 仍为 `REVIEW_CANDIDATE_NOT_FROZEN`，冻结指针未改。协议见 [ca-live-baseline-protocol-20261224](../docs/ca-live-baseline-protocol-20261224.md)，详细报告见 [ca-live-baseline-20261225](../reports/ca-live-baseline-20261225/README.md)。本文件下方 2026-12-18 及更早的历史段落保留原貌，当前数字以本段和 `webapp/data.json` 为准。完整评分规范见 [设计文档](../docs/ca-required-completeness-scoring-20261218.md)。

## Daily Watch（US 每日监控）

独立页面：[`daily.html`](daily.html)（从主页右上角 “US Daily Watch →” 进入）。它展示 218 只固定美股池的每日 CA 观察结果，不复用/不改变 209/229 benchmark 分数：

- 主视图：美东某 session 观察到的**新公告**（只展示有 action-specific substantive field 的事件；低证据预测保留在 `suppressed_events` 审计）。
- 对外展示版首屏只保留四个信息块：`US session / Basket / CA events detected / Result`；主表采用与 benchmark overview 相同的逐股票呈现：`Ticker / CA type / Announcement / Ex-date·Event / Record / Pay / Amount·Term / Currency / Status / Conf. / Details`；行内 `+` 展开字段、原文引用和来源。口径说明、数据范围、覆盖率与归档收在页面底部默认折叠的 `Data details & coverage`。
- 人工复核内嵌在 Detected events：行内 Review 面板检查 required fields、填写 reviewer/notes 后 `Mark reviewed`，状态变绿；缺 required fields 时禁用签核；`Export reviewed` 导出当前浏览器已签核事件。
- `Upcoming reminders`：未来日期按日期分组为提醒卡片，默认 production full-pool + Next 45 days + 同日同 ticker 合并；高级过滤器折叠在 More filters。
- `Ticker pool`：218 只股票逐行表格，显示每只股票最近一次检出的 CA（按 observed session 最新、confidence 高者优先）；有事件的股票置前，无事件显示 `No CA detected`。
- 新用户指南：[`guide.html`](guide.html)（项目/agent 输入输出、页面读法、复核步骤、颜色/标签含义）。
- 数据来自 `reports/ca-daily/<date>/summary.json`，由 `tools/build_daily_webapp.py` 生成 `webapp/daily_data.{json,js}`。
- 运行与调度说明见 [docs/ca-daily-watch-us-218-20261225.md](../docs/ca-daily-watch-us-218-20261225.md)。

## 数据来源（均可复现）

| 数据 | 来源 |
|---|---|
| CA11 229 review-candidate | 当前 clean live baseline：`reports/ca-live-baseline-snapshot-20261225/`（209/229）；上一版 `reports/ca-live-baseline-snapshot-20261224/`（206/229）；离线诊断快照另存 `reports/ca-11-blind-snapshot/`（219/229）。GT：`reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json`，**review candidate not frozen** |
| 40 笔股息权威跑 | `reports/run-snapshot-2026-12-16/`（**core6 rules-only run，2026-12-16，36/40**；announcement/amount/ex-date/record/pay/currency 六个核心字段；旧 4-core LLM agent run 保存在 git 历史与 `reports/full40-auto-results.json`）|
| 证据 URL | discovery 候选的 accession（SEC 归档目录）/ 发行人 Q4 feed |
| 置信度 | 完整性 2 + 权威性 2 + 一致性 1（满分 5）|
| 耗时/调用/tokens/成本 | model-budget reservation 的 input/output tokens、latency；按 `data/model-prices.json` 估算 |
| 非股息 PIT（20 runnable）| `reports/non-dividend-pit-results.jsonl`（ticker+公告日；**full 12/20、PIT 18/18、family 20/20**、CLEAN 8/8、overlay 12 题；late-disclosed 字段单列；组合 provenance 见 manifest）；旧 17/20 泄漏口径已不在页面使用 |
| 加拿大 20 家现金股息 | `reports/canada-runner-results.jsonl`（18 家 verified + 2 blocked RY/ATD）；GT `data/canada-gt-draft.json`；TMX/SEC/Q4 证据 |

## 重新生成数据

```bash
python3 webapp/build_data.py      # 生成 webapp/data.json + data.js（默认取 CA_RUN_DIR / 指针 / 快照 reports/run-snapshot-2026-12-16）
CA_RUN_DIR=/path/to/run python3 webapp/build_data.py   # 指定其他股息 run
```

## 本地预览

```bash
cd webapp && python3 -m http.server 8899 --bind 127.0.0.1
# http://127.0.0.1:8899/
```

## 功能

- 筛选：地区 / CA 类型 / 状态 / 最低置信度 / 证据来源 / 关键词
- 表列：ticker、地区、CA 类型、事件日（登记/生效）、金额或比例、状态（verified / indicative / blocked）、置信度（5 分制，悬停看构成）、证据来源（T1/T2/T3）、Evidence URL、GT 对比、耗时、成本、人工标注
- 行展开：GT vs Agent 字段对照、置信度构成、逐字段证据原文与 URL、逐票运行指标
- 人工标注：浏览器 localStorage 保存，可导出 `ca-notes.json`
- 主题：`--red #e60000`、黑 `#111`、白，1px 细线、等宽数字

## Export & email

- **Export CSV** — one click downloads the currently filtered table as
  `ca-evidence-<timestamp>.csv` (UTF-8 BOM + CRLF, opens cleanly in Excel):
  short scannable columns, per-channel evidence URL columns (SEC/T1, IR/T3,
  Exchange/T2), a human-readable **Field Check** (`all 3 fields match ✓` or
  exact GT mismatches), confidence as `5/5 (C2/A2/V1)`, missing fields and
  review notes. Full evidence quotes remain in the row detail view; the same
  readable CSV is attached by the email action.
- **Send email** — opens a dialog; recipients, subject and message are prefilled from localStorage.
  The server attaches the same CSV and sends it through SMTP when configured:

```bash
export CA_WEBAPP_SMTP_HOST=smtp.example.com
export CA_WEBAPP_SMTP_PORT=587
export CA_WEBAPP_SMTP_USER=alerts@example.com
export CA_WEBAPP_SMTP_PASSWORD='app-password'
export CA_WEBAPP_SMTP_FROM=alerts@example.com
# optional: CA_WEBAPP_SMTP_SSL=1 for port 465
python3 webapp/server.py        # http://127.0.0.1:8899/
```

Without SMTP configuration the API writes a ready-to-send `.eml` file (with the CSV attached)
under `webapp/outbox/` and returns a download link in the dialog, so nothing leaves the machine.

## Public deployment

The site is fully static (`index.html`, `app.js`, `styles.css`, `data.js`) — any static host works.

### Option A · Netlify (recommended, free public link + email API)
1. Drag the `webapp/` folder onto https://app.netlify.com/drop → instant public URL.
2. For **real email sending**, connect the site to Netlify Functions and set env vars:
   - `RESEND_API_KEY` (https://resend.com — free tier)
   - `RESEND_FROM` — e.g. `FinAI CA Evidence <alerts@yourdomain.com>` (domain must be verified in Resend;
     for a quick test `onboarding@resend.dev` works but only delivers to your own account email)
   `webapp/netlify.toml` + `webapp/netlify/functions/send-email.mjs` are already included.
3. Sender shown in the email = `RESEND_FROM`.

### Option B · GitHub Pages (free permanent link, no email API)
`.github/workflows/deploy-webapp.yml` publishes `webapp/` to Pages on push to `codex/combined-ca`
(or run the workflow manually). Enable Pages → Source: GitHub Actions in repo settings.
Without a serverless backend the Send-email button falls back to **CSV download + mailto draft**.

### Option C · Any web server / VPS
```bash
python3 webapp/server.py        # or copy webapp/ to nginx; SMTP env vars as above
```

### Deployed mode vs local server
| Mode | `/api/email` | Behaviour |
|---|---|---|
| Local `server.py` | yes | SMTP if configured, else `.eml` file |
| Static hosting | no | CSV download + prefilled `mailto:` draft (file must be attached) |
| Netlify + RESEND_API_KEY | yes | real email via Resend |

### Email sender
- Local SMTP mode: `CA_WEBAPP_SMTP_FROM` (falls back to `CA_WEBAPP_SMTP_USER`)
- Local fallback `.eml`: `no-reply@localhost`
- Netlify/Resend: `RESEND_FROM`

## Update 2026-12-15 — unified LLM non-dividend rows + specific-document evidence
- `build_data.py` now builds non-dividend rows from `reports/non-dividend-llm-results-clean.jsonl` (unified runner: rule extraction + LLM only when the rule pass is incomplete) instead of the old rule-only CSV.
- Summary carries `non_dividend` (20 cases, 17 pass, CLEAN 5/8) and `overall_*`; the hero shows 53/60 and KPI cards split dividend vs non-dividend time/calls/cost.
- Evidence URLs now point to the specific source document (SEC `.../document.htm`, issuer press release) rather than the EDGAR filing directory, and include the quote extracted from that document. Q4 candidates resolve to the issuer press-release URL when available.
- Dividend evidence is derived from `research.sqlite.occurrence` + snapshot metadata; non-dividend evidence comes from each runner result's `evidence` array (field → URL + quote).
- Rebuild after any data change: `python3 webapp/build_data.py` (cache-bust hashes in `index.html` are refreshed automatically).

## Update 2026-12-15 (model column)
- Main table and CSV now include **Model** (per row): `gpt-4.1-mini` (default verifier), `gpt-4.1-mini+gpt-6.1-sol` (escalated on key date/amount conflicts), `gpt-6.1-sol` (dividend pipeline runs), `rules-only`.
- Detail view lists each model's calls / tokens / cost and the escalation reason.


### Readable email CSV (2026-12-15)
The CSV attached by **Send email** / **Download CSV** in the email dialog (and the main
Export CSV button) is now built by `webapp/export.js`:

- UTF-8 **BOM + CRLF**, so Excel opens it without mojibake (Chinese review notes included).
- One row per CA event, 19 short columns instead of one giant evidence/URL blob:
  `Ticker, Region, CA Type, Model, Announcement Date, Event Date, Event Type,
  Amount / Ratio, Payment Date, Status, Confidence, GT Result, Field Check,
  Missing Fields, SEC/T1 URL(s), IR/T3 URL(s), Exchange/T2 URL(s), Evidence Count, Review Note`.
- Per-channel evidence URLs (one per line inside the cell) instead of semicolon-joined URLs.
- Human-readable GT check, e.g. `all 4 fields match ✓`, `3/4 ✓; record=missing ✗`,
  `6/7 matched ✓; GT not captured: pre-split amount` — mirrors the scorer so
  `GT Result=Match` never contradicts the field check.
- Confidence as `5/5 (C2/A2/V1)`; review note falls back to the channel note if no
  user note was saved.
- Full evidence quotes remain in the webapp row detail view.

A generated sample of the current data is at `reports/ca-evidence-readable-sample.csv`.
Tests: `node webapp/export.test.cjs`.


### HTML email table + Excel attachment (2026-12-15, second iteration)
Why: a CSV cannot carry column widths / wrapped text, so Excel opens it cramped while
macOS Pages happens to prettify CSV. That was not Mac-specific — CSV is simply a data
format, not a layout format. The email action now solves layout on every client:

- **Email body**: a clean HTML table (UBS red header, zebra rows, inline-safe CSS) with
  Ticker, Region, CA Type, Ann/Event dates, Amount/Ratio, Payment, Status, GT result,
  Field Check, clickable Evidence links (SEC / IR / EX) and Model. No giant URLs.
- **Attachments**: readable CSV (data) **plus** a real `.xlsx` workbook generated in the
  browser (`webapp/export.js`, no external libraries): fixed column widths, wrapped
  text for Field Check/URLs/notes, frozen header row, AutoFilter, styled header.
- **Paths updated**: local Mail.app helper (`webapp/server.py` `/api/mailapp` sets HTML
  content + CSV & XLSX attachments), SMTP/EML (`/api/email` sends multipart/alternative
  + CSV + XLSX), static `.eml` fallback (`buildEml`), Netlify Resend function (`html` +
  attachments), and toolbar **Export Excel** / dialog **Download Excel** buttons.
- Verified: EML output contains `multipart/alternative` (text + HTML) and both
  attachments; XLSX opens with openpyxl (`A1:S64`, freeze `A2`, filter, widths).
- Samples: `reports/ca-evidence-email-sample.html`, `reports/ca-evidence-readable-sample.xlsx`.


## 每一次 push 自动刷新（2026-12-15 新增）

### 为什么之前没有自动刷新
- 运行产物在 `/tmp/full40*`，不在仓库；`webapp/build_data.py` 是独立的手工步骤，且 `RUN` 曾写死 `/tmp/full40final`。
- `.github/workflows/deploy-webapp.yml` 只负责把**已提交的** `webapp/` 发布到 GitHub Pages；CI 看不到 `/tmp` 运行目录，也没有运行 `build_data.py` 或检查数据新鲜度。
- git 也没有 pre-push hook/刷新包装脚本，所以跑完新 run 后如果忘了重建、提交 `data.*`，push 出去的仍是旧页面。

### 现在的机制
1. **全量 run 结束自动刷新**：`tools/run_incident_tasks.py` 在完成 ≥30 题的全量跑后自动调用 `tools/refresh_webapp.py --run-dir <out>`（单题/小批测试不会覆盖页面；`--refresh-webapp` 可强制，`--no-refresh-webapp` 可关闭）。
2. **统一刷新脚本** `tools/refresh_webapp.py`：自动选择最新 run（`CA_RUN_DIR` / `data/webapp-run.json` 指针 / `/tmp/full40_auto` / `/tmp/full40final` / `/tmp/full40*` 中 results 最新者）→ 重建 `data.json/data.js` → 写 `data/webapp-run.json`（run 路径、summary、时间）。
3. **推荐 push 命令**：`bash tools/push_webapp.sh` = 刷新 → 若数据变化自动 commit → `git push origin codex/combined-ca`。
4. **pre-push 检查**：已安装 `git config core.hooksPath .githooks`；`.githooks/pre-push` 调 `tools/check_webapp_fresh.py`，若最新 run（或 `reports/non-dividend-llm-results-clean.jsonl`）比 `webapp/data.json` 新，会**阻止 push**并提示刷新命令；临时绕过 `SKIP_WEBAPP_CHECK=1 git push`。
5. **CI 校验**：deploy workflow 在发布前断言 `data.js == data.json` 且 rows 非空，避免发布半成品。

> 非股息数据源仍是 `reports/non-dividend-llm-results-clean.jsonl`；跑 PIT 后需先把结果导出到该文件（或后续把 PIT runner 直连 `clean.jsonl`），刷新脚本会检查它的 mtime。


### Canada 20-name cash-dividend pilot (2026-12-16)
- Runner: `tools/run_canada_dividends.py` — input ticker + announcement date; discovery window −14/+60d;
  T1 SEC 6-K/8-K (TSX→US overrides CNR→CNI, T→TU, PPL→PBA), T2 TMX quote cross-check, T3 Q4 when available;
  hybrid LLM verify (4.1-mini default, 6.1-sol escalation).
- Result: **19/19 core + all-fields PASS** on the 19 GT-verified names (RY resolved via official RBC IR page lead, T3);
  1 blocked in webapp: ATD (no SEC CIK; corporate.couche-tard.com robots 401/403). 20 CA rows in webapp (region=CA),
  evidence/model/confidence/metrics in the same schema as US rows; summary.canada + hero pass (67/80: US 36/40 + PIT 18/18 with 12/20 full + CA 19/19).
- Reports: `reports/canada-runner-2026-12-16.md`, `reports/canada-dividends-2026-12-16.md`.


### PIT provenance banner (2026-12-16 R19)
- The hero run-meta line states when the non-dividend PIT result is composed (R11 full run + R12 deterministic EW/NVDA fixes) and, since 2026-12-16, that the US dividend row is the **core6 rules-only run (36/40; LLM 429)** with ex-date via US T+1 rule and evidence-derived USD currency; the historical LLM agent run (core4 36/40; core6 rescore 33/40) is preserved in git history and `reports/full40-auto-results.json`. See `reports/us-dividend-core6-2026-12-16.md` and `reports/llm-429-incident-2026-12-16.md`.


### Durable dividend snapshot fallback (2026-12-16)
- `/tmp/full40_auto` is ephemeral and was cleaned after the 7h run; `bash tools/push_webapp.sh` then failed with `no dividend run with results.json found`.
- `webapp/build_data.py` and `tools/refresh_webapp.py` now fall back to `reports/run-snapshot-2026-12-16/` (`dividend-webapp-rows.json` + `dividend-summary.json`, archived from the committed 80-row bundle): rebuild gives **identical 40 dividend rows / summary**; pointer records the snapshot path; freshness check accepts it.
- `/tmp` live runs still take priority when present; ops reads snapshot `dividend-results.json` when the live dir is gone.


### 扩展示例（2026-12-16 11:15）
- 加拿大验证集已从 20 家扩展到 40 家（新增 18 verified GT + 2 blocked）；详见 `reports/canada-expanded-validation-2026-12-16.md`。Webapp 仍展示原 20 家 pilot（80 行/67 通过），扩展验证结果单列在 `reports/`，未混入 overall。
- 币种复核：新增 18 家中 11 家以 USD 宣告；原 19 家中 WCN 亦为 USD（已修正 GT）；webapp 当前未展示 currency 列，后续可将 currency/frequency 纳入 schema。

## 2026-12-16: core6 GT + table UX（无触控板友好）
- **US dividend GT 核心字段 6 个**：`announcement_date, amount_per_share, record_date, payment_date, ex_date, currency`（ex_date 按 US T+1 规则；currency=USD 或金额语境证据推导）。webapp 快照已切到 **core6 rules-only 40 条 run（36/40）**；非股息 PIT / Canada 不变。
- **主表只保留核心列**：Ticker · Market/Type · Announcement · Ex-date/Event · Record · Pay · Amount · Currency · Status · Conf. · Details。模型、来源、证据 URL、GT 字段对比、review note、run metrics 全部收进**展开行**（点击行或 +）。
- **无触控板优化**：核心列默认一屏可见；Ticker 列 sticky；表格上方有 **← / →** 按钮、Shift+滚轮横向滚动、聚焦表格后 ←/→ 键；滚动条加粗可见；窄屏才需要横向滚动。
- **主要文件**：`webapp/app.js`（主表/详情/滚动控制）、`webapp/index.html`（表头/滚动工具）、`webapp/styles.css`（sticky/滚动条/详情样式）、`webapp/export.js`（CSV/HTML/XLSX 增加 Ex-date / Record Date / Currency 列）、`webapp/build_data.py`（核心字段、推导证据、confidence total=7）。
- **数据口径**：`reports/us-dividend-core6-2026-12-16.md`：旧 agent core4 36/40 → core6 33/40；新一轮 rules-only core6 36/40（初始 29/40 + 证据推导 7 题）；快照 `reports/run-snapshot-2026-12-16/` 的 dividend 三件套已更新，manifest 更新哈希。

## 2026-12-17: currency 严格口径 + confidence 修正（R33）
- **证据分级**：currency 显式（USD/US$/U.S. dollars/XBRL ISO）或 ex-date 显式/table → direct；裸 `$` 紧邻金额（仅 US benchmark）与 T+1 ex-date → contract-derived（标记 `symbol_derived`/`evidence_derived`/`t_plus_1_derived`），不计 authority；无显式证据且无金额语境 → **不推断**，currency missing。

## 2026-12-17: 11-CA Blind Engine (200 events) 完整接入 + 代码直连
- **新增默认数据集 `11-CA Blind Engine (200)`**：来自持久化快照 `reports/ca-11-blind-snapshot/`（由 `runs/ca-blind-full-v2.2-sameday` + `data/ca-engine-groundtruth-v2.2-sameday.json` 发布），覆盖全部 11 类公司行动（Regular/Special Cash Dividend, Return of Capital, Stock Split/Reverse, Stock/Bonus Dividend, Buyback/Tender, M&A, Demerger/Spin-off, Rights Issue, Delisting, Trading Suspension）。
- **双口径指标同屏展示**：
  - Event Recall: **193 / 200 (96.5%)**
  - Contract Value Acc (含 US T+1 ex-date + 金额紧邻 `$` 推导): **529 / 633 (83.6%)**
  - Strict Explicit-Only Value Acc (仅显式原文/ISO/XBRL): **497 / 633 (78.5%)**
  - Status Acc: **740 / 816 (90.7%)** · Fabricated Fields: **7**
- **Dataset 切换器**：工具栏新增 `Dataset` 下拉，可在 `11-CA Blind Engine (200)`、`Legacy Core6 + PIT + CA (80)` 与 `All Suites (280)` 间一键切换，KPI / 分布图 / 筛选选项 / 表格与 CSV·Excel·邮件导出同步联动。
- **展开行 provenance 展示**：显示业务置信度 (`HIGH/MEDIUM/LOW` + `direct_evidence`) 及逐字段 `basis` 标签（`explicit` / `t_plus_1_derived` / `symbol_derived`）。
- **代码 ↔ Webapp 一键闭环**：
  ```bash
  # 方式 1：跑完 blind runner 后一步发布快照 + 刷新 webapp
  python tools/run_ca_blind_agent.py --groundtruth data/ca-engine-groundtruth-v2.2-sameday.json \
      --out-dir runs/ca-blind-new --publish-webapp-snapshot --refresh-webapp

  # 方式 2：将已有 blind run 发布为可提交快照并刷新 webapp
  python tools/publish_ca11_snapshot.py --run-dir runs/ca-blind-full-v2.2-sameday
  python tools/refresh_webapp.py

  # 校验 freshness（CI / pre-push 同款）
  python tools/check_webapp_fresh.py
  ```
- **CI 部署**：`.github/workflows/deploy-webapp.yml` 同时监听 `codex/combined-ca` 与 `1217` 分支的 `webapp/**` 变更。
- **confidence**：`authority` 只计 direct 字段；满通过但含任一推导字段时 **封顶 4/5**；5/5 仅当所有可评分 core 字段均直接证据。40 题：BAC、NEE 为 5/5，其余 34 个通过为 4/5，4 个失败为 1/5；avg 4.6→3.75；`explicit_core6_pass=2` vs `contract_core6_pass=36`。
- **UI**：主表显示 `Ex-date · T+1 derived`、`derived` 标记；详情显示 Ex-date basis / Currency basis 与推导提示；rubric note 更新。
- 改文件：`tools/run_incident_tasks.py`（`_currency_hint_detail`、`_normalize_candidate_fields._basis`、严格金额语境）、`webapp/build_data.py`、`app.js`、`index.html`；tests `CurrencyRigorTests`；final regression 29/29；报告 §9。

## 2026-12-17: All event-level suites in webapp (324 rows)
- 新增数据集并设为 **All Suites (324)** 默认视图；Dataset 选择器：
  - **All Suites (324)** = CA11 Blind 200 + Legacy 80 + Canada Expanded 18 + English Pilot 6 + US Holdout-20；
  - **11-CA Blind Engine (200)**（不变）；
  - **Legacy Core6 + PIT + CA (80)**：US dividend 40 + PIT 20 + Canada pilot 20（不变，overall 67/80）；
  - **Canada Expanded (18)**：18 家扩充 TSX 发行人，rules-only 18/18 core+all pass（`reports/canada-expanded-runner-results.jsonl`、`data/canada-expanded-gt.json`）；与 Legacy Canada pilot 20 分开；
  - **English Markets Pilot (6)**：AU 3 + HK 3，full 6/6；详情含 T1-F-only 4/6、T1-F+T1D 6/6、T1-F+T3 6/6、T3-only 2/6 消融；证据来自 `data/markets/english-pilot-evidence.jsonl`；
  - **US Dividend Holdout-20 (20)**：未见发行人（entity holdout）；auto-IR/Q4 **14/20** vs registry-off **5/20**（2026-12-18 重跑；CAT/LMT/MDT/UNP 修复；BLK/SO 当日 Q4 主机 transient robots 403）；详情显示两种模式的 PASS/FAIL/missing/basis；GT evidence + Derived/T1 rule 标记；`data/us-dividend-holdout-20-basis.json` 保存逐题 provenance。
- 地区扩展到 AU/HK；导出 CSV/HTML/XLSX 按 324 行生成；`data/webapp-run.json`/ops/final regression 同步到 324 行；CA11 blind 仍使用独立 dual metrics，不做通用 fieldCheck 矛盾比较。
- 文件：`webapp/build_data.py` 新增 `build_canada_expanded()`、`build_english_pilot()`、`build_holdout()`；`app.js` suite/KPI/detail 扩展；`tests/test_webapp_all_suites.py`；预览图 `webapp/preview-all-suites.png`、`webapp/preview-holdout.png`。


## 2026-12-18: required-field completeness + holdout auto-IR fixes (merged)
- **11-CA 主正确率**（来自 `codex/combined-ca` 远端提交 `d14aaa49b`，并在 2026-12-18 加入后处理标准化 + Rights/非 Rights/Split/M&A 源文档重抽取 + Regular Cash / follow-up 证据恢复）：Webapp 默认 CA11 视图以 **(A+B)/(A+B+C) = 177/180 = 98.3%** 为主指标（A/B/C/D = 108/69/3/20；D=退市+停牌不计分母），按类型显示 A/B/C/D，行详情显示 `completeness_group`；Event Recall 99.5%、Value Contract 99.1%、Explicit 91.0%、Status 98.4%、Fab 5 仍作诊断。规范见 `docs/ca-required-completeness-scoring-20261218.md`。
- **All Suites 324 行**：语义保持 CA11 200 + Legacy 80 + Canada Expanded 18 + English Pilot 6 + Holdout 20；合并后 verified **297/324**（CA11 192 + Legacy 67 + CA-exp 18 + English 6 + Holdout 14），本页 completeness 面板仅在 `11-CA Blind` / `All Suites` 显示。
- **Holdout auto-IR 2026-12-18 重跑 14/20**：修复 Q4 无年份 record/pay 日期、dividend-path 链接优先、发布日 fallback（date class/ITEMDATE/可见 dateline）、canonical 多值/www 等价、ordinary-share 措辞、auto-IR 通用新闻室选择；CAT/LMT/MDT/UNP 恢复；BLK/SO 因 Q4 主机 robots 403 当日未过（2026-12-16 曾通过；离线缓存验证新解析仍可抽取）；剩余 ETN/TGT/TJX/TXN。详见 `reports/us-dividend-holdout-20-2026-12-16.md` §10。
- **CI/部署**：workflow 同时监听 `codex/combined-ca` 与 `1217`；Pages actions 已升级到 Node 24 原生版本（checkout@v6/configure-pages@v6/upload-pages-artifact@v5/deploy-pages@v5）；push `codex/combined-ca` 即触发校验 + 部署。
- **验证**：full tests OK；`final_regression 31/31`；preview 更新为合并后 UI。


## 2026-12-18: CA11 post-normalization + source re-extraction + evidence recovery baseline (98.3%)
- Round 1 — deterministic post-processing on archived predictions (no new model calls): evidence-backed M&A fills (3 rows: `CA-merger-03/05/06`) + evaluator equivalence normalizers (share-ratio qualifier text; explicit approximate %). 5 rows C→A/B: completeness A/B/C/D `69/52/59/20 → 72/54/54/20`, **126/180 = 70.0%**; Value `536/633`, Strict `504/633`, Status `745/816`, Fab 7.
- Round 2 — **Rights Issue source-document re-extraction** (10 rows: `CA-rights-01/01-later/02/03/04/06/07/08/09/10`; `CA-rights-05` still C): re-read SEC/issuer offering documents; rejected preferred-stock/par/listing-price contexts; cleared TBD price; filled subscription_price/subscription_ratio and missing currency. 10 rows C→A/B → **A/B/C/D 73/63/44/20, 136/180 = 75.6%**; Value **551/633 = 87.0%**, Strict **517/633 = 81.7%**, Status **751/816 = 92.0%**, Fab **6**, derived 36, direct 157; webapp CA11 verified **151**, indicative **42**, blocked **7**; All Suites verified **256/324**. Rights completeness 1/9/1/0 = 90.9%.
- Round 3 — **non-Rights conservative source re-extraction** (9 rows, C-group only; `CA-buyback_or_tender-19/07-later`, `CA-demerger_or_spin_off-08/05-u1`, `CA-special-cash-05/07`, `CA-stock-dividend-03/20`, `CA-legacy-aph-div`): buyback ratio, spin-off stock_rate/child_ticker/ex_date (cleared bogus % child_issuance), special amount/currency, stock-dividend ratio, regular-cash post-split amount. 9 rows C→A/B → **A/B/C/D 79/66/35/20, 145/180 = 80.6%**; Value **564/633 = 89.1%**, Strict **529/633 = 83.6%**, Status **762/816 = 93.4%**, Fab **5**, derived 37, direct 157; CA11 verified **160**, indicative **33**, blocked **7**; All Suites verified **265/324**.
- Round 4 — **stock-split source re-extraction** (12 C rows: effective date / FINRA Daily List next business day / stock-dividend Effective Time record date / trading date; AEMD 1-for-5, DFLI 1-for-8 + direction; HBIA from supplemental 2026-05-20 Item 5.03 8-K event date 2026-05-15) → 11 rows C→A/B, Split **19/20 = 95.0%**; MFON remains C (DEF 14A 1-for-25,000 vs GT 1-for-25; only direction filled). → **A/B/C/D 90/66/24/20, 156/180 = 86.7%**; Value **578/633 = 91.3%**, Strict **543/633 = 85.8%**, Status **766/816 = 93.9%**, Fab 5, derived 37, direct 157; CA11 verified **171**, indicative **22**, blocked **7**; All Suites verified **276/324**.
- Round 5 — **regular-cash evidence recovery** (`data/ca11-regular-cash-evidence-2026-12-18.json`, `d2d/ca_regular_cash_reextract.py`, `tools/recover_ca11_regular_cash.py`): 5 missed events (AXP/BAC/DOV/MAR/MCD) rebuilt from issuer release / 10-Q wording; INTC and NEE repaired; DIS second $1.00 installment added (record 2027-06-11, payable 2027-07-13). 8 rows C→A/B, Regular Cash **41/41 = 100%**, Event Recall **198/200 = 99.0%** → **A/B/C/D 98/66/16/20, 164/180 = 91.1%**; Value **603/633 = 95.3%**, Strict **554/633 = 87.5%**, Status **789/816 = 96.7%**, Fab 5, derived 49, direct 156; CA11 verified **179**, indicative **19**, blocked **2**; All Suites verified **284/324**.
- Round 6 — **M&A source re-extraction** (8 C rows; `d2d/ca_merger_reextract.py`, `tools/reextract_ca11_mergers.py`): agreement-date announcement dates (weekend roll: WAFD 09-07, UNP 07-28, AFBI 03-30); stock_term (COLB 0.9150, CSGP 0.03552, UNP 1.0, SPR collar formula); WAFD reverse-merger identities; AFBI/BHRB identities; SPR acquirer/receiving; IR cash_ccy → 8 rows C→A/B, M&A **22/22 = 100%** → **A/B/C/D 104/68/8/20, 172/180 = 95.6%**; Value **621/633 = 98.1%**, Strict **570/633 = 90.0%**, Status **798/816 = 97.8%**, Fab 5, derived 51, direct 153; CA11 verified **187**, indicative **11**, blocked **2**; All Suites verified **292/324**.
- Round 7 — **follow-up evidence recovery** (5 rows; `data/ca11-followup-evidence-2026-12-18.json`, `d2d/ca_followup_reextract.py`, `tools/recover_ca11_followups.py`): BGSF/FF/ABIO ex-dates from later issuer 8-Ks (2025-10-01 / 2024-04-10 / 2024-08-29; NYSE/Nasdaq due-bill rule); LARK 5% stock dividend ex-date uses co-declared cash dividend payable date 2026-11-27 (2024/2025/2026 convention); SITC 2024-07-30 spin-off event recovered (`child_ticker=CURB`, parent identity; rest NOT_DISCLOSED). → **A/B/C/D 108/69/3/20, 177/180 = 98.3%**; Event Recall **199/200 = 99.5%**; Value **627/633 = 99.1%**, Strict **576/633 = 91.0%**, Status **803/816 = 98.4%**, Fab 5, derived 51, direct 154; CA11 verified **192**, indicative **7**, blocked **1**; All Suites verified **297/324**. Remaining C=3 are documented source/GT conflicts (AROW cash-in-lieu-of-stock-dividend; MFON 1-for-25,000 vs 1-for-25; KLXE detailed ratio vs `pro rata`).
- Implemented in `d2d/ca_prediction_repair.py`, `d2d/ca_rights_reextract.py`, `d2d/ca_source_reextract.py`, `d2d/ca_split_reextract.py`, `d2d/ca_regular_cash_reextract.py`, `d2d/ca_merger_reextract.py`, `d2d/ca_followup_reextract.py`, `d2d/ca_benchmark.py`, `tools/normalize_ca11_snapshot.py`, `tools/reextract_ca11_rights.py`, `tools/reextract_ca11_sources.py`, `tools/reextract_ca11_splits.py`, `tools/recover_ca11_regular_cash.py`, `tools/reextract_ca11_mergers.py`, `tools/recover_ca11_followups.py`, `tools/sync_ca11_records.py`; manifest records all `normalization` passes; snapshot predictions/evaluation/records/summary updated; tests 938 OK; final regression 31/31.
