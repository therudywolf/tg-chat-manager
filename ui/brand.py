# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Общий знак в навигации, трее и на значке Windows."""
from PIL import Image, ImageDraw


def folder_mark(size):
    scale = 4 * size / 180
    im = Image.new("RGBA", (4 * size, 4 * size))
    draw = ImageDraw.Draw(im)

    def shape(points, color):
        draw.polygon([(round(x * scale), round(y * scale)) for x, y in points], fill=color)

    shape([(7, 18), (77, 18), (96, 38), (170, 38), (170, 162), (7, 162)], "#225CEC")
    for x, color in ((25, "#FFFDF7"), (61, "#FFFDF7"), (97, "#FF6357")):
        shape([(x, 132), (x + 23, 132), (x + 52, 69), (x + 29, 69)], color)
    return im.resize((size, size), Image.Resampling.LANCZOS)
