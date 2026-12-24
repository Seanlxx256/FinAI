import json, re, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
queries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for q in queries:
    for p in (BASE / "forward_sources").glob("*" + q["file"] + "*.txt"):
        text = re.sub(r"\s+", " ", p.read_text(encoding="utf-8"))
        print("\n===", p.name, q["pattern"])
        ms = list(re.finditer(q["pattern"], text, re.I))
        last = None
        seen = 0
        for m in ms:
            s = max(0, m.start() - q.get("width", 500)); e = min(len(text), m.end() + q.get("width", 500))
            snip = text[s:e]
            if last and snip[:80] == last[:80]:
                continue
            last = snip
            print(snip)
            print()
            seen += 1
            if seen >= q.get("maxn", 5):
                break
