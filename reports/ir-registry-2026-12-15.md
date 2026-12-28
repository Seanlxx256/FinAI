# 自动 IR registry 发现（2026-12-15）

## 目标
不人工准备 `ir.json`：ticker -> SEC 年报官网声明/域名 -> 候选 host 探测（robots/限速/快照）-> IR/newsroom 链接与 Q4 feed 探测 -> 可审计 registry。

## 实现（`tools/build_issuer_registry.py`）
- 年报 10-K/20-F/40-F：声明句正则 + 公司名域名打分（排除 XBRL xmlns、sec.gov、wire/social 等）。
- 无年报声明时：交易所 profile 回退 + 名称/ticker/首字母/full-name/about 域猜测（**页面内容校验**：ticker、规范化公司名或 ≥2 个显著 token 命中才接受）。
- 候选 host：声明域 → www/root → IR 子域（investor/investors/ir/news/newsroom/corporate/about…）→ ticker 域；探测全部走 Fetcher（robots、限速、超时、快照/哈希）。
- IR 入口：Q4 `GetPressReleaseList`（当年/前一年）> IR 子域/新闻室链接 > 主页；记录 `platform/q4_feed/declared_quotes/attempts/robots_blocked/external_hosts/derived_from`。
- 可审计输出：`data/registries/issuer_sources.json`、`ir_auto.json`（ir.json 兼容）；快照缓存在 `data/registries/snapshots`。
- 本轮同时修复 `d2d/robots.py`：robots.txt 重定向按 RFC 9309 跟随**同注册域**（root ↔ www）最多 3 跳（之前 root→www 被当作 unreachable，导致大量站点被误封）。

## 全量 46 家首轮（v1，2026-12-15T08:19Z 完成，1211s）
- verified=20、partial=13、failed=13；Q4=18；与手工 `ir.json` 同注册域：**29/46**。
- 全量产物：`data/registries/issuer_sources.json`（含 attempts/robots/provenance）。
- 失败主因：robots/网络（RemoteDisconnected/timeout/301）、年报未写官网且交易所 profile 为 JS、IR 位于独立域（aboutamazon.com/newsroom.wf.com/thewaltdisneycompany.com）未从主页 HTML 发现。

## 定向复测（v3/v4，改进后）
- **LOW**：`ir.lowes.com`（root 与手工 `lowes.com` 匹配）— robots 重定向修复后解锁。
- **AMD**：`ir.amd.com` — initials/ticker 猜测 + 内容校验命中（修正了误判 `advanced.com`）。
- **XOM**：`investor.exxonmobil.com`（gcs-web，与手工一致）— 年报缺失时 name 猜测回退。
- **INTC**：`www.intc.com`（gcs-web，root 与手工一致）。
- **ABBV/WDC/TSLA**：IR 子域 robots 401/403/denied（`investors.abbvie.com`、`investor.wdc.com`、`ir.tesla.com`）→ 合规阻断，记录 `robots_blocked`，不绕过。
- **AMZN/DIS/WFC**：主页 HTML 未暴露外部 IR 域（JS/导航），仍停在公司主页；**MCD/MS/BMY** 仍受 RemoteDisconnected/301 网络与 robots 处理限制。

## 仍待完善
1. robots/网络：RemoteDisconnected 重试与更低并发；BMY 301 robots 链（dev 环境）；对 `ir.*` 同域/跨域重定向的完整处理。
2. IR 独立域发现：主页 HTML 解析不到的（JS 渲染/导航）需要渲染、sitemap/robots 声明、或搜索 lead + 官方内容验证。
3. 交易所 profile JS shell：需渲染或改用其他官方来源（10-K exhibit/新闻稿）。
4. 接入发现管线：自动 registry 作为默认/回退，生成合并版 + 待复核清单，记录 `last_verified_at` 定期重验；当前 `ir.json` 仍为手工种子。
5. 审计：把每次 run 的 registry 快照与 diff 入库（版本化），并在 webapp/报告中展示来源证据链。

## 16:55 更新：robots 缓存刷新 + 合并/复核（v5）

