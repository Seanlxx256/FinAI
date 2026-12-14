import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

root = Path(r"E:\work\_UBS\combined-ca")
run = root / "runs/optimize-20261210T0100/iter-10-qwen35-paid"
tasks = json.loads((run / "tasks.json").read_text(encoding="utf-8"))
ir = json.loads((root / "data/watchlists/jglo-us-46/ir.json").read_text(encoding="utf-8"))

by_ticker = defaultdict(list)
for task in tasks:
    by_ticker[task["ticker"]].append(task["target"])

def root_domain(url):
    host = (urlsplit(url).hostname or "").lower()
    if host.endswith(".mediaroom.com"):
        return host.split(".")[0] + ".com"
    if host.endswith(".gcs-web.com"):
        return host.split(".")[0] + ".com"
    labels = host.split(".")
    if len(labels) >= 3 and labels[0] in {
            "www", "ir", "investor", "investors", "news", "about",
            "corporate", "pressroom", "newsroom", "nvidianews"}:
        return ".".join(labels[-2:])
    return host

rows = []
for ticker in sorted(by_ticker):
    info = ir.get(ticker) or {}
    home = info.get("ir_home") or ""
    archives = info.get("official_archives") or []
    domain = root_domain(home) if home else ""
    variants = []
    if domain and "." in domain:
        variants = [f"https://{prefix}{domain}/" for prefix in
                    ("", "www.", "ir.", "investor.", "news.", "about.", "corporate.")]
    rows.append((ticker, ", ".join(sorted(set(by_ticker[ticker]))), home,
                 "<br>".join(archives) or "—", domain,
                 "<br>".join(variants) or "—"))

print("| Ticker | Announcement date(s) | Official IR / home | Official archive | Root domain | Host variants |")
print("|---|---|---|---|---|---|")
for row in rows:
    print("| **{}** | {} | {} | {} | `{}` | {} |".format(*row))
print("ROWS", len(rows))
