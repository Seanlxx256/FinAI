import json, time, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
UA = "CA GT Research research@example.com"
tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
ciks = sorted({t["cik"] for t in tasks if t.get("cik")})
out = BASE / "submissions"
out.mkdir(exist_ok=True)
for cik in ciks:
    p = out / f"CIK{cik}.json"
    if p.exists():
        continue
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            p.write_bytes(r.read())
        print("ok", cik)
    except Exception as e:
        print("ERR", cik, repr(e))
    time.sleep(0.15)
print("done", len(ciks))
