import json
import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.research_tools import markup_options, ranked
from d2d.snapshots import pinned_pair
from datetime import date
base = root / "runs/optimize-20261210T0100/diag-qwen35-stagefix/ann-ma-2026-12-01"
rows = json.loads((base / "case-results.json").read_text(encoding="utf-8"))
doc = rows[0]["documents"][0]
url = doc["url"]
text = pinned_text(base / "snapshots", url, doc["sha256"])
raw, _, _ = pinned_pair(base / "snapshots", url, doc["sha256"])
opts = markup_options(raw, url, "https://investor.mastercard.com/", date(2026,12,1), date(2026,12,1), doc["sha256"])
print("URL", url)
print("OPTS", len(opts))
for opt in ranked(opts):
    print(opt["tool"], opt["rank"], opt["url"][:180])
