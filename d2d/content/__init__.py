"""P1: content acquisition and parsing, kept separate from the immutable bytes.

The snapshot corpus stays exactly as fetched. Everything in this package derives
a SECOND, versioned artefact from those bytes and records how it was produced, so
a reviewer can tell a decoding loss from a genuine absence of content.
"""

PARSER_VERSION = "content-parse-3"
# Version 3 adds table geometry. The canonical text and its offsets stay identical.
EVIDENCE_TEXT_VERSION = "content-parse-2"
