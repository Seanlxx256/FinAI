import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
base = root / "runs/optimize-20261210T0100"
url = "https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm"
sha = "d5072a934f1441f0b55ce22a4e596046c0d27749b302287ebdf0c90878896e97"
t = pinned_text(base / "iter-08-qwen38-responses/ann-googl-2026-10-28/snapshots", url, sha)
for a, b in ((4969, 4996), (4982, 5009), (4943, 4977), (4977, 5004)):
    print(a, b, repr(t[a:b]))
for needle in ("dividend of $0.22 per share", "declared a quarterly cash dividend"):
    i = t.find(needle)
    print("FIND", needle, i, i + len(needle))
