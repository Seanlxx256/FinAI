"""Ground cash distributions whose terms span adjacent sentences or schedule rows."""

from decimal import Decimal
import re

from ..extract import DATE_FRAG, NON_COMMON_RX
from ..textutil import date_window, parse_date

_LABEL = r"(?:(?:regular|ordinary|quarterly|monthly|annual|special|supplemental|cash)\s+){1,4}dividend"
_RATE = r"(?:US\$|USD\s+|\$)\s*\d+(?:\.\d+)?\s+per\s+(?:common\s+)?share"
_DECLARATION = re.compile(
    rf"\b(?:the\s+)?board (?:also )?(?:declared|authorized|approved) (?:a|an) "
    rf"(?P<rate>{_RATE}) (?P<label>{_LABEL}) to be paid to (?:share|stock)holders "
    rf"of record (?:at the close of business )?(?:on|as of) (?P<record>{DATE_FRAG})\.", re.I)
_SHARED_PAY = re.compile(
    rf"\s*Both (?:the )?(?P<one>{_RATE}) (?P<label_one>{_LABEL}) and "
    rf"(?:the )?(?P<two>{_RATE}) (?P<label_two>{_LABEL})"
    rf"(?: \((?P<total>{_RATE}) (?:in total|combined)\))? are payable on (?P<pay>{DATE_FRAG})\b", re.I)

_EQUAL_INSTALLMENTS = re.compile(
    rf"\b(?:board(?: of directors)?\s+(?:today\s+)?(?:declared|approved)) (?:a|its) cash dividend of "
    rf"(?P<total>{_RATE})\.(?: This represents (?:[^.]|\.(?=\d)){{1,190}}\.)?"
    rf" The dividend will be paid in (?P<count>two|three|four|[2-9]) (?:equal )?installments of "
    rf"(?P<rate>{_RATE}),? (?:according to|on) (?:the )?following (?:record and (?:payment|payable) dates|schedule):",
    re.I)
_POST_SPLIT = re.compile(
    rf"\bboard(?: of directors)?\s+(?:has\s+)?(?:declared|approved) "
    rf"(?:the|a) (?P<period>(?:[\w-]+\s+){{0,7}})(?:cash )?dividend on (?:its|the company[’']s) common stock "
    rf"(?:of|in the amount of) (?P<before>{_RATE}) "
    rf"\((?:or )?(?P<after>{_RATE}) post[- ]split\) "
    rf"(?:payable|to be paid) on (?P<pay>{DATE_FRAG}) to (?:share|stock)holders of record "
    rf"(?:at the close of business )?(?:on|as of) (?P<record>{DATE_FRAG})\b", re.I)
