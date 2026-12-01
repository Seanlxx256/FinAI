"""P1: content acquisition and parsing, kept separate from the immutable bytes.

The snapshot corpus stays exactly as fetched. Everything in this package derives
a SECOND, versioned artefact from those bytes and records how it was produced, so
a reviewer can tell a decoding loss from a genuine absence of content.
"""

PARSER_VERSION = "content-parse-2"
