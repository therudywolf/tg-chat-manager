# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Подтверждение операции со списком всех затронутых чатов.
Если задан ack_text, кнопка разблокируется только после явной отметки.
"""
import customtkinter as ctk

from ui.art import icon
from ui.plural import chats
from ui.theme import (
    ACCENT_MUTED, ACCENT_MUTED_TEXT, BLUE_TEXT, BORDER, BTN_RADIUS, CANVAS_BG, DANGER_SOFT,
    DANGER_TEXT, INK, PAD, PAD_SM, RADIUS, SOFT_BLUE, SURFACE, TEXT_MUTED, accent_style,
    danger_style, font, secondary_style,
)

WRAP_DEFAULT = 540
WRAP_MIN = 200


class ConfirmDialog(ctk.CTkToplevel):
    """Модальное окно с независимой прокруткой условий и списка чатов."""

    def __init__(self, parent, title, summary, items=(), note="", danger=False,
                 ack_text=None, confirm_text="Продолжить"):
        super().__init__(parent, fg_color=CANVAS_BG)
        self.result = False
        self._ack_text = ack_text
        self.ack_check = None
        items = list(items)
        self.title(title)
        self.transient(parent)
        self.resizable(True, True)
        self.minsize(460, (360 if items else 270) + (42 if ack_text else 0))
        height = 278 + (42 if ack_text else 0) + (98 + min(110, len(items) * 22) if items else 0)
        self.geometry(f"632x{height}")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        heading = ctk.CTkFrame(self, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 12))
        badge = icon("warning", 22, "danger") if danger else icon("info", 22, "blue")
        ctk.CTkLabel(heading, text="", image=badge, width=38, height=38, corner_radius=BTN_RADIUS,
                     fg_color=DANGER_SOFT if danger else SOFT_BLUE).pack(side="left", padx=(0, 12))
        ctk.CTkLabel(heading, text=title, anchor="w", font=font(18, "bold"),
                     text_color=DANGER_TEXT if danger else INK).pack(side="left", fill="x", expand=True)

        # Высоту при сжатии отдаём только областям с прокруткой. Кнопки и условие остаются на месте.
        body = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        body.grid(row=1, column=0, sticky="nsew", padx=PAD)
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        details = self._details = ctk.CTkScrollableFrame(body, fg_color=SURFACE, corner_radius=0,
                                                        height=112 if note else 68)
        details._scrollbar.configure(height=0)
        details.grid(row=0, column=0, sticky="nsew", padx=(PAD, PAD_SM), pady=12)
        self._wrapped = []
        summary_label = ctk.CTkLabel(details, text=summary, anchor="w", justify="left", font=font(15, "bold"),
                                     text_color=INK, wraplength=WRAP_DEFAULT)
        summary_label.pack(fill="x")
        self._wrapped.append(summary_label)
        if note:
            note_label = ctk.CTkLabel(details, text=note, anchor="w", justify="left", font=font(13),
                                      text_color=TEXT_MUTED, wraplength=WRAP_DEFAULT)
            note_label.pack(fill="x", pady=(PAD_SM, 0))
            self._wrapped.append(note_label)
        details.bind("<Configure>", self._rewrap, add="+")

        self.scroll = None
        if items:
            body.grid_rowconfigure(2, weight=2)
            ctk.CTkLabel(body, text=f"Затронет {chats(len(items))}", anchor="w", font=font(13, "bold"),
                         text_color=BLUE_TEXT).grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, 4))
            self.scroll = ctk.CTkTextbox(
                body, fg_color=CANVAS_BG, corner_radius=BTN_RADIUS, border_width=0, border_spacing=6,
                text_color=INK, font=font(13), height=84, wrap="word", spacing3=4,
            )
            self.scroll.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))
            self.scroll.insert("1.0", "\n".join(f"• {item}" for item in items))
            self.scroll.configure(state="disabled")

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=2, column=0, sticky="ew", padx=PAD, pady=PAD)
        self.ack_var = ctk.BooleanVar(value=not ack_text)
        if ack_text:
            self.ack_check = ctk.CTkCheckBox(bottom, text=ack_text, variable=self.ack_var, command=self._sync,
                                             font=font(13), text_color=INK)
            self.ack_check.pack(fill="x", pady=(0, 12))

        buttons = ctk.CTkFrame(bottom, fg_color="transparent")
        buttons.pack(fill="x")
        self.cancel_btn = ctk.CTkButton(
            buttons, text="Отмена", command=self._cancel, corner_radius=BTN_RADIUS,
            width=120, height=38, **secondary_style(),
        )
        self.cancel_btn.pack(side="left")
        self._confirm_style = danger_style() if danger else accent_style()
        self.confirm_btn = ctk.CTkButton(
            buttons, text=confirm_text, command=self._confirm, corner_radius=BTN_RADIUS,
            width=190, height=38, **self._confirm_style,
        )
        self.confirm_btn.pack(side="right")

        self._sync()
        self.bind("<Escape>", lambda _e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _rewrap(self, event=None):
        # Учитываем реальную ширину области после вычета отступов, полосы прокрутки и масштаба.
        area = self._details
        width = max(WRAP_MIN, int(area._reverse_widget_scaling(area.winfo_width())) - 4)
        for label in self._wrapped:
            if label.cget("wraplength") != width:
                label.configure(wraplength=width)
        if self.ack_check is not None and self.ack_check.winfo_exists():
            # У CTkCheckBox нет wraplength. Встроенный Tk Label принимает физические пиксели.
            self.ack_check._text_label.configure(wraplength=area.winfo_width())

    def _sync(self):
        if self.ack_var.get():
            self.confirm_btn.configure(state="normal", **self._confirm_style)
        else:
            self.confirm_btn.configure(state="disabled", fg_color=ACCENT_MUTED, text_color_disabled=ACCENT_MUTED_TEXT)

    def _confirm(self):
        if not self.ack_var.get():
            return
        self.result = True
        self.destroy()

    def _cancel(self):
        self.result = False
        self.destroy()

    def ask(self) -> bool:
        """Показать модально и вернуть решение пользователя."""
        try:
            self.grab_set()
        except Exception:
            pass
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass
        self.wait_window()
        return self.result


def confirm_action(parent, title, summary, items=(), note="", danger=False,
                   ack_text=None, confirm_text="Продолжить") -> bool:
    """Спросить подтверждение. True — пользователь согласился."""
    return ConfirmDialog(
        parent, title, summary, items=items, note=note, danger=danger,
        ack_text=ack_text, confirm_text=confirm_text,
    ).ask()
