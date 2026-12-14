import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
sys.modules.setdefault("pwd", types.SimpleNamespace(getpwuid=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("reviewer unavailable"))))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.references import prepare_reference_input, rule_reference_reviews
from d2d.model import SourceDocument, SourceType

items = [
    ("iter-08-qwen38-responses", "ann-bkr-2026-10-27",
     "https://investors.bakerhughes.com/news/press-releases/news-details/2026/Baker-Hughes-Declares-Quarterly-Dividend-9b1492e78/default.aspx",
     "27cb55556fdaf506ed3b520a83d22f882d3d3d9b7e65f3555bc6a26035e61ea8", "2026-10-27"),
    ("iter-08-qwen38-responses", "ann-googl-2026-10-28",
     "https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm",
     "d5072a934f1441f0b55ce22a4e596046c0d27749b302287ebdf0c90878896e97", "2026-10-28"),
    ("iter-01-expanded", "ann-low-2026-08-28",
     "https://corporate.lowes.com/newsroom/press-releases/lowes-companies-inc-declares-cash-dividend-08-28-26",
     "45f02a4cb8585d9d4375ba475ff6108aaa13528bbeeeaced5db201e3151f6640", "2026-08-28"),
]
base = root / "runs/optimize-20261210T0100"
for run, task, url, sha, published in items:
    print("=" * 30, task)
    text = pinned_text(base / run / task / "snapshots", url, sha)
    doc = SourceDocument("probe", url, SourceType.ISSUER, "", 200, True, sha256=sha,
                         text=text, published_at=published)
    prepared = prepare_reference_input(doc, None, [])
    print("CHUNKS", len(prepared.chunks), "SOURCES", len(prepared.sources))
    trace = []
    reviews = rule_reference_reviews(prepared, published, diagnostics=trace)
    print("REVIEWS", len(reviews))
    for r in reviews:
        print(" REVIEW", {k: r.get(k) for k in ("component", "grounding_rejections")})
        print(" FIELDS", {k: v.get("value") for k, v in r.get("field_evidence", {}).items()})
    print("TRACE", len(trace))
    for t in trace[:3]:
        print(" ", {k: t.get(k) for k in ("declaration", "rate", "field_errors", "date_fields", "grounded_fields")})
