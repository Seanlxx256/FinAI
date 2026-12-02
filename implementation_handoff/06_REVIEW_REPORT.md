# 实际实现评估报告

以下是对原实施提交 `2bf0ff3` 的独立评估。后续修复与复验记录见 [07_REPAIR_VERIFICATION.md](07_REPAIR_VERIFICATION.md)。

评估日期：2026 年 12 月 1 日，Asia/Shanghai。结论：P0 有条件通过，P1 有条件通过，P2 不通过工程验收。可以保留既有纯规则路径；新增 AI 限离线开发，不应参与自动放行。在修复模型请求重定向问题前，不建议接入真实凭据。

确实交付了代码、实验与复核材料，没有把真实模型效果伪装成已验证成果。但“P0 至 P2 工程完成”声明过强：AI 语义门槛和异常隔离存在可复现缺陷，当前无可选依赖环境也未全部通过测试。

## 评估范围与证据

- 评估提交 `2bf0ff3`，对比基线 `d848a021f726a7104a6f2adffde33166f02e2210`。开始评估时工作区干净。
- 核查 content、ai、hybrid、memory、修改后的路由和抓取器、经验库、CLI，以及提交的 R0/R1/H1 结果。
- 当前 44 个实现文件的代码哈希与实验 manifest 一致：`dbb384d583011cbcf4f73e6512d5541bb8abc0cace4c88c4fb869cc4aeca5b83`。
- [隔离检查结果](review_evidence/checks/results.json)、[测试日志](review_evidence/checks/unit_tests.log)、[负例脚本](review_evidence/reproduce.py)、[负例结果](review_evidence/probes.json)。
- [audit.py](review_evidence/audit.py) 执行全量隔离回放与快照字节核查，见 [audit.json](review_evidence/audit.json) 和 [独立回放比较](review_evidence/replay_comparison.md)。模型客户端强制使用 UnavailableClient，未读取 provider 凭据或调用真实模型。
- 独立回放三组各 91 案例，与提交产物的业务状态差异均为零；841 份快照实际字节的 SHA256 全部匹配 sidecar，案例数据哈希也匹配。
- 本评估仅增加报告、复现脚本与结果，未修改业务实现、原测试或原实验产物。

## 阶段结论

| 阶段 | 工程状态 | 集成与效果 | 结论 |
|---|---|---|---|
| P0 | 有基线、失败分类、协议及人工队列 | 人工签核为零，日志存在版本与数值不一致 | 工程基线有条件通过，正确性证据不足 |
| P1 | 有可选解析、PDF 候选、质量诊断和带期限的失败记忆 | 压缩 PDF 失败；无 pypdf 时一项测试失败；OCR 和渲染无执行适配器 | 有条件通过，完整能力待修复 |
| P2 | 有 schema、shadow、客户端、缓存、预算及 ledger | 错误语义候选能通过；异常可中断批次；真实调用为零 | 不通过工程验收，业务效果证据不足 |

P3 至 P6 属后续范围，不因尚未实施扣除首轮交付。当前没有加拿大或欧洲已支持的证据。

## 已确认问题与修复要求

### F01 P1 引文存在被错误当成字段语义成立

位置：`d2d/ai/schema.py:103`、`:170`，`d2d/ai/shadow.py:123`。

币种、证券与每股单位仅检查引文位置，没有验证 value 是否被引文支持；日期只检查出现，没有验证角色。ground() 丢弃 security_reference、per_share_unit、gross_or_net 和 ambiguities，约束未进入统一验证器。同一个 verify() 仍依赖上游提取器语义正确，不能替代这些检查。

离线构造负例以 `quote="Apple Inc."`、`value="CAD"` 生成币种候选，schema 返回 ok，shadow 从 BLOCKED 变 VERIFIED。另一负例将支付日标为登记日，并使 claim 与该错误结果一致，schema 和 shadow 同样通过。这是模拟错误输出的控制逻辑反例，不代表已经观察到真实模型或生产市场误判。生产状态未变。

