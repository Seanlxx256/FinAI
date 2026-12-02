"""Re-run the replay experiment in isolation with model network disabled."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from d2d.hybrid import baseline as bl
from d2d.hybrid import experiment as ex
from d2d.ai.client import UnavailableClient

OUT = Path(__file__).parent
manifest = json.loads((ROOT / "runs/hybrid/r0-20261201/manifest.json").read_text())
actual = bl.code_hash(ROOT)
bad = []
count = 0
for p in (ROOT / "data/snapshots").rglob("*.body"):
    count += 1
    m = json.loads(p.with_suffix(".json").read_text())
    if hashlib.sha256(p.read_bytes()).hexdigest() != m["sha256"]:
        bad.append(str(p.relative_to(ROOT)))
results = {}
with tempfile.TemporaryDirectory(prefix="ca-evidence-independent-review-") as td:
    iso = Path(td) / "checkout"
    iso.mkdir()
    bl._isolated_checkout(ROOT, iso)
    cases = json.loads((ROOT / "data/cases/cases.json").read_text())["cases"]
    with patch.object(ex.EnvHttpClient, "from_env", return_value=UnavailableClient("review_offline")):
        for variant in ex.VARIANTS:
            results[variant] = ex.run_variant(iso, cases, variant, Path(td) / variant,
                                              ai_enabled=variant == "H1", store_parsed=False)
    comparison = ex.compare(results)
    (OUT / "replay_comparison.json").write_text(json.dumps(comparison, ensure_ascii=False, indent=2))
    (OUT / "replay_comparison.md").write_text(ex.render_comparison(comparison))
    artifact_diffs = {}
    for variant in ex.VARIANTS:
        changed = []
        for row in results[variant]["rows"]:
            stored = json.loads((ROOT / f"runs/hybrid/r0-20261201/{variant}/{row['case_id']}.json").read_text())
            if stored["status"] != row["status"]:
                changed.append(row["case_id"])
        artifact_diffs[variant] = changed
audit = {
    "head": bl.git_state(ROOT)["head_commit"],
    "current_code_hash": actual,
    "recorded_code_hash": manifest["code"],
    "code_hash_matches_recorded": actual == manifest["code"],
    "dataset_matches_recorded": bl.dataset_hash(ROOT) == manifest["dataset"],
    "snapshot_count": count,
    "snapshot_body_hash_mismatches": bad,
    "replayed_cases_per_variant": len(cases),
    "verdict_differences_from_submitted_artifacts": artifact_diffs,
    "model_client": "UnavailableClient forced by mock; no credentials read or model requests issued",
    "store_parsed": False,
    "note": "timings are this environment only; model runtime is excluded by implementation",
}
(OUT / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2))
print(json.dumps(audit, ensure_ascii=False, indent=2))
