"""Map the canonical HTML table grid to dated cash-dividend evidence."""

from decimal import Decimal
import re

from .textutil import date_window


_TABLE_COLS = {
    "declarationdate": "declaration_date",
    "recorddate": "record_date",
    "paymentdate": "pay_date",
    "payabledate": "pay_date",
    "paydate": "pay_date",
    "dividendpershare": "distribution_amount",
    "amountpershare": "distribution_amount",
    "dividendamount": "distribution_amount",
    "exdividenddate": "ex_date",
    # Short headers actually used by issuers. PepsiCo: Declared/Amount/Record/
    # Payable/Type. Keys are stripped of hyphens too -- Main Street writes
    # "Ex-Dividend Date", which normalised to "ex-dividenddate" and matched none
    # of the entries above, so its whole table was skipped.
    "declared": "declaration_date",
    "declaration": "declaration_date",
    # Front-ends label the announcement column "Announced" (Bank of America's
    # dividend widget) and the ex-date "Ex-Div Date", which normalise to keys the
    # table above did not cover.
    "announced": "declaration_date",
    "announcement": "declaration_date",
    "exdivdate": "ex_date",
    "exdate2": "ex_date",
    "record": "record_date",
    "payable": "pay_date",
    "payment": "pay_date",
    "paid": "pay_date",
    "amount": "distribution_amount",
    "exdividend": "ex_date",
    "exdate": "ex_date",
    "cashamount": "distribution_amount",
    "pershare": "distribution_amount",
}

_PER_SHARE_HEADERS = {
    "dividendpershare", "amountpershare", "pershare", "cashdividendpershare",
    "dividendpercommonshare", "distributionpershare", "distributionpercommonshare",
}
_TABLE_AMOUNT = re.compile(
    r"(?:(?P<prefix>US[$]|CA?[$]|USD|CAD|EUR|GBP|[$€£])\s*)?"
    r"(?P<amount>[0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
    r"(?:\s*(?P<suffix>USD|CAD|EUR|GBP))?", re.I)
_CURRENCY_CODES = {"US$": "USD", "C$": "CAD", "CA$": "CAD", "€": "EUR", "£": "GBP"}
_STANDALONE_CURRENCY = {"$", "USD", "CAD", "EUR", "GBP", *_CURRENCY_CODES}


_DATE_ROLES = ("declaration_date", "record_date", "pay_date", "ex_date")
_TOTAL = re.compile(r"\b(?:sub\s*)?totals?\b", re.I)


def _header_role(cell):
    key = re.sub(r"[^a-z0-9]", "", cell["text"].lower())
    if key in _PER_SHARE_HEADERS:
        return "distribution_amount", True
    return _TABLE_COLS.get(key), False


def _header_columns(header_rows):
    slots = {}
    invalid = any(row["grid_errors"] for row in header_rows)
    for row in header_rows:
        for header in row["cells"]:
            if header["scope"] in {"row", "rowgroup"}:
                continue
            role, per_share = _header_role(header)
            if role:
                slots.update((col, (role, per_share, header))
                             for col in range(header["column_start"], min(header["column_end"], 1000)))
    if any(per_share for _, per_share, _ in slots.values()):
        slots = {col: entry for col, entry in slots.items() if entry[0] != "distribution_amount" or entry[1]}
    return slots, invalid


