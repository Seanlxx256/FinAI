"""P2: a controlled AI extraction fallback. OFF by default, shadow only.

Nothing here can release a case. The model returns CANDIDATE facts; they are
grounded against the real document characters and then passed through the very
same ``verify()`` the rule path uses. A confident model, a valid schema and a
verbatim quote are all necessary and none is sufficient.
"""

SCHEMA_VERSION = "ai-extract-2"
PROMPT_VERSION = "ai-extract-prompt-4"
CHUNK_SELECTION_VERSION = "chunk-select-3"
