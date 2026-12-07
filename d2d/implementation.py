"""Identify the installed US dividend decision and discovery implementation."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

# Changes in any of these files can change evidence eligibility, a candidate,
# routing, the final decision or the interpretation of its audit record.
_FILES = (
    "../cli.py","ai/__init__.py","ai/budget.py","ai/chunks.py","ai/dividend_terms.py",
    "ai/references.py","ai/schema.py","ai/shadow.py","ai/shared_client.py","ai/client.py","ai/usage.py",
    "content/decode.py","content/official_article.py","content/parse.py","content/pdf.py","content/quality.py","content/tables.py",
    "contract.py","coordinator.py","decision_ops.py","disclosure_inputs.py","disclosure_evidence.py","extract.py","net.py","provenance.py","publication.py","us_monitor.py","security_master.py","release_recovery.py",
    "review_policy.py","research_agent.py","research_tools.py","research_resolution.py","dividend_registry.py","disclosure_search.py","issuer_origin.py","ai/local_client.py","robots.py","router.py","snapshots.py","sources/issuer.py","sources/sec.py",
    "sources/vendor.py","transport.py","us_batch.py","us_discovery.py","us_event.py","us_review.py","verify.py",
)


@lru_cache(maxsize=1)
def fingerprint():
    root=Path(__file__).resolve().parent
    parts={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in _FILES}
    return hashlib.sha256(json.dumps(parts,sort_keys=True,separators=(",",":")).encode()).hexdigest()
