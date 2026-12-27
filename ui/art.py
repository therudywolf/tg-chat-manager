# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Пиктограммы и иллюстрации для интерфейса. Рисуются с запасом для экранов HiDPI."""
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw

from ui.brand import folder_mark
from ui.theme import BLUE_TEXT, DANGER_TEXT, INK, SUCCESS, PURPLE_TEXT, TEXT_MUTED

_TONES = {
    "normal": INK, "muted": TEXT_MUTED, "white": ("#FFFFFF", "#FFFFFF"),
    "blue": BLUE_TEXT, "danger": DANGER_TEXT, "success": SUCCESS, "purple": PURPLE_TEXT,
    "nav": ("#C7D7EF", "#C7D7EF"), "ink": ("#01193D", "#01193D"),
}


def _glyph(name, color):
    image = Image.new("RGBA", (144, 144))
    draw = ImageDraw.Draw(image)

    def xy(values):
        return tuple(round(v * 6) for v in values)

    def line(*points):
        draw.line(xy(points), fill=color, width=11, joint="curve")

    def box(x1, y1, x2, y2, r=2):
        draw.rounded_rectangle(xy((x1, y1, x2, y2)), r * 6, outline=color, width=11)

    def circle(x, y, radius, solid=False):
        draw.ellipse(xy((x-radius, y-radius, x+radius, y+radius)),
                     fill=color if solid else None, outline=color, width=11)

    if name == "chats":
        line(6, 16, 3, 19, 3, 4, 17, 4, 17, 9)
        line(9, 10, 21, 10, 21, 21, 18, 18, 9, 18, 9, 10)
    elif name in ("export", "download"):
        line(3, 14, 3, 20, 21, 20, 21, 14)
        line(12, 3, 12, 15)
        line(6.5, 9.5, 12, 15, 17.5, 9.5)
    elif name in ("user", "members"):
        x = 9 if name == "members" else 12
        circle(x, 7.5, 4.5)
        draw.arc(xy((x-7, 14, x+7, 26)), 180, 360, fill=color, width=11)
        if name == "members":
            draw.arc(xy((11, 3, 20, 12)), 275, 80, fill=color, width=11)
            draw.arc(xy((9, 14, 23, 26)), 280, 360, fill=color, width=11)
    elif name in ("settings", "filter"):
        for y, x in [(5, 8), (12, 16), (19, 10)]:
            line(2, y, x-2.5, y)
            line(x+2.5, y, 22, y)
            circle(x, y, 2.8)
    elif name == "log":
        box(2, 4, 22, 20, 3)
        line(6, 9, 9, 12, 6, 15)
        line(12, 15, 18, 15)
    elif name == "search":
        circle(10, 10, 7.5)
        line(15, 15, 21, 21)
    elif name == "folder":
        line(2, 6, 2, 19, 22, 19, 22, 8, 12, 8, 9, 5, 2, 5, 2, 7)
        line(3, 11, 21, 11)
    elif name == "file":
        line(5, 3, 5, 21, 19, 21, 19, 8, 14, 3, 5, 3)
        line(13, 3, 13, 9, 19, 9)
        line(8, 13, 16, 13)
        line(8, 17, 14, 17)
    elif name in ("arrow", "back", "chevron", "logout"):
        if name == "logout":
            line(10, 3, 3, 3, 3, 21, 10, 21)
        if name != "chevron":
            line(8 if name == "logout" else 3, 12, 20, 12)
        if name == "chevron":
            line(9, 5, 16, 12, 9, 19)
        else:
            line(13, 5, 20, 12, 13, 19)
        if name == "back":
            image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    elif name == "close":
        line(5, 5, 19, 19)
        line(19, 5, 5, 19)
    elif name == "check":
        line(3, 12, 9, 18, 21, 5)
    elif name in ("plus", "minus"):
        line(4, 12, 20, 12)
        if name == "plus":
            line(12, 4, 12, 20)
    elif name == "pause":
        line(8, 4, 8, 20)
        line(16, 4, 16, 20)
    elif name == "stop":
        box(5, 5, 19, 19)
    elif name == "refresh":
        draw.arc(xy((3, 3, 21, 21)), -38, 265, color, 11)
        line(15, 8, 20, 8, 20, 3)
    elif name == "trash":
        line(3, 6, 21, 6)
        line(9, 6, 9, 3, 15, 3, 15, 6)
        line(5, 6, 6, 21, 18, 21, 19, 6)
        line(10, 10, 10, 17)
        line(14, 10, 14, 17)
    elif name == "warning":
        line(12, 3, 22, 21, 2, 21, 12, 3)
        line(12, 9, 12, 14)
        circle(12, 17, 1, True)
    elif name == "lock":
        box(4, 10, 20, 22, 3)
        draw.arc(xy((7, 2, 17, 14)), 175, 365, color, 11)
        line(12, 14, 12, 18)
    elif name == "shield":
        line(12, 2, 21, 6, 19, 16, 12, 22, 5, 16, 3, 6, 12, 2)
        line(8, 11, 11, 14, 16, 9)
    elif name == "send":
        line(2, 11, 21, 3, 17, 21, 11, 15, 2, 11)
        line(11, 15, 20, 4)
    elif name == "pin":
        circle(12, 9, 7)
        circle(12, 9, 2.5)
        line(6, 13, 12, 22, 18, 13)
    elif name == "eye":
        line(1, 12, 6, 7, 12, 5, 18, 7, 23, 12, 18, 17, 12, 19, 6, 17, 1, 12)
        circle(12, 12, 4)
    elif name in ("info", "clock"):
        circle(12, 12, 10)
        if name == "info":
            circle(12, 8, 1.15, True)
            line(12, 11, 12, 17)
        else:
            line(12, 6, 12, 12, 16, 15)
    elif name == "calendar":
        box(3, 5, 21, 21)
        line(3, 10, 21, 10)
        for x in (8, 16):
            line(x, 2, x, 8)
    elif name == "copy":
        box(8, 8, 21, 21)
        line(5, 16, 3, 16, 3, 3, 16, 3, 16, 5)
    elif name == "power":
        draw.arc(xy((3, 3, 21, 21)), -58, 238, color, 11)
        line(12, 1, 12, 12)
    elif name == "more":
        for x in (5, 12, 19):
            circle(x, 12, 1.7, True)
    else:
        raise ValueError(f"Unknown icon: {name}")
    return image


