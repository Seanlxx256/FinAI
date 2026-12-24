import json, re, time, urllib.request
from pathlib import Path
from lxml import html as LH

BASE = Path(__file__).resolve().parent
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
by_task = {t["task_id"]: t for t in tasks}
search = json.loads((BASE / "forward_search.json").read_text(encoding="utf-8"))
UA = "CA GT Research research@example.com"
out = BASE / "forward_sources"
out.mkdir(exist_ok=True)
manifest = {}
for rec in search:
    if rec["task_id"] not in by_task:
        continue
    t = by_task[rec["task_id"]]
    if t["action_type"] != "BUYBACK_OR_TENDER":
        continue
    if rec["term"] != '"average price paid per share"':
        continue
    hits = [h for h in rec.get("hits", []) if h["form"] in ("10-Q", "10-K")]
    # download up to 6 docs: first two and last four
    chosen = hits[:2] + hits[-4:]
    uq = []
    for h in chosen:
        if h["id"] not in [x["id"] for x in uq]:
            uq.append(h)
    for h in uq:
        adsh, fn = h["id"].split(":", 1)
        cik = str(int(t["cik"]))
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{fn}"
        key = adsh.replace("-", "") + "_" + re.sub(r"[^A-Za-z0-9._-]", "_", fn)
        raw = out / (key + ".htm")
        if not raw.exists():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=90) as r:
                    raw.write_bytes(r.read())
                time.sleep(0.15)
            except Exception as e:
                print("ERR", t["task_id"], url, repr(e))
                continue
        txtp = out / (key + ".txt")
        if not txtp.exists():
            try:
                doc = LH.fromstring(raw.read_bytes())
                for bad in doc.xpath("//script|//style|//noscript"):
                    bad.drop_tree()
                text = "\n".join(x.strip() for x in doc.itertext() if x and x.strip())
                text = re.sub(r"[ \t]+", " ", text)
                txtp.write_text(text, encoding="utf-8")
            except Exception as e:
                print("EXTRACT ERR", key, repr(e))
        manifest[key] = {"task_id": t["task_id"], "ticker": t["ticker"], "url": url, "date": h["date"], "form": h["form"], "id": h["id"], "text": str(txtp.relative_to(BASE))}
        print(t["task_id"], h["date"], h["form"], key)
(BASE / "buyback_10q_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("docs", len(manifest))
