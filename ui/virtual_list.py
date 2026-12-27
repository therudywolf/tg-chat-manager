# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Прокрутка по всей модели с небольшим окном переиспользуемых строк."""
import math
import tkinter as tk

import customtkinter as ctk


def window_ranges(count, step, top, height):
    """В выбор входят строки с центром на экране. Запас для прокрутки в него не входит."""
    top = max(0, min(top, count * step - height))
    start = max(0, math.ceil(top / step - 0.5))
    stop = min(count, math.ceil((top + height) / step - 0.5))
    return range(start, stop), range(max(0, start - 2), min(count, stop + 2))


def saved_position(state):
    value = state.get("position")
    return value if type(value) is int and value >= 0 else 0


class VirtualList(ctk.CTkScrollableFrame):
    """Полотно имеет полную область прокрутки, но само окно Tk остаётся маленьким."""

    def __init__(self, parent, row_height, create, update, changed, **kwargs):
        super().__init__(parent, **kwargs)
        self._row_height = row_height
        self._step = max(1, round(self._apply_widget_scaling(row_height)))
        self._create = create
        self._update_row = update
        self._changed = changed
        self.items = []
        self.rows = {}
        self._visible = range(0)
        # Штатная привязка CTk ограничивает прокрутку высотой дочернего окна.
        self.bind("<Configure>", self._empty_size)
        self._parent_canvas.configure(yscrollcommand=self._scrolled)

    def _empty_size(self, event):
        if not self.items:
            self._parent_canvas.configure(scrollregion=(0, 0, event.width, event.height))

    def _set_scaling(self, *args):
        position = self.position()
        super()._set_scaling(*args)
        self._step = max(1, round(self._apply_widget_scaling(self._row_height)))
        if self.items:
            self.set_items(self.items, position)

    def position(self):
        top = max(0, int(self._parent_canvas.canvasy(0)))
        return (top + self._step // 2) // self._step

    def sync_window(self):
        """Перед массовым выбором учесть прокрутку и первый показ ещё до callback Canvas."""
        if self._parent_canvas.winfo_height() <= 1:
            self._parent_canvas.update_idletasks()
        if self.items:
            self._render()

    def visible_items(self):
        return self.items[self._visible.start:self._visible.stop]

    def set_items(self, items, position=0):
        canvas = self._parent_canvas
        if not self.items or not items:
            for child in self.winfo_children():
                child.destroy()
            self.rows.clear()
        self.items = items
        if not items:
            self._visible = range(0)
            canvas.coords(self._create_window_id, 0, 0)
            canvas.itemconfigure(self._create_window_id, height=0)
            canvas.configure(scrollregion=(0, 0, 1, 1))
            self._changed()
            return
        canvas.configure(scrollregion=(0, 0, 1, len(items) * self._step))
        canvas.yview_moveto(min(position, len(items) - 1) / len(items))
        self._render(force=True)

    def _scrolled(self, first, last):
        self._scrollbar.set(first, last)
        if self.items:
            self._render()

    def _render(self, force=False):
        canvas = self._parent_canvas
        visible, buffered = window_ranges(len(self.items), self._step, int(canvas.canvasy(0)),
                                          canvas.winfo_height())
        if not force and visible == self._visible:
            return
        self._visible = visible
        spare = [row for i, row in self.rows.items() if i not in buffered]
        rows = {}
        for i in buffered:
            row = self.rows.get(i)
            if row is None:
                row = spare.pop() if spare else self._create(self.items[i])
            if force or i not in self.rows:
                self._update_row(row, self.items[i])
            # Координаты Canvas уже в пикселях монитора. Второй раз масштабировать их нельзя.
            tk.Place.place_configure(row, y=(i - buffered.start) * self._step + 1,
                                     relwidth=1, height=max(1, self._step - 2))
            rows[i] = row
        for row in spare:
            row.destroy()
        self.rows = rows
        canvas.coords(self._create_window_id, 0, buffered.start * self._step)
        canvas.itemconfigure(self._create_window_id, height=len(rows) * self._step)
        self._changed()
