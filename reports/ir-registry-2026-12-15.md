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