_RATIO_VALUES = {"two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}
_SPLIT_RATIO = re.compile(r"\b(?P<new>two|three|four|five|ten|[2-9]\d*|1\d+)\s*[- ]for[- ]"
                          r"(?:one|1) (?:forward )?stock split\b", re.I)
_SPLIT_SCHEDULE = re.compile(
    rf"\b(?:additional|new|split) shares (?:will be|are scheduled to be) distributed on (?P<d>{DATE_FRAG})\b", re.I)
_UNSAFE = re.compile(r"\b(?:conditional|subject to|pending|cancell?ed|rescinded|withdrawn|reiterat\w*|not)\b", re.I)
_AMOUNT = re.compile(r"\d+(?:\.\d+)?")
_MEETING = re.compile(rf"\bat (?:its|the) (?:quarterly )?meeting of the board(?: of directors)?,?"
                      rf" held on (?P<d>{DATE_FRAG}),?\s*$", re.I)
_CADENCE = re.compile(r"\b(quarterly|monthly|annual)\b", re.I)
_QUARTER = re.compile(r"\b(?:first|second|third|fourth)[ -]quarter\b", re.I)


def _amount(match):
    return Decimal(_AMOUNT.search(match).group())


def _pin(value, span):
    return str(value), list(span)


def _day(match, group, publication):
    value = parse_date(match[group])
    return value if value and publication <= value else None


def _field(match, group, value=None):
    return _pin(match[group] if value is None else value, match.span(group))


def _prepared(text, start, end, fields, *, group=None):
    return {"text": text[start:end], "start": start, "schedule_fields": fields,
            "declaration_span": group or [start, end]}


def _safe(text, start, end):
    # Only the nearby context can qualify the declaration. The rest of the
    # release can discuss unrelated pending actions.
    context = text[max(0, start - 85):min(end + 90, len(text))]
    return not (_UNSAFE.search(context) or NON_COMMON_RX.search(context))


def _shared_payments(text, publication):
    for first in _DECLARATION.finditer(text):
        second = _DECLARATION.match(text, first.end() + 1)
        shared = _SHARED_PAY.match(text, second.end()) if second else None
        if not shared or not _safe(text, first.start(), shared.end()):
            continue
        declarations = (first, second)
        rates = tuple(_amount(item["rate"]) for item in declarations)
        if (rates[0] == rates[1] or any(item["label"].casefold() != shared["label_" + name].casefold()
                                         or rate != _amount(shared[name])
                                         for item, rate, name in zip(declarations, rates, ("one", "two")))
                or shared["total"] and _amount(shared["total"]) != sum(rates)):
            continue
        pay = _day(shared, "pay", publication)
        records = [_day(item, "record", publication) for item in declarations]
        if not pay or any(not day or day > pay for day in records):
            continue
        meeting = _MEETING.search(text, max(0, first.start() - 160), first.start())
        approved = parse_date(meeting["d"]) if meeting else None
        for item, rate, record in zip(declarations, rates, records):
            fields = {"amount": _field(item, "rate", rate), "record_date": _field(item, "record", record),
                      "pay_date": _field(shared, "pay", pay)}
            if approved and approved <= publication:
                fields["board_approval_date"] = _field(meeting, "d", approved)
            if cadence := _CADENCE.search(item["label"]):
                fields["cadence"] = _field(item, "label", cadence[1].lower())
            yield _prepared(text, item.start(), item.end(), fields,
                            group=[first.start(), shared.end()])


def _schedule_cell(cell, row, column):
    return (cell["span"] is not None and not (cell["has_footnote"] or cell.get("nested") or cell.get("grid_invalid"))
            and (cell["column_start"], cell["column_end"]) == (column, column + 1)
            and (cell["row_start"], cell["row_end"]) == (row, row + 1))


def _installments(text, tables, publication):
    for match in _EQUAL_INSTALLMENTS.finditer(text):
        count = {"two": 2, "three": 3, "four": 4}.get(match["count"].lower(), match["count"])
        count = int(count)
        rate = _amount(match["rate"])
        if count * rate != _amount(match["total"]):
            continue
        for table in tables:
            if not table["closed"] or len(table["rows"]) != count + 1:
                continue
            header, *body = table["rows"]
            headers = header["cells"]
            labels = [re.sub(r"[^a-z]", "", c["text"].lower()) for c in headers]
            if (len(headers) != 2 or header["grid_errors"] or any(
                    not _schedule_cell(cell, header["index"], index) for index, cell in enumerate(headers))
                    or labels[0] not in {"recorddate", "recorddates"}
                    or labels[1] not in {"paymentdate", "paymentdates", "payabledate", "payabledates"}):
                continue
            gap = text[match.end():headers[0]["span"][0]]
            if not 0 <= headers[0]["span"][0] - match.end() <= 70 or gap.strip():
                continue
            rows = []
            for row in body:
                cells = row["cells"]
                if (len(cells) != 2 or row["grid_errors"] or row.get("carried_cells")
                        or any(not _schedule_cell(cell, row["index"], index) for index, cell in enumerate(cells))):
                    break
                dates = [date_window(c["text"]) for c in cells]
                if any(len(parts) != 1 or parts[0][1:] != (0, len(cell["text"]))
                       for cell, parts in zip(cells, dates)):
                    break
                record, pay = [parts[0][0] for parts in dates]
                if not publication <= record <= pay or rows and record <= rows[-1][0]:
                    break
                rows.append((record, pay, cells))
            if len(rows) != count or not _safe(text, match.start(), rows[-1][2][-1]["span"][1]):
                continue
            group = [match.start(), match.end()]
            for index, (record, pay, cells) in enumerate(rows, 1):
                start, end = cells[0]["span"][0], cells[-1]["span"][1]
                fields = {"amount": _field(match, "rate", rate), "record_date": _pin(record, cells[0]["span"]),
                          "pay_date": _pin(pay, cells[1]["span"]), "installment_number": _pin(index, [start, end]),
                          "installment_count": _field(match, "count", count),
                          "declaration_total_per_share": _field(match, "total", _amount(match["total"]))}
                yield _prepared(text, start, end, fields, group=group)


def _post_split_rates(text, publication):
    for match in _POST_SPLIT.finditer(text):
        record, pay = (_day(match, role, publication) for role in ("record", "pay"))
        context_start = max(0, match.start() - 1200)
        preceding = text[context_start:match.start()]
        schedules = list(_SPLIT_SCHEDULE.finditer(preceding))
        ratios = {hit["new"].lower() for hit in _SPLIT_RATIO.finditer(preceding)}
        if (not record or not pay or pay < record or len(schedules) != 1 or len(ratios) != 1
                or _UNSAFE.search(preceding[schedules[0].start():]) or not _safe(text, match.start(), match.end())):
            continue
        distribution = parse_date(schedules[0]["d"])
        if not distribution or not publication <= distribution < record:
            continue
        before, after = (_amount(match[field]) for field in ("before", "after"))
        token = ratios.pop()
        ratio = _RATIO_VALUES[token] if token in _RATIO_VALUES else int(token)
        if before != ratio * after:
            continue
        fields = {"amount": _field(match, "after", after), "record_date": _field(match, "record", record),
                  "pay_date": _field(match, "pay", pay),
                  "amount_basis": _pin("post_split", [match.start("after"), match.end()]),
                  "pre_split_amount_per_share": _field(match, "before", before)}
        if period := _CADENCE.search(match["period"]):
            fields["cadence"] = _field(match, "period", period[1].lower())
        elif _QUARTER.search(match["period"]):
            fields["cadence"] = _field(match, "period", "quarterly")
        yield _prepared(text, match.start(), match.end(), fields)


def schedule_rows(text, tables, published_at):
    """Emit bounded source rows with exact spans from supported declaration shapes."""
    publication = parse_date((published_at or "")[:10])
    if not publication:
        return
    yield from _shared_payments(text, publication)
    yield from _installments(text, tables, publication)
    yield from _post_split_rates(text, publication)
