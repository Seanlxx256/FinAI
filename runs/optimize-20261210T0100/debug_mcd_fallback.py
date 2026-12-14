import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
sys.modules.setdefault("pwd", types.SimpleNamespace(getpwuid=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.references import prepare_reference_input, _prose_fields
from d2d.ai.dividend_terms import scan_rates
from d2d.model import SourceDocument, SourceType
base = root / "runs/optimize-20261210T0100"
url = "https://mcdonalds.mediaroom.com/2026-09-17-McDONALDS-MARKS-50-CONSECUTIVE-YEARS-OF-DIVIDEND-INCREASES,-JOINING-THE-RANKS-OF-DIVIDEND-KINGS"
sha = "98be637702d5924eee388e1f149807c0fdafdc441469ede79295460784051c26"
text = pinned_text(base / "diag-qwen35-stagefix/ann-mcd-2026-09-17/snapshots", url, sha)
doc = SourceDocument("probe", url, SourceType.ISSUER, "", 200, True, sha256=sha, text=text, published_at="2026-09-17")
prepared = prepare_reference_input(doc, None, [])
print("FULL LEN", len(prepared.full_text), "SAME", prepared.full_text == text)
rates, _, _ = scan_rates(prepared.full_text)
print("RATES", [m.group(0) for m in rates[:5]])
for rate in rates[:5]:
    lo = max(0, rate.start() - 420); hi = min(len(prepared.full_text), rate.end() + 1100)
    window = prepared.full_text[lo:hi]
    print("WINDOW", repr(window[:900]))
    trace = {}
    fields, errors = _prose_fields({"text": window, "start": lo, "published_at": "2026-09-17"},
                                   {"paragraph_id": "fallback1"}, published_at="2026-09-17", trace=trace)
    print("FIELDS", {k: v.get("value") for k, v in fields.items()}, "ERRORS", errors, "TRACE", trace)
