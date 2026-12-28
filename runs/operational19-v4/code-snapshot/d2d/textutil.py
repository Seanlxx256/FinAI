"""Deterministic text helpers. No model involvement anywhere in this module."""

import html as _html
import re
from datetime import date

_SCRIPT_STYLE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n\s*\n+")


def html_to_text(raw: str) -> str:
    """Strip markup to normalised plain text. Offsets into this string are the
    evidence spans recorded against each extracted field."""
    s = _SCRIPT_STYLE.sub(" ", raw)
    s = re.sub(r"<(br|/p|/div|/tr|/li|/h[1-6])\s*/?>", "\n", s, flags=re.I)
    s = _TAG.sub(" ", s)
    s = _html.unescape(s)
    s = s.replace("\u00a0", " ").replace("\u200b", "")
    s = _WS.sub(" ", s)
    s = "\n".join(line.strip() for line in s.split("\n"))
    s = _NL.sub("\n", s)
    # A single-line form keeps character offsets stable and easy to cite.
    return re.sub(r"\s+", " ", s).strip()


_COMMENT = re.compile(r"<!--.*?-->", re.S)


def html_inline_text(raw: str) -> str:
    """Strip markup WITHOUT inserting spaces at inline tag boundaries.

    Needed for table cells such as `Ex-Div<span>idend</span> Date`, where the
    block-oriented html_to_text() would yield "Ex-Div idend Date".
    """
    s = _COMMENT.sub("", raw)
    s = _SCRIPT_STYLE.sub("", s)
    s = _TAG.sub("", s)
    s = _html.unescape(s).replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()


MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

# November 16, 2026 | Nov. 16, 2026 | Nov 16 2026
_DATE_MDY = re.compile(
    r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b")
# 16 November 2026
_DATE_DMY = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b")
# 2026-11-16
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
# 05/06/26 or 06/30/2026 -- numeric US order, as used in issuer dividend tables.
# Without this, PepsiCo's 103-row history parsed to zero dates and the whole
# table channel silently returned nothing.
_DATE_NUMERIC = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?![\d/])")


def parse_date(text: str) -> date | None:
    """Parse the first date appearing in a short fragment. Returns None on failure."""
    text = text.strip()
    m = _DATE_ISO.search(text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = _DATE_MDY.search(text)
    if m:
        mon = MONTHS.get(m.group(1).lower().rstrip("."))
        if mon:
            try:
                return date(int(m.group(3)), mon, int(m.group(2)))
            except ValueError:
                return None
    m = _DATE_DMY.search(text)
    if m:
        mon = MONTHS.get(m.group(2).lower().rstrip("."))
        if mon:
            try:
                return date(int(m.group(3)), mon, int(m.group(1)))
            except ValueError:
                return None
    return None


def date_window(text: str) -> list[tuple[date, int, int]]:
    """All dates found in a text, with character spans."""
    out: list[tuple[date, int, int]] = []
    for rx, order in ((_DATE_MDY, "mdy"), (_DATE_DMY, "dmy"),
                      (_DATE_ISO, "iso"), (_DATE_NUMERIC, "numeric")):
        for m in rx.finditer(text):
            if order == "mdy":
                mon = MONTHS.get(m.group(1).lower().rstrip("."))
                if not mon:
                    continue
                y, d = int(m.group(3)), int(m.group(2))
            elif order == "dmy":
                mon = MONTHS.get(m.group(2).lower().rstrip("."))
                if not mon:
                    continue
                y, d = int(m.group(3)), int(m.group(1))
            elif order == "iso":
                y, mon, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            else:
                # US convention MM/DD. A first component above 12 cannot be a
                # month; refuse rather than silently reinterpret it as DD/MM.
                mon, d = int(m.group(1)), int(m.group(2))
                if mon > 12:
                    continue
                y = int(m.group(3))
                if y < 100:
                    y += 2000 if y < 70 else 1900
            try:
                out.append((date(y, mon, d), m.start(), m.end()))
            except ValueError:
                continue
    return sorted(out, key=lambda t: t[1])