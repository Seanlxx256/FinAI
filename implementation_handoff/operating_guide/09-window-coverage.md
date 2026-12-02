# 窗口执行、来源覆盖与独立签核

2026-12-02，美国普通股现金派息。按固定证券清单离线重跑两个窗口，两个批次均运行至 idle，审计链通过，真实模型调用为零。[评分输出](../../runs/module-acceptance/forward-refill/coverage-states/coverage.json)附每窗的起止日、候选数、暂缓 URL 和不可读快照。

| 维度 | 实测 | 如何使用 |
|---|---|---|
| execution_status | finished 72 | 该窗口发现及候选文档阶段的工作已结束。模型、人工裁决、交付另有状态。 |
| source_status | known_gaps 70，unproven 2 | 已知缺口包括来源暂缓、文档不可用、目录或预算限制。没有观察到错误且无完整性凭据时保持 unproven。reviewed_inventory_matched 表示在给定审核范围内，系统实际读到签核所列的全部 URL 和同版本原件。 |
| reference_status | unsigned 72 | signed、reference_gap、requires_resign 分别表示可用签核、签有缺口、旧口径待重签。已签但系统未覆盖的窗口仍不能进入完整窗口评分。 |

[四家公司复验](../../runs/module-acceptance/forward-refill/coverage-states/acceptance.json)包括 GILD 两期与 COP 两期。GILD 的排序结果只有当前档案首页自身。BLK 晚窗口的首次缓存读取留下 access_challenge，后续缓存查找同样未得到可用首页。EOG 有独立补查的公司 PDF，而机器发现未取得档案入口。COP 早窗口取得派息候选，读取其他来源时仍有缺口；晚窗口排除了同一公告。以上均保留未签核状态。

## 独立审核人入口

先打开[来源材料清单](../../runs/module-acceptance/forward-refill/coverage-states/independent-review.json)。它列出 72 个窗口、309 条 SEC 登记记录及官方补查入口，包含已存原件的相对路径、摘要和取得时间。该文件省略模型结果、规则结果和预填事件标签。各窗口附带的补充公告是此前研究发现的线索；审核人仍需自行枚举官方档案。已用于调试的公司窗口不能作为最终未暴露测试集。

对同时覆盖 SEC 和发行人渠道的完整签核，在原有 us-coverage sign 的 answer 中增加下列对象。示例域名及日期引文仅用于说明结构：

```json
{
  "issuer_archive_review": {
    "start": "2026-11-04",
    "end": "2026-11-17",
    "pages": ["https://issuer.example/news", "https://issuer.example/news?page=2"],
    "releases": ["https://issuer.example/news/quarterly-results"],
    "boundary_evidence": {
      "url": "https://issuer.example/news?page=2",
      "quote": "October 30, 2026"
    },
    "pagination_checked": true
  }
}
```

- 指定实际发行人注册表。将逐页链接、同期公告及相关附件的 URL 和 SHA-256 加入 inventory。审核人负责确认频道选择、发布范围、实际日期、分页顺序及相关展品齐全。系统检查归属、可读性、分页链接、原文日期引文和窗口结束后的目录采集时间。
- 支持已保存的 SEC 申报目录 JSON 或 Filing Detail HTML。当前报告需有主件，或同一注册发行人主机上按 accession、文件名对应的主件镜像。审核人与系统使用不同 URL 或不同版本时，计分器分别列出缺失 URL 或不同版本；不会凭文件大小推定字节相同。
- 对空档案、动态翻页、跨站托管或其他当前无法验证范围的来源，可提交带 gaps 的真实签核。禁止为了覆盖率回填日期或空事件。旧版双渠道完整签核须补齐材料后重新签署；历史记录保留。
- 匹配范围是独立审核人枚举并签核的来源。这一指标不能证明全市场无遗漏，也不能拯救漏列公告的人工参考。真实人工签名由受权审核员提交。

复核评分可执行：

```sh
pack=runs/module-acceptance/forward-refill/coverage-states
python3 cli.py us-coverage --db runs/us-monitor/reference.sqlite score \
  --batch "$pack/early.sqlite" --batch "$pack/late.sqlite"
```

下一步优先给 GILD 找到可枚举的新闻档案入口，针对 EOG 和 BLK 验证能否从登记入口自动读到已知原文；继续补齐 4 张完整申报目录及 32 份缺少本地主件镜像的申报，同时开始独立人工审阅。
