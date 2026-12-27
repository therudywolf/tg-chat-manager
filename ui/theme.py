# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Типографика и цвета TG Chat Manager. В парах сначала светлая тема, затем тёмная."""
import sys

import customtkinter as ctk

FONT_FAMILY = "Segoe UI Variable" if sys.platform == "win32" else "DejaVu Sans"
PAD, PAD_SM = 16, 8
RADIUS, BTN_RADIUS = 12, 8
SIDEBAR_WIDTH = 242
SCROLLBAR_GUTTER = 17

# Бумага, чернила и синий из оформления проекта. Красный зарезервирован для риска.
CANVAS_BG = ("#F2F5FB", "#0A1426")
SURFACE = ("#FFFFFF", "#121F35")
PANEL_BG = SURFACE
BORDER = ("#D8E0EE", "#2B3D59")
INK = ("#01193D", "#F5F8FF")
TEXT_MUTED = ("#4B607D", "#B0C1DC")
SUCCESS = ("#086952", "#63E0BA")
BLUE_TEXT = ("#174ACE", "#8BB4FF")
PURPLE_TEXT = ("#6635B5", "#C6AAFF")
SOFT_BLUE = ("#E4EDFF", "#1D3969")
ACCENT = "#225CEC"
ACCENT_HOVER = "#1746C7"
ACCENT_MUTED = ("#DCE6FA", "#253D65")
ACCENT_MUTED_TEXT = ("#435982", "#B1C9F0")
DANGER = ("#BC2636", "#BD2C43")
DANGER_HOVER = ("#A01A2B", "#A21E34")
DANGER_TEXT = ("#A82238", "#FF9EAD")
DANGER_SOFT = ("#FFE8ED", "#462237")
BTN_TEXT_DISABLED_ON_DANGER = ("#FFE6EA", "#FFE6EA")

SIDEBAR_BG = ("#01193D", "#081123")
SIDEBAR_BORDER = ("#123768", "#243350")
NAV_INK = "#C7D7EF"
NAV_MUTED = "#9EB4D2"
CARD_BG = SURFACE
SCROLL_FRAME_BG = SURFACE
ROW_BG = ("#F6F8FD", "#17273F")
ROW_HOVER = ("#EAF1FE", "#213653")
ACTIVE_BG = ACCENT

BTN_TEXT = INK
BTN_TEXT_ON_COLOR = ("#FFFFFF", "#FFFFFF")
BTN_TEXT_DISABLED = ("#586B88", "#9BB0CB")
BTN_TEXT_ON_TERTIARY = INK
BTN_SECONDARY = ("#E7EDF8", "#233754")
BTN_SECONDARY_HOVER = ("#D5E1F7", "#304A72")
BTN_SECONDARY_DANGER = DANGER_SOFT
BTN_QUIET = ("#F0F4FA", "#1A2C47")
BTN_QUIET_HOVER = BTN_SECONDARY_HOVER
BTN_TERTIARY = BTN_QUIET
BTN_TERTIARY_HOVER = BTN_QUIET_HOVER
BTN_NAV = SIDEBAR_BG
BTN_NAV_HOVER = ("#14366A", "#172B4C")
BTN_SECTION = BTN_QUIET
BTN_SECTION_HOVER = BTN_QUIET_HOVER
SEGMENT_SELECTED = ACCENT
SEGMENT_SELECTED_HOVER = ACCENT_HOVER
SEGMENT_UNSELECTED = ("#233C62", "#243654")
SEGMENT_UNSELECTED_HOVER = ("#304D77", "#304A72")
SEGMENT_BG = SEGMENT_UNSELECTED

_DEFAULT_APPEARANCE = "dark"


def set_theme(mode: str = "dark"):
    mode = str(mode).lower()
    ctk.set_appearance_mode(mode if mode in {"dark", "light", "system"} else _DEFAULT_APPEARANCE)


def get_current_theme() -> str:
    return ctk.get_appearance_mode().lower()


def font(size: int = 14, weight: str = "normal"):
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)


def _button(bg, hover, text, disabled, extra):
    return {"fg_color": bg, "hover_color": hover, "text_color": text,
            "text_color_disabled": disabled, **extra}


def secondary_style(**extra):
    return _button(BTN_SECONDARY, BTN_SECONDARY_HOVER, INK, BTN_TEXT_DISABLED, extra)


def quiet_style(**extra):
    return _button(BTN_QUIET, BTN_QUIET_HOVER, INK, BTN_TEXT_DISABLED, extra)


def tertiary_style(**extra):
    return _button(BTN_TERTIARY, BTN_TERTIARY_HOVER, INK, BTN_TEXT_DISABLED, extra)


def danger_style(**extra):
    return _button(DANGER, DANGER_HOVER, BTN_TEXT_ON_COLOR, BTN_TEXT_DISABLED_ON_DANGER, extra)


def pause_style(**extra):
    return secondary_style(**extra)


def accent_style(**extra):
    return _button(ACCENT, ACCENT_HOVER, BTN_TEXT_ON_COLOR, "#E4ECFF", extra)


def segment_style():
    return {
        "selected_color": SEGMENT_SELECTED, "selected_hover_color": SEGMENT_SELECTED_HOVER,
        "unselected_color": SEGMENT_UNSELECTED, "unselected_hover_color": SEGMENT_UNSELECTED_HOVER,
        "fg_color": SEGMENT_BG, "text_color": BTN_TEXT_ON_COLOR,
    }


def _install_palette():
    ctk.set_default_color_theme("dark-blue")
    theme = ctk.ThemeManager.theme
    for name in ("CTk", "CTkToplevel"):
        theme[name].update(fg_color=CANVAS_BG)
    theme["CTkFont"].update(family=FONT_FAMILY, size=13)
    theme["CTkButton"].update(corner_radius=BTN_RADIUS, **accent_style())
    theme["CTkLabel"].update(text_color=INK)
    theme["CTkFrame"].update(fg_color=SURFACE, top_fg_color=ROW_BG, border_color=BORDER, corner_radius=RADIUS)
    for name in ("CTkEntry", "CTkTextbox", "CTkComboBox", "CTkOptionMenu"):
        theme[name].update(fg_color=ROW_BG, border_color=BORDER, corner_radius=8, border_width=1,
                           text_color=INK, text_color_disabled=TEXT_MUTED)
    for name in ("CTkComboBox", "CTkOptionMenu"):
        theme[name].update(button_color=BTN_SECONDARY, button_hover_color=BTN_SECONDARY_HOVER)
    theme["CTkEntry"].update(placeholder_text_color=TEXT_MUTED)
    theme["CTkSegmentedButton"].update(**segment_style())
    theme["DropdownMenu"].update(fg_color=SURFACE, text_color=INK, hover_color=ROW_HOVER)
    theme["CTkCheckBox"].update(fg_color=ACCENT, hover_color=ACCENT_HOVER, checkmark_color="#FFFFFF",
                                text_color=INK, text_color_disabled=TEXT_MUTED, corner_radius=6,
                                border_color=("#8196B5", "#718BB0"), border_width=2)
    theme["CTkRadioButton"].update(fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=INK)
    theme["CTkSwitch"].update(progress_color=ACCENT, button_color="#FFFFFF",
                              button_hover_color="#E2EEFF", fg_color=("#798CA8", "#4A6284"), text_color=INK)
    theme["CTkProgressBar"].update(fg_color=BORDER, progress_color=ACCENT)
    theme["CTkScrollbar"].update(button_color=("#B7C7E0", "#3B5275"),
                                 button_hover_color=("#839EC9", "#5C78A3"))


_install_palette()
set_theme()
