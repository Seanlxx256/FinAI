"""Constructed second-source perturbations, for testing adjudication.

Why this exists
---------------
The corpus contained ZERO genuine cross-source conflicts, so the conflict
handling was untested code. Real conflicts cannot be manufactured by editing a
real snapshot -- that would destroy the evidence chain.

Rule enforced here: a perturbation is a COPY. It gets its own synthetic URL and
doc_id, is flagged `is_synthetic`, and the original snapshot is never touched.
Synthetic evidence is excluded from corroboration counting, so a fabricated
second source can never make a case look independently corroborated.
"""

import re
from datetime import date, timedelta
from decimal import Decimal

from ..extract import AMOUNT_RX, AMOUNT_RX_LOOSE, PAY_RX, RECORD_RX
from ..model import SourceDocument, SourceType
from ..textutil import MONTHS

SYNTHETIC_SCHEME = "synthetic://"

_KINDS = ("amount_x10", "pay_plus7", "currency_cad", "aggregate_total",
          "supplemental", "future_publish")

# Event-shape perturbations. Unlike the conflict kinds these do NOT add a second
# source: the clause is appended to a COPY that REPLACES the base document, so
# there is still one source and it genuinely describes an elective distribution.
# That is how the clause appears in reality -- inside the same release.
SHAPE_CLAUSES = {
    "shape_drip": (" Shareholders may elect to receive the dividend in cash or in "
                   "newly issued shares under the Dividend Reinvestment Plan.",
                   "CASH_OR_STOCK_ELECTION"),
    "shape_scrip": (" The dividend will be satisfied by the issue of new shares "
                    "unless shareholders elect otherwise.",
                    "STOCK_SETTLED_DIVIDEND"),
    "shape_instalment": " The dividend will be paid in two equal instalments.",
    "shape_pending": " The dividend remains subject to shareholder approval.",
}
SHAPE_KINDS = tuple(SHAPE_CLAUSES)


def _fmt_like(token: str, d: date) -> str:
    """Render a date the same way the source wrote it, so parsing still works."""
    if re.match(r"^\d{4}-\d{2}-\d{2}$", token.strip()):
        return d.isoformat()
    inv = {v: k for k, v in MONTHS.items()}
    mon = inv.get(d.month, "jan")
    if re.match(r"^[A-Za-z]{3}\b", token.strip()) and len(token.strip().split()[0]) <= 4:
        return f"{mon.capitalize()} {d.day}, {d.year}"
    return f"{mon.capitalize()} {d.day}, {d.year}"


def build_synthetic(base: SourceDocument, kind: str, case_id: str) -> SourceDocument | None:
    """Return a perturbed COPY of `base`, or None if the edit cannot be made."""
    if kind not in _KINDS and kind not in SHAPE_KINDS:
        raise ValueError(f"unknown synthetic kind {kind}")
    text = base.text or ""
    if not text:
        return None
    published = base.published_at
    note = ""

    if kind in SHAPE_KINDS:
        entry = SHAPE_CLAUSES[kind]
        clause = entry[0] if isinstance(entry, tuple) else entry
        # Append right after the declaration sentence so the clause stays inside
        # the declaration window the sentinel reads.
        m = AMOUNT_RX.search(text) or AMOUNT_RX_LOOSE.search(text)
        if not m:
            return None
        cut = text.find(". ", m.end())
        cut = cut + 1 if cut != -1 else min(len(text), m.end() + 200)
        text = text[:cut] + clause + text[cut:]
        note = f"event-shape clause appended: {kind}"

    elif kind in ("amount_x10", "aggregate_total"):
        m = AMOUNT_RX.search(text) or AMOUNT_RX_LOOSE.search(text)
        if not m:
            return None
        old = m.group("amt")
        factor = Decimal("10") if kind == "amount_x10" else Decimal("1000000")
        new = str(Decimal(old) * factor)
        if kind == "aggregate_total":
            # A real aggregate-only line says "in aggregate", not "per share".
            # Rewrite the unit phrase in the SAME sentence, otherwise the quote
            # carried into adjudication never shows the aggregate wording.
            per = m.groupdict().get("per")
            if per and m.start("per") > 0:
                text = (text[:m.start("per")] + "in aggregate total"
                        + text[m.end("per"):])
                m = AMOUNT_RX_LOOSE.search(text)
                if not m:
                    return None
                new = str(Decimal(m.group("amt")) * factor)
                old = m.group("amt")
        text = text[:m.start("amt")] + new + text[m.end("amt"):]
        note = f"amount {old} replaced by {new}"

    elif kind == "pay_plus7":
        m = PAY_RX.search(text)
        if not m:
            return None
        tok = m.group("d")
        from ..textutil import parse_date
        d = parse_date(tok)
        if not d:
            return None
        new_tok = _fmt_like(tok, d + timedelta(days=7))
        text = text[:m.start("d")] + new_tok + text[m.end("d"):]
        note = f"pay date {tok} replaced by {new_tok}"

    elif kind == "currency_cad":
        # Placed inside the declaration, where a real release states currency.
        # Appending at the end of a 100-page filing was unrealistic and fell
        # outside the declaration window once currency extraction was scoped.
        m = AMOUNT_RX.search(text) or AMOUNT_RX_LOOSE.search(text)
        if not m:
            return None
        cut = text.find(". ", m.end())
        cut = cut + 1 if cut != -1 else min(len(text), m.end() + 200)
        text = (text[:cut] + " The dividend will be paid in Canadian dollars "
                "(CAD), not United States dollars." + text[cut:])
        note = "explicit CAD statement inside the declaration, against a USD claim"

    elif kind == "supplemental":
        m = AMOUNT_RX.search(text) or AMOUNT_RX_LOOSE.search(text)
        if not m:
            return None
        extra = str(Decimal(m.group("amt")) + Decimal("0.30"))
        text += (f" In addition, the board declared a supplemental cash dividend of "
                 f"${extra} per share.")
        note = f"supplemental component ${extra} appended"

    elif kind == "future_publish":
        if not published:
            return None
        published = (date.fromisoformat(published) + timedelta(days=400)).isoformat()
        note = f"publication date moved to {published}, after as-of"

    url = f"{SYNTHETIC_SCHEME}{case_id}/{kind}"
    raw = text.encode()
    return SourceDocument(
        doc_id=SourceDocument.make_id(url, raw), url=url,
        source_type=base.source_type, fetched_at=base.fetched_at,
        http_status=200, ok=True, sha256="", snapshot_path="",
        published_at=published, title=f"SYNTHETIC {kind} copy of {base.title}",
        text=text, form=base.form, items=base.items, accession=base.accession,
        is_synthetic=True)