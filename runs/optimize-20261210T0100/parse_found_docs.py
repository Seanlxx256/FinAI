import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.dividend_terms import scan_rates

items = [
    ("iter-08-qwen38-responses", "ann-bkr-2026-10-27",
     "https://investors.bakerhughes.com/news/press-releases/news-details/2026/Baker-Hughes-Declares-Quarterly-Dividend-9b1492e78/default.aspx",
     "27cb55556fdaf506ed3b520a83d22f882d3d3d9b7e65f3555bc6a26035e61ea8", ("0.23", "0.230")),
    ("iter-08-qwen38-responses", "ann-googl-2026-10-28",
     "https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm",
     "d5072a934f1441f0b55ce22a4e596046c0d27749b302287ebdf0c90878896e97", ("0.22", "0.220")),
    ("iter-01-expanded", "ann-low-2026-08-28",
     "https://corporate.lowes.com/newsroom/press-releases/lowes-companies-inc-declares-cash-dividend-08-28-26",
     "45f02a4cb8585d9d4375ba475ff6108aaa13528bbeeeaced5db201e3151f6640", ("1.25", "1.250")),
]
base = root / "runs/optimize-20261210T0100"
for run, task, url, sha, needles in items:
    print("=" * 30, task)
    cache = base / run / task / "snapshots"
    try:
        text = pinned_text(cache, url, sha)
    except Exception as exc:
        print("TEXT ERROR", type(exc).__name__, exc)
        continue
    for needle in needles:
        idx = text.find(needle)
        if idx >= 0:
            print("TEXT", repr(text[max(0, idx - 260):idx + 420]))
            break
    rates, count, errors = scan_rates(text)
    print("SCAN", len(rates), count, errors)
    for m in rates[:10]:
        print(" RATE", m.group(0), m.groupdict())
