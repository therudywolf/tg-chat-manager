# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Результаты текущей сессии. Намеренно без названий чатов, текстов и путей."""
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime

import customtkinter as ctk

from ui.art import icon
from ui.theme import (
    BLUE_TEXT, BORDER, DANGER_TEXT, INK, SURFACE, SUCCESS, TEXT_MUTED, font, quiet_style, secondary_style,
)
from ui.widgets import PageHeader


@dataclass(frozen=True)
class Outcome:
    action: str
    done: int
    unit: str
    skipped: int = 0
    failed: int = 0
    unverified: int = 0
    errors: int = 0
    stopped: bool = False
    note: str = ""
    time: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))

    @property
    def status(self):
        if self.stopped:
            return "Остановлено"
        if self.failed or self.unverified or self.errors:
            return "Проверьте итог"
        if self.skipped:
            return "Есть пропуски"
        return "Готово"

    def summary(self):
        parts = [f"{self.unit}: {self.done}"]
        for label, amount in (("Пропущено", self.skipped), ("Ошибок", self.failed), ("Не подтверждено", self.unverified)):
            if amount:
                parts.append(f"{label}: {amount}")
        return "   ·   ".join(parts)


class ResultsFrame(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self.history = deque(maxlen=50)
        self.header = PageHeader(self, "Результаты", "До 50 последних операций этого аккаунта за сеанс.", "log")
        self.header.pack(fill="x", pady=(0, 12))
        self.log_button = ctk.CTkButton(self.header.actions, text="Журнал", image=icon("log"), height=36,
                                        command=self.toggle, **secondary_style())
        self.log_button.pack(side="right")
        self.clear = ctk.CTkButton(self.header.actions, text="Очистить список", width=142, height=36,
                                   command=self.reset, **quiet_style())
        self.clear.pack(side="right", padx=(0, 8))
        self.rows = ctk.CTkScrollableFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER)
        self.log = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=13), wrap="word",
                                  fg_color=SURFACE, border_width=1, border_color=BORDER, border_spacing=12,
                                  state="disabled")
        self._show_log = False
        self.rows.pack(fill="both", expand=True)
        self._dirty = True
        self.bind("<Map>", lambda _: self._render(), add="+")

    def toggle(self):
        self._show_log = not self._show_log
        if self._show_log:
            self.rows.pack_forget()
            self.log.pack(fill="both", expand=True)
            self.log.see("end")
            self.clear.pack_forget()
            self.header.title.configure(text="Журнал")
            self.header.subtitle.configure(text="Записи могут содержать личные данные. Не публикуйте их.")
            self.log_button.configure(text="Результаты", image=icon("back"))
        else:
            self.log.pack_forget()
            self.rows.pack(fill="both", expand=True)
            self.clear.pack(side="right", padx=(0, 8))
            self.header.title.configure(text="Результаты")
            self.header.subtitle.configure(text="До 50 последних операций этого аккаунта за сеанс.")
            self.log_button.configure(text="Журнал", image=icon("log"))
            self._render()

    def add(self, result):
        self.history.appendleft(result)
        self._dirty = True
        if self.winfo_ismapped():
            self._render()

    def reset(self):
        self.history.clear()
        self._dirty = True
        self._render()

    def _render(self):
        if not self._dirty:
            return
        self._dirty = False
        for child in self.rows.winfo_children():
            child.destroy()
        self.rows._parent_canvas.yview_moveto(0)
        self.clear.configure(state="normal" if self.history else "disabled")
        if not self.history:
            ctk.CTkLabel(self.rows, text="Здесь появятся итоги поиска, экспорта и удаления.",
                         text_color=TEXT_MUTED, font=font(14)).pack(pady=60)
        for result in self.history:
            row = ctk.CTkFrame(self.rows, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=(12, 0))
            row.grid_columnconfigure(1, weight=1)
            color = DANGER_TEXT if result.failed or result.unverified or result.errors else BLUE_TEXT if result.stopped or result.skipped else SUCCESS
            ctk.CTkLabel(row, text=result.time, text_color=TEXT_MUTED, font=font(12)).grid(row=0, column=0, padx=(0, 16))
            ctk.CTkLabel(row, text=result.action, font=font(15, "bold"), anchor="w", text_color=INK).grid(row=0, column=1, sticky="w")
            ctk.CTkLabel(row, text=result.status, font=font(13, "bold"), text_color=color).grid(row=0, column=2, sticky="e")
            ctk.CTkLabel(row, text=result.summary(), font=font(13), anchor="w",
                         text_color=INK).grid(row=1, column=1, columnspan=2, sticky="ew")
            if result.note:
                ctk.CTkLabel(row, text=result.note, font=font(12), wraplength=670, justify="left",
                             text_color=TEXT_MUTED).grid(row=2, column=1, columnspan=2, sticky="w")
            ctk.CTkFrame(row, height=1, fg_color=BORDER).grid(row=3, column=0, columnspan=3, sticky="ew", pady=(12, 0))
