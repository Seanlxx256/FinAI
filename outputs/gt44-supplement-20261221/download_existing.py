import hashlib, json, os, re, time, urllib.request, urllib.error
from pathlib import Path
from lxml import html as LH

BASE = Path(__file__).resolve().parent
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
UA = "CA GT Research research@example.com"
data = json.loads(TASKS.read_text(encoding="utf-8"))
urls = set()
for t in data["tasks"]:
    for n in t["existing_announcement_nodes"]:
        if n.get("source", {}).get("url"):
            urls.add(n["source"]["url"])
        for v in n.get("same_day_fields", {}).values():
            if v.get("source_url"):
                urls.add(v["source_url"])
    for u in t.get("seed_urls", []):
        urls.add(u)
urls = sorted(u for u in urls if "sec.gov/edgar/browse" not in u)

meta = {}
for i, url in enumerate(urls, 1):
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    ext = ".pdf" if url.lower().split("?")[0].endswith(".pdf") else ".html"
    rawp = BASE / "sources" / (key + ext)
    txtp = BASE / "extracted" / (key + ".txt")
    rec = {"url": url, "key": key, "raw": str(rawp.relative_to(BASE)), "text": str(txtp.relative_to(BASE))}
    if rawp.exists():
        rec["downloaded"] = True
        rec["bytes"] = rawp.stat().st_size
    else:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                rec["http_status"] = r.status
                rec["content_type"] = r.headers.get("content-type")
            rawp.write_bytes(body)
            rec["downloaded"] = True
            rec["bytes"] = len(body)
            time.sleep(0.15)
        except Exception as e:
            rec["downloaded"] = False
            rec["error"] = repr(e)[:500]
    if rawp.exists() and rawp.suffix == ".html":
        try:
            doc = LH.fromstring(rawp.read_bytes())
            for bad in doc.xpath("//script|//style|//noscript"):
                bad.drop_tree()
            text = "\n".join(x.strip() for x in doc.itertext() if x and x.strip())
            text = re.sub(r"[ \t]+", " ", text)
            text = re.sub(r"\n{2,}", "\n", text)
            txtp.write_text(text, encoding="utf-8")
            rec["text_chars"] = len(text)
        except Exception as e:
            rec["extract_error"] = repr(e)[:500]
    meta[key] = rec
    print(i, len(urls), rec.get("http_status"), rec.get("bytes"), rec.get("text_chars"), url[:110])
(BASE / "existing_sources.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
