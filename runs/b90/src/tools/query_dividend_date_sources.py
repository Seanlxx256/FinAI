import json
import sqlite3
con = sqlite3.connect(r"data/ground-truth.sqlite")
con.row_factory = sqlite3.Row
for ticker in ("WDC", "YUMC"):
    print("=" * 30, ticker)
    rows = con.execute("""
    select e.id, v.version, v.dates, v.terms, v.published_at, v.status
    from events e join securities s on s.id=e.security_id
    join event_versions v on v.event_id=e.id
    where s.ticker=? and e.family='CASH_DIVIDEND'
    """, (ticker,)).fetchall()
    for r in rows:
        print("EVENT", r["id"], "v", r["version"], "published", r["published_at"], "dates", r["dates"])
        ev = con.execute("""
        select f.field, f.quote, d.url, d.publisher, d.published_at as doc_published
        from field_evidence f left join documents d on d.id=f.doc_id
        where f.event_id=? and f.version=?
        """, (r["id"], r["version"])).fetchall()
        for x in ev:
            print("  EV", dict(x))
