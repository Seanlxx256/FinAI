import sys
import types
from pathlib import Path
sys.modules.setdefault("fcntl", types.SimpleNamespace(flock=lambda *a, **k: None, LOCK_EX=2, LOCK_SH=1))
root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.research_resolution import pinned_text
from d2d.ai.dividend_terms import scan_rates
from d2d.extract import AMOUNT_RX, INCREASE_RX, STOCK_QUALIFIED_RX, PREPOSED_DIVIDEND_AMOUNT_RX
cache = Path(r"runs/optimize-20261210T0100/diag-deepseek-jnj-url/ann-jnj-2026-10-13/snapshots")
url = "https://www.investor.jnj.com/investor-news/news-details/2026/Johnson--Johnson-Announces-Quarterly-Dividend-for-Fourth-Quarter-2026/default.aspx"
sha = "d949e4bd3d49d56b711dc044320df3619d4bc085c2c2e81419d7fa230356f0ce"
text = pinned_text(cache, url, sha)
i = text.find("1.34")
print("IDX", i)
print(repr(text[max(0, i-250):i+300]))
rates, count, errors = scan_rates(text[max(0, i-250):i+300])
print("RATES", len(rates), "COUNT", count, "ERRORS", errors)
for m in rates:
    print(m.group(0), m.groupdict())
for name, pattern in (("AMOUNT", AMOUNT_RX), ("INCREASE", INCREASE_RX), ("STOCK", STOCK_QUALIFIED_RX), ("PREPOSED", PREPOSED_DIVIDEND_AMOUNT_RX)):
    print(name, [m.group(0) for m in pattern.finditer(text[max(0, i-250):i+300])])
