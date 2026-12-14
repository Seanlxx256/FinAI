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

items = [
    ("diag-qwen35-stagefix", "ann-mcd-2026-09-17",
     "https://mcdonalds.mediaroom.com/2026-09-17-McDONALDS-MARKS-50-CONSECUTIVE-YEARS-OF-DIVIDEND-INCREASES,-JOINING-THE-RANKS-OF-DIVIDEND-KINGS",
     "98be637702d5924eee388e1f149807c0fdafdc441469ede79295460784051c26", "2026-09-17"),
    ("iter-10-qwen35-paid", "ann-syk-2026-08-05",
     "https://investors.stryker.com/press-releases/news-details/2026/Stryker-declares-an-0-88-per-share-quarterly-dividend-cabaf911d/default.aspx",
     "67ebead9acf3a7655b1bcca48c37e8a6aaea47978a294f5a520e0beb26c74a32", "2026-08-05"),
]
# Use the actual SYK sha from its case file below.
import json
syk = json.loads((root / "runs/optimize-20261210T0100/iter-10-qwen35-paid/ann-syk-2026-08-05/case-results.json").read_text(encoding="utf-8"))
syk_doc = syk[0]["documents"][0]
items[1] = ("iter-10-qwen35-paid", "ann-syk-2026-08-05", syk_doc["url"], syk_doc["sha256"], "2026-08-05")
items.append(("diag-qwen35-searchfix", "ann-yum-2026-11-13",
              "https://investors.yum.com/news-events/financial-releases/news-details/2026/Yum-Brands-Inc--Declares-Quarterly-Dividend-of-0-75-Per-Share-0bee54233/default.aspx",
              "8958328c32992604688852312ead07874ece84bd17e46561d4c579d574b5b68f", "2026-11-13"))
base = root / "runs/optimize-20261210T0100"
for run, task, url, sha, published in items:
    print("=" * 30, task)
    text = pinned_text(base / run / task / "snapshots", url, sha)
    doc = SourceDocument("probe", url, SourceType.ISSUER, "", 200, True, sha256=sha,
                         text=text, published_at=published)
    prepared = prepare_reference_input(doc, None, [])
    print("CHUNKS", [(len(c.get("text") or ""), c.get("start")) for c in prepared.chunks])
    for chunk in prepared.chunks:
        print("CHUNK", repr((chunk.get("text") or "")[:500]))
    trace = []
    reviews = rule_reference_reviews(prepared, published, diagnostics=trace)
    print("REVIEWS", len(reviews))
    for review in reviews:
        print(" REVIEW", review.get("component"), review.get("grounding_rejections"))
        print(" FIELDS", {k: v.get("value") for k, v in review.get("field_evidence", {}).items()})
