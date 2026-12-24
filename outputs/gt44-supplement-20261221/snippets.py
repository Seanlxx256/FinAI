import json, re, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
meta = json.loads((BASE / "existing_sources.json").read_text(encoding="utf-8"))
by_url = {v["url"]: v for v in meta.values()}

def normalize(text):
    return re.sub(r"\s+", " ", text)

def snippets(url_part, pattern, width=500, maxn=8):
    for url, rec in by_url.items():
        if url_part not in url:
            continue
        txtp = BASE / rec["text"]
        if not txtp.exists():
            continue
        text = normalize(txtp.read_text(encoding="utf-8"))
        ms = list(re.finditer(pattern, text, re.I))
        print(f"=== {url} | {pattern} | {len(ms)}")
        seen = set()
        for m in ms:
            s = max(0, m.start() - width); e = min(len(text), m.end() + width)
            snip = text[s:e]
            key = snip[:100]
            if key in seen:
                continue
            seen.add(key)
            print(snip)
            print()
            if len(seen) >= maxn:
                break
        return
    print("URL NOT FOUND", url_part)

queries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for q in queries:
    snippets(q["url"], q["pattern"], q.get("width", 500), q.get("maxn", 6))
