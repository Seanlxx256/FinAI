"""Write the central rules registry to data/rules-registry.json.

The rules live in the modules where they are used; this tool records them in one
auditable file: id, kind, purpose, provenance (hand-written vs learned) and
whether a holdout run verified that it generalises.

    python3 tools/rules_registry.py [--out data/rules-registry.json]
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.rules_registry import RULES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data/rules-registry.json")
    args = parser.parse_args()
    payload = {"policy": "us-dividend-rules-registry-1", "count": len(RULES), "rules": list(RULES)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"wrote {args.out} ({len(RULES)} rules)")
    for rule in RULES:
        mark = "✓holdout" if rule["holdout_verified"] else "unverified"
        print(f"  {rule['id']:28} {rule['kind']:12} {mark}")


if __name__ == "__main__":
    main()
