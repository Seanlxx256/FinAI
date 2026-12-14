import sqlite3, json
from pathlib import Path
p=Path(r"runs/optimize-20261210T0100/diag-qwen-search-info/ann-bmy-2026-09-16/case-journals/BMY.sqlite")
con=sqlite3.connect(p)
for row in con.execute("select payload from batch_audit order by seq"):
    e=json.loads(row[0])
    if e.get("action")=="observed":
        o=e.get("observation",{})
        print(json.dumps({k:o.get(k) for k in ("outcome","provider_response_status","provider_source_count","provider_sources_retained","search_hits","unregistered_leads")},ensure_ascii=False,indent=2)[:5000])
