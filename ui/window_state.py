# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Размер окна и представления аккаунтов. Здесь нет ключей, паролей и отметок для удаления."""
import json
import os
import re
import sys
from pathlib import Path

import customtkinter as ctk

MIN_WIDTH = 1180
MIN_HEIGHT = 680


def fit_display(width, height, dpi):
    """Физические размеры рабочей области без панели задач. Учесть заголовок и рамку."""
    width = max(1, width - round(18 * dpi))
    height = max(1, height - round(42 * dpi))
    scale = min(dpi, width / MIN_WIDTH, height / MIN_HEIGHT)
    return scale, max(MIN_WIDTH, int(width / scale)), max(MIN_HEIGHT, int(height / scale))


def configure_display(root):
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    if sys.platform == "win32":
        import ctypes
        from ctypes.wintypes import RECT
        area = RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0):
            w, h = area.right - area.left, area.bottom - area.top
    dpi = root._get_window_scaling()
    scale, max_w, max_h = fit_display(w, h, dpi)
    if scale < dpi:
        # Коэффициенты относятся только к этому процессу. Масштаб Windows не меняется.
        ratio = scale / dpi
        ctk.set_widget_scaling(ctk.ScalingTracker.widget_scaling * ratio)
        ctk.set_window_scaling(ctk.ScalingTracker.window_scaling * ratio)
    return max_w, max_h


def fit_geometry(value, limits):
    match = re.fullmatch(r"(\d+)x(\d+)((?:[+-]\d+){2})?", value)
    if not match:
        return None
    w, h = int(match[1]), int(match[2])
    if w < 200 or h < 200:
        return None
    new_w = max(MIN_WIDTH, min(w, limits[0]))
    new_h = max(MIN_HEIGHT, min(h, limits[1]))
    # При переносе на меньший экран старое смещение может спрятать нижние кнопки.
    offset = match[3] if w == new_w and h == new_h else None
    return f"{new_w}x{new_h}{offset or ''}"


def read_window(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_window(path, geometry, views, private):
    file = Path(path)
    tmp = file.with_suffix(".json.tmp")
    data = read_window(file)
    data.update(geometry=geometry, views=views, privacy=private)
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, file)
