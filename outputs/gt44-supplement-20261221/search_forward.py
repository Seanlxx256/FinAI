import json, time, urllib.parse, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
UA = "CA GT Research research@example.com"
tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
CUTOFF = "2026-12-18"
TERMS = {
    "BUYBACK_OR_TENDER": [
        '"average price paid per share"',
        '"share repurchase program" repurchased',
        '"accelerated share repurchase" settlement',
        '"repurchased" "shares of common stock" "approximately"',
    ],
    "DEMERGER_OR_SPIN_OFF": [
        '"distribution ratio"',
        '"record date" "distribution date"',
        '"spin-off" "shares of common stock"',
        '"when-issued"',
    ],
    "RETURN_OF_CAPITAL": [
        '"return of capital" "per share"',
        '"tax treatment" "return of capital"',
        '"Form 8937" "return of capital"',
        '"return of capital" "common stock"',
    ],
    "MERGER_AND_ACQUISITION": [
        '"exchange ratio" "merger agreement"',
        '"cash consideration" "per share"',
        '"merger" "consideration"',
    ],
    "RIGHTS_ISSUE": [
        '"subscription price"',
        '"rights offering" "subscription"',
    ],
}
out = []
for ti, t in enumerate(tasks, 1):
    if not t.get("cik"):
        continue
    start = t["anchor_date"]
    for term in TERMS[t["action_type"]]:
        params = {
            "q": term,
            "ciks": t["cik"],
            "dateRange": "custom",
            "startdt": start,
            "enddt": CUTOFF,
        }
        url = "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params)
        rec = {"task_id": t["task_id"], "ticker": t["ticker"], "anchor": start, "term": term}
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                d = json.load(r)
            rec["total"] = d["hits"]["total"]["value"]
            rec["hits"] = [
                {
                    "id": h["_id"],
                    "date": h["_source"].get("file_date"),
                    "form": h["_source"].get("form"),
                    "type": h["_source"].get("file_type"),
                    "name": h["_source"].get("display_names"),
                    "items": h["_source"].get("items"),
                }
                for h in d["hits"]["hits"][:25]
            ]
        except Exception as e:
            rec["error"] = repr(e)
        out.append(rec)
        print(ti, t["task_id"], term, rec.get("total"), rec.get("error", ""))
        time.sleep(0.12)
(BASE / "forward_search.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
