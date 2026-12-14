import json
import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
sys.modules.setdefault("pwd", types.SimpleNamespace(getpwuid=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.references import prepare_reference_input, _security_scoped_sentences, _prose_fields
from d2d.model import SourceDocument, SourceType
base = root / "runs/optimize-20261210T0100"
url = "https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm"
sha = "d5072a934f1441f0b55ce22a4e596046c0d27749b302287ebdf0c90878896e97"
text = pinned_text(base / "iter-08-qwen38-responses/ann-googl-2026-10-28/snapshots", url, sha)
doc = SourceDocument("probe", url, SourceType.ISSUER, "", 200, True, sha256=sha, text=text, published_at="2026-10-28")
prepared = prepare_reference_input(doc, None, [])
for reference, paragraph, _ in prepared.sources.values():
    print("PARA", reference, repr(paragraph["text"][:1400]))
    print("SENTENCES", [repr(x["text"][:500]) for x in paragraph.get("sentences", [])])
    scoped = _security_scoped_sentences(paragraph.get("sentences", [paragraph]))
    print("SCOPED", [repr(x["text"][:800]) for x in scoped])
    trace = {}
    fields, errors = _prose_fields({**paragraph, "sentences": scoped}, reference,
                                   published_at="2026-10-28", trace=trace)
    print("FIELDS", json.dumps(fields, ensure_ascii=False)[:3000])
    print("ERRORS", errors)
    print("TRACE", trace)
