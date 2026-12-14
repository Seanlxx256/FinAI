import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
sys.modules.setdefault("pwd", types.SimpleNamespace(getpwuid=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.references import prepare_reference_input, _prose_fields
from d2d.model import SourceDocument, SourceType
base = root / "runs/optimize-20261210T0100"
url = "https://investors.bakerhughes.com/news/press-releases/news-details/2026/Baker-Hughes-Declares-Quarterly-Dividend-9b1492e78/default.aspx"
sha = "27cb55556fdaf506ed3b520a83d22f882d3d3d9b7e65f3555bc6a26035e61ea8"
text = pinned_text(base / "iter-08-qwen38-responses/ann-bkr-2026-10-27/snapshots", url, sha)
doc = SourceDocument("probe", url, SourceType.ISSUER, "", 200, True, sha256=sha, text=text, published_at="2026-10-27")
prepared = prepare_reference_input(doc, None, [])
for reference, paragraph, _ in prepared.sources.values():
    print("PARA", repr(paragraph["text"][:1000]))
    trace = {}
    fields, errors = _prose_fields(paragraph, reference, published_at="2026-10-27", trace=trace)
    print("FIELDS", {k: v.get("value") for k, v in fields.items()})
    print("ERRORS", errors)
    print("TRACE", trace)
