import json, re
from pathlib import Path
from lxml import html as LH
BASE = Path(__file__).resolve().parent
dir = BASE / "forward_sources"
items = json.loads((BASE / "buyback_10q_items.json").read_text(encoding="utf-8"))
for it in items:
    p = Path(it["raw"])
    if not p.exists():
        continue
    key = p.stem.replace(".htm", "")
    txtp = p.with_name(p.stem + ".txt")
    if not txtp.exists():
        doc = LH.fromstring(p.read_bytes())
        for bad in doc.xpath("//script|//style|//noscript"):
            bad.drop_tree()
        text = "\n".join(x.strip() for x in doc.itertext() if x and x.strip())
        text = re.sub(r"[ \t]+", " ", text)
        txtp.write_text(text, encoding="utf-8")
    text = re.sub(r"\s+", " ", txtp.read_text(encoding="utf-8"))
    print("\n\n#####", it["task_id"], it["date"], it["form"], it["url"])
    patterns = [r"Issuer Purchases of Equity Securities", r"Total Number of Shares Purchased", r"share repurchase program"]
    for pat in patterns:
        ms = list(re.finditer(pat, text, re.I))
        if not ms:
            continue
        # prefer occurrence with table nearby
        for m in ms[-2:]:
            s = max(0, m.start() - 300); e = min(len(text), m.end() + 2800)
            snip = text[s:e]
            if "Average Price" in snip or "Total Number" in snip or "repurchased" in snip.lower():
                print(f"--- {pat} @ {m.start()}")
                print(snip)
                break
        break