@lru_cache(maxsize=160)
def icon(name, size=18, tone="normal"):
    light, dark = _TONES[tone]
    return ctk.CTkImage(light_image=_glyph(name, light), dark_image=_glyph(name, dark), size=(size, size))


@lru_cache(maxsize=24)
def sheet(name="chats", size=54):
    """Сложенный лист с синей подложкой и знаком раздела."""
    im = Image.new("RGBA", (240, 240))
    d = ImageDraw.Draw(im)
    d.polygon([(7, 55), (161, 17), (205, 190), (49, 228)], fill="#225CEC")
    d.polygon([(30, 66), (152, 37), (182, 183), (62, 210)], fill="#88ACFF")
    d.polygon([(46, 26), (164, 26), (208, 68), (208, 208), (46, 208)], fill="#01193D")
    d.polygon([(46, 18), (164, 18), (204, 58), (204, 198), (46, 198)],
              fill="#FFFDF7", outline="#01193D", width=6)
    d.polygon([(163, 19), (163, 60), (204, 60)], fill="#ACC7FF", outline="#01193D", width=5)
    im.alpha_composite(_glyph(name, "#143567").resize((102, 102), Image.Resampling.LANCZOS), (72, 60))
    for x in range(133, 186, 18):
        d.line((x, 178, x + 10, 159), "#FF392F", width=8)
    return ctk.CTkImage(light_image=im, size=(size, size))


@lru_cache(maxsize=1)
def signature():
    """Три косых штриха на корешке папки."""
    im = folder_mark(180)
    return ctk.CTkImage(light_image=im, size=(38, 38))


@lru_cache(maxsize=4)
def empty_folder():
    """Пустая папка для старта поиска, без примеров переписки и личных данных."""
    im = Image.new("RGBA", (800, 432))
    d = ImageDraw.Draw(im)
    navy, blue, red = "#01193D", "#225CEC", "#FF392F"
    for x in range(48, 746, 28):
        for y in range(112, 374, 28):
            d.ellipse((x, y, x+5, y+5), fill="#7595CE")
    d.polygon([(115, 135), (318, 135), (350, 163), (644, 163), (644, 392), (115, 392)],
              fill=navy, outline=navy, width=9)
    d.polygon([(175, 86), (549, 15), (603, 69), (630, 298), (201, 358)],
              fill="#FFFDF7", outline=navy, width=8)
    d.polygon([(549, 15), (557, 80), (603, 69)], fill="#B2D3FF", outline=navy, width=6)
    for i, color in enumerate([navy, red, blue]):
        x, y = 241 + 10*i, 129 + 57*i
        d.ellipse((x, y, x+30, y+30), fill=color)
        d.line((x+55, y+8, x+238, y-28), color, 9)
        d.line((x+59, y+27, x+169, y+6), color, 5)
    d.polygon([(113, 246), (312, 246), (349, 218), (679, 218), (627, 394), (119, 394)],
              fill=blue, outline=navy, width=8)
    for x in range(155, 227, 24):
        d.line((x, 352, x+16, 316), "#FFFDF7", width=10)
    d.ellipse((489, 168, 650, 329), fill="#BDD6FF", outline=navy, width=14)
    d.line((627, 305, 716, 395), navy, width=32)
    d.line((628, 307, 712, 389), red, width=17)
    d.arc((516, 196, 625, 301), 195, 273, "#FFFFFF", 10)
    return ctk.CTkImage(light_image=im, size=(172, 93))
