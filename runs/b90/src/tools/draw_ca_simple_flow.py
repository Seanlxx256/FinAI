#!/usr/bin/env python3
"""One-page, human-readable CA daily-search flowchart."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "ca-simple-flow-20261215.png"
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


def box(draw, xy, title, body, fill, border, title_size=24, body_size=17):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle(xy, radius=18, fill=fill, outline=border, width=3)
    tf = font(title_size, True)
    bf = font(body_size)
    draw.text(((x1 + x2) / 2, y1 + 16), title, font=tf, fill=TITLE, anchor="ma")
    if body:
        lines = wrap(draw, body, (x2 - x1) - 36, bf)
        draw.multiline_text((x1 + 18, y1 + 58), "\n".join(lines), font=bf, fill=BODY, spacing=4)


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


W, H = 1700, 1370
im = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(im)
d.text((55, 35), "CA 每日搜寻 — 一页版流程", font=font(42, True), fill=TITLE)
d.text((55, 94), "先确认事件，再确认能不能自动处理；字段没披露不是搜索失败", font=font(21), fill=MUTED)
d.line((55, 135, W - 55, 135), fill=(203, 213, 225), width=2)

# Main pipeline
box(d, (430, 165, 1270, 255), "每天搜索",
    "SEC / EDGAR · 发行人 IR / Q4 · 交易所；覆盖所有 ticker × CA type",
    (224, 242, 254), (2, 132, 199), title_size=25, body_size=17)
arrow(d, (850, 255), (850, 285))
box(d, (430, 285, 1270, 390), "保存今天的快照",
    "公告里实际写了什么就保存什么；字段为空 = 未披露，不等于没搜到",
    (220, 252, 231), (22, 163, 74), title_size=25, body_size=17)
arrow(d, (850, 390), (850, 425))

# Gate 1: coverage
box(d, (500, 425, 1200, 525), "① 来源都查全了吗？",
    "该 ticker × CA 类型的 required sources 是否全部成功检查",
    (237, 233, 254), (124, 58, 237), title_size=25, body_size=16)
box(d, (1285, 415, 1650, 545), "BLOCKED",
    "来源不可用/不完整\n不能当“没有 CA”\n已有官方事件时只记 coverage=PARTIAL",
    (254, 226, 226), (220, 38, 38), title_size=25, body_size=15)
arrow(d, (1200, 475), (1285, 475))
d.text((1227, 445), "否", font=font(20, True), fill=(220, 38, 38))
arrow(d, (850, 525), (850, 555))
d.text((868, 532), "是", font=font(20, True), fill=(22, 163, 74))

# Gate 2: event candidate
box(d, (500, 555, 1200, 655), "② 发现 CA 候选了吗？",
    "官方文件、公告、交易所通知，或只有 PR wire / web 线索",
    (237, 233, 254), (124, 58, 237), title_size=25, body_size=16)
box(d, (60, 550, 420, 670), "NO_CA",
    "覆盖完整 + 没有事件\n仅代表截止本次搜索",
    (243, 244, 246), (107, 114, 128), title_size=25, body_size=16)
arrow(d, (500, 605), (420, 605))
d.text((450, 575), "否", font=font(20, True), fill=(100, 116, 139))
arrow(d, (850, 655), (850, 685))
d.text((868, 662), "是", font=font(20, True), fill=(22, 163, 74))

# Gate 3: official confirmation
box(d, (500, 685, 1200, 785), "③ 官方原文确认了吗？",
    "必须看 Tier 1 官方来源：SEC、发行人官网/IR、交易所/监管通知",
    (237, 233, 254), (124, 58, 237), title_size=25, body_size=16)
box(d, (1285, 680, 1650, 800), "INDICATIVE",
    "只有线索/模糊提及\n继续等官方确认",
    (254, 243, 199), (217, 119, 6), title_size=25, body_size=15)
arrow(d, (1200, 735), (1285, 735))
d.text((1227, 705), "否", font=font(20, True), fill=(217, 119, 6))
arrow(d, (850, 785), (850, 815))
d.text((868, 792), "是 → VERIFIED", font=font(19, True), fill=(22, 163, 74))

# Gate 4: readiness
box(d, (500, 815, 1200, 920), "④ 调价关键字段和 T 齐了吗？",
    "ratio/amount、record、distribution、effective/ex-date 等；T 是实际调价日",
    (237, 233, 254), (124, 58, 237), title_size=25, body_size=15)
# READY / PARTIAL
box(d, (70, 975, 650, 1115), "READY",
    "事件已确认 + 关键字段齐全 + T 已知 + 无 blocker\n→ 可以自动处理 / 调价",
    (220, 252, 231), (22, 163, 74), title_size=26, body_size=17)
box(d, (880, 975, 1630, 1115), "PARTIAL",
    "事件已确认，但字段或 T 还没披露（不是 BLOCKED）\n→ T-3 预警；T-1 仍未 READY 人工复核\n→ T 未知进入 DATE_MISSING 队列",
    (254, 243, 199), (217, 119, 6), title_size=26, body_size=17)
arrow(d, (680, 920), (360, 975))
d.text((545, 935), "是", font=font(20, True), fill=(22, 163, 74))
arrow(d, (1040, 920), (1240, 975))
d.text((1085, 935), "否", font=font(20, True), fill=(217, 119, 6))

# Footer highlights
d.rounded_rectangle((70, 1150, 1630, 1315), radius=16, fill=(255, 255, 255), outline=(148, 163, 184), width=2)
d.text((95, 1168), "记住三句话", font=font(22, True), fill=TITLE)
d.text((95, 1205), "字段没披露 ≠ BLOCKED；不是所有缺失都要人工介入", font=font(19), fill=BODY)
d.text((95, 1238), "BLOCKED ≠ NO_CA；来源不可用时，不能下“没有 CA”的结论", font=font(19), fill=BODY)
d.text((95, 1271), "只有 VERIFIED + READY 才能自动调价；T-1 仍未 READY 必须人工", font=font(19, True), fill=TITLE)

im.save(OUT)
print(OUT)
