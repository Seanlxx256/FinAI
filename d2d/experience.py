"""Mine repeated, source-grounded work from calibration traces for rule engineering."""
from collections import defaultdict
import json
from pathlib import Path
import re

from .batch_audit import digest
from .textutil import date_window
from .us_review import _read_snapshot


def _pattern(field,quote):
    text = quote.casefold()
    if field in ("ex_date","record_date","pay_date"):
        for _,start,end in sorted(date_window(text),key=lambda x:x[1],reverse=True):
            text = text[:start]+"{date}"+text[end:]
    elif field=="amount":
        text = re.sub(r"(?<!\w)(?:\d*\.\d+|\d+)(?!\w)","{amount}",text)
    else:
        return None
    compact = " ".join(text.split())
    return compact if "{" in compact and len(re.findall(r"[a-z]{2,}",compact))>=3 else None


def proposals(trace,caches,*,minimum=2):
    if minimum<2:
        raise ValueError("a repeated pattern requires at least two distinct source versions")
    groups=defaultdict(dict)
    calibration = excluded = source_gaps = ungrounded = confirmed = 0
    for doc in trace.get("documents",[]):
        if doc.get("split")!="calibration":
            excluded+=1
            continue
        calibration+=1
        model = doc.get("model") or {}
        if model.get("status")!="scored":
            continue
        source=doc["input"]
        for cache in caches:
            try:
                canonical=_read_snapshot(source,cache)["text"]
                break
            except (OSError,ValueError):
                continue
        else:
            source_gaps+=1
            continue
        for event in model.get("candidates",[]):
            for name,ev in event.get("field_evidence",{}).items():
                span = ev.get("span")
                if (not isinstance(span,list) or len(span)!=2 or any(type(v) is not int for v in span)
                        or not 0<=span[0]<span[1]<=len(canonical) or canonical[span[0]:span[1]]!=ev.get("quote")
                        or event.get("fields",{}).get(name)!=ev.get("value")):
                    ungrounded+=1
                    continue
                confirmed+=1
                pattern=_pattern(name,ev["quote"])
                if not pattern:
                    continue
                duplicate=any(r.get("source")==event.get("source") and
                              (r.get("field_evidence",{}).get(name) or {}).get("span")==span and
                              r.get("fields",{}).get(name)==ev["value"] for r in doc.get("rule_candidates",[]))
                key=(source["sha256"],span[0],span[1])
                groups[name,pattern][key]={"ticker":doc["ticker"],"url":source["url"],"sha256":source["sha256"],
                                            "span":span,"value":ev["value"],"also_in_rule_output":duplicate}
    output=[]
    for (field,pattern),items in groups.items():
        observations=list(items.values())
        distinct={r["sha256"] for r in observations}
        if len(distinct)<minimum:
            continue
        repeated=sum(r["also_in_rule_output"] for r in observations)
        output.append({"id":digest([field,pattern]),"state":"proposed","field":field,"text_pattern":pattern,
                       "source_versions":len(distinct),"issuers":sorted({r["ticker"] for r in observations}),
                       "duplicate_field_reads":repeated,"model_only_field_reads":len(observations)-repeated,
                       "examples":observations})
    return {"policy":"us-dividend-calibration-patterns-1","trace_sha256":digest(trace),
            "calibration_documents":calibration,"other_splits_excluded":excluded,"source_gaps":source_gaps,
            "grounded_field_reads":confirmed,"rejected_field_reads":ungrounded,
            "proposals":sorted(output,key=lambda r:(-r["source_versions"],r["id"])),
            "activated_rules":0,"measured_token_savings":None}


def command(args):
    result = proposals(json.loads(args.trace.read_bytes()), args.cache, minimum=args.minimum)
    if getattr(args, "out", None):
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, indent=2))


_AMOUNT_TOKEN = r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)"
_CUR_TOKEN = r"(?P<cur>US\$|USD\s?|C\$|CAD\s?|\$)?\s*"
_DATE_TOKEN = r"(?P<d>[A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})"


def _phrase(part):
    # The mined template keeps the literal currency symbol ("$0.25 per share"
    # -> "${amount} per share"), but the token regex already captures currency.
    # Strip a bare symbol so the compiled regex does not require it twice.
    part = re.sub(r"^[\$\u20ac\u00a3]+\s*|\s*[\$\u20ac\u00a3]+\s*$", "", part.strip())
    words = [re.escape(w) for w in part.split()]
    return r"\s+".join(words)


def compile_pattern(field, text_pattern):
    """Compile a mined template into an extractor regex, or None if not a field we emit."""
    if field == "amount":
        token, prefix = "{amount}", _CUR_TOKEN + _AMOUNT_TOKEN
    elif field in ("ex_date", "record_date", "pay_date", "declaration_date", "announcement"):
        token, prefix = "{date}", _DATE_TOKEN
    else:
        return None
    parts = text_pattern.split(token)
    body = ""
    for i, p in enumerate(parts):
        body += _phrase(p)
        if i < len(parts) - 1:
            body += r"\s+" + prefix
            if parts[i + 1].strip():
                body += r"\s+"
    if not body or token not in text_pattern:
        return None
    return re.compile(body, re.I)


def activate(path, proposals):
    """Persist mined patterns as active extractor rules, returning the count written.

    The activation is reversible: rules live in a plain JSON file next to the
    mined trace, so an operator can inspect or clear them. ``minimum`` has
    already enforced that a pattern repeats across distinct sources.
    """
    from pathlib import Path
    path = Path(path)
    active = []
    for proposal in proposals:
        rx = compile_pattern(proposal["field"], proposal["text_pattern"])
        if rx is None:
            continue
        active.append({"field": proposal["field"], "text_pattern": proposal["text_pattern"],
                       "pattern": rx.pattern, "source_versions": proposal["source_versions"],
                       "issuers": proposal["issuers"], "id": proposal["id"]})
    path.write_text(json.dumps({"policy": "us-dividend-learned-patterns-1", "patterns": active},
                               ensure_ascii=False, indent=2))
    return len(active)


def load_activated(path):
    """Return compiled regexes for every active learned pattern, grouped by field."""
    from pathlib import Path
    path = Path(path)
    if not path.is_file():
        return {}
    data = json.loads(path.read_text())
    out = {}
    for item in data.get("patterns", []):
        out.setdefault(item["field"], []).append(re.compile(item["pattern"], re.I))
    return out
