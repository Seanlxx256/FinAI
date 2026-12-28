import sqlite3
con = sqlite3.connect(r"data/ground-truth.sqlite")
print([r[0] for r in con.execute("select name from sqlite_master where type='table'")])
for name, sql in con.execute("select name, sql from sqlite_master where type='table' limit 12"):
    print("TABLE", name)
    print(sql[:1000])
