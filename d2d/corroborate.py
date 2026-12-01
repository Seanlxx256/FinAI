"""Second-origin probe: does a second document add independence, or just an echo?

The default route stops as soon as every required field has evidence, so every
VERIFIED output rests on one document. That is efficient but it is single-source
verification, and saying "multi-source" about it would be false.

This probe deliberately spends one extra issuer-site visit AFTER the fields are
already covered, purely to measure independence. It is kept out of the routing
comparison so the two policies stay comparable on cost.
"""

from pathlib import Path

from .extract import extract_from_document
from .model import SourceDocument, SourceType
from .net import Fetcher, Recorder
from .sources.issuer import IssuerAdapter, load_registry
from .verify import verify


def probe(root: Path, claim, security, base_result: dict,
          fetcher: Fetcher) -> dict:
    """Re-verify with issuer-site documents added, and report the level change."""
    reg = load_registry(root / "data" / "issuers.json")
    src = IssuerAdapter(fetcher, reg)

    docs = []
    for d in base_result["documents"]:
        docs.append(SourceDocument(
            doc_id=d["doc_id"], url=d["url"],
            source_type=SourceType(d["source_type"]),
            fetched_at=d.get("fetched_at", ""), http_status=d.get("http_status", 200),
            ok=d.get("ok", True), sha256=d.get("sha256", ""),
            snapshot_path=d.get("snapshot_path", ""),
            published_at=d.get("published_at"), title=d.get("title", ""),
            text=d.get("text", ""), form=d.get("form", ""),
            items=d.get("items", ""), accession=d.get("accession", ""),
            is_synthetic=d.get("is_synthetic", False)))

    idocs, iext, info = src.explore(claim.ticker, claim.fields.get("issuer_name"),
                                  top_k=3)
    pairs = [(d, extract_from_document(d, claim.fields)) for d in idocs]
    pairs = [(d, ex) for d, ex in pairs if ex]

    before = base_result.get("case_corroboration_level", "")
    if not pairs:
        return {"probed": False, "reason": info.get("error") or "no issuer evidence",
                "before_level": before, "after_level": before,
                "issuer_docs": 0, "info": info}

    # Rebuild extractions for the base documents from their stored text so the
    # second pass sees exactly the same first source plus the new one.
    base_pairs = [(d, extract_from_document(d, claim.fields)) for d in docs
                  if not d.is_synthetic]
    base_pairs = [(d, ex) for d, ex in base_pairs if ex]
    out = verify(claim, security, [d for d, _ in base_pairs + pairs],
                 base_pairs + pairs)
    return {
        "probed": True,
        "before_level": before,
        "after_level": out.get("case_corroboration_level", ""),
        "before_status": base_result["status"],
        "after_status": out["status"].value,
        "issuer_docs": len(pairs),
        "issuer_urls": [d.url for d, _ in pairs],
        "field_levels": {k: v["level"] for k, v in (out.get("corroboration") or {}).items()},
        "reasons": [r.value for r in out["reasons"]],
        "info": info,
    }