"""Render independent acceptance artifacts after the discovery runs have sealed."""
from collections import Counter
from pathlib import Path
import hashlib,json

HERE=Path(__file__).resolve().parent
R=HERE.parents[1]/'runs/model-local'
D=R/'research50-agent-live'
S=R/'research50-supplement-agent'
F=R/'research50-symbols-basket-final'
def read(p):return json.loads(p.read_bytes())
def sealed(p): 
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=p.with_suffix('.sha256').read_text().strip():raise ValueError(p)
    return json.loads(raw)
def dur(s):return f'{s:.1f}秒' if s<60 else f'{int(s)//60}分{int(s)%60:02d}秒'
def states(x):return '、'.join(f'{v} {k}' for k,v in x.items())
def calls(u):return f"{u['provider_calls']} / {u['reported_input']:,} / {u['reported_output']:,}"
def rate(g):return f"{g['same_url']}/{g['reference_records']} · {g['same_publication_three_terms']}/{g['reference_records']} · {g['same_publication_four_terms']}/{g['reference_records']}"
def main():
    b=read(HERE/'baseline-audit.json');d=read(HERE/'diagnostic-audit.json');f=read(HERE/'six-symbol-audit.json')
    z=read(HERE/'symbols-final-audit.json');refs=read(HERE/'supplement-score.json');grades=read(HERE/'diagnostic-score.json')
    fscore=read(HERE/'six-symbol-score.json')
    assessed=sealed(S/'evaluated/assessment.json');summary=assessed['summary'];cost=assessed['usage']
    baseline_score=read(HERE/'baseline-score.json')
    replay=read(HERE/'full-replay-audit.json');replay_score=read(HERE/'full-replay-score.json')
    gr=refs['rows']
    accounting=read(HERE/'usage-total.json')['total'];pair=read(HERE/'paired-comparison.json')
    stock_input=read(R/'research50-ticker-replay/source-inventory.json')
    if not pair['same_stock_url_and_digest']:raise ValueError('reexamine the paired results')
    out=['# 同批诊断和逐股明细','',
      '按项目真实回执统计。表中 token 栏顺序为调用次数、输入、输出。参照匹配栏依次为同一原文 URL、同一发布日且金额和两项日期一致、在此基础上币种也得到明确证据支持。不能从这三个数推算全市场准确率。','',
      '| 试验 | 股票 | 找到候选的股票 / 公告数 | 候选原文与参照匹配 | 真实调用 / 输入 / 输出 | 墙钟时间 |',
      '|---|---:|---:|---|---:|---|',
      f"| 冷启动初查 | 46 | {b['tickers_with_candidates']} / {b['flow']['pinned_candidate_documents']} | {rate(baseline_score)} | {calls(b['usage'])} | {dur(b['capture_seconds'])} |",
      f"| 早期策略，冷启动全量 | 46 | {d['tickers_with_candidates']} / {d['flow']['pinned_candidate_documents']} | {rate(grades)} | {calls(d['usage'])} | {dur(d['capture_seconds'])} 采集及首批处理；含补评的 token |",
      f"| 修复后，同一份已封存初查继续搜索 | 46 | {summary['tickers_with_candidates']} / {summary['documents']} | {rate(refs)} | {calls(cost)} | {dur(summary['discovery_seconds'])} 搜索 + {dur(summary['assessment_seconds'])} 评估 |",
      f"| 只给全池代码，使用项目取得的固定原始快照从头执行 | 46 | {replay['tickers_with_candidates']} / {replay['flow']['pinned_candidate_documents']} | {rate(replay_score)} | {calls(replay['usage'])} | {dur(replay['capture_seconds'])} |",
      f"| 修复后，股池每隔八只取一只，只给代码、空缓存 | 6 | {f['tickers_with_candidates']} / {f['flow'].get('pinned_candidate_documents',0)} | {rate(fscore)} | {calls(f['usage'])} | {dur(f['capture_seconds'])} |",
      f"| 名单外，两只代码、空缓存 | 2 | {z['tickers_with_candidates']} / {z['flow']['pinned_candidate_documents']} | 无独立标签 | {calls(z['usage'])} | {dur(z['capture_seconds'])} |",'',
      f"全部为本机模型，无外部 API 费。独立实跑和后续复读分别记账。46 股补搜使用了 {summary['actions']} 个后续动作，{summary['model_selections']} 次由模型成功选路，起始 {summary['initial']} 份，新增 {summary['additional']} 份。案件状态为 {states(summary['states'])}。正式 claim 裁决为 0。",'',
      f"46 股补搜复用了项目自己取得、按已请求 URL 查找的公开快照，也访问了缺失的新 URL。全池从头复演只带入股票代码、证券登记资料、{len(stock_input['aliases'])} 个已捕获 URL 的原始字节和 {len(stock_input['robots'])} 份站点政策记录；没有导入逐股候选、行动路线或已有结论。六只股票是同一开发池的空缓存联网抽查。三个口径不可互换。","",
      '同条件选路对照中，规则和模型面对同一批冻结原件，执行相同数量的 138 个动作，分别找到相同的 7 家、8 份文档。两边各有 19 次请求没有对应快照。模型组选路 17 次；加入文档复核后实际调用 27 次，共 13,718 token，未观测到更多原文或严格匹配。该结论仅适用于这批可重放材料。','',
      '## 46 只股票逐项结果','',
      '| 代码 | 本窗候选原文及发布日期 | 当前状态 | 真实模型调用 | 输入 / 输出 token | 暂定正例 / 四项匹配 |','|---|---|---|---:|---:|---:|']
    label={'human_review_required':'待人工','needs_evidence':'待取证','awaiting_event_signoff':'待独立签核','independent_review_recorded':'已登记独立签核'}
    for c in assessed['cases']:
        t=c['ticker'];u=cost['per_stock'].get(t,{})
        docs='、'.join(f"[{i['publication_date']}]({i['url']})" for i in sorted(c['documents'],key=lambda k:k['publication_date'],reverse=True)) or '未取得合格原文'
        rg=[x for x in gr if x['ticker']==t]
        out.append(f"| {t} | {docs} | {label[c['state']]} | {u.get('provider_calls',0)} | {u.get('reported_input',0)} / {u.get('reported_output',0)} | {len(rg)} / {sum(bool(x['same_publication_four_terms']) for x in rg)} |")
    out+=['','零参照表示教师资料没有这只股票的合格正例，不能视为真负例。每个研究案件均保留唯一的可查询当前状态及历史版本。',
      '','## 项目模型总用量','',
      f"本次所有列明的开发对照、调研和补评共记录 {accounting['provider_calls']} 次本机推理，输入 {accounting['input_tokens']:,}、输出 {accounting['output_tokens']:,}，合计 {accounting['input_tokens']+accounting['output_tokens']:,} token。外部 API 估算费用为零，本机运算仍有成本。这里不包含 Codex 编写代码的用量。详见[逐试验、逐股、逐日和逐任务对账](usage-total.json)。"]
    (HERE/'results.md').write_text('\n'.join(out)+'\n')
    compact={k:assessed[k] for k in ('comparison_sha256','input_sha256','research_sha256','implementation','capture_implementation','summary','usage')}
    compact['assessment_sha256']=(S/'evaluated/assessment.sha256').read_text().strip()
    (HERE/'supplement-audit.json').write_text(json.dumps(compact,indent=2)+'\n')
if __name__=='__main__':main()
