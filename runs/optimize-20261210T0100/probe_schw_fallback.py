import json
import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
sys.modules.setdefault("pwd", types.SimpleNamespace(getpwuid=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.references import prepare_reference_input, rule_reference_reviews
from d2d.model import SourceDocument, SourceType
base = root / "runs/optimize-20261210T0100/iter-10-qwen35-paid/ann-schw-2026-10-22"
rows = json.loads((base / "case-results.json").read_text(encoding="utf-8"))
doc = rows[0]["documents"][0]
text = pinned_text(base / "snapshots", doc["url"], doc["sha256"])
print("URL", doc["url"])
print("LEN", len(text))
for needle in ("$0.32", "record", "payable", "November"):
    i = text.find(needle)
    print(needle, i, repr(text[max(0, i-300):i+600]) if i >= 0 else "")
source = SourceDocument("probe", doc["url"], SourceType.ISSUER, "", 200, True,
                        sha256=doc["sha256"], text=text, published_at="2026-10-22")
prepared = prepare_reference_input(source, None, [])
trace = []
reviews = rule_reference_reviews(prepared, "2026-10-22", diagnostics=trace)
print("REVIEWS", len(reviews))
for review in reviews:
    print(review.get("component"), review.get("grounding_rejections"),
          {k: v.get("value") for k, v in review.get("field_evidence", {}).items()})
