# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Полоса хода операции: этап, счётчик, время и прогресс в одном месте.

Пока объём неизвестен, полоса движется сама. После подсчёта показываем
долю выполненной работы и оценку оставшегося времени.
"""
import time

import customtkinter as ctk

from ui.art import icon
from ui.theme import ACCENT, BLUE_TEXT, BORDER, INK, PAD_SM, RADIUS, SUCCESS, SURFACE, TEXT_MUTED, font

DETAIL_MAX = 46


def _shorten(text, limit=DETAIL_MAX):
    text = " ".join(str(text or "").split())
    return (text[: limit - 1] + "…") if len(text) > limit else text


def format_duration(seconds) -> str:
    """Секунды в «мм:сс» или «чч:мм:сс»."""
    seconds = max(0, int(seconds or 0))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%d:%02d" % (minutes, secs)


def estimate_remaining(done, total, elapsed):
    """Сколько ещё ждать, по средней скорости. None, пока считать не из чего."""
    if not total or not done or done <= 0 or elapsed <= 0 or done >= total:
        return None
    return elapsed / done * (total - done)


class ProgressStrip(ctk.CTkFrame):
    """Единая полоса хода для всех длинных операций экрана."""

    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color=SURFACE, corner_radius=RADIUS,
                         border_width=1, border_color=BORDER, **kw)
        self._stage = ""
        self._done = 0
        self._total = None
        self._detail = ""
        self._started_at = None
        self._finished_at = None
        self._tick_job = None
        self._running = False

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=(PAD_SM, 5))
        inner.grid_columnconfigure(0, weight=1)
        self.stage_label = ctk.CTkLabel(
            inner, text="", anchor="w", justify="left", wraplength=415, height=21, font=font(13, "bold"),
        )
        self.stage_label.grid(row=0, column=0, sticky="ew")
        self.counter_label = ctk.CTkLabel(inner, text="", height=21, font=font(13, "bold"), text_color=INK)
        self.counter_label.grid(row=0, column=1, padx=PAD_SM)
        self.percent_label = ctk.CTkLabel(inner, text="", height=21, font=font(13, "bold"), text_color=BLUE_TEXT)
        self.percent_label.grid(row=0, column=2, padx=(0, 12))
        self.timer_label = ctk.CTkLabel(
            inner, text="", image=icon("clock", 15, "muted"), compound="left", height=21,
            font=font(12), text_color=TEXT_MUTED,
        )
        self.timer_label.grid(row=0, column=3, sticky="e")
        self.bar = ctk.CTkProgressBar(self, height=6, fg_color=BORDER, progress_color=ACCENT)
        self.bar.pack(fill="x", padx=12, pady=(0, 10))
        self.detail_label = ctk.CTkLabel(self, text="", height=18, anchor="w", font=font(12), text_color=TEXT_MUTED)

    # ------------------------------------------------------------------
    # Управление
    # ------------------------------------------------------------------

    def start(self, stage: str, total=None, now=None):
        """Начать показ. total=None — пока считаем неизвестным."""
        self._stage = stage or "Выполняется"
        self._done = 0
        self._total = int(total) if total else None
        self._detail = ""
        self._started_at = now if now is not None else time.monotonic()
        self._finished_at = None
        self._running = True
        self.stage_label.configure(text_color=INK)
        self.percent_label.configure(text_color=BLUE_TEXT)
        self.bar.configure(progress_color=ACCENT)
        self._apply_mode()
        self._render(now=self._started_at)
        self._schedule_tick()

    def update_progress(self, done=None, total=None, detail=None, stage=None):
        """Обновить счётчик, общий объём и подпись. Любой аргумент можно опустить."""
        if stage is not None:
            self._stage = stage
        if total is not None:
            new_total = int(total or 0) or None
            if new_total != self._total:
                self._total = new_total
                self._apply_mode()
        if done is not None:
            self._done = int(done)
        if detail is not None:
            self._detail = detail
        self._render()

    def finish(self, text: str = "", ok: bool = True):
        """Операция закончилась: полоса замирает на итоге."""
        self._running = False
        self._finished_at = time.monotonic()
        self._cancel_tick()
        self.bar.stop()
        color = SUCCESS if ok else TEXT_MUTED
        self.bar.configure(mode="determinate", progress_color=color)
        ratio = 1.0 if ok else self._ratio()
        self.bar.set(ratio)
        self.stage_label.configure(text=text or ("Готово" if ok else "Прервано"), text_color=color)
        self.counter_label.configure(text=self._counter_text())
        self.percent_label.configure(text=self._percent_text(complete=ok), text_color=color)
        self.timer_label.configure(text=format_duration(self.elapsed()))
        self.detail_label.configure(text="")
        self.detail_label.pack_forget()

    def hide(self):
        self._running = False
        self._cancel_tick()
        self.bar.stop()
        self.pack_forget()

    def destroy(self):
        self._cancel_tick()
        self.bar.stop()
        super().destroy()

    # ------------------------------------------------------------------
    # Внутреннее
    # ------------------------------------------------------------------

    @property
    def is_running(self) -> bool:
        return self._running

    def _apply_mode(self):
        if self._total:
            self.bar.stop()
            self.bar.configure(mode="determinate")
            self.bar.set(self._ratio())
        else:
            self.bar.configure(mode="indeterminate")
            self.bar.start()

    def _ratio(self):
        if not self._total:
            return 0.0
        return max(0.0, min(1.0, self._done / self._total))

    def _counter_text(self):
        if self._total:
            return "%s / %s" % (self._done, self._total)
        return str(self._done) if self._done else ""

    def _percent_text(self, complete=False):
        if not self._total:
            return ""
        percent = 100 if complete else max(0, min(100, 100 * self._done // self._total))
        return f"{percent}%"

    def elapsed(self, now=None):
        if self._started_at is None:
            return 0.0
        if now is None:
            now = self._finished_at if self._finished_at is not None else time.monotonic()
        return max(0.0, now - self._started_at)

    def timer_text(self, now=None):
        """«0:07» или «0:07 · осталось ~0:22», когда есть из чего оценить."""
        elapsed = self.elapsed(now)
        text = format_duration(elapsed)
        left = estimate_remaining(self._done, self._total, elapsed) if self._running else None
        if left is not None and left >= 1:
            text += " · осталось ~%s" % format_duration(left)
        return text

    def _render(self, now=None):
        self.stage_label.configure(text=self._stage)
        self.counter_label.configure(text=self._counter_text())
        self.timer_label.configure(text=self.timer_text(now))
        detail = _shorten(self._detail)
        self.detail_label.configure(text=detail)
        if detail:
            self.detail_label.pack(fill="x", padx=12, pady=(0, PAD_SM))
        else:
            self.detail_label.pack_forget()
        self.percent_label.configure(text=self._percent_text())
        if self._total:
            self.bar.set(self._ratio())

    def _schedule_tick(self):
        self._cancel_tick()
        if not self._running:
            return
        try:
            self._tick_job = self.after(1000, self._tick)
        except Exception:
            self._tick_job = None

    def _tick(self):
        self._tick_job = None
        if not self._running or not self.winfo_exists():
            return
        self.timer_label.configure(text=self.timer_text())
        self._schedule_tick()

    def _cancel_tick(self):
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None
