import json, re, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
meta = json.loads((BASE / "existing_sources.json").read_text(encoding="utf-8"))
by_url = {v["url"]: v for v in meta.values()}

def find(url_part, patterns, ctx=500):
    for url, rec in by_url.items():
        if url_part not in url:
            continue
        txtp = BASE / rec["text"]
        if not txtp.exists():
            print("NO TEXT", url)
            continue
        text = txtp.read_text(encoding="utf-8")
        print("====", url)
        for pat in patterns:
            ms = list(re.finditer(pat, text, re.I | re.S))
            print(f"--- {pat}: {len(ms)} matches")
            for m in ms[:10]:
                s = max(0, m.start() - ctx); e = min(len(text), m.end() + ctx)
                print(text[s:e].replace("\n", " "))
                print("...")
            if not ms:
                print()
        return
    print("URL NOT FOUND", url_part)

if __name__ == "__main__":
    queries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for q in queries:
        find(q["url"], q["patterns"], q.get("ctx", 500))
