"""Mine repeated, source-grounded work from calibration traces for rule engineering."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from .batch_audit import digest
from .snapshots import atomic_write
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


_RELEASE_POLICY = "us-dividend-learned-patterns-2"


def _reviewed_ids(approval):
    """Read the reviewer decision without executing anything from the artifact."""
    ids = approval.get("proposal_ids")
    if (not isinstance(ids, list) or not ids
            or not all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in ids)
            or len(set(ids)) != len(ids)
            or approval.get("decision") != "approved"
            or not isinstance(approval.get("reviewer"), str) or not approval["reviewer"].strip()
            or not isinstance(approval.get("reason"), str) or not approval["reason"].strip()
            or not isinstance(approval.get("holdout_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", approval["holdout_sha256"])):
        raise ValueError("requires a reviewed proposal list and a pinned holdout report")
    return set(ids)


def activate(path, proposals, *, approval, holdout):
    """Publish only explicitly approved proposals bound to a frozen holdout report."""
    ids = _reviewed_ids(approval)
    if sha256(Path(holdout).read_bytes()).hexdigest() != approval["holdout_sha256"]:
        raise ValueError("holdout report digest mismatch")
    active = []
    for proposal in proposals:
        if proposal.get("id") not in ids:
            continue
        field, template = proposal["field"], proposal["text_pattern"]
        if (proposal["id"] != digest([field, template]) or proposal.get("state") != "proposed"
                or proposal.get("source_versions", 0) < 2 or compile_pattern(field, template) is None):
            raise ValueError("approved item is not a valid mined proposal")
        active.append({key: proposal[key] for key in
                       ("id", "field", "text_pattern", "source_versions", "issuers")})
    if len(active) != len(ids) or {r["id"] for r in active} != ids:
        raise ValueError("approval references missing or duplicate proposals")
    payload = {"policy": _RELEASE_POLICY, "approval": approval, "patterns": active}
    atomic_write(Path(path), (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return len(active)


def release_command(args):
    proposals = json.loads(args.proposals.read_bytes())["proposals"]
    approval = json.loads(args.approval.read_bytes())
    count = activate(args.out, proposals, approval=approval, holdout=args.holdout)
    print(json.dumps({"activated_rules": count, "out": str(args.out)}))


def load_activated(path):
    """Load a reviewed release and compile literal templates at runtime."""
    path = Path(path)
    if not path.is_file():
        return {}
    data = json.loads(path.read_bytes())
    if data.get("policy") != _RELEASE_POLICY:
        return {}
    ids = _reviewed_ids(data["approval"])
    patterns = data["patterns"]
    if len(patterns) != len(ids) or {r["id"] for r in patterns} != ids:
        raise ValueError("learned rule release does not match approved IDs")
    out = defaultdict(list)
    for item in patterns:
        field, template = item["field"], item["text_pattern"]
        regex = compile_pattern(field, template)
        if item["id"] != digest([field, template]) or regex is None:
            raise ValueError("learned rule does not match its approved template")
        out[field].append(regex)
    return dict(out)