修复验收：逐字段检查币种、单位和日期角色，事件绑定保留证券、组成、gross/net 与歧义；不能证明支持时拒绝或保持未解决。以上两例不得再得到 shadow VERIFIED。

### F02 P1 合法 JSON 中的错误类型会中断 AI 路径

位置：`d2d/ai/schema.py:65`、`:157`，`d2d/ai/shadow.py:242`。

`event_component={}` 在集合查询抛 TypeError，`chunk_id=[]` 在字典查询抛 TypeError。validate() 声称 never raises，但未先检查类型，调用处也未隔离异常。真实模型返回这种 JSON 时可能中断 hybrid-eval 批次，当前实验案例也可能尚未落盘。

修复验收：模型可控字段先验证类型；返回 invalid_output。AI 边界隔离客户端与解析异常，释放预留预算、记录原因、继续后续案例。补充错误嵌套类型、非字符串 content 和异常 usage 测试。

### F03 P1 HTTP 重定向绕过模型域名白名单

位置：`d2d/ai/client.py:113`、`:155`。

仅构造客户端时检查 endpoint，请求使用默认 urllib opener。离线调用标准库 redirect handler 证明，302 到另一未允许域名时，新请求保留 Authorization。若 endpoint 返回此类重定向，凭据可能发往未允许目标。没有真实网络请求、真实密钥或已经泄露的证据。

修复验收：禁用重定向，或逐跳检查协议、目标域、端口和目标地址；跨来源不转发认证头。mock 测试覆盖 301/302/303/307/308、HTTPS 降级及跨域，拒绝目标不得收到请求或凭据。

### F04 P2 格式分派先于传输解压导致 gzip PDF 无法解析

位置：`d2d/content/parse.py:28`、`:40`。

二进制分支把原始响应传给 PDF 提取器，没有经过 inflate。同一合法 PDF 不压缩可提取 186 字符，gzip 后配正确 MIME 与 Content-Encoding 得到零字符、binary_unhandled。

修复验收：先执行有大小限制的传输解压，再识别格式；保留原字节与解压血缘。压缩与未压缩 PDF 产生等价文本和页码；损坏数据明确失败。

### F05 P2 可选依赖在测试中成为必需依赖

位置：`tests/test_content.py:197`，尤其 `:206`。

当前 python3 环境无 pypdf，解析器合法使用 builtin，但测试无条件要求 adapter=pypdf。完整 268 项中 267 通过、1 失败，隔离复查相同。这不否定实施者当时安装 pypdf 的结果，但无第三方必需依赖的可复现条件未满足。

修复验收：无 pypdf 时运行 builtin 测试，pypdf 专项明确 skip；有 pypdf 时比较两适配器。记录两种环境结果及安装方式。

### F06 P2 离线评测声明与模型调用开关不一致

位置：`cli.py:1008`，`d2d/hybrid/experiment.py:81`，`cli.py:918`。

hybrid-eval 默认包含 H1，H1 直接读取 EnvHttpClient.from_env。一旦环境已配置 CA_EVIDENCE_MODEL_ENDPOINT、KEY、ID，该“offline”命令会访问 provider，manifest 却仍写 network=false，feature_flags 和 capability_status 仍写无凭据。当前提交没有真实调用；问题影响未来有凭据环境的开销控制和记录准确性。

修复验收：新增显式真实模型开关，默认离线；manifest 按实际客户端填写联网属性、模型、提示、schema、采样配置及能力状态，不能硬编码运行事实。

### F07 P2 计时和成本不足以代表端到端开销

位置：`d2d/hybrid/experiment.py:76`、`:85`，`d2d/ai/ledger.py:70`。

比较表 elapsed_ms 在 shadow 前取自规则路由，模型调用、schema、缓存与二次 verify 不计入。ledger 的网络、OCR、浏览器方法未连接主实验；Budget.note_request 和 max_retries 未连接实际执行，socket timeout 也不是整个响应读取的总时限。目前不能据此声称共享总预算和总成本均完成。

