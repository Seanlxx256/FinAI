"""Versioned extraction cache. A hit never skips verification.

The key includes everything that could change the answer: content hash, parser
version, chunk-selection version, schema version, model id, prompt version, the
normalisation context and the extraction config. Change any one and the entry
misses. Contexts are hashed separately so two securities cannot share a reading.

Only the model OUTPUT is cached. Grounding and verify() run again on every hit,
because a rule update must be able to overturn a previously accepted candidate.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import CHUNK_SELECTION_VERSION, PROMPT_VERSION, SCHEMA_VERSION


def context_hash(context: dict) -> str:
    return hashlib.sha256(json.dumps(context, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def cache_key(*, content_hash: str, parser_version: str, model_id: str,
              context: dict, config: dict,
              chunk_version: str = CHUNK_SELECTION_VERSION,
              prompt_version: str = PROMPT_VERSION,
              schema_version: str = SCHEMA_VERSION) -> str:
    payload = {
        "content_hash": content_hash, "parser_version": parser_version,
        "chunk_version": chunk_version, "schema_version": schema_version,
        "model_id": model_id, "prompt_version": prompt_version,
        "context_hash": context_hash(context),
        "config": config,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class ExtractionCache:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0
        self.misses = 0

    def _path(self, key: str) -> Path:
        return self.dir / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict | None:
        p = self._path(key)
        if not p.exists():
            self.misses += 1
            return None
        try:
            row = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            self.misses += 1
            return None
        if not isinstance(row, dict) or not isinstance(row.get("payload"), dict) or not isinstance(row["payload"].get("text"), str):
            self.misses += 1
            return None
        self.hits += 1
        return row

    def put(self, key: str, payload: dict, *, model_id: str, simulated: bool) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"key": key, "model_id": model_id,
                                 "simulated": simulated, "payload": payload},
                                ensure_ascii=False, indent=2))

    def stats(self) -> dict:
        return {"hits": self.hits, "misses": self.misses,
                "note": "a cache hit still re-runs grounding and verify()"}
