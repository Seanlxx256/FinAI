"""Generate the human signoff checklist for the 46-stock ground truth.

The checklist is a read-only view. Signoff is persisted in
``data/ground-truth-signoffs.json`` (reviewer, time, original hash, note) so a
regenerated checklist never overwrites an attestation. Families with no candidate
are NOT_CHECKED, never a confirmed negative.

Run from the repository root::

    python3 tools/ground_truth_signoff.py
"""

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth import GROUND_TRUTH_FAMILIES, classify, in_window as _in_window

GT = ROOT / "data/ground-truth-46.json"
SIGNOFFS = ROOT / "data/ground-truth-signoffs.json"
OUT = ROOT / "reports/ground-truth-signoff.md"


def load_signoffs():
    if not SIGNOFFS.exists():
        return {}
    data = json.loads(SIGNOFFS.read_text(encoding="utf-8"))
    return {s["event_id"]: s for s in data.get("signoffs", [])}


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
    signoffs = load_signoffs()

    by_family = defaultdict(list)
    for event in events:
        family = classify(event["family"], event.get("component"), event.get("terms"))
        by_family[family].append(event)

    lines = [
        "# 46-stock corporate-action ground truth — signoff checklist",
        "",
        f"- universe: {gt['universe']}  events: {len(events)}  signed: {len(signoffs)}  pending: {len(events) - len(signoffs)}",
        f"- signoff records persist in `data/ground-truth-signoffs.json` (reviewer, time, original hash, note).",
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
                  "| ✓ | ticker | event_id | dates | terms | source |",
                  "|---|---|---|---|---|---|"]
        for r in rows:
            sig = signoffs.get(r["event_id"])
            mark = "✓" if sig else "☐"
            src = (r.get("source") or {}).get("source_url", "")
            lines.append(f"| {mark} | {r['ticker']} | {r['event_id']} | {_date(r)} | {_terms(r)} | {src} |")
        lines.append("")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Emit an empty signoff template only if none exists, so a reviewer can fill it.
    if not SIGNOFFS.exists():
        SIGNOFFS.write_text(json.dumps({"signoffs": []}, indent=2) + "\n", encoding="utf-8")

    print(f"events {len(events)} · signed {len(signoffs)} · pending {len(events) - len(signoffs)}")
    print(f"wrote {OUT}")
    print(f"signoff records: {SIGNOFFS}")


if __name__ == "__main__":
    main()
