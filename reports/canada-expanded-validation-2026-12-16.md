# 加拿大扩展验证（20 → 40 家）：覆盖、币种、消融与新样本泛化（2026-12-16）

> 目标：回应"加拿大 19/19 是否只是同批调参"的疑问——扩大测试集到 40 家（新增 20 家），用真实首方证据建立 GT，跑规则/LLM runner，并做消融；如实区分 **in-sample 调参**、**新样本开发验证** 与 **未调参 holdout**。
> 产物：`data/canada-expanded-gt.json`（18 家验证 GT）、`data/canada-expanded-evidence.jsonl`（20 行）、`reports/canada-expanded-2026-12-16.md`、`reports/canada-expanded-runner-2026-12-16.md`、`reports/canada-expanded-2026-12-16/`（runner 结果 + 6 组消融 + summary JSON）。

## 1. 扩展名单与覆盖
新增 20 家（覆盖银行/资管/能源/矿业/电信/工业/消费/公用事业；含 SEC 跨市场申报者与非 SEC 的 TSX 公司）：
`SLF BN BAM IMO ABX AEM NTR CCO WPM RCI.B TRI TFII QSR BEPC OTEX GIB.A IFC GWO L TOU`

| 指标 | 原有 20 家 | 新增 20 家 | 合计 |
|---|---|---|---|
| GT verified | 19 | **18** | **37** |
| blocked | 1（ATD） | **2**（IFC、L） | 3 |
| T1 SEC 证据 | 16 | 15 | 31 |
| T3 Q4 / 官方 IR lead | 2 Q4（EMA/WCN）+ 1 lead（RY） | 3 lead（BN/GWO/TOU） | 6 |
| 币种 | 18 CAD + 1 USD（WCN） | 7 CAD + **11 USD** | 18 CAD + 12 USD |
| runner（规则模式） | 19/19 core+all | **18/18 core+all** | 37/37 |

- **新增 blocked 原因**：IFC（`intactfc.com`/`newsroom.intactfc.com` robots 405/401 → 合规不抓取）；L（`loblaw.ca` 可访问但当前股息未在可抓取页面/官方发布中出现；无 SEC 申报）。
- **IMPORTANT 币种发现**：新增 18 家中 **11 家以 USD 宣告**（ABX/AEM/BAM/BEPC/BN/NTR/OTEX/QSR/TFII/TRI/WPM），原有 19 家也发现 **WCN 为 USD**（`$0.385 U.S. per common share`；原 GT 误标 CAD，已修正）。原先行 `currency` 全 CAD 的假设是错的；金额数值仍匹配，但真实生产需要 currency 字段。
- 其他口径发现：**CCO 为年度股息**（"2026 annual dividend"），其余为季度；**RCI.B** 公告日应为 2026-10-22（Q3 报告正文声明日期），而非报告 dateline 的 2026-09-30；**OTEX** 董事会 11-03 宣布、11-05 发布（GT 用发布日 11-05）；**BN** 最新季度在官方 distributions 表 2026-11-12 宣告（USD 0.07，CAD 等价另列）。

## 2. 首轮失败 → 通用修复（不是逐题硬编码）
| 首轮（13 verified / 6 blocked / 1 partial） | 通用修复 |
|---|---|
| IMO blocked：`87 cents per share` 无 `$` | 新增 cents 金额解析（`N cents per share` → $N/100） |
| WPM partial：`paid to holders of record ... and distributed on or about Dec 3` | 重写 payable 匹配：要求 `paid/will be paid` 接 on/about，新增 `distributed on`；避免把 "paid to holders of record" 当支付日 |
| BN/GWO/TOU blocked：仅官方 IR 页（表格/标签块，非句子） | `data/canada-ir-leads.json` 增加 **结构化 lead**（页面抓取 + lead-scoped 正则：BN distributions 表、GWO 股息表、TOU Base Dividend 块）；robots+内容校验，仍为首方 T3 |
| RCI.B 公告日 2026-09-30（季末）、OTEX 声明日/发布日 | 新增 `declared_date_in_sentence`（仅当 dateline 距 filing >7 天且句子明确 "declared ... on DATE"，排除 payable/record 日期）；OTEX 保留发布日 |
| 币种误标 | `infer_currency`（US$/U.S. dollars/USD vs C$/Canadian dollars）+ `data/canada-currency-evidence.json`（BEPC=USD、IMO=CAD 的报告币种证据） |