- 发现 v1 失败中一批是 **robots 缓存把瞬时失败固定了 15 分钟**（`UNREACHABLE_RETRY_SECONDS=900`）；给 builder 加 `--refresh-robots` 后重测：
  - **AMZN** → `https://ir.aboutamazon.com/`（与手工完全一致，verified）
  - **BMY** → `https://news.bms.com/`（Q4，root 与手工一致，verified）
  - 其余仍受 WAF/网络：MCD（mcdonalds.com robots 401/403、mcd.com RemoteDisconnected）、MS（连接超时/断开）、TSLA（robots denied）；DIS/WFC/WDC 主页 HTML 不暴露独立 IR 域（thewaltdisneycompany.com / newsroom.wf.com / investor.wdc.com）。
- 合并脚本 `tools/merge_ir_registry.py`（auto→manual 优先级 + 冲突/失败入复核队列）：
  - **auto verified = 25/46；与手工 ir.json 同注册域 = 35/46（76%）**；
  - 合并版 `data/watchlists/jglo-us-46/ir_merged.json`：35 家 auto 优先、11 家 manual fallback；
  - 复核清单 `data/registries/ir_review.json`（11 家）：DIS（root mismatch）、MCD/AZO/MS/USB/DOV/MAR/BURL/TSLA（auto failed）、WFC/WDC（partial mismatch）。
- 下一步：把 `ir_merged.json` 接入发现管线（auto 优先、manual 回退、review 人工确认）；对 11 家复核项补渲染/搜索 lead/网络重试；定期 `last_verified_at` 重验；高覆盖后再替换手工 `ir.json`。

## 17:15 更新：自动 registry 接入发现管线 + BMY 端到端验证

- `tools/run_independent_discovery.py`：优先加载 `ir_merged.json`（自动发现 + 复核合并版），未找到或 `CA_IR_SOURCE=manual` 时回退 `ir.json`；`ir_merge_manifest.json` 记录每家来源（auto_verified / auto_conflict / manual_fallback）、auto 平台与发现方式。
- `run_incident_tasks.py` 无需改参数：默认 registry 目录现在自动使用合并版（BMY 的 `ir_home` = 自动发现的 `https://news.bms.com/`，平台 Q4）。
- 端到端验证：**BMY 2026-09-16 股息 → PASS**（core_missing=[]；record 2026-10-02 / pay 2026-11-02 / amount 0.63 / announcement 2026-09-16；Q4 通道 marked `ISSUER_Q4`；耗时 136s）。
- 测试：新增 `tests/test_registry_selection.py`（合并版优先 / 手动回退 / `CA_IR_SOURCE=manual`），全套测试全绿。
- 覆盖：auto verified 25/46；与手工同域 35/46（76%）；复核清单 11 家（见 `data/registries/ir_review.json`）。

## 17:40 更新：修复 HTML 链接提取（Fetcher 规范化文本 vs 原始快照）+ DIS 自动命中

- 发现 bug：`Fetcher.text` 是规范化纯文本（约 5KB），`<a href>` 全部丢失；链接/外域发现改读 `doc.snapshot_path` 的**原始 HTML**（约 238KB）。
- **DIS**：自动发现链 主页 → `theadwaltdisneycompany.com` → `investors.thewaltdisneycompany.com` → `https://thewaltdisneycompany.com/press-releases/`，**与手工完全一致**（verified）。
- **WFC**：raw HTML 仍未暴露 `newsroom.wf.com`（自动误收 `locations.wellsfargo.com` 为 verified 误报）→ 合并策略改严：root mismatch 一律保留手工 IR 并进复核，不再自动采用（`auto_conflict_manual_kept`）。
- 复核 11 家现状（均为合规/网络阻断或独立域未被主页暴露）：MCD/AZO/DOV/MAR/TSLA/WDC（robots 401/403/denied）、MS/BURL（网络/robots）、WFC（独立域未暴露）、USB（品牌域 usbank.com 无法从公司名/年报推导）。
- 合并结果：auto verified 26/46；同域匹配 manual **36/46（78%）**；11 家 manual fallback + 复核。

## 18:10 更新：每日自动事件发现 watcher（ticker + as-of only）+ 修复 ABBV 回归

