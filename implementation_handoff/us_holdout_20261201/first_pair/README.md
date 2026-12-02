# CSWC 与 JBSS 首轮复核

两份文件已入一个独立评估队列。它们也保留在八份文件的原队列中。签核草案只包含这两份文件。

## 原文核对

| 文件 | 待签核结论 | 复核资料 |
|---|---|---|
| CSWC 8-K 附件 | 三笔每股 0.1934 的常规派息，一笔每股 0.06 的补充派息。九月两笔同日登记、同日支付，分别保留 | [SEC 原件](https://www.sec.gov/Archives/edgar/data/17313/000001731326000044/cswc-pressreleasex93026div.htm) |
| JBSS XBRL R39 | 全文四行均为已宣告且已支付的历史记录，拟签为 `no_new_dividend`。结论的范围是 R39 文件 | [SEC 原件](https://www.sec.gov/Archives/edgar/data/880117/000119312526356919/R39.htm) |

CSWC 的 8-K 封面确认 CSWC 是纳斯达克上市普通股。签核草案按发行人通过 GlobeNewswire 发布的时间预填 `2026-05-27T16:01:00-04:00`，公开来源精度为分钟。原 SEC 附件的证据偏移给出当天日期。模板保留裸 `$` 的原文引文，币种及内部证券 ID 由审核人确认。[SEC 8-K 封面](https://www.sec.gov/Archives/edgar/data/17313/000001731326000044/cswc-20260527.htm) · [发行人新闻稿发布时间](https://www.globenewswire.com/news-release/2026/05/27/3302358/0/en/capital-southwest-announces-quarterly-regular-dividend-for-the-quarter-ending-september-30-2026-and-quarterly-supplemental-dividend-payable-on-september-30-2026.html)

## 离线预检

修复前共核验 45 处证据偏移，规则对两份文件均输出 0 笔。CSWC 四行可以出现在新版 AI 的输入中，源 HTML 的表头及数据单元格使用 `colspan="3"`，当时的解析器将它们标为 `row_not_pinned_to_original_text`。手工提交四个正确行 ID 也未能生成有效字段。JBSS 的预检未产出规则事件。预检没有消耗模型 token。[预检报告](preflight.json)

通用表格网格修复后，CSWC 四笔均可通过规则及引用绑定。CSWC 用作本次修复的回归样本。额外用 HRZN 的 SEC 附件核对了跨列金额表头、分开的币种符号和数值、六笔支付和两个合计行。[HRZN SEC 原件](https://www.sec.gov/Archives/edgar/data/1487428/000143774926025691/ex_998155.htm)

## 签核与运行

从 [签核草案](signoff.template.json) 复制出 `signoff.json`。审核人填写署名、提交 ID、来源 ID、授权依据和保留期限，确认 CSWC 的内部证券 ID、币种及全部四笔后，将其 `evaluation_complete` 设为 `true`。审核人确认 JBSS 全文结论后保留 `no_new_dividend`。

```zsh
# Run from the repository root
PAIR_DIR="$PWD/implementation_handoff/us_holdout_20261201/first_pair"
LOCAL_DIR="$PWD/runs/model-local/us-holdout-20261201"
PAIR_RUN=f830407651a56f2f43ea48a1cbd4ddcf9ba04a411868da0c6c1418b928fe4aa8

python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" review-pilot "$PAIR_RUN"

python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" \
  sign-discovery "$PAIR_DIR/signoff.json" --cache "$LOCAL_DIR/snapshots"

CA_EVIDENCE_MODEL_ENDPOINT=https://api.openai.com/v1/chat/completions \
CA_EVIDENCE_MODEL_ID=gpt-4.1-mini CA_EVIDENCE_MODEL_PROFILE=chat CA_EVIDENCE_MODEL_TRANSPORT=macos_curl \
python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" \
  evaluate-pilot "$PAIR_RUN" --cache "$LOCAL_DIR/snapshots" \
  --live-model --compare-legacy --max-documents 2
```

真实评估命令使用当前终端导出的 `CA_EVIDENCE_MODEL_API_KEY`，两份文件总计最多四次模型请求。运行结果自动保存到 `runs/model-local/`，可从最新的 `evaluate-pilot-*.json` 读取。
