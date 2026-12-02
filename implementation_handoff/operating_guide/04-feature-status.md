# 美国普通股现金派息 · 功能清单与运行入口

2026-12-02。当前交付范围是单机 SQLite、单工作者、美国普通股现金派息。同一台机器上的审核权限以操作系统账户为边界。功能入口、实际运行结果、上线验收分别记录。

| 模块 | 当前运行入口与输出 | 验收或外部依赖 |
|---|---|---|
| 证券池与主动发现 | `us-monitor` 从证券清单生成已结束的纽约日历日任务，回看前一天，可用登记 CIK 查 SEC；按显式提供的 IR 注册表检查 HTTPS 同主机公告 | SEC 渠道和各发行人 IR 的实际覆盖需逐窗口签核。当前 SEC 搜索限 8-K/6-K 及修订与所选附件，可补查与窗口相交的历史目录分片，每次至多四页 |
| 供应商输入 | 原有 Stock Analysis 单案取数、授权事件批次导入；监控可消费本地标准化 JSON 收件箱。持久化去重、有限补证、按证券唤醒待证记录 | 接入特定商业供应商需其授权、交付文件或 API 映射。网站缺稳定记录 ID 时须先解决身份 |
| 公告、候选与规则 | 原件和元数据按采集尝试保留，文档 SHA-256 绑定引文。发现的候选进官方人工签核队列，固定文档进规则和可选模型批次 | 表格、同公告多次派息、修订、跨模板准确率需分层评测 |
| Agent 复核与预算 | 规则缺口触发复核，已批准的路由规则也可追加复核。监控中的文档与申报共用真实调用预留账本；预算用尽、调用结果未知分别记录 | 本次尚无真实付费长跑。确有高风险、缺少有效 AI 证据时可冻结放行 |
| 申报身份与发布 | 来源、原始记录 ID、观察上下文确定身份。来源修订号检查乱序及同号异文。SQLite 保留唯一当前版本和历史；旧导出可单独登记为历史观察 | 已有稳定 ID 的输入可跨金额与 URL 更正；对无稳定 ID 的旧输入，仍需人工映射 |
| 人工裁决 | 查询冻结、领取、交接、要求补证或拆分；导出重核包、核对来源快照哈希、审核身份、申报摘要、工单及预期版本，再事务结案 | 审核人须实际审阅。拆分工单保留原案冻结，需提供各子事件的独立身份；系统不能凭同金额自动拆单 |
| 正式事件与对账 | 官方发现签核后入事件版本库；已授权供应商与官方批次可按时点对账。官方更正按旧文档定位受影响当前申报，按稳定供应商 ID 对账的有据差异或歧义可冻结 | 缺少文档关联的更正单列；仅官方有记录时登记调查线索。多人、复杂同公告影响范围需回放 |
| 变更交付与呈现 | 当前版本、历史和按消费者拉取/确认的变更记录；本地只读实时网页；英文演示继续使用固定实验快照 | 消费方按申报键及版本幂等消费；实际下游系统、商业推送渠道需接入 |
| 守护与恢复 | `--interval` 持续运行，断点补窗，维护单工作者锁、任务、尝试时间、来源原因、退避与人工重试；暂停或机器重启后重新启动同目录续跑 | 尚未部署成开机服务。需真实时间跨天、断网、重启、资源与留存演练 |
| 经验与规则管理 | 原有发行人路径经验、过期重探及优化候选；新增按域名、文本与有效期追加复核的规则，可提案、验证正反样本、授权启用及撤回 | 适用范围限上述路由策略。影响经济条款提取或放行标准的规则变更仍走代码版本与独立评测 |
| 发现评估 | `us-coverage` 绑定登记 cohort 摘要，独立审核员签来源目录、正负例或覆盖缺口；审计批次按事件对应的公告是否找到计分 | 36 家 × 2 窗口，目前 0 个独立签核窗口。公告发现、事件条款提取、最终裁决分别评测 |
| 市场与事件扩展 | 美国普通股现金派息为首期。美国拆股、并购、配股及其他国家仍属后续工作包 | 每一事件族需专属身份、字段及独立证据；每一市场需来源、日历及许可 |

## 运营员用法

以下命令以仓库根目录为工作目录。保存 `--root` 指向的整个目录用于持续运行。一次运行的来源范围、证券清单、预算及授权应可复查。

```bash
python3 cli.py us-monitor --root runs/us-monitor --universe implementation_handoff/us_forward_discovery/universe.txt \
  --cohort implementation_handoff/us_forward_discovery/cohort.json --start 2026-11-04 \
  --through 2026-11-17 --max-jobs 4
python3 cli.py monitor-queue --root runs/us-monitor status
python3 cli.py monitor-queue --root runs/us-monitor retry --ticker ACN --day 2026-11-04 --reason "source restored"
```

