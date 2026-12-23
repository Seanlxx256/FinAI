# 其他CA失败案例修复

按用户指示停止154条分类复测；该尝试在52条完成时中止，保留INTERRUPTED.json，不公布为完整批次。此后仅运行6个修复案例、NBBK追加单例和AXP发现诊断单例。

## 已修复且分别单项通过

| 案例 | 修复 | 单项结果 |
|---|---|---|
| ONB | 并购签署日期绑定当前原文的entered into Agreement and Plan of Merger，不借用其他协议日期 | A |
| NBBK | 收购方/标的方/接收证券别名展开；非法股票标签不能充当币种，仅用接收证券发行人的明确美股上市证据推导USD并标DERIVED | A（追加修复后） |
| ABBV | from旧金额to新金额提取新股息，排除普通EPS | A |
| APH | 现金股息日期绑定自身金额段，不借用同文拆股登记日 | A |
| GOOGL | 普通股与优先股金额、登记日、支付日分别绑定 | A |
| FF | 支持$金额per share special dividend的倒装句式 | A |

这不是同一新全量批次的6/6成绩：初次6例为5A/1C，NBBK追加修复后另行单例A；所有尝试均保留。

## 发现链路修复及未解决界限

AXP列表页?l=100、?o=10原被当成公告，耗费12次正文读取。现在识别为导航并优先读取发行人明确提供的较大列表页（仍受原2页上限约束），不猜测公告URL。单例导航请求修复已验证，但所查列表中所有文章均不在任务日期窗口内，事件仍为C，不虚报修复通过。

新增每任务source-diagnostics输出，保存初始来源回执与失败原因，避免再次只看到NONE而无法诊断。

## 验证

- 13项新增边界检查通过；28项既有回归通过。单元测试临时目录设在工作区，避免Windows沙箱卷原子重命名问题。
- 用户停止前完成的固定原文回放：229条176→185通过、零回退；其中3项来自前一轮回购修复、6项为本轮改善。该回放发生在NBBK接收证券补充约束和导航修复之前，且不是在线全量成绩。
- 模型、原单例预算、冻结GT与公告日时间边界保持；不向运行时提供GT字段或答案URL。不合并部分批次更新Webapp总成绩。

## 仍未修复通过的33条

其中10条继承GT待裁决，16条没有取得目标类的时点合格原文（含路由未进入目标类），7条需要源文/GT/字段合同核查。不能将这些项当作已修复。

- SITC（041_SITC_2024-07-30）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- TDG（057_TDG_2025-08-20）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- SWI（066_SWI_2024-03-15）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- LARK（082_LARK_2024-10-30）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- LARK（083_LARK_2025-10-29）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- AROW（085_AROW_2024-10-03）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- KLXE（114_KLXE_2026-08-10）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- ABBV（131_ABBV_2026-09-10）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- AXP（136_AXP_2026-09-28）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- BAC（137_BAC_2026-10-21）：GT_PENDING；ex_date
- DOV（142_DOV_2026-11-06）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- INTC（146_INTC_2024-08-01）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- MAR（151_MAR_2026-11-05）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- MCD（152_MCD_2026-09-17）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- MSFT（156_MSFT_2026-12-02）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- CSGP（178_CSGP_2025-02-28）：SOURCE_GT_OR_FIELD_CONTRACT_REVIEW
- BGSF（180_BGSF_2025-09-16）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- ABIO（182_ABIO_2024-08-26）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- SIGA（183_SIGA_2024-03-13）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- ORI（184_ORI_2025-12-17）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- GNTY（185_GNTY_2025-09-18）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- COST（186_COST_2026-11-11）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- LQR（188_LQR_2024-02-12）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- ETD（187_ETD_2024-08-02）：DISCOVERY_OR_ROUTING_NO_TARGET_DOCUMENT
- FLEX（192_FLEX_2026-12-11）：GT_PENDING；child_ccy,child_issuance,ex_date,parent_identity
- HON（194_HON_2026-06-05）：GT_PENDING；child_ccy,child_issuance,ex_date,parent_identity
- FDX（193_FDX_2026-05-13）：GT_PENDING；child_ccy,child_issuance,ex_date,parent_identity
- GE（196_GE_2022-11-30）：GT_PENDING；child_ccy,child_issuance,ex_date,parent_identity
- HON（195_HON_2025-10-01）：GT_PENDING；child_ccy,child_issuance,ex_date,parent_identity
- MPTI（198_MPTI_2025-02-27）：GT_PENDING；currency,ex_date,issuer_identity,subscription_price,subscription_ratio
- LEE（199_LEE_2026-09-11）：GT_PENDING；currency,ex_date,issuer_identity,subscription_price,subscription_ratio
- GE（197_GE_2024-02-29）：GT_PENDING；child_ccy,child_issuance,ex_date,parent_identity
- TCBX（200_TCBX_2026-02-02）：GT_PENDING；acquirer_identity,cash_ccy,cash_term,event_dates,option_election,receiving_currency,receiving_security,stock_term,target_identity

原始记录位于 D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\ca-remaining-fixes-20261223：failed6、nbbk-final-one、axp-discovery-one、axp-navigation-one、live154（已中止）。result.json含逐条对应路径。
