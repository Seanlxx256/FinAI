"""Generate the human signoff checklist for the 46-stock ground truth.

The checklist is a read-only view. Signoff lives in the versioned SQLite store
(``data/ground-truth.sqlite``, the ``reviews`` table), bound to event version +
original hash + reviewer + field citations. A term change makes an old signoff
``stale``; regenerating the checklist never overwrites it.

Run from the repository root::

    python3 tools/ground_truth_signoff.py
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth import GROUND_TRUTH_FAMILIES, classify
from d2d.ground_truth_db import connect, signoff_state

GT = ROOT / "data/ground-truth-46.json"
DB = ROOT / "data/ground-truth.sqlite"
OUT = ROOT / "reports/ground-truth-signoff.md"

_MARK = {"signed": "✓", "stale": "⚠", "unsigned": "☐"}


def _date(record):
    return " ".join(f"{k.replace('_date', '')}={v}" for k, v in sorted(record.get("dates", {}).items()))


def _terms(record):
    terms = record.get("terms", {})
    if "new_per_old" in terms:
        r = terms["new_per_old"]
        return f"{r.get('new')}:{r.get('old')}"
    if "amount_per_share" in terms:
        return f"{terms['amount_per_share']} {terms.get('currency', '')}"
    if "child_ticker" in terms:
        return f"{terms.get('parent_ticker')}->{terms.get('child_ticker')}"
    if "target_ticker" in terms:
        return f"{terms.get('acquirer_ticker')}+{terms.get('target_ticker')}"
    return terms.get("description", "")[:60]


def main():
    gt = json.loads(GT.read_text(encoding="utf-8"))
    events = gt["events"]

    db = connect(DB)
    states = {e["event_id"]: signoff_state(db, e["event_id"]) for e in events}
    db.close()

    by_family = defaultdict(list)
    for event in events:
        family = classify(event["family"], event.get("component"), event.get("terms"))
        by_family[family].append(event)

    signed = sum(1 for s in states.values() if s == "signed")
    stale = sum(1 for s in states.values() if s == "stale")

    lines = [
        "# 46-stock corporate-action ground truth — signoff checklist",
        "",
        f"- universe: {gt['universe']}  events: {len(events)}  signed: {signed}  stale: {stale}  unsigned: {len(events) - signed - stale}",
        "- ✓ signed (version + original hash bound) · ⚠ stale (terms changed since signoff) · ☐ unsigned",
        f"- signoff lives in the SQLite store (`{DB.name}`); this checklist is regenerated, never overwritten.",
        "- A family with no in-window candidate is NOT_CHECKED, not a confirmed negative.",
        "",
    ]
    for family in GROUND_TRUTH_FAMILIES:
        rows = sorted(by_family.get(family, []), key=lambda r: (r["ticker"], r["event_id"]))
        if not rows:
            lines += [f"## {family} — NOT_CHECKED", "",
                      "- No in-window candidate yet; absence is unproven until the official",
                      "  directory is checked per stock with recorded coverage.", ""]
            continue
        lines += [f"## {family} ({len(rows)})", "",
                  "| state | ticker | event_id | dates | terms | source |",
                  "|---|---|---|---|---|---|"]
        for r in rows:
            src = (r.get("source") or {}).get("source_url", "")
            lines.append(f"| {_MARK[states[r['event_id']]]} | {r['ticker']} | {r['event_id']} | "
                         f"{_date(r)} | {_terms(r)} | {src} |")
        lines.append("")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"events {len(events)} · signed {signed} · stale {stale} · unsigned {len(events) - signed - stale}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
