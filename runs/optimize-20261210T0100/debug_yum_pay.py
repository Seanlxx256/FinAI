import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
base = root / "runs/optimize-20261210T0100/diag-qwen35-searchfix/ann-yum-2026-11-13/snapshots"
url = "https://investors.yum.com/news-events/financial-releases/news-details/2026/Yum-Brands-Inc--Declares-Quarterly-Dividend-of-0-75-Per-Share-0bee54233/default.aspx"
sha = "8958328c32992604688852312ead07874ece84bd17e46561d4c579d574b5b68f"
text = pinned_text(base, url, sha)
for needle in ("November 27", "payable", "December"):
    i = text.find(needle)
    print(needle, i, repr(text[max(0, i - 350):i + 600]) if i >= 0 else "")
