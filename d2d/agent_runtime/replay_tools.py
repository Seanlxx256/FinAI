"""Read-only tool adapters over a ReplayCorpus."""
from __future__ import annotations

from .corpus import ReplayCorpus
from .state import ResearchState
from .tools import ToolRegistry, ToolResult, ToolSpec


def register_replay_tools(registry: ToolRegistry, corpus: ReplayCorpus) -> None:
    def list_documents(arguments: dict, state: ResearchState) -> ToolResult:
        docs = corpus.list_documents(
            form=arguments.get("form", ""),
            date_from=arguments.get("date_from", ""),
            date_to=arguments.get("date_to", ""),
            url_contains=arguments.get("url_contains", ""),
        )
        data = {
            "count": len(docs),
            "documents": [doc.metadata() for doc in docs],
            "note": (
                "Metadata only. Call read_document to see text and cite a quote."
                if docs else
                "No document matched those filters. The corpus is already scoped to this task; "
                "retry list_documents without filters or use search_documents before concluding "
                "the corpus is empty."
            ),
        }
        return ToolResult(True, f"{len(docs)} document(s) in the replay corpus", data)

    def search_documents(arguments: dict, state: ResearchState) -> ToolResult:
        query = str(arguments["query"])
        limit = int(arguments.get("limit", 5))
        matches = corpus.search(query, limit=limit)
        data = {
            "query": query,
            "count": len(matches),
            "matches": matches,
            "note": ("Snippets are search leads, not evidence. Read the document before citing a quote."),
        }
        return ToolResult(True, f"{len(matches)} matching document(s) for {query!r}", data)

    def read_document(arguments: dict, state: ResearchState) -> ToolResult:
        url = str(arguments["url"])
        offset = int(arguments.get("offset", 0))
        max_chars = int(arguments.get("max_chars", 10000))
        doc = corpus.get(url)
        if doc is None:
            return ToolResult(False, f"document not in allowed corpus: {url}",
                              error="document not in allowed corpus")
        text = doc.text or ""
        if not text:
            return ToolResult(False, f"document has no extracted text: {url}",
                              error="document has no extracted text")
        if offset < 0 or offset >= len(text):
            return ToolResult(False, f"offset {offset} outside document (0..{len(text) - 1})",
                              error="offset outside document")
        chunk = text[offset:offset + max_chars]
        next_offset = offset + len(chunk)
        data = {
            **doc.metadata(),
            "offset": offset,
            "total_chars": len(text),
            "next_offset": next_offset if next_offset < len(text) else None,
            "text": chunk,
        }
        return ToolResult(
            True,
            f"read {len(chunk)}/{len(text)} chars of {url}",
            data,
            documents=[doc],
        )

    registry.register(ToolSpec(
        name="list_documents",
        description=("List documents in the allowed replay corpus with metadata (form, filed date, URL, size). "
                     "The corpus is already scoped to the task; optional filters (form, dates, "
                     "url_contains matching URL/title/issuer/ticker) narrow it. If a filtered call "
                     "returns zero, retry without filters. Metadata alone is not evidence."),
        input_schema={
            "type": "object",
            "properties": {
                "form": {"type": "string", "maxLength": 40},
                "date_from": {"type": "string", "maxLength": 20},
                "date_to": {"type": "string", "maxLength": 20},
                "url_contains": {
                    "type": "string", "maxLength": 200,
                    "description": "Substring matched against URL, title, form, issuer and ticker.",
                },
            },
            "additionalProperties": False,
        },
        handler=list_documents,
        version="replay-v2",
    ))
    registry.register(ToolSpec(
        name="search_documents",
        description=("Full-text search inside the allowed document corpus. Returns ranked document "
                     "leads with snippets and character offsets; snippets are not evidence until read."),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 2, "maxLength": 300},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        handler=search_documents,
        version="replay-v2",
    ))
    registry.register(ToolSpec(
        name="read_document",
        description=("Read a document from the allowed corpus. Returns a text chunk, total length and "
                     "next_offset for paging. Prefer search_documents to locate an offset and read a "
                     "narrow window (4k-12k chars); avoid re-reading already covered ranges. The "
                     "document becomes readable evidence for citations only after this tool returns its text."),
        input_schema={
            "type": "object",
            "properties": {
                "url": {"type": "string", "minLength": 8, "maxLength": 2050},
                "offset": {"type": "integer", "minimum": 0},
                "max_chars": {"type": "integer", "minimum": 500, "maximum": 16000},
            },
            "required": ["url"],
            "additionalProperties": False,
        },
        handler=read_document,
        version="replay-v2",
    ))
