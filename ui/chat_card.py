# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Строка чата. Фокус для просмотра и отметка для групповой операции независимы."""
import customtkinter as ctk

from core import Place
from ui.art import icon
from ui.privacy import chat_label, is_private, personal
from ui.theme import ACCENT, BLUE_TEXT, INK, PAD_SM, ROW_HOVER, SOFT_BLUE, SURFACE, TEXT_MUTED, font
from ui.tooltip import bind_tooltip

_AVATARS = (
    (("#E6EFFF", "#213F70"), ("#194CCB", "#A9CBFF")),
    (("#EEE8FF", "#382962"), ("#6230AC", "#D7B5FF")),
    (("#DDF5F2", "#124344"), ("#095F59", "#85E6DD")),
    (("#FFE7E0", "#512C37"), ("#982E29", "#FFB9AE")),
)


def _trim(text, n):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n-1].rstrip() + "…"


class ChatCard(ctk.CTkFrame):
    can_start = staticmethod(lambda: True)

    def __init__(self, parent, place: Place, *, selected=False, compact=False, on_check=None,
                 on_click=None, on_double_click=None, **kw):
        super().__init__(parent, corner_radius=8, fg_color=SURFACE, cursor="hand2", **kw)
        self.place = place
        self._active = False
        self._hover = False
        self._check_var = ctk.BooleanVar(value=selected)
        self._on_check = on_check
        self._on_click = on_click
        self._open = on_double_click
        self._compact = compact
        self.grid_columnconfigure(2, weight=1)
        self.mark = ctk.CTkCheckBox(self, text="", width=22, height=24, checkbox_width=19, checkbox_height=19,
                                   command=self._toggle, variable=self._check_var)
        self.mark.grid(row=0, column=0, padx=(PAD_SM if compact else 13, 10))
        size = 28 if compact else 40
        avatar = self.avatar = ctk.CTkFrame(self, width=size, height=size, corner_radius=size//2)
        avatar.grid(row=0, column=1, padx=(0, 12), pady=5 if compact else 11)
        monogram = self.monogram = ctk.CTkLabel(avatar, text="", height=18,
                                font=font(11 if compact else 14, "bold"))
        monogram.place(relx=0.5, rely=0.5, anchor="center")
        labels = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        labels.grid(row=0, column=2, sticky="ew")
        title = self.title = ctk.CTkLabel(labels, text="", font=font(13 if compact else 15, "bold"),
                             text_color=INK, height=22, anchor="w", width=1)
        title.pack(fill="x")
        targets = [self, labels, title, avatar, monogram]
        if compact:
            kind = ctk.CTkLabel(self, text="", width=130, anchor="w", font=font(12), text_color=TEXT_MUTED)
            kind.grid(row=0, column=3, sticky="e", padx=(6, PAD_SM))
            targets.append(kind)
        else:
            sub = self.sub = ctk.CTkLabel(labels, text="", height=20, anchor="w", width=1,
                               text_color=TEXT_MUTED, font=font(13))
            sub.pack(fill="x")
            kind = ctk.CTkLabel(self, text="", width=107, anchor="w", text_color=TEXT_MUTED, font=font(12))
            kind.grid(row=0, column=3, padx=(8, 2))
            date = self.date = ctk.CTkLabel(self, text="", width=133, anchor="w", text_color=TEXT_MUTED, font=font(12))
            date.grid(row=0, column=4, padx=(6, 8))
            count = self.count = ctk.CTkLabel(self, text="", width=64, anchor="e",
                                 text_color=BLUE_TEXT, font=font(14, "bold"))
            count.grid(row=0, column=5)
            bind_tooltip(count, "Ваши сообщения в результатах скана")
            self.open_btn = ctk.CTkButton(self, text="", image=icon("chevron", 17, "blue"),
                                         fg_color="transparent", hover_color=ROW_HOVER, width=32, height=32, text_color=BLUE_TEXT,
                                         command=self._open_chat)
            self.open_btn.grid(row=0, column=6, padx=(10, 8))
            bind_tooltip(self.open_btn, "Открыть сообщения")
            targets.extend([sub, kind, date, count])

        self.kind = kind
        self.refresh_privacy()
        for widget in targets:
            widget.bind("<Button-1>", self._choose, add="+")
            if self._open:
                widget.bind("<Double-Button-1>", self._open_chat, add="+")
        self.bind("<Enter>", lambda _: self._set_hover(True), add="+")
        self.bind("<Leave>", lambda _: self._set_hover(False), add="+")
        self._paint()

    def set_place(self, place, selected=False, active=False):
        self.place = place
        self._active = active
        self.refresh_privacy()
        self.set_checked(selected)

    def refresh_privacy(self):
        place = self.place
        name = chat_label(place.title or "Без названия", place.chat_id)
        fg, ink = _AVATARS[0 if is_private() else abs(place.chat_id) % len(_AVATARS)]
        initials = "".join(w[0] for w in name.split() if w[0].isalnum())[:2].upper() or "#"
        self.avatar.configure(fg_color=fg)
        self.monogram.configure(text=personal(initials, "#"), text_color=ink)
        self.title.configure(text=_trim(name, 58 if self._compact else 45))
        self.kind.configure(text=personal(place.type_str, "Чат"))
        if not self._compact:
            _, preview, stamp = place.messages[0] if place.messages else (0, "", "")
            if stamp and len(stamp) >= 10 and stamp[4] == "-":
                stamp = f"{stamp[8:10]}.{stamp[5:7]}.{stamp[:4]}  {stamp[11:16]}"
            self.sub.configure(text=personal(_trim(preview, 65)))
            self.date.configure(text=personal(stamp or "—", "—"))
            self.count.configure(text=f"{len(place.messages):,}".replace(",", " "))

    def _choose(self, event=None):
        if self._on_click:
            self._on_click(self)

    def _open_chat(self, event=None):
        if self._open:
            self._open(self.place)

    def _set_hover(self, hover):
        self._hover = hover
        self._paint()

    def _paint(self):
        bg = SOFT_BLUE if self.is_checked else ROW_HOVER if self._active or self._hover else SURFACE
        self.configure(fg_color=bg, border_width=1 if self._active else 0, border_color=ACCENT)

    def set_active(self, value):
        self._active = value
        self._paint()

    def _toggle(self):
        self._paint()
        if self._on_check:
            self._on_check(self.place.chat_id, self.is_checked)

    @property
    def is_checked(self):
        return self._check_var.get()

    def set_checked(self, value):
        self._check_var.set(value)
        self._paint()
