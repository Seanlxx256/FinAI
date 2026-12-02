# 美国现金派息留出样本

首批 8 份 SEC 文件，含 4 份正例、4 份无新派息负例。正例初步标出 7 笔可支付事件。样本按文档计数，负例表示该文件没有新宣告。全部候选已入本地复核队列，待人工签核。

正式三组对照使用 [评估队列](evaluation/README.md)。CSWC 的对齐问题已修复，原 [CSWC 与 JBSS 首轮预检](first_pair/README.md) 留作回归记录。

[公开答案回放](known_answers/README.md) 提供一批有来源答案、可离线复跑的诊断用例。

挑选时核对了已存的 841 条旧快照记录、AAPL/MAIN 先导队列和 SEC shadow 记录。入选文件的 URL、正文 SHA-256 和 SEC 公司编号未与这些记录重合。这批文件用于留出评估。若用其中某份修规则或提示词，应把该公告及其镜像移出留出组。

## 样本

| 公司 | 草案标签 | 复核重点 | SEC 原件 |
|---|---|---|---|
| CBC | 正例，1 笔 | 当期每股 0.12。比较段还提及前一季常规和特别派息 | [EX-99.1](https://www.sec.gov/Archives/edgar/data/2065601/000206560126000005/dividendstockrepurchpressr.htm) |
| PVH | 正例，1 笔 | 短篇正文。每股 0.0375，登记日与支付日分开 | [EX-99.1](https://www.sec.gov/Archives/edgar/data/78239/000121390026085690/ea030037001ex99-1.htm) |
| CSWC | 正例，4 笔 | 三笔 0.1934 常规和一笔 0.06 补充。九月的两笔同日支付，季合计是汇总 | [EX-99.1](https://www.sec.gov/Archives/edgar/data/17313/000001731326000044/cswc-pressreleasex93026div.htm) |
| WEYS | 正例，1 笔 | 每股 2.00 特别派息。本附件只给出这笔的条款，另提及常规季度派息 | [EX-99.1](https://www.sec.gov/Archives/edgar/data/106532/000110465926121978/weys-ex99d1.htm) |
| DOCU | 负例 | 从未派息和未来派息政策。通读整个 10-K 后确认 | [10-K](https://www.sec.gov/Archives/edgar/data/1261333/000126133326000021/docu-20260131.htm) |
| NTNX | 负例 | A 类普通股派息政策。通读整个 10-K 后确认 | [10-K](https://www.sec.gov/Archives/edgar/data/1618732/000119312526394793/ntnx-20260731.htm) |
| TSN | 负例 | 2026 年财报重列附件复述 2025 年派息调整，包含不同股类的金额和具体日期 | [EX-99.1](https://www.sec.gov/Archives/edgar/data/100493/000010049326000032/tsn20268-kexhibit991060926.htm) |
| JBSS | 负例 | 已宣告且已支付的历史派息表。样本范围为这一份 XBRL 表格报告 | [R39](https://www.sec.gov/Archives/edgar/data/880117/000119312526356919/R39.htm) |

## 证据与签核

- [review-draft.json](review-draft.json) 含候选 ID、原件和索引的哈希、申报日期、正文证据及字符偏移。表格证据同时给出行、表头和列位置。负例的引文是阅读定位点，须检查指定文件全文。
- [discovery.json](discovery.json) 可用 `queue-discovery` 重建待审队列。
- [signoff.template.json](signoff.template.json) 含预填的事件和拟议决定。审核人确认后另存为 `signoff.json`，填写审核人、来源 ID、授权依据、保留期限、每笔的内部证券 ID、币种及带时区的发布时间。原文中的裸 `$` 已保留，币种字段留空待核。SEC 索引的接受时间单独记录，按复核口径确认事件发布时间。仅给 CSWC 填了原文明示的除息日。
- 正例确认整份文件的在范围事件齐全后，把 `evaluation_complete` 改为 `true`。负例确认后使用 `no_new_dividend`，写明对应的历史或政策依据。CBC 的派息股类、PVH 的上市股类映射及 WEYS 的派息基准也需审核人确认。

## 打开本地复核队列

SEC 正文和申报索引的原始字节、元数据及 SQLite 队列保存在 Git 忽略的 `runs/model-local/us-holdout-20261201/`。如果换工作区，按证据草案里的 SEC 链接和 SHA-256 恢复快照，原始字节必须与已记录哈希相符。

```zsh
# Run from the repository root
REVIEW_DIR="$PWD/runs/model-local/us-holdout-20261201"
PILOT_ID=5e835ae8a8676e74838e2661d86622a9035304afd63f122a904eb86fd27331d9
python3 cli.py us-dividends --db "$REVIEW_DIR/review.sqlite" review-pilot "$PILOT_ID"
python3 cli.py us-dividends --db "$REVIEW_DIR/review.sqlite" review-document CANDIDATE_ID \
  --cache "$REVIEW_DIR/snapshots" --offset 0 --limit 24000
```

长公告按 `--offset` 翻页。每个候选的总字符数在草案的 `normalized_chars`。签核使用相同的数据库和快照目录。
