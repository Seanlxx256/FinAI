import json
import sqlite3
from collections import Counter, defaultdict

con = sqlite3.connect(r"data/ground-truth.sqlite")
con.row_factory = sqlite3.Row

# Latest version per cash-dividend event.
rows = con.execute("""
select e.id, s.ticker, e.component,
       v.version, v.dates, v.terms, v.status, v.published_at,
       (select group_concat(coalesce(d.publisher,''), '|')
          from field_evidence f join documents d on d.id=f.doc_id
         where f.event_id=e.id and f.version=v.version) as ev_docs
from events e
join securities s on s.id=e.security_id
join event_versions v on v.event_id=e.id
where e.family='CASH_DIVIDEND'
  and v.version=(select max(version) from event_versions x where x.event_id=e.id)
order by s.ticker, e.id
""").fetchall()

print("events", len(rows))
print("date presence", {
    name: sum(bool(json.loads(r["dates"] or "{}").get(name)) for r in rows)
    for name in ("announcement_date", "ex_date", "record_date", "payment_date", "pay_date", "effective_date")
})
print("source publishers", Counter((r["ev_docs"] or "").strip("|") for r in rows))

for r in rows:
    dates = json.loads(r["dates"] or "{}")
    print(r["ticker"], r["id"], "ann", dates.get("announcement_date"),
          "ex", dates.get("ex_date"), "rec", dates.get("record_date"),
          "pay", dates.get("payment_date") or dates.get("pay_date"),
          "vpublished", r["published_at"], "docs", r["ev_docs"])
