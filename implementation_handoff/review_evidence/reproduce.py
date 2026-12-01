"""Offline independent review probes. No provider calls or production writes."""
from pathlib import Path
import copy
import gzip
import json
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_ai_shadow import make_doc, make_claim, good_payload, field
from test_content import make_pdf, DECL_LINES
from d2d.ai.chunks import select_chunks
from d2d.ai.schema import validate
from d2d.ai.shadow import run_shadow
from d2d.ai.client import FixtureClient
from d2d.model import Security
from d2d.content.parse import parse_document

results = {}
doc = make_doc()
chunks = select_chunks(doc.text, doc.doc_id)
cmap = {c["chunk_id"]: c for c in chunks}
payload = good_payload(doc, chunks)
ch = chunks[0]

# A real quote with no CAD statement is accepted as evidence of CAD.
p = copy.deepcopy(payload)
p["events"][0]["currency_raw"] = field(ch["text"], "Apple Inc.", "CAD", ch["chunk_id"])
claim = make_claim()
claim.fields["currency"] = "CAD"
checked = validate(p, cmap, expected_doc_id=doc.doc_id)
rec = run_shadow(claim, Security(ticker="AAPL", resolved=True), [doc], [],
                 production_status="BLOCKED", client=FixtureClient([p]), enabled=True)
results["unsupported_currency"] = {
    "schema_ok": checked["ok"], "production_status": rec["production_status"],
    "shadow_status": rec["shadow_status"], "evidence": rec["ai_evidence"],
}

# A payment date quote can be relabelled as a record date.
p = copy.deepcopy(payload)
p["events"][0]["date_roles"]["record_date"] = copy.deepcopy(p["events"][0]["date_roles"]["pay_date"])
results["wrong_date_role"] = validate(p, cmap)
claim = make_claim()
claim.fields.update(record_date=claim.fields["pay_date"], ex_date=claim.fields["pay_date"])
p["events"][0]["currency_raw"] = field(ch["text"], "Apple Inc.", "USD", ch["chunk_id"])
role_record = run_shadow(claim, Security(ticker="AAPL", resolved=True), [doc], [],
                         production_status="BLOCKED", client=FixtureClient([p]), enabled=True)
results["wrong_date_role"]["shadow_status"] = role_record["shadow_status"]

# validate() promises not to throw for model output, but valid JSON types do.
for label, mutate in (
    ("unhashable_enum", lambda p: p["events"][0].update(event_component={})),
    ("unhashable_chunk", lambda p: p["events"][0]["amount_raw"].update(chunk_id=[])),
):
    p = copy.deepcopy(payload)
    mutate(p)
    try:
        results[label] = {"result": validate(p, cmap)}
    except Exception as exc:
        results[label] = {"raised": type(exc).__name__, "message": str(exc)}

# No actual HTTP request: exercise stdlib redirect construction with a dummy key.
request = urllib.request.Request("https://api.openai.com/review", data=b"{}",
                                 headers={"Authorization": "Bearer DUMMY_REVIEW_ONLY"})
redirect = urllib.request.HTTPRedirectHandler().redirect_request(
    request, None, 302, "Found", {}, "https://outside-allowlist.invalid/target")
results["cross_host_redirect"] = {
    "target": redirect.full_url,
    "dummy_authorization_forwarded": redirect.get_header("Authorization") is not None,
    "network_requests": 0,
}

raw = make_pdf(DECL_LINES)
plain = parse_document(raw, content_type="application/pdf", http_status=200)
compressed = parse_document(gzip.compress(raw), content_type="application/pdf",
                            content_encoding="gzip", http_status=200)
results["gzip_pdf"] = {
    "plain_chars": plain["text_chars"], "plain_quality": plain["quality_status"],
    "compressed_chars": compressed["text_chars"], "compressed_quality": compressed["quality_status"],
    "compressed_notes": compressed["notes"],
}

dest = Path(__file__).with_name("probes.json")
dest.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str))
print(json.dumps({k: ({x:y for x,y in v.items() if x not in ("evidence", "events")} if isinstance(v, dict) else v)
                  for k,v in results.items()}, ensure_ascii=False, indent=2, default=str))