持续追踪时省略 `--through` 并指定 `--interval 300`。提供 `--issuer-registry data/issuers.json` 会启用该配置中的 IR 主页。可选 `--vendor-inbox DIR` 读取新 JSON；输入与 `data/cases/cases.json` 的单条结构相同，须有 `claim_provenance.source_record`，例如 `{"source":"vendor-a","id":"123","revision":1}`。运营申报启用严格观察时点。文件仅在完整写好后移入收件箱。有权使用的事件增量继续通过 `us-dividends` 导入。传入 `--reconcile VENDOR_ID OFFICIAL_ID` 可在每轮对已注册的两条来源对账。

实时模型须显式指定 `--live-model`、模型设置及 `--total-model-calls N --total-model-tokens N`，应从第一次初始化监控目录起确定模型。同一目录维持预算与调用记录，预留后未确认的请求不会自动重复计费。默认不开模型。独立固定材料批次支持 `us-batch ... init --live-model` 和 `run --live-model`，模型必须匹配。真正对供应商发送请求的监控账以 `model-ledger.sqlite` 为准。

## 当前决策与人工操作

监控检查到冻结后会重新读取固定材料，为带稳定来源 ID 的申报在 `reviews/申报键/版本/` 准备待签核包。已有更正记录的旧文档会退出重核。人工复现监控案件时，同样传入 `--monitor-root`。

监控默认使用其根目录下的 `decisions.sqlite`；单案 CLI 默认使用 `runs/single/escalations.sqlite`。对同一运营范围显式传相同数据库。历史导入保留原始结论作为历史观察，避免复活旧放行。

```bash
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite current
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite dashboard --port 8765
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite history --claim-key KEY
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite changes --consumer settlement
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite ack --consumer settlement --claim-key KEY --revision 2
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite impact --sha256 OLD_DOCUMENT_HASH
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite source-change --sha256 OLD_DOCUMENT_HASH --change-id CORRECTION_ID
python3 cli.py decision-ops --db runs/us-monitor/decisions.sqlite sync-official --events-db runs/us-monitor/events.sqlite
```

数据库同目录的 `reviewers.json` 是已授权本机用户名的 JSON 数组，需由本机信任账户管理、禁止组和其他账户写入。项目不默认授予任何人资格。审核员通过 `review-escalations --db DB` 读取规则和 AI 的差异、原件与字段；`decision-ops --db DB ticket submission.json` 支持 `claim`、`request_evidence`、`request_split`、`handoff`，提交需包含 `claim_key,revision,ticket,reviewer,action,reason`，交接另填 `to`。

```bash
python3 cli.py run --claim-file claim.json --decisions-db DB --mode replay --prepare-review > review.json
python3 cli.py run --claim-file claim.json --decisions-db DB --mode replay --signed-review review.json
```

第一条命令输出拟发布字段、原文依据与签核摘要。审核员回读后填写 `reviewer` 和 `reason`；如需纠正申报，使用同一稳定身份和递增修订号重新核验。未能补齐证据的工单应保留。若上游更正已使某一证据失效，继续引用旧哈希的重核会被拒绝。

## 评测与策略

`us-coverage --db DB sign --answer ANSWER --cache CACHE` 的输入为 `reviewer,ticker,window,expected_version,scope,gaps,inventory,events`。目录项含 `url,sha256`，每项事件含 `document,event,evidence`。事件字段引用复用官方签核的 span 与 quote 契约。参考答案可独立保存；评分时再读取系统输出。评分输出 `events_with_source_found` 度量有多少参考事件所在的公告被找到并读入。

```bash
python3 cli.py us-coverage --db runs/us-monitor/reference.sqlite score \
  --batch runs/model-local/us-forward-discovery/audited/early.sqlite \
  --batch runs/model-local/us-forward-discovery/audited/late.sqlite
```

`review-policy --db DIR/review-policy.sqlite propose|activate|retire submission.json` 管理额外复核规则。提案包含 `id,expected_version,market,event_type,host,phrase,expires,rationale,example_sha256`；启用提交包含 `id,expected_version,reviewer,reason,validation`。验证项包含 `document,url,sha256,content_type,expect_review`。使用独立原件的正反例，撤回或过期后停止新增匹配。策略库应与运营裁决库位于同一目录。

本轮只做接线与功能冒烟。真实长跑、实盘预算、独立裁决误放率、性能和运营 SLA 留到分模块验收阶段。