修复验收：分列规则、AI、解析和端到端时间，涵盖失败；连接实际计量，未支持维度标 unavailable。用可控时钟和慢响应验证累计预算与总时限。P3 的全抓取调度可后续实现，但 P2 不能声称已有未接入的能力。

### F08 P2 实施日志与提交产物数值不一致

位置：`04_IMPLEMENTATION_LOG.md` 和 `runs/hybrid/r0-20261201/{R0,R1}/summary.json`。

日志 CPU median 为 260→618 ms，P95 为 811→2329 ms；提交 summary 为 203→588 ms、582→1710 ms，未给两个测量各自 run_id。日志写 no commit，可作为提交前记录保留，但需追加最终提交。`runs/consistency.json` 相对基线仅更新时间戳，与所有原 runs JSON 无差异的字面声明不符；不是指标篡改。

修复验收：每组数值绑定 run_id，补最终记录并明确历史诊断文件变化；保留旧测量时注明版本。

## 验收条款核查

| 条款 | 结果 | 依据 |
|---|---|---|
| A01 | 基本满足，声明需修正 | data、playbooks、核心冻结结果无基线差异；consistency 仅时间戳改变 |
| A02 | 已检查部分通过 | 既有 180 项测试通过；提交 R0 与旧 candidate 状态无差异 |
| A03 | 不通过 | F01，错误语义 AI 候选可通过统一 verify |
| A04 | 部分满足 | 有引文位置，缺少币种和日期角色支持验证 |
| A05 | 部分满足 | 有分类和无凭据 skip，但异常 JSON 可中断流程 |
| A06 | 回归检查通过 | sentinel PASS，旧访问控制路径保留；未做真实网络覆盖测试 |
| A07 | 当前 shadow 隔离通过 | 反例的生产状态保持 BLOCKED；多市场规则未实现 |
| A08 | 不通过完整验收 | 无模型工具权限，凭据来自环境；重定向风险见 F03 |

## 效果与成本结论

提交 R0、R1、H1 各 91 案例，均为 VERIFIED 23、INDICATIVE 2、BLOCKED 66。23 个真实案例放行率 52.17%，无增益。人工标签为零，无法计算可信的错误放行率、过度拒绝或每正确事件成本。

H1 的 72/91 案例触发后备，但真实模型调用为零，均缺凭据跳过。不能证明 AI 提高质量、减少抓取或节省 token。较高触发比例值得调优，但不是错误率。

提交 R1 回放 CPU median 为 588 ms，R0 为 203 ms，约 2.90 倍；P95 为 1710 对比 582 ms，约 2.94 倍。H1 表中耗时不包含完整 AI 路径，不能当真实模型延迟。

R1 和 H1 的 parsed_manifest 各约 86.8 MB，包含大量表格与页面数据。store_parse 没有被运行链路调用，重复解析未使用内容缓存。建议按内容哈希复用解析，manifest 仅保存路径、哈希和摘要。

OCR 和动态渲染当前仅检测包能否导入，没有实际执行适配器；安装依赖不等于能力接入。当前报告 unavailable 是恰当的，后续需实现和烟测。

## 下一轮工作

1. 修复 F01 语义与事件约束；不以提高放行率替代正确性。
2. 修复 F02 异常隔离、F03 重定向和 F06 显式联网开关，再接入凭据。
3. 修复 F04 压缩 PDF 与 F05 无依赖测试，补代表性真实 PDF 烟测。
4. 完成 F07 测量和预算，增加解析缓存；按 F08 修正记录。
5. 做小批真实模型 shadow，补人工标签与独立发行人留出，再比较正确性和总成本；此前不启用自动放行。

可以继续原有美国纯规则模式，这不等于已证明原系统市场准确率。新增 AI 处于开发验证阶段，多市场支持尚未交付。
