
"""Score actual FinAI worker outputs against separate, frozen cash-dividend references."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3
from urllib.parse import unquote, urlsplit

RUN = Path(__file__).resolve().parent


def get_json(path, fallback):
    return json.loads(path.read_bytes()) if path.is_file() else fallback


def db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def url_key(url):
    if not url:
        return ("", "")
    p = urlsplit(url)
    # Compare the decoded path: Mediaroom uses literal commas while the
    # reference URL may encode them as %2C.
    return (p.netloc.lower(), unquote(p.path).rstrip("/"))


def events_and_documents(out):
    docs = [doc for c in get_json(out/"case-results.json",[]) for doc in c["documents"]]
    events = {}
    for doc in docs:
        for kind in ("rule_events","model_events"):
            for event in doc.get(kind) or []:
                fields = event.get("fields") or {}
                values = {k: item.get("value") for k,item in fields.items() if isinstance(item,dict)}
                if not values:
                    continue
                signature = tuple(values.get(k) for k in ("record_date","pay_date"))
                if any(signature):
                    signature += (str(values.get("amount")) if values.get("amount") is not None else None,)
                if not any(signature):
                    signature += (doc.get("sha256") or doc.get("url"), json.dumps(values,sort_keys=True))
                events.setdefault(signature,[]).append(dict(
                    origin=kind,url=doc["url"],sha256=doc.get("sha256"),
                    publication=doc.get("publication_date"),fields=fields,values=values))
    return docs,list(events.values())


def provider_search(out):
    models = []
    for path in (out/"case-journals").glob("*.sqlite"):
        with db(path) as con:
            for body, in con.execute("SELECT payload FROM batch_audit ORDER BY seq"):
                event=json.loads(body)
                obs=event.get("observation") or {}
                if obs.get("provider")=="openai":
                    models.append(dict(outcome=obs.get("outcome"),provider_status=obs.get("provider_response_status"),
                                       sources=obs.get("provider_source_count"),hits=obs.get("search_hits") or []))
    return models


def tokens(path):
    if not path.is_file():
        return []
    with db(path) as con:
        con.row_factory=sqlite3.Row
        return [dict(r) for r in con.execute("""
            SELECT operation,state,error_kind,input_tokens,output_tokens,input_basis,
                   output_basis,web_search_calls,requested_model,returned_model
            FROM llm_event WHERE state IN ('started','failed','succeeded') ORDER BY id""")]


def match_quality(ref, candidate, task, permit_source_only):
    dates=ref["dates"]
    values=candidate["values"]
    pay=values.get("pay_date")==dates.get("payment_date") and bool(dates.get("payment_date"))
    record=values.get("record_date")==dates.get("record_date") and bool(dates.get("record_date"))
    exact=url_key(ref["url"])==url_key(candidate["url"])
    public=candidate["publication"]==ref["benchmark_announcement"]
    if task["type"]=="pay" and not pay:
        return 0
    if not (pay and record or (pay or record) and (exact or public)
            or exact and permit_source_only and task["type"].startswith("ann")):
        return 0
    return 4*int(pay)+4*int(record)+3*int(exact)+2*int(public)


def grade_fields(ref, candidates):
    dates=ref["dates"]
    terms=ref["terms"]
    expected={k:v for k,v in {
        "amount":terms.get("amount_per_share") or terms.get("amount"),
        "record_date":dates.get("record_date"),
        "pay_date":dates.get("payment_date"),
        "ex_date":dates.get("ex_date"),
        "currency":terms.get("currency"),
    }.items() if v is not None}
    def grade(candidate):
        rows={}
        for name,ref_value in expected.items():
            item=candidate["fields"].get(name) or {}
            actual=item.get("value")
            equal=actual==ref_value
            if name=="amount" and actual is not None:
                try:
                    equal=Decimal(str(actual))==Decimal(str(ref_value))
                except InvalidOperation:
                    pass
            citation=bool(item.get("quote") and item.get("span") and item.get("source"))
            outcome=("pass" if equal and citation else "no_evidence" if equal
                     else "missing" if actual is None else "different")
            rows[name]=dict(outcome=outcome,expected=ref_value,actual=actual,
                            quote=item.get("quote"),span=item.get("span"),source=item.get("source"))
        return rows
    if not candidates:
        return None, expected
    # Use one actual emitted version for every field to avoid filling an event
    # with fields borrowed from unrelated candidate objects.
    assessed=[(grade(c),c) for c in candidates]
    best,candidate=max(assessed,key=lambda row: sum(x["outcome"]=="pass" for x in row[0].values()))
    return dict(fields=best,url=candidate["url"],origin=candidate["origin"]),expected


def score(task, refs, completion):
    id=task["id"]
    out=RUN/id
    current=get_json(out/"predictions.json",{}).get("summary") or {}
    docs,groups=events_and_documents(out)
    links=provider_search(out)
    hits=[hit for obs in links for hit in obs["hits"]]
    pairs=[]
    ambiguity=set()
    remaining_refs=list(range(len(refs)))
    remaining_groups=list(range(len(groups)))
    while remaining_refs and remaining_groups:
        ranks=[(max(match_quality(refs[r], c, task, len(refs) == 1 and len(groups) == 1) for c in groups[g]),r,g)
               for r in remaining_refs for g in remaining_groups]
        n,r,g=max(ranks)
        if not n:
            break
        tied=[a for score,a,b in ranks if b==g and score==n]
        tied_groups=[b for score,a,b in ranks if a==r and score==n]
        if len(tied)>1 or len(tied_groups)>1:
            ambiguity.update(tied)
            remaining_refs.remove(r)
            if len(tied)>1:
                remaining_groups.remove(g)
            continue
        pairs.append((r,g))
        remaining_refs.remove(r)
        remaining_groups.remove(g)
    paired=dict(pairs)
    scored=[]
    for r,ref in enumerate(refs):
        url=url_key(ref["url"])
        matched=groups[paired[r]] if r in paired else []
        actual,expected=grade_fields(ref,matched)
        exact_read=any(url_key(d["url"])==url and d.get("sha256") for d in docs)
        hit=any(url_key(h.get("normalized_url") or h.get("url"))==url for h in hits)
        identity_docs=[c for c in matched if c.get("sha256")]
        scored.append(dict(reference_id=ref["id"],reference_url=ref["url"],found_event=bool(matched),
                           ambiguous=r in ambiguity,located_source=hit or exact_read or bool(identity_docs),
                           read_source=exact_read or bool(identity_docs),reference_link_in_gpt_hits=hit,
                           expected_fields=expected,field_result=actual,matched_sources=matched))
    usage=tokens(RUN/f"{id}-usage.sqlite")
    issuer=(get_json(out/"issuers"/f'{task["ticker"]}.json',{}).get("securities") or [{}])[0]
    return dict(task=task,execution=completion or None,finished=bool(current),
                elapsed_seconds=current.get("wall_seconds"),model_config=current.get("model_configuration"),
                verdicts=current.get("case_states"),references=scored,
                nonmatched_candidate_groups=len(groups)-len(paired),gpt=usage,web_observations=links,
                access_gaps=[{k:a.get(k) for k in ("step","outcome","detail","url","http_status")}
                             for a in issuer.get("attempts",[]) if a.get("outcome") not in ("OK","CACHED")])


def totals(rows):
    refs=[r for row in rows if row["finished"] for r in row["references"]]
    fields=[f for r in refs for f in (r.get("field_result") or {}).get("fields",{}).values()]
    fsum=Counter(x["outcome"] for x in fields)
    complete_fields=sum(bool((r.get("field_result") or {}).get("fields"))
                        and all(x["outcome"]=="pass" for x in r["field_result"]["fields"].values())
                        for r in refs)
    usage=[x for row in rows for x in row["gpt"]]
    return dict(tasks=len(rows),finished=sum(r["finished"] for r in rows),
                configured_references=sum(len(r["references"]) for r in rows),
                evaluated_references=len(refs),located=sum(r["located_source"] for r in refs),
                read=sum(r["read_source"] for r in refs),found=sum(r["found_event"] for r in refs),
                exact_links_from_gpt=sum(r["reference_link_in_gpt_hits"] for r in refs),
                reference_fields=sum(len(r["expected_fields"]) for r in refs),
                paired_fields=len(fields),fields_by_result=fsum,all_known_fields_pass=complete_fields,
                ambiguous=sum(r["ambiguous"] for r in refs),
                unadjudicated_candidates=sum(row["nonmatched_candidate_groups"] for row in rows),
                api_attempts=len(usage),api_states=Counter(x["state"] for x in usage),
                api_errors=Counter(x["error_kind"] for x in usage if x["error_kind"]),
                reported_input=sum(x["input_tokens"] or 0 for x in usage if x["input_basis"]=="reported"),
                reported_output=sum(x["output_tokens"] or 0 for x in usage if x["output_basis"]=="reported"),
                no_complete_receipt=sum(x["input_basis"]!="reported" or x["output_basis"]!="reported"
                                        or x["input_tokens"] is None or x["output_tokens"] is None for x in usage),
                web_calls_reported=sum(x["web_search_calls"] or 0 for x in usage),
                elapsed_seconds=sum(row["elapsed_seconds"] or 0 for row in rows))


def main():
    tasks=get_json(RUN/"tasks.json",[])
    frozen=get_json(RUN/"reference_answers.json",{})
    done={}
    file=RUN/"progress.jsonl"
    if file.is_file():
        for line in file.read_text(encoding="utf-8").splitlines():
            try:
                row=json.loads(line)
            except json.JSONDecodeError:
                continue
            done[row["id"]]=row
    rows=[score(t,frozen["answers"][t["id"]],done[t["id"]]) for t in tasks if t["id"] in done]
    for task in tasks:
        if task["id"] not in done:
            rows.append(dict(task=task,finished=False,references=frozen["answers"][task["id"]],
                             gpt=[],nonmatched_candidate_groups=0,elapsed_seconds=None))
    groups={
        "ann":[r for r in rows if r["task"]["type"]=="ann"],
        "ann_review":[r for r in rows if r["task"]["type"]=="ann-review"],
        "pay_past":[r for r in rows if r["task"]["type"]=="pay" and not r["task"]["prospective"]],
        "pay_future":[r for r in rows if r["task"]["type"]=="pay" and r["task"]["prospective"]],
    }
    output=dict(groups={k:totals(v) for k,v in groups.items()},overall=totals(rows),
                source_sha256=frozen.get("source_sha256"),excluded=frozen.get("omitted"),
                tasks=rows)
    print(json.dumps(output,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
