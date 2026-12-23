import json
import sqlite3
con = sqlite3.connect(r"data/ground-truth.sqlite")
con.row_factory = sqlite3.Row
# latest versions for cash dividend events
rows = con.execute("""
select e.id, s.ticker, e.family, e.component, v.version, v.dates, v.terms, v.status, v.published_at
from events e
join securities s on s.id=e.security_id
join event_versions v on v.event_id=e.id
where e.family='CASH_DIVIDEND'
""").fetchall()
print("rows", len(rows))
for field in ("effective_date", "net_date", "ex_date", "record_date", "pay_date"):
    missing = []
    for r in rows:
        dates = json.loads(r["dates"] or "{}")
        terms = json.loads(r["terms"] or "{}")
        if not dates.get(field):
            missing.append((r["ticker"], r["id"], r["version"], dates, terms))
    print(field, "missing", len(missing))
    for item in missing[:8]:
        print(" ", item[0], "dates=", item[3], "terms=", item[4])
