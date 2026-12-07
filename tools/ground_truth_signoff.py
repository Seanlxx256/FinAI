"""Generate the human signoff checklist for the 46-stock ground truth.

Reads data/ground-truth-46.json and emits reports/ground-truth-signoff.md: one
attestation row per event plus the families confirmed negative by web research.
Signoff is the step that turns the provisional reference into a certified
ground truth.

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

GT = ROOT / "data/ground-truth-46.json"
OUT = ROOT / "reports/ground-truth-signoff.md"

# Families confirmed absent from the 46 US megacaps over the 2021-2026 registry,
# with the search basis. A signoff row is still emitted so a reviewer can
# re-open any family by supplying a counter-example.
NEGATIVE_BASIS = {
    "SPECIAL_DIVIDEND": "searched 2024-2026 special dividends; occurrences (COST, W.R. Berkley, AES) are outside the 46",
    "RETURN_OF_CAPITAL": "not observed among the 46 megacaps over the window",
    "REVERSE_STOCK_SPLIT": "reverse splits are small-cap distress events (e.g. DuPont 1:3, outside the 46); the 46 are megacaps that split forward",
    "BONUS_ISSUE": "bonus shares are a non-US convention; absent from the 46",
    "RIGHTS_ISSUE": "rights offerings are a non-US convention; absent from the 46 US megacaps",
    "PARTIAL_BUYBACK": "the 46 run open-market repurchases, not tender offers; no partial-tender observed",
}


def _date(record):
    return " ".join(f"{k.replace('_date','')}={v}" for k, v in sorted(record.get("dates", {}).items()))


def _terms(record):
    terms = record.get("terms", {})
    if "new_per_old" in terms:
        r = terms["new_per_old"]
        return f"{r.get('new')}:{r.get('old')}"
    if "amount_per_share" in terms:
        return f"{terms['amount_per_share']} {terms.get('currency','')}"
    if "child_ticker" in terms:
        return f"{terms.get('parent_ticker')}->{terms.get('child_ticker')}"
    if "target_ticker" in terms:
        return f"{terms.get('acquirer_ticker')}+{terms.get('target_ticker')}"
    return terms.get("description", "")[:60]


def main():
    gt = json.loads(GT.read_text(encoding="utf-8"))
    events = gt["events"]

    by_family = defaultdict(list)
    for event in events:
        by_family[classify(event["family"], event.get("component"), event.get("terms"))].append(event)

    lines = [
        "# 46-stock corporate-action ground truth — signoff checklist",
        "",
        f"- universe: {gt['universe']}  events: {len(events)}  signoff: {gt['signoff']}",
        "- A record is signed when an independent reviewer attests it against the cited source.",
        "- Confirmed-negative families still get a row: re-open one by supplying a counter-example.",
        "",
    ]
    for family in GROUND_TRUTH_FAMILIES:
        rows = sorted(by_family.get(family, []), key=lambda r: (r["ticker"], r["event_id"]))
        if not rows:
            lines += [f"## {family} — CONFIRMED NEGATIVE", "",
                      f"- {NEGATIVE_BASIS.get(family, 'no occurrence observed')}", "",
                      "| ✓ | ticker | basis |",
                      "|---|---|---|",
                      "| ☐ | all 46 | searched, no occurrence in window |", ""]
            continue
        lines += [f"## {family} ({len(rows)})", "",
                  "| ✓ | ticker | event_id | dates | terms | source |",
                  "|---|---|---|---|---|---|"]
        for r in rows:
            src = (r.get("source") or {}).get("source_url", "")
            lines.append(f"| ☐ | {r['ticker']} | {r['event_id']} | {_date(r)} | {_terms(r)} | {src} |")
        lines.append("")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    signed = sum(1 for r in events if r.get("signoff") == "signed")
    print(f"events {len(events)} · signed {signed} · pending {len(events) - signed}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
