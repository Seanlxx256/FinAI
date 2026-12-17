import sqlite3
con = sqlite3.connect(r"data/ground-truth.sqlite")
print("documents", con.execute("select count(*) from documents").fetchone()[0])
print("field_evidence", con.execute("select count(*) from field_evidence").fetchone()[0])
print("dividend evidence", con.execute("""
select count(*) from field_evidence f join events e on e.id=f.event_id
where e.family='CASH_DIVIDEND'
""").fetchone()[0])
print("dividend docs", con.execute("""
select count(distinct f.doc_id) from field_evidence f join events e on e.id=f.event_id
where e.family='CASH_DIVIDEND'
""").fetchone()[0])
print("reviews", con.execute("select count(*) from reviews").fetchone()[0])
print("benchmark releases", con.execute("select count(*) from benchmark_releases").fetchone()[0])
