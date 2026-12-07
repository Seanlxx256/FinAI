"""Report which (ticker, ground-truth-family) cells still lack evidence.

Loads the provisional ground-truth-46.json and produces the research queue to
complete a full 46-stock x 11-family ground truth, split by the regular 12-month
window and the rare 5-year registry.

Run from the repository root::

    python3 tools/ground_truth_gaps.py
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth import (GROUND_TRUTH_FAMILIES, RARE_FAMILIES, RARE_WINDOW,
                              REGULAR_WINDOW, classify, window_for)

GT = ROOT / "data/ground-truth-46.json"
UNIVERSE = ROOT / "data/watchlists/jglo-us-46/universe.txt"
OUTPUT = ROOT / "data/ground-truth-gaps.json"


def main():
    universe = [line.strip() for line in UNIVERSE.read_text().split() if line.strip()]
    gt = json.loads(GT.read_text(encoding="utf-8"))

    positive = defaultdict(set)  # ground-truth family -> set of tickers with a positive example
    for event in gt["events"]:
        family = classify(event["family"], event.get("component"), event.get("terms"))
        positive[family].add(event["ticker"])

    gaps = {}
    for family in GROUND_TRUTH_FAMILIES:
        missing = [t for t in universe if t not in positive[family]]
        gaps[family] = {"window": window_for(family), "positive": len(positive[family]),
                        "missing": len(missing), "missing_tickers": missing}

    payload = {
        "regular_window": list(REGULAR_WINDOW), "rare_registry": list(RARE_WINDOW),
        "universe": len(universe), "signoff": gt.get("signoff"), "gaps": gaps,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"ground-truth gap report (universe {len(universe)})")
    print(f"regular window: {REGULAR_WINDOW[0]} -> {REGULAR_WINDOW[1]}")
    print(f"rare registry:  {RARE_WINDOW[0]} -> {RARE_WINDOW[1]}")
    print()
    for family in GROUND_TRUTH_FAMILIES:
        g = gaps[family]
        print(f"{family:24s} [{g['window']:7s}] positive {g['positive']:2d} / missing {g['missing']:2d}")
    print()
    empty = [f for f in GROUND_TRUTH_FAMILIES if gaps[f]["positive"] == 0]
    print(f"families with ZERO positive examples: {empty}")
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