修复后：**18 verified / 2 blocked**（+5 家、WPM partial→verified、RCI.B 日期与 11 家 USD 币种修正）。

## 3. Runner 与消融（LLM provider 429 → 全部 rules-only）
| 消融 | 原 19 家 core/all | 新 18 家 core/all | 合计 | 失败性质 |
|---|---|---|---|---|
| **默认（TMX amount/pay hint + 官方 lead/Q4；GT 公告日输入）** | **19/19** | **18/18** | **37/37** | — |
| **关闭 TMX hint**（仍用 GT 公告日窗口/证据） | **12/19** | **13/18** | **25/37（67.6%）** | 全部是 **amount 选错**（取到年化/优先股/其他金额；日期仍对）：BCE、BMO、BNS、CVE、ENB、FTS、TRP；ABX、AEM、BAM、GIB.A、TRI |
| **盲公告日**（不用 GT 公告日；窗口由 TMX pay date−35d 推导、back 60/fwd 21） | **19/19**（ann 19/19） | **18/18**（ann 18/18） | **37/37** | 说明公告日不必来自 GT，可仅由 ticker+TMX 公开数据推导；但仍依赖 TMX 与证据文本 |
| 规则模式（无 LLM） | 19/19 | 18/18 | 37/37 | 两套数据 LLM 纠正数均为 0；当前样本中 LLM 未证明增益（TMX hint 存在时），但 429 下无法做 LLM 对照 |
- 证据来源依赖：37 家中 **31 家 T1 SEC**；**6 家依赖非 SEC 来源**（EMA/WCN 的 Q4；RY/BN/GWO/TOU 的官方 IR 页）——没有 lead/Q4 时覆盖率直接少 6 家。
- 结论：**加拿大高成功率高度依赖 TMX amount/pay 提示（关掉后从 100% 降到 67.6%）**；证据抽取规则+官方 lead 足够；公告日可由 TMX 推导；LLM 贡献在当前样本≈0（需配额恢复后复测）。

## 4. 诚实定位：这是哪一类"验证"？
- **不是未调参 holdout**：新 20 家首次证据跑出 13 verified/6 blocked/1 partial 后，我们做了上述**通用修复**再评估；这些修复受新样本暴露的问题驱动，因此 18/18 属于 **new-sample development validation**，不是盲测。
- **属于真实泛化验证的部分**：首轮覆盖率（13/20 GT；13/18 若只看最终 verified）、币种（11/18 USD）、公告日/年化/表格页/robots 阻断等失败模式；以及消融（no-TMX-hint 67.6%）量化了关键依赖。
- **仍未验证**：完全 blind（只给 ticker、无 TMX、无 GT 公告日）；SEDAR+ 仅申报的中小公司；special dividend/DRIP/非 CAD/拆股并购；下一季度新公告（真正的 prospective holdout）。
- 建议：冻结当前规则；下一季度新公告按 holdout 先跑后调；把 currency/frequency 纳入 GT schema；用 SEDAR+ 补 IFC/L/ATD 类非 SEC 公司；把 expanded 37 家另立 validation 层（不混入现有 80 行 webapp，或单列 region/cohort）。

## 5. 复现
```bash
# 证据/GT（非 LLM）
python3 tools/canada_dividend_evidence.py --only SLF,BN,BAM,IMO,ABX,AEM,NTR,CCO,WPM,RCI.B,TRI,TFII,QSR,BEPC,OTEX,GIB.A,IFC,GWO,L,TOU \
  --out data/canada-expanded-evidence.jsonl --gt-out data/canada-expanded-gt.json --report reports/canada-expanded-2026-12-16.md
# runner（规则模式，LLM 429 时）
python3 tools/run_canada_dividends.py --gt data/canada-expanded-gt.json \
  --out reports/canada-expanded-runner-results.jsonl --report reports/canada-expanded-runner-2026-12-16.md --rules-only
# 消融
python3 tools/run_canada_dividends.py --gt data/canada-expanded-gt.json --out /tmp/a.jsonl --rules-only --no-tmx-hint
python3 tools/run_canada_dividends.py --gt data/canada-expanded-gt.json --out /tmp/b.jsonl --rules-only --anchor-mode tmx
# 汇总见 reports/canada-expanded-2026-12-16/ablation-summary.json
```
