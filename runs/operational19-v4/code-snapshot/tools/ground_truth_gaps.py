"""Report which (ticker, ground-truth-family) cells still lack in-window evidence.

Loads the provisional ground-truth-46.json and produces, per family, the tickers
with an in-window candidate versus those not yet checked. A cell with no
candidate is NOT_CHECKED, never a confirmed negative: proving absence requires a
per-stock check of the official directory with recorded coverage, which lives in
the window-signoff path, not in this report.

Run from the repository root::

    python3 tools/ground_truth_gaps.py
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth import (GROUND_TRUTH_FAMILIES, RARE_WINDOW, REGULAR_WINDOW,
                              classify, in_window, window_for)

GT = ROOT / "data/ground-truth-46.json"
UNIVERSE = ROOT / "data/watchlists/jglo-us-46/universe.txt"
OUTPUT = ROOT / "data/ground-truth-gaps.json"


def main():
    universe = [line.strip() for line in UNIVERSE.read_text().split() if line.strip()]
    gt = json.loads(GT.read_text(encoding="utf-8"))

    positive = defaultdict(set)       # family -> tickers with an in-window event
    undated = defaultdict(set)        # family -> tickers with an event but no window date
    out_of_window = defaultdict(int)  # family -> event count dropped by the date filter
    for event in gt["events"]:
        family = classify(event["family"], event.get("component"), event.get("terms"))
        status = in_window(event, family)
        if status is True:
            positive[family].add(event["ticker"])
        elif status is None:
            undated[family].add(event["ticker"])
        else:
            out_of_window[family] += 1

    gaps = {}
    for family in GROUND_TRUTH_FAMILIES:
        checked = positive[family] | undated[family]
        not_checked = [t for t in universe if t not in checked]
        gaps[family] = {
            "window": window_for(family),
            "positive": len(positive[family]),
            "undated": len(undated[family] - positive[family]),
            "out_of_window_events": out_of_window[family],
            "not_checked": len(not_checked),
            "not_checked_tickers": not_checked,
        }

    payload = {
        "regular_window": list(REGULAR_WINDOW), "rare_registry": list(RARE_WINDOW),
        "universe": len(universe), "signoff": gt.get("signoff"),
        "note": "not_checked means no in-window candidate yet; it is NOT a confirmed negative.",
        "gaps": gaps,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"ground-truth gap report (universe {len(universe)})")
    print(f"regular window: {REGULAR_WINDOW[0]} -> {REGULAR_WINDOW[1]}")
    print(f"rare registry:  {RARE_WINDOW[0]} -> {RARE_WINDOW[1]}")
    print()
    print(f"{'family':24s} [window ]  positive  undated  out_of_win  not_checked")
    for family in GROUND_TRUTH_FAMILIES:
        g = gaps[family]
        print(f"{family:24s} [{g['window']:7s}]  {g['positive']:8d}  {g['undated']:7d}  "
              f"{g['out_of_window_events']:10d}  {g['not_checked']:11d}")
    print()
    print("not_checked ≠ confirmed negative; proving absence needs a recorded per-stock directory check.")
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
