#!/usr/bin/env python3
"""Render the CA daily-search architecture diagrams as PNG files."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

TITLE = (30, 41, 59)
BODY = (51, 65, 85)
MUTED = (100, 116, 139)
BG = (248, 250, 252)
ARROW = (71, 85, 105)


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def wrap(draw, text, max_width, fnt):
    lines = []
    for raw in str(text).split("\n"):
        line = ""
        for ch in raw:
            trial = line + ch
            if draw.textlength(trial, font=fnt) <= max_width:
                line = trial
            else:
                if line:
                    lines.append(line)
                line = ch
        lines.append(line)
    return lines


def box(draw, xy, title, body, fill, border, title_size=23, body_size=17):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle(xy, radius=16, fill=fill, outline=border, width=3)
    tf = font(title_size, True)
    bf = font(body_size, False)
    # Title centered near the top.
    draw.text(((x1 + x2) / 2, y1 + 16), title, font=tf, fill=TITLE, anchor="ma")
    title_h = 34
    body_text = str(body) if body else ""
    if body_text:
        lines = wrap(draw, body_text, (x2 - x1) - 34, bf)
        draw.multiline_text(
            (x1 + 17, y1 + 16 + title_h + 10),
            "\n".join(lines),
            font=bf,
            fill=BODY,
            spacing=5,
        )


def arrow(draw, start, end, color=ARROW, width=4, head=15):
    x1, y1 = start
    x2, y2 = end
    draw.line((x1, y1, x2, y2), fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    left = (x2 - head * math.cos(angle) + head * 0.55 * math.sin(angle),
            y2 - head * math.sin(angle) - head * 0.55 * math.cos(angle))
    right = (x2 - head * math.cos(angle) - head * 0.55 * math.sin(angle),
             y2 - head * math.sin(angle) + head * 0.55 * math.cos(angle))
    draw.polygon([(x2, y2), left, right], fill=color)


def header(draw, title, subtitle, width):
    draw.text((60, 38), title, font=font(42, True), fill=TITLE)
    draw.text((60, 97), subtitle, font=font(20), fill=MUTED)
    draw.line((60, 135, width - 60, 135), fill=(203, 213, 225), width=2)


def main_diagram():
    W, H = 1800, 1580
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    header(d, "Corporate Actions 每日搜寻与状态架构",
           "每日公告字段快照 + 最新 ticker × action_type 状态；证据、验证、就绪与覆盖四维分离", W)

    # Inputs
    sources = [
        (60, "SEC EDGAR", "8-K · 10-Q · 10-K\nDEF 14A · S-4 · SC TO\nForm 25 · 6-K", (224, 242, 254), (2, 132, 199)),
        (480, "Issuer IR / Q4", "official releases\nIR calendars\nissuer notices", (224, 242, 254), (2, 132, 199)),
        (900, "Exchange / regulator", "exchange notices\nofficial calendars\nexchange-rule derived dates", (224, 242, 254), (2, 132, 199)),
        (1320, "Discovery leads", "PR wires / web search\nlead only\nmust verify with official source", (241, 245, 249), (100, 116, 139)),
    ]
    for x, title, body, fill, border in sources:
        box(d, (x, 165, x + 390, 310), title, body, fill, border, title_size=22, body_size=15)
        d.line((x + 195, 310, x + 195, 320), fill=ARROW, width=4)

    # Coverage gate
    box(d, (60, 320, 1710, 450), "Coverage gate  —  ticker × CA type × required source",
        "all tickers × 11 CA types; record source attempts, coverage, errors\n"
        "NO_CA may be asserted only when required coverage is COMPLETE; an empty search result alone is not NO_CA",
        (237, 233, 254), (124, 58, 237), title_size=25, body_size=17)
    arrow(d, (885, 450), (885, 475))

    # Daily sweep
    box(d, (420, 475, 1350, 560), "Daily sweep",
        "incremental fetch of new / updated official documents; diff by accession · URL · sha256",
        (219, 234, 254), (37, 99, 235), title_size=24, body_size=16)
    arrow(d, (885, 560), (885, 585))

    # Evidence
    box(d, (260, 585, 1510, 700), "Evidence & event model",
        "observed_fields  ·  field_status = present / not_disclosed_at_announcement / found_later / not_found_in_source / blocked\n"
        "event_version  ·  source_url  ·  source_published_at  ·  field_as_of  ·  sha256",
        (220, 252, 231), (22, 163, 74), title_size=25, body_size=16)
    arrow(d, (885, 700), (885, 720))

    # State evaluator
    box(d, (60, 720, 1710, 940), "State evaluator  —  orthogonal dimensions",
        "", (255, 247, 237), (234, 88, 12), title_size=25)
    cols = [
        ("event_state", "NONE / UNKNOWN / POSSIBLE /\nANNOUNCED / EFFECTIVE /\nCOMPLETED / CANCELLED", (239, 246, 255), (59, 130, 246)),
        ("verification_state", "VERIFIED /\nINDICATIVE /\nBLOCKED", (254, 242, 242), (220, 38, 38)),
        ("readiness_state", "READY /\nPARTIAL /\nNOT_READY", (240, 253, 244), (22, 163, 74)),
        ("coverage_state", "COMPLETE / PARTIAL /\nUNAVAILABLE / NOT_RUN", (249, 250, 251), (100, 116, 139)),
    ]
    for i, (name, values, fill, border) in enumerate(cols):
        x = 85 + i * 410
        d.rounded_rectangle((x, 765, x + 380, 925), radius=12, fill=fill, outline=border, width=2)
        d.text((x + 190, 780), name, font=font(19, True), fill=TITLE, anchor="ma")
        d.multiline_text((x + 16, 820), values, font=font(16), fill=BODY, spacing=3)

    # Branch outcomes
    branch_y = 975
    branch_h = 140
    branches = [
        (60, "NO_CA", "coverage COMPLETE + no event\nas-of snapshot only", (243, 244, 246), (107, 114, 128)),
        (475, "VERIFIED / PARTIAL", "official event confirmed\ncritical fields or T missing\nnot auto-adjustable", (254, 243, 199), (217, 119, 6)),
        (890, "VERIFIED / READY", "event confirmed\ncritical fields + T known\nno open blocker", (220, 252, 231), (22, 163, 74)),
        (1305, "BLOCKED", "required source failed\nor coverage incomplete\nevent unknown — not NO_CA", (254, 226, 226), (220, 38, 38)),
    ]
    for x, title, body, fill, border in branches:
        box(d, (x, branch_y, x + 395, branch_y + branch_h), title, body, fill, border, title_size=22, body_size=16)
    # Fan out from evaluator.
    for x in (257, 672, 1087, 1502):
        arrow(d, (885, 940), (x, branch_y))

    # Latest materialized view
    box(d, (300, 1160, 1500, 1270), "Latest CA status + append-only history",
        "one latest message per ticker × action_type; event detail when present\n"
        "new document → new event_version → recompute → material change / deadline alert",
        (224, 231, 255), (79, 70, 229), title_size=25, body_size=17)
    for x in (257, 672, 1087, 1502):
        arrow(d, (x, branch_y + branch_h), (x, 1160))

    # Footer notes
    d.rounded_rectangle((60, 1310, 1710, 1435), radius=14, fill=(255, 255, 255), outline=(148, 163, 184), width=2)
    d.text((85, 1328), "READY = VERIFIED + execution-critical fields + price_adjustment_date known + no unresolved blocker",
           font=font(22, True), fill=TITLE)
    d.text((85, 1370), "Auto gate: only VERIFIED + READY.   NO_CA requires coverage COMPLETE; BLOCKED means coverage is not complete.",
           font=font(19), fill=BODY)
    d.text((85, 1475), "field_status ≠ event status.  A field absent from the first announcement is not a failed search.",
           font=font(18), fill=MUTED)

    path = OUT / "ca-daily-architecture-20261215.png"
    im.save(path)
    return path


def timeline_diagram():
    W, H = 1750, 1280
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    header(d, "Human review, deadlines, blockers",
           "T = price_adjustment_date · split: legal/trading effective · dividend: ex-date · spin-off: distribution · merger: completion · rights: ex-rights", W)

    # T known? and date-missing branch
    box(d, (70, 190, 420, 320), "T known?", "estimated or confirmed official date\notherwise DATE_MISSING", (239, 246, 255), (59, 130, 246), title_size=24, body_size=15)
    d.line((420, 255, 770, 255, 770, 520), fill=ARROW, width=4)
    arrow(d, (770, 500), (770, 530))
    d.text((440, 235), "YES", font=font(17, True), fill=(22, 163, 74))
    arrow(d, (245, 320), (245, 365))
    d.text((260, 330), "NO", font=font(17, True), fill=(220, 38, 38))
    box(d, (70, 365, 700, 490), "DATE_MISSING queue",
        "event ANNOUNCED and date missing ≥ 2 business days\nhuman review + daily recheck\nwhen official date appears → recalculate T-3 / T-1",
        (254, 243, 199), (217, 119, 6), title_size=23, body_size=16)

    # Timeline
    d.rounded_rectangle((40, 530, 1710, 860), radius=16, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    d.text((70, 550), "If T is known: review window", font=font(24, True), fill=TITLE)
    line_y = 635
    d.line((150, line_y, 1600, line_y), fill=(71, 85, 105), width=5)
    points = [
        (360, "T-3", "auto priority alert\nif READY = false", (254, 243, 199), (217, 119, 6)),
        (800, "T-1", "mandatory human review\nif READY = false; auto gate closed", (254, 226, 226), (220, 38, 38)),
        (1280, "T", "incident if READY = false\nblock auto price adjustment", (254, 226, 226), (220, 38, 38)),
    ]
    for x, label, body, fill, border in points:
        d.ellipse((x - 12, line_y - 12, x + 12, line_y + 12), fill=border)
        d.text((x, line_y - 53), label, font=font(26, True), fill=TITLE, anchor="ma")
        box(d, (x - 210, 710, x + 210, 840), label + " review", body, fill, border, title_size=21, body_size=15)
        arrow(d, (x, line_y + 12), (x, 710))

    # Blocked / no CA rules
    box(d, (70, 900, 850, 1085), "Coverage BLOCKED",
        "2 consecutive sweeps → manual queue\nwithin 3 business days of T → immediate review\nchronic source issue → source incident + weekly review\nnever classify as NO_CA",
        (254, 226, 226), (220, 38, 38), title_size=24, body_size=18)
    box(d, (940, 900, 1670, 1085), "NO_CA",
        "coverage COMPLETE + no event\nas-of snapshot, not a permanent fact\nnext scheduled sweep; no human review",
        (243, 244, 246), (107, 114, 128), title_size=24, body_size=18)

    # Status transition note
    box(d, (300, 1130, 1450, 1220), "On every new official document: append event_version → re-evaluate state → update latest → alert only on material change",
        "READY = VERIFIED + execution-critical fields + T known + no unresolved blocker",
        (240, 253, 244), (22, 163, 74), title_size=18, body_size=17)
    d.text((70, 1250), "Auto gate: only VERIFIED + READY.  NO_CA requires coverage COMPLETE; BLOCKED means coverage is not complete.",
           font=font(18), fill=MUTED)
    path = OUT / "ca-deadline-review-20261215.png"
    im.save(path)
    return path


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    print(main_diagram())
    print(timeline_diagram())