- 新增 `tools/ca_daily_watch.py`：**只给 ticker + as-of 日期**（无公告日、无 family、无 GT），自动扫描窗口内 SEC 新事件 filing（8-K/8-K/A/425/S-4/10-12B）+ 自动 registry 中的 Q4/IR 新闻稿 → 分类（股息/拆股/并购/分拆，先判非股息特定签名避免把拆股 8-K 误判股息，再判严格股息：金额+record≥公告日+pay>record）→ 同 family 7 天内聚合 → 公告日取最早披露日 → 写账本（文档/观测/版本/变更/checkpoint）→ 与已有事件 10 天内同 family 复用 event_key 去重。
- 验证：
  - **BMY 2026-09-17, lookback 7**：只给 ticker+日期 → 自动发现 `BMY|2026-09-16` CASH_DIVIDEND，字段 `0.63 / 2026-10-02 / 2026-11-02 / 2026-09-16`，来源 **issuer_q4**（auto registry `news.bms.com`）；第二次运行同 as-of：版本仍为 v1、无新 change、观测按 run 追加 → 幂等。
  - **CRWD 2026-06-04, lookback 5**：自动发现 `CRWD|2026-06-03` STOCK_SPLIT（4-for-1 + record 6-25/effective 7-01/market 7-02），来源 SEC 8-K。
- 修复：
  - 合并策略：auto 仅命中公司裸根域且无 Q4 feed 时保留手工 IR 路径（修复 **ABBV** 从 `www.abbvie.com` 回退到 `news.abbvie.com/index.php`；LOW/INTC 同理）；
  - Q4 金额正则支持 `($0.63) per share`；ledger 认可 `issuer_q4_v1` 等抽取器权威度（不再记成 llm）；
  - 全量 40 题已用修正后的 merged registry 重启（job `bash-cb4746ea3827483a`）。

## 18:40 更新：watcher 接入 LLM 核实/家族仲裁 + 2.01 完成公告更新

- `tools/ca_daily_watch.py` 新增：
  - **LLM family 仲裁**（非股息）：复用 PIT 的 `decide_family`（mini，冲突升 sol）；
  - **LLM 全局核实**：`llm_verify_cluster` 复用 `run_ca_agent.llm_verify`，按 quote 角色校验覆盖、关键日期/金额冲突升级 sol；所有 family（含股息）均接入（`R.PROFILE` 已有 dividend profile）。
  - **8-K 2.01 完成公告更新**：将 completion event 挂到已有事件（同 ticker/family、公告后 ≤1100 天），写 `completion_date =  filing date` 并置状态 completed；找不到公告事件时记录 note。
- 验证：
  - **CRWD 2026-06-04**：STOCK_SPLIT 4-for-1；family 规则=LLM=STOCK_SPLIT；mini 核实确认 5 字段，并补 legal_effective_date=2026-07-01（added）；
  - **BMY 2026-09-17**：CASH_DIVIDEND 0.63/10-02/11-02；mini 核实确认日期，并补 `amount_per_share=0.63`；
  - 单测新增 2.01 completion 更新（MSFT-ATVI 式 633 天后完成）通过；全套测试全绿。
- 全量 40 题（`/tmp/full40_auto`，job `bash-cb4746ea3827483a`）进行中：目前 **6 PASS / 0 FAIL**，AVGO 重试已 PASS，ABBV 修复后两笔均 PASS。

## 18:30 更新：auto-merged registry 全量 40 题完成 → 36/40
- `/tmp/full40_auto`：**36 PASS / 4 FAIL**，失败仍为预期 DOV / LOW-2026-08-28 / MAR / MCD；自动 IR registry 无准确率回退（ABBV 修复后两笔 PASS；BMY/DIS 自动入口 PASS；AVGO retry 后 PASS）。
- 指标：avg 173.3s、calls 4.38/题（总 175）、tokens 156,373、成本 $0.42、pass 36/40；已重建 webapp（默认读 `/tmp/full40_auto`）。
- 详见 `reports/full40-auto-2026-12-15.md`、`reports/full40-auto-results.json`。

## R8（2026-12-16 03:25）：IR registry 复验 + 官方 lead 恢复 WFC/USB
- 新增 `tools/revalidate_ir_registry.py` + `data/registries/ir_leads.json` + `ir_health.json`：46 家全部复验并写 `last_verified_at`；健康 ok 32 / robots_blocked 12 / http_error 1 / unreachable 1。
- 通过 web_search 官方 lead（导航线索）→ robots+身份内容校验 → Q4 feed 复核：**WFC → newsroom.wf.com（Q4, 65 releases）**、**USB → ir.usbank.com（Q4, 87 releases）** 恢复为 `lead_verified`；清单 10→8。
- 剩余 8 家均为 robots_blocked/403（MCD/AZO/MS/DOV/MAR/BURL/WDC/TSLA），保持手工 fallback；不绕过。
- 报告：`reports/ir-revalidation-2026-12-16.md`；测试：`tests/test_ir_revalidation.py`。
