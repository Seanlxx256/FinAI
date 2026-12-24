import re, sys
from pathlib import Path
from lxml import html as LH

pats = [r"Total [Nn]umber of Shares Purchased", r"Issuer Purchases of Equity Securities", r"Purchase of Equity Securities", r"share repurchase"]
for fn in sys.argv[1:]:
    p = Path(fn)
    raw = p.read_bytes()
    doc = LH.fromstring(raw)
    for bad in doc.xpath("//script|//style|//noscript"):
        bad.drop_tree()
    text = "\n".join(x.strip() for x in doc.itertext() if x and x.strip())
    text = re.sub(r"\s+", " ", text)
    txtp = p.with_suffix(".txt")
    txtp.write_text(text, encoding="utf-8")
    print("\n\n#####", p.name)
    for pat in pats:
        ms = list(re.finditer(pat, text, re.I))
        if not ms:
            continue
        got = False
        for m in reversed(ms):
            s = max(0, m.start() - 250); e = min(len(text), m.end() + 2600)
            snip = text[s:e]
            if re.search(r"Average [Pp]rice|Approximate Dollar|repurchase|repurchased", snip, re.I):
                print(f"--- {pat} @ {m.start()}")
                print(snip)
                got = True
                break
        if got:
            break
