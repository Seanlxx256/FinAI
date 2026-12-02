# 美国现金派息独立复核包 · 2026-12-02

[按证券和窗口打开 72 份材料](packets/) · [机器可读索引](packet-index.json) · [分母和汇总](summary.json)。每份材料列出窗口内 SEC 目录的**全部表单**、原始 accession、主件与目录 URL、登记时间、原件路径和 SHA-256。缓存相对路径以本目录为根，使用同一份 SEC 目录复核同一发行人的两个窗口。

| 核查项 | 11 月 4–17 日 | 11 月 18 日–12 月 1 日 | 合计 |
|---|---:|---:|---:|
| 登记且取得覆盖窗口的 SEC 发行人目录 | 36 | 36 | 72 |
| 需追加的历史分页 | 0 | 0 | 0 |
| 窗口内匹配发现表单的申报（本次均为 8-K） | 22 | 11 | 33 |
| 有匹配申报、仍需 SEC 主件和附件目录的窗口 | 17 | 11 | 28 |
| 目录中没有匹配发现表单的窗口 | 19 | 25 | 44 |
| 独立签核完成的窗口 | 0 | 0 | 0 |

每份目录均核对 CIK、表单数组、抓取时间和原始字节摘要。36 份目录的 recent 列表均向前覆盖窗口起点，filings.files 中与窗口相交的分页为零。两个窗口共列出 309 条各类型申报。SEC 附件主机访问策略阻止本次批量下载，33 份主件尚缺；附件须先读取对应申报目录才能枚举，当前附件总数未知。[早窗口采集轨迹](early-live.json) · [晚窗口采集轨迹](late-live.json) · [访问策略记录](robots/)

## 独立审核顺序

1. 先看 [early](packets/early/) 和 [late](packets/late/) 内的单个证券包。每包的 reference.events 初始为空值，保留审核人独立作答。使用 inventory 的 URL、fetched_at 和 sha256 回查本地原件，再核对窗口和发行人。
2. 检查 all_indexed_filings、公司新闻档案及修订公告。对 33 份 8-K 按所列目录索取主件及相关附件；保留原文、来源、取得时间和哈希。对于目录中没有匹配表单的 44 个窗口，也须独立检查发行人披露。两种来源对同一新闻稿按同一公告处理。
3. issuer_sources_to_examine 为补充定位信息。EOG 早窗口保存了发行人分发的 29 页 PDF，第 1 页可读；BLK 晚窗口保存了含 11 月 18 日声明的 HTML，自动质量检查标记 access_challenge，需人工定位正文。Deere 新闻页本地仅取得 JavaScript 外壳。其他来源的访问结果和窗口外样本均保存在[首批记录](issuer-leads.json)和[补查记录](issuer-additional.json)。只凭链接、搜索结果或页面标题不能签事件。UPS 和 BDX 早窗口另附发行人转载申报的定位链接。
4. 将每项事件的证券、公布日期、分派组成、金额、币种、各日期角色绑定到原文引文。无法取得或读清的来源登记 gaps；完整审阅整个已声明范围后才能签无事件。签核沿用 us-coverage sign 的受权审核人、版本检查和证据校验。若采用新发行人域名，先核实归属并登记到正式发行人注册表。
5. 完成独立审阅后再打开[发现评分输出](coverage.json)比较。原始 SEC 回放读取本轮目录和项目历史缓存，两个新批次均运行至 idle，未调用模型。44 个 completed 仅指当前发现器在指定 SEC 表单范围执行完毕；发行人补查材料属于独立复核路径，均未回灌为系统发现或参考答案。

## 复跑评分

从仓库根目录执行：

```sh
root=runs/module-acceptance/forward-refill
python3 cli.py us-coverage --db runs/us-monitor/reference.sqlite score \
  --batch "$root/early.sqlite" --batch "$root/late.sqlite"
```

下一步优先从获准的 SEC 档案或发行人官方转载渠道补 28 个窗口的 33 份主件和附件目录，同步完成 72 个窗口的发行人新闻档案核对。发现召回率在独立签核前保持为空。

## 后续补证

[最新覆盖、发行人原件、申报镜像及同快照回放](followup/README.md)。上文数字为首次回放的基线；每个单窗口文件的 followup 节包含后来取得的材料。

[最新一轮：COP 金额与日期绑定、发行人档案分页和 SEC 展品定位](terms-and-pages/README.md)

[最新逐窗覆盖和执行状态](coverage-states/coverage.json) · [独立审核人来源材料](coverage-states/independent-review.json) · [复验指南](../../../implementation_handoff/operating_guide/09-window-coverage.md)
