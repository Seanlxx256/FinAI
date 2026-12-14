import sqlite3, json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-company-name-exact/ann-bmy-2026-09-16/research.sqlite")
con = sqlite3.connect(p)
for (name,) in con.execute("select name from sqlite_master where type='table'"):
    print("TABLE", name)
    cols = [row[1] for row in con.execute(f"PRAGMA table_info({name})")]
    print("COLS", cols)
    for row in con.execute(f"select * from {name} limit 5"):
        print(row)
