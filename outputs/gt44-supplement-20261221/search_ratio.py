import json, time, urllib.parse, urllib.request
from pathlib import Path
BASE = Path(__file__).resolve().parent
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
UA = "CA GT Research research@example.com"
out = []
for t in tasks:
    if t["action_type"] != "BUYBACK_OR_TENDER":
        continue
    for term in ['"repurchased" "% of shares outstanding"', '"repurchased" "representing approximately"']:
        params = {"q": term, "ciks": t["cik"], "dateRange": "custom", "startdt": t["anchor_date"], "enddt": "2026-12-18"}
        url = "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params)
        rec = {"task_id": t["task_id"], "ticker": t["ticker"], "term": term}
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            rec["total"] = d["hits"]["total"]["value"]
            rec["hits"] = [{"id": h["_id"], "date": h["_source"].get("file_date"), "form": h["_source"].get("form")} for h in d["hits"]["hits"][:10]]
        except Exception as e:
            rec["error"] = repr(e)
        out.append(rec)
        print(t["task_id"], term, rec.get("total"), rec.get("error", ""))
        time.sleep(0.1)
(BASE / "ratio_search.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
