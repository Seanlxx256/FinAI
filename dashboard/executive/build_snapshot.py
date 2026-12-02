"""Refresh the offline executive view from saved research runs."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sources = [
    "runs/model-local/us-batch-recall/terms-live.json",
    "runs/model-local/us-forward-discovery/review-queue.json",
    "runs/model-local/us-forward-discovery/report-index.json",
]
batch, queue, index = [json.loads((ROOT / path).read_bytes()) for path in sources]
routes = ["rules", "rules_plus_risk_ai", "full_ai"]
documents = []
for doc in batch["documents"]:
    counts = [doc["scores"][route]["counts"] for route in routes]
    events = doc["scores"][routes[1]]["events"]
    documents.append(dict(
        ticker=doc["ticker"], date=doc["input"]["publication_date"],
        url=doc["input"]["url"], digest=doc["input"]["sha256"], label=doc["label"],
        expected=counts[0].get("expected_events", 0),
        correct=[c.get("correct_events", 0) for c in counts],
        events=[{field: v.get("extracted") for field, v in event["fields"].items()}
                for event in events],
    ))
snapshot = dict(
    routes=[batch["summary"]["all"][key] for key in routes],
    documents=documents, windows=queue, index=index,
    sources={path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in sources},
)
(HERE / "snapshot.js").write_text("const snapshot = " + json.dumps(snapshot, separators=(",", ":")) + ";\n")
