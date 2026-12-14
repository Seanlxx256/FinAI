import json
import sys
import types
from pathlib import Path

sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.dividend_terms import scan_rates

items = [
    ("diag-qwen35-stagefix", "ann-mcd-2026-09-17"),
    ("iter-10-qwen35-paid", "ann-syk-2026-08-05"),
    ("iter-10-qwen35-paid", "ann-yum-2026-11-13"),
]
base = root / "runs/optimize-20261210T0100"
for run, task in items:
    print("=" * 30, task)
    p = base / run / task / "case-results.json"
    rows = json.loads(p.read_text(encoding="utf-8"))
    for doc in rows[0].get("documents") or []:
        print("URL", doc["url"])
        print("ISSUES", doc.get("issues"))
        print("RULE", json.dumps(doc.get("rule_events"), ensure_ascii=False)[:1200])
        print("MODEL", json.dumps(doc.get("model_events"), ensure_ascii=False)[:1200])
        text = pinned_text(base / run / task / "snapshots", doc["url"], doc["sha256"])
        print("LEN", len(text))
        for needle in ("per share", "record", "payable"):
            idx = text.lower().find(needle)
            if idx >= 0:
                print("TEXT", repr(text[max(0, idx - 350):idx + 550]))
                break
        rates, count, errors = scan_rates(text)
        print("SCAN", len(rates), count, errors)
        for m in rates[:5]:
            print(" RATE", m.group(0))
