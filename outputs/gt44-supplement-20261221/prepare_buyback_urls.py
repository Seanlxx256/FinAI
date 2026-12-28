import json, re
from pathlib import Path
BASE = Path(__file__).resolve().parent
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
by_task = {t["task_id"]: t for t in tasks}
search = json.loads((BASE / "forward_search.json").read_text(encoding="utf-8"))
out = BASE / "forward_sources"
out.mkdir(exist_ok=True)
items = []
seen = set()
for rec in search:
    t = by_task.get(rec["task_id"])
    if not t or t["action_type"] != "BUYBACK_OR_TENDER":
        continue
    if rec["term"] != '"average price paid per share"':
        continue
    hits = [h for h in rec.get("hits", []) if h["form"] in ("10-Q", "10-K")]
    chosen = hits[:2] + hits[-4:]
    for h in chosen:
        if h["id"] in seen:
            continue
        seen.add(h["id"])
        adsh, fn = h["id"].split(":", 1)
        cik = str(int(t["cik"]))
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{fn}"
        key = adsh.replace("-", "") + "_" + re.sub(r"[^A-Za-z0-9._-]", "_", fn)
        items.append({"task_id": t["task_id"], "ticker": t["ticker"], "url": url, "date": h["date"], "form": h["form"], "id": h["id"], "key": key, "raw": str(out / (key + ".htm")), "text": str(out / (key + ".txt"))})
(BASE / "buyback_10q_items.json").write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
# curl config
cfg = BASE / "buyback_10q_curl.conf"
lines = ['user-agent = "CA GT Research research@example.com"', "retry = 3", "retry-delay = 2", "max-time = 120", "silent", "show-error"]
for it in items:
    lines.append(f'url = "{it["url"]}"')
    lines.append(f'output = "{it["raw"]}"')
cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(len(items), cfg)