def _row_fields(row, slots):
    fields, errors = {}, {}
    cells = row["cells"]
    first = next((cell["text"] for cell in cells if cell["text"]), "")
    if row["section"] == "tfoot" or _TOTAL.match(first):
        return fields, {"row": "summary_row"}
    if row["grid_errors"]:
        return fields, {"row": "invalid_table_geometry"}
    by_col = {col: cell for cell in row["carried_cells"] + cells
              for col in range(cell["column_start"], min(cell["column_end"], 1000))}
    if not slots.keys() <= by_col.keys():
        return fields, {"row": "missing_cells_under_headers"}

    by_role = {}
    for col, (role, _, header) in slots.items():
        cell = by_col[col]
        grouped = by_role.setdefault(role, {})
        grouped.setdefault(id(header), {})[id(cell)] = cell
    for role, groups in by_role.items():
        if len(groups) != 1:
            errors[role] = "ambiguous_header"
            continue
        matches = list(next(iter(groups.values())).values())
        populated = [cell for cell in matches if cell["text"]]
        if role == "distribution_amount":
            # A spanning amount header may cover a separate currency symbol.
            populated = [cell for cell in populated if cell["text"].upper() not in _STANDALONE_CURRENCY]
        if len(populated) != 1:
            errors[role] = "ambiguous_cells" if populated else "missing_cell_value"
            continue
        cell = populated[0]
        covered_roles = {slots[col][0] for col in range(cell["column_start"], cell["column_end"]) if col in slots}
        if (len(covered_roles) != 1 or cell["row_start"] != row["index"] or cell["row_end"] != row["index"] + 1
                or cell.get("grid_invalid") or cell["nested"]):
            errors[role] = "cell_crosses_event_or_field_boundaries"
            continue
        header = next(header for key, _, header in slots.values() if key == role)
        if cell["span"] is None or header["span"] is None:
            errors[role] = "cell_or_header_span_unverified"
            continue
        val = cell["text"]
        if cell["has_footnote"]:
            errors[role] = "footnoted_cell"
        elif role == "distribution_amount":
            match = _TABLE_AMOUNT.fullmatch(val)
            if not match or Decimal(match["amount"]) <= 0:
                errors[role] = "unsupported_cell_value"
                continue
            prefix, suffix = match["prefix"], match["suffix"]
            neighbor = by_col.get(cell["column_start"] - 1)
            currency_cell = cell
            if not prefix and not suffix and neighbor and neighbor is not cell and neighbor["span"] is not None:
                neighbor_role = slots.get(cell["column_start"] - 1)
                same_row = neighbor["row_start"] == row["index"] and neighbor["row_end"] == row["index"] + 1
                if (neighbor["text"].upper() in _STANDALONE_CURRENCY and same_row
                        and (not neighbor_role or neighbor_role[0] == role)
                        and not neighbor["has_footnote"] and not neighbor.get("grid_invalid")):
                    prefix = neighbor["text"]
                    currency_cell = neighbor
            tokens = {token.upper() for token in (prefix, suffix) if token and token != "$"}
            codes = {_CURRENCY_CODES.get(token, token) for token in tokens}
            fields[role] = {"value": Decimal(match["amount"]), "raw": match["amount"], "cell": cell, "header": header}
            if len(codes) > 1:
                errors["currency"] = "conflicting_currency_tokens"
            elif codes or prefix == "$":
                fields["currency"] = {"value": next(iter(codes)) if codes else "USD",
                                      "raw": suffix or prefix, "derived": not codes,
                                      "cell": currency_cell, "header": header}
        else:
            dates = date_window(val)
            if len(dates) != 1:
                errors[role] = "unsupported_cell_value"
            else:
                value, a, b = dates[0]
                fields[role] = {"value": value, "raw": val[a:b], "cell": cell, "header": header}
    return fields, errors


def dividend_table_rows(text, tables):
    """Return reviewable rows, including unresolved layouts and summary rows."""
    for table in tables:
        header_rows = []
        slots = {}
        started_body = False
        body_index = 0
        for row in table["rows"]:
            if not any(cell["text"] for cell in row["cells"]):
                continue
            # SEC exhibits often style their header with TD.
            roles_here = {_header_role(cell)[0] for cell in row["cells"]} - {None}
            semantic_header = len(roles_here) >= 2
            primary_headers = all(cell["tag"] == "th" and cell["scope"] not in {"row", "rowgroup"}
                                  for cell in row["cells"] if cell["text"])
            if row["section"] != "tfoot" and (row["section"] == "thead" or semantic_header or primary_headers):
                if started_body:
                    header_rows = []
                header_rows.append(row)
                slots, invalid = _header_columns(header_rows)
                started_body = False
                continue
            started_body = True
            roles = {role for role, _, _ in slots.values()}
            if "distribution_amount" not in roles or "record_date" not in roles:
                continue
            body_index += 1
            if not table["closed"]:
                fields, errors = {}, {"row": "unclosed_table"}
            elif invalid:
                fields, errors = {}, {"row": "invalid_header_geometry"}
            else:
                fields, errors = _row_fields(row, slots)
            spans = [c["span"] for c in row["cells"] if c["span"] is not None]
            span = [spans[0][0], spans[-1][1]] if spans else None
            header_starts = [h["span"][0] for _, _, h in slots.values() if h["span"] is not None]
            start = min(header_starts) if header_starts else 0
            context = text[max(0, start - 145):start].strip()
            yield {"table_index": table["index"], "row_index": body_index, "span": span,
                   "quote": text[slice(*span)] if span else "", "context": context, "cells": row["cells"],
                   "columns": {f"c{col + 1}": slot[2]["text"] for col, slot in slots.items()},
                   "per_share": any(per_share for _, per_share, _ in slots.values()),
                   "fields": fields, "errors": errors}
