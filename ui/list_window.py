# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Окно результатов и положение прокрутки для каждого режима списка."""
from dataclasses import dataclass, field

import customtkinter as ctk

from ui.privacy import personal
from ui.theme import BLUE_TEXT, PAD_SM, font, quiet_style

PAGE_SIZE = 40


@dataclass
class ListWindow:
    section: str = "Все"
    query: str = ""
    page: int = 0
    offsets: dict[int, float] = field(default_factory=dict)

    def remember(self, canvas):
        self.offsets[self.page] = canvas.yview()[0]

    def filter(self, section, query):
        if (self.section, self.query) != (section, query):
            self.section, self.query = section, query
            self.page = 0
            self.offsets.clear()

    def bounds(self, count, size):
        self.page = max(0, min(self.page, (count - 1) // size))
        start = self.page * size
        return start, min(start + size, count)

    def restore(self, canvas):
        canvas.yview_moveto(self.offsets.get(self.page, 0))


class PageBar(ctk.CTkFrame):
    """Появляется только при нескольких страницах. Диапазон относится к фильтру."""

    def __init__(self, parent, before, go):
        super().__init__(parent, fg_color="transparent")
        self._before = before
        self._last = self._page = 0
        self._restore_job = None
        self.range_label = ctk.CTkLabel(self, text="", font=font(12, "bold"), text_color=BLUE_TEXT)
        self.range_label.pack(side="left")

        def button(label, command):
            btn = ctk.CTkButton(self, text=label, width=76, height=28, command=command, **quiet_style())
            btn.pack(side="right", padx=(4, 0))
            return btn

        self.last = button("В конец", lambda: go(self._last))
        self.next = button("Далее", lambda: go(self._page + 1))
        self.previous = button("Назад", lambda: go(self._page - 1))
        self.first = button("В начало", lambda: go(0))

    def display(self, view, count, size):
        if count <= size:
            if self.winfo_manager():
                self.pack_forget()
            return
        start, end = view.bounds(count, size)
        self._page = view.page
        self._last = (count - 1) // size
        self.range_label.configure(text=f"Строки {start + 1}-{end} из {count}")
        for btn in (self.first, self.previous):
            btn.configure(state="normal" if start else "disabled")
        for btn in (self.next, self.last):
            btn.configure(state="normal" if end < count else "disabled")
        if not self.winfo_manager():
            self.pack(fill="x", padx=12, pady=(0, PAD_SM), before=self._before)

    def restore_scroll(self, view, canvas):
        # После короткой последней страницы Tk сначала ограничивает yview старой высотой.
        if self._restore_job is not None:
            self.after_cancel(self._restore_job)
        view.restore(canvas)

        def restore():
            self._restore_job = None
            view.restore(canvas)

        self._restore_job = self.after_idle(restore)

    def destroy(self):
        if self._restore_job is not None:
            self.after_cancel(self._restore_job)
        super().destroy()


class PrivateLabel(ctk.CTkLabel):
    """Закрывает и обновления, которые приложение пишет напрямую в status_label."""

    def __init__(self, master, *, text="", placeholder="Скрыто", **kwargs):
        self._original = text
        self._mask = placeholder
        super().__init__(master, text=personal(text, placeholder) if text else "", **kwargs)

    def configure(self, **kwargs):
        if "text" in kwargs:
            self._original = kwargs["text"]
            if self._original:
                kwargs["text"] = personal(self._original, self._mask)
        super().configure(**kwargs)

    def refresh_privacy(self):
        self.configure(text=self._original)
