
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Просмотр результатов скана одного чата и отдельная панель удаления."""
from dataclasses import replace
from datetime import date
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk

from core import Place
from ui.art import icon
from ui.cache_export import export_messages_to_csv, export_messages_to_json
from ui.confirm_dialog import confirm_action
from ui.plural import in_chats, messages
from ui.privacy import chat_label, is_private, personal
from ui.queues import request_queue
from ui.virtual_list import VirtualList, saved_position
from ui.theme import (
    BLUE_TEXT, BORDER, BTN_RADIUS, DANGER_SOFT, DANGER_TEXT, INK, PAD, PAD_SM, RADIUS,
    SOFT_BLUE, SURFACE, TEXT_MUTED, accent_style, font, quiet_style, secondary_style,
)
from ui.tooltip import bind_tooltip
from ui.widgets import PageHeader, PlaceholderEntry, set_accent_enabled

SELECTED = "Удалить выбранные"
ALL_HERE = "Удалить всё здесь"
EXCEPT_HERE = "Удалить кроме этого"
NO_SCAN = "Без скана"


def _iso_day(value):
    """Принимаем только ГГГГ-ММ-ДД, в том числе в версиях Python с расширенным fromisoformat."""
    if not value:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return None
    return day if day.isoformat() == value else None


def _display_date(value):
    """Формат кэша и экспорта остаётся прежним."""
    day = _iso_day((value or "")[:10])
    return f"{day:%d.%m.%Y}   {value[11:]}".rstrip() if day else "Без даты"


class PostsFrame(ctk.CTkFrame):
    """Поиск по превью, отметки видимых строк и экспорт всего скана чата."""

    on_delete_start = None
    can_start = staticmethod(lambda: True)

    def __init__(self, parent, on_back, all_places_getter, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self.on_back = on_back
        self.all_places_getter = all_places_getter
        self.current_place: Optional[Place] = None
        self.check_vars = []
        self._search_job = None
        self._selected_ids = set()
        self._preview_ids = set()
        self._expanded = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        header = PageHeader(self, "Сообщения", "Откройте чат из результатов скана", icon="chats")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.title_label = header.title
        self.subtitle = header.subtitle
        ctk.CTkButton(header.actions, text="Назад", image=icon("back"), command=on_back,
                      width=104, height=34, **secondary_style()).pack(side="right")

        sheet = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        sheet.grid(row=1, column=0, sticky="nsew")
        sheet.grid_columnconfigure(0, weight=1)
        sheet.grid_rowconfigure(3, weight=1)
        self._build_search(sheet)
        ctk.CTkFrame(sheet, fg_color=BORDER, height=1, corner_radius=0).grid(
            row=2, column=0, sticky="ew", padx=PAD)
        self.scroll = VirtualList(sheet, 48, self._add_row, self._update_row, self._viewport_changed,
                                  fg_color=SURFACE, corner_radius=0, height=100)
        self._build_footer(sheet)
        self._build_delete_panel()
        self.posts_search_var.trace_add("write", self._schedule_search)
        self.set_place(None)

    def _build_search(self, sheet):
        bar = ctk.CTkFrame(sheet, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 4))
        bar.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(bar, text="  Поиск", image=icon("search", tone="blue"), compound="left",
                     font=font(13, "bold")).grid(row=0, column=0, padx=(0, PAD_SM))
        self.posts_search_var = ctk.StringVar()
        self.search_entry = PlaceholderEntry(bar, placeholder_text="Первые 50 знаков текста или подписи",
                                             textvariable=self.posts_search_var, width=180)
        self.search_entry.grid(row=0, column=1, sticky="ew")
        bind_tooltip(self.search_entry, "Поиск по загруженным превью без учёта регистра.")
        self.clear_search = ctk.CTkButton(bar, text="", image=icon("close"), width=34, height=34,
                                          command=lambda: self.posts_search_var.set(""), **quiet_style())
        self.clear_search.grid(row=0, column=2, padx=(4, PAD))
        bind_tooltip(self.clear_search, "Очистить поиск и снять отметки")
        ctk.CTkLabel(bar, text="Экспорт всего скана", text_color=INK, font=font(13, "bold")).grid(
            row=0, column=3, padx=(0, PAD_SM))
        self.csv_btn = ctk.CTkButton(bar, text="CSV", image=icon("download", tone="white"), width=84, height=34,
                                     command=self._export_messages_csv, **accent_style())
        self.csv_btn.grid(row=0, column=4)
        self.json_btn = ctk.CTkButton(bar, text="JSON", width=72, height=34, command=self._export_messages_json,
                                      **secondary_style())
        self.json_btn.grid(row=0, column=5, padx=(PAD_SM, 0))
        for button in (self.csv_btn, self.json_btn):
            bind_tooltip(button, "Сохранить все загруженные превью этого чата. Поиск, даты и отметки не учитываются.")

        counts = ctk.CTkFrame(sheet, fg_color="transparent")
        counts.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD_SM))
        self.result_label = ctk.CTkLabel(counts, text="", text_color=BLUE_TEXT, anchor="w", font=font(13, "bold"))
        self.result_label.pack(side="left")
        ctk.CTkLabel(counts, text="При смене запроса отметки сбросятся", font=font(12),
                     text_color=TEXT_MUTED).pack(side="right")

    def _build_footer(self, sheet):
        ctk.CTkFrame(sheet, fg_color=BORDER, height=1, corner_radius=0).grid(
            row=4, column=0, sticky="ew", padx=PAD)
        bar = ctk.CTkFrame(sheet, fg_color="transparent")
        bar.grid(row=5, column=0, sticky="ew", padx=PAD, pady=12)
        self.selection = ctk.CTkLabel(bar, text="", font=font(13, "bold"), anchor="w")
        self.selection.pack(side="left", padx=(0, 12))
        self.toggle_checks = ctk.CTkButton(bar, text="Отметить видимые", width=152, height=34,
                                           command=self._toggle_visible, **quiet_style())
        self.toggle_checks.pack(side="left")
        bind_tooltip(self.toggle_checks, "Только строки, середина которых на экране. Остальные отметки сохраняются.")
        self.more_btn = ctk.CTkButton(bar, text="Другие действия", image=icon("more"), width=162, height=34,
                                      command=self._toggle_panel, **secondary_style())
        self.more_btn.pack(side="right")
        self.clear_checks = ctk.CTkButton(bar, text="Снять все", width=98, height=34,
                                          command=self._clear_selection, **quiet_style())
        self.clear_checks.pack(side="left", padx=6)
        bind_tooltip(self.clear_checks, "Снять все отметки, в том числе за пределами экрана.")
        bind_tooltip(self.more_btn, "Выбрать способ удаления и проверить объём до подтверждения.")

    def _build_delete_panel(self):
        self.panel = ctk.CTkFrame(self, fg_color=SURFACE, border_width=1, border_color=BORDER, corner_radius=RADIUS)
        bar = ctk.CTkFrame(self.panel, fg_color="transparent")
        bar.pack(fill="x", padx=PAD, pady=(12, 4))
        self.mode = ctk.CTkOptionMenu(
            bar, values=[SELECTED, ALL_HERE, EXCEPT_HERE, NO_SCAN], command=self._sync_scope,
            height=34, width=210, dynamic_resizing=False, fg_color=SOFT_BLUE, text_color=BLUE_TEXT,
            button_color=SOFT_BLUE, button_hover_color=BORDER, dropdown_fg_color=SURFACE,
            dropdown_text_color=INK, dropdown_hover_color=SOFT_BLUE, font=font(13, "bold"),
        )
        self.mode.pack(side="left")
        self.review_btn = ctk.CTkButton(
            bar, text="Проверить удаление", image=icon("warning", tone="danger"), width=190, height=34,
            corner_radius=BTN_RADIUS, command=self._review, fg_color=SURFACE, hover_color=DANGER_SOFT,
            border_width=1, border_color=BORDER, text_color=DANGER_TEXT, text_color_disabled=TEXT_MUTED,
        )
        self.review_btn.pack(side="right")
        self.period = ctk.CTkFrame(bar, fg_color="transparent")
        self.date_from_var = ctk.StringVar()
        self.date_to_var = ctk.StringVar()
        for caption, variable in (("От", self.date_from_var), ("До", self.date_to_var)):
            ctk.CTkLabel(self.period, text=caption, font=font(13)).pack(side="left", padx=PAD_SM)
            entry = PlaceholderEntry(self.period, textvariable=variable, placeholder_text="ГГГГ-ММ-ДД", width=118)
            entry.pack(side="left")
            bind_tooltip(entry, "Включая указанный день. Пустое поле снимает ограничение с этой стороны.")
            variable.trace_add("write", self._sync_scope)
        self.scope_label = ctk.CTkLabel(self.panel, text="", anchor="w", justify="left",
                                         font=font(13), wraplength=800)
        self.scope_label.pack(fill="x", padx=PAD, pady=(0, 10))

    def _toggle_panel(self):
        self._expanded = not self._expanded
        if self._expanded:
            self.mode.set(SELECTED)
            self.panel.grid(row=2, column=0, sticky="ew", pady=(10, 0))
            self.more_btn.configure(text="Свернуть", image=icon("close"))
            self._sync_scope()
        else:
            self._preview_ids = set()
            self.panel.grid_forget()
            self.more_btn.configure(text="Другие действия", image=icon("more"))

    def _visible_ids(self):
        return {mid for mid, _, _ in self.scroll.visible_items()}

    def _volume(self, ids):
        total = len(ids)
        visible = len(self._visible_ids().intersection(ids))
        return f"Видно: {visible} · скрыто: {total - visible} · всего в работе: {messages(total)}."

    def _other_chats(self):
        return [p for p in self.all_places_getter() if p.chat_id != self.current_place.chat_id and p.messages]

    def _sync_scope(self, *_, scrolling=False):
        if not self._expanded or not self.current_place:
            return
        mode = self.mode.get()
        enabled = True
        color = TEXT_MUTED
        if mode in (SELECTED, ALL_HERE):
            self.period.pack(side="left", padx=PAD_SM)
            # При прокрутке меняется только видимая часть. Перед подтверждением перечитываем модель.
            if not scrolling:
                rows = self._messages_in_date_range()
                self._preview_ids = None if rows is None else set(self._targets(rows, mode == SELECTED))
            ids = self._preview_ids
            if ids is None:
                hint = self._date_error
                color = DANGER_TEXT
                enabled = False
            else:
                enabled = bool(ids) and self._search_job is None
                hint = self._volume(ids)
                if mode == SELECTED:
                    hint += " Только отметки за период, обе даты включительно."
                else:
                    hint += " Весь скан за период. Поиск и отметки не учитываются."
        else:
            self.period.pack_forget()
            if mode == EXCEPT_HERE:
                if scrolling:
                    return
                others = self._other_chats()
                total = sum(len(p.messages) for p in others)
                enabled = bool(others)
                hint = (f"Видно: 0 · скрыто: {total} · всего в работе: {messages(total)} {in_chats(len(others))}. "
                        "Открытый чат останется. Даты, поиск и отметки не учитываются.")
            else:
                hint = self._no_scan_hint()
        self.scope_label.configure(text=hint, text_color=color)
        self.review_btn.configure(state="normal" if enabled else "disabled")

    def _no_scan_hint(self):
        visible = len(self._visible_ids())
        hidden = len(self.current_place.messages) - visible
        return (f"В скане видно: {visible} · скрыто: {hidden}. Всего в работе: число заранее неизвестно. "
                "Поиск, даты, отметки и глубина скана не ограничивают удаление.")

    def _targets(self, rows, selected):
        return [mid for mid, _, _ in rows if not selected or mid in self._selected_ids]

    def _review(self):
        actions = {SELECTED: self._delete_selected, ALL_HERE: self._delete_all_here,
                   EXCEPT_HERE: self._delete_all_except, NO_SCAN: self._delete_all_no_scan}
        actions[self.mode.get()]()

    def _schedule_search(self, *_):
        # Старые строки должны сразу стать недоступными, даже до отложенной перерисовки.
        self.scroll.grid_forget()
        self._selected_ids.clear()
        self._preview_ids = set()
        self.scroll.set_items([])
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self.result_label.configure(text="Ищем в загруженных превью…")
        self.clear_search.configure(state="normal" if self.posts_search_var.get() else "disabled")
        self._search_job = self.after(250, self._refresh_posts_list)
        self._sync_selection()

    def view_state(self):
        if not self.current_place:
            return {}
        return {"chat_id": self.current_place.chat_id, "query": self.posts_search_var.get(),
                "position": self.scroll.position()}

    def restore_view(self, state):
        # App уже отобрал аккаунт и открыл чат из его кэша. Состояние не открывает другой чат.
        if not self.current_place or not isinstance(state, dict):
            return
        cid = state.get("chat_id")
        if type(cid) is not int or cid != self.current_place.chat_id:
            return
        query = state.get("query")
        self.set_place(self.current_place, query=query if isinstance(query, str) else "", position=saved_position(state))

    def set_place(self, place: Optional[Place], *, query=None, position=None):
        if self._expanded:
            self._toggle_panel()
        same = place and self.current_place and self.current_place.chat_id == place.chat_id
        if not same:
            self.date_from_var.set("")
            self.date_to_var.set("")
        if position is None:
            position = self.scroll.position() if same and self._search_job is None else 0
        if query is None:
            query = self.posts_search_var.get() if same else ""
        self.current_place = place
        self.more_btn.configure(state="normal" if place else "disabled")
        self.posts_search_var.set(query)
        self._refresh_posts_list(position)
        self.refresh_privacy()

    def refresh_privacy(self):
        self.search_entry.configure(show="•" if is_private() else "")
        place = self.current_place
        title = chat_label(place.title or "Без названия", place.chat_id) if place else "Сообщения"
        subtitle = "Откройте чат из результатов скана"
        if place:
            title = " ".join(title.split())
            subtitle = f"Ваши сообщения   ·   {place.type_str}   ·   ID {place.chat_id}"
            if len(title) > 32:
                short = title[:68] + "…" if len(title) > 68 else title
                title, subtitle = "Ваши сообщения", f"{short}   ·   {place.type_str}   ·   ID {place.chat_id}"
            subtitle = personal(subtitle, "Приватный режим")
        self.title_label.configure(text=title)
        self.subtitle.configure(text=subtitle)
        for i, row in self.scroll.rows.items():
            self._update_row(row, self.scroll.items[i])

    def _refresh_posts_list(self, position=0):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
            self._search_job = None
        self._selected_ids.clear()
        self.scroll.grid(row=3, column=0, sticky="nsew", padx=PAD_SM, pady=PAD_SM)
        query = self.posts_search_var.get().strip().casefold()
        rows = self.current_place.messages if self.current_place else []
        set_accent_enabled(self.csv_btn, bool(rows))
        self.json_btn.configure(state="normal" if rows else "disabled")
        matches = [r for r in rows if query in (r[1] or "").casefold()] if query else rows
        self.result_label.configure(text=f"Найдено {len(matches)} из {len(rows)}")
        self.scroll.set_items(matches, position)
        self._sync_scope()
        if not matches:
            if not rows:
                title = "Нет загруженных сообщений"
                hint = "Вернитесь к чатам и запустите скан."
            else:
                title = "В превью ничего не найдено"
                hint = "Сократите запрос или очистите поиск. Проверяются первые 50 знаков."
            ctk.CTkLabel(self.scroll, text=title, font=font(16, "bold"), text_color=INK).pack(pady=(36, 0))
            ctk.CTkLabel(self.scroll, text=hint, font=font(13), text_color=TEXT_MUTED,
                         wraplength=560).pack(pady=(0, PAD))

    def _add_row(self, item):
        row = ctk.CTkFrame(self.scroll, fg_color=SURFACE, corner_radius=BTN_RADIUS, cursor="hand2")
        row.var = ctk.BooleanVar(value=False)
        box = ctk.CTkCheckBox(row, text="", variable=row.var, width=24, height=24, checkbox_width=20, checkbox_height=20)
        box.pack(side="left", padx=(PAD_SM, 4), pady=PAD_SM)
        row.when = ctk.CTkLabel(row, text="", width=144, anchor="w", cursor="hand2",
                               font=font(13), text_color=TEXT_MUTED)
        row.when.pack(side="left", padx=(0, PAD_SM))
        row.preview = ctk.CTkLabel(row, text="", anchor="w", justify="left", cursor="hand2",
                                  wraplength=560, font=font(14), text_color=INK)
        row.preview.pack(side="left", fill="x", expand=True, padx=(0, PAD_SM), pady=2)
        for part in (row, row.when, row.preview):
            part.bind("<Button-1>", box.toggle)

        def changed(*_):
            if row.mid is None:
                return
            if row.var.get():
                self._selected_ids.add(row.mid)
            else:
                self._selected_ids.discard(row.mid)
            row.configure(fg_color=SOFT_BLUE if row.var.get() else SURFACE)
            self._sync_selection()

        trace = row.var.trace_add("write", changed)
        row.bind("<Destroy>", lambda _: row.var.trace_remove("write", trace))
        return row

    def _update_row(self, row, item):
        mid, preview, stamp = item
        row.mid = None  # Перепривязка строки не должна менять выбор.
        checked = mid in self._selected_ids
        row.var.set(checked)
        row.mid = mid
        row.configure(fg_color=SOFT_BLUE if checked else SURFACE)
        row.when.configure(text=personal(_display_date(stamp), "—"))
        row.preview.configure(text=personal(" ".join((preview or "Без текста").split())),
                              text_color=INK if preview else TEXT_MUTED)

    def _viewport_changed(self):
        self.check_vars = [(row.mid, row.var) for row in self.scroll.rows.values()]
        self._sync_selection(scrolling=True)

    def _sync_selection(self, *, scrolling=False):
        visible = self._visible_ids()
        count = len(self._selected_ids)
        hidden = count - len(visible & self._selected_ids)
        text = f"Отмечено {count}" + (f" · скрыто {hidden}" if hidden else "")
        self.selection.configure(text=text, text_color=BLUE_TEXT if count else TEXT_MUTED)
        self.clear_checks.configure(state="normal" if count else "disabled")
        self.toggle_checks.configure(text="Снять с видимых" if visible & self._selected_ids else "Отметить видимые",
                                     state="normal" if visible else "disabled")
        self._sync_scope(scrolling=scrolling)

    def _clear_selection(self):
        self._selected_ids.clear()
        self._set_checks(False)
        self._sync_selection()

    def _set_checks(self, value):
        visible = self._visible_ids()
        if value:
            self._selected_ids.update(visible)
        else:
            self._selected_ids.difference_update(visible)
        for i, row in self.scroll.rows.items():
            self._update_row(row, self.scroll.items[i])

    def _toggle_visible(self):
        self.scroll.sync_window()
        self._set_checks(self._visible_ids().isdisjoint(self._selected_ids))
        self._sync_selection()

    def _messages_in_date_range(self, show_errors=False):
        self._date_error = ""
        if not self.current_place:
            return []
        start = self.date_from_var.get().strip()
        end = self.date_to_var.get().strip()
        if not start and not end:
            return self.current_place.messages

        # Сравниваем только канонические ISO-даты. При ограничении периода неизвестная дата не подходит.
        start_day, end_day = _iso_day(start), _iso_day(end)
        for caption, value, parsed in (("От", start, start_day), ("До", end, end_day)):
            if value and not parsed:
                self._date_error = f"Проверьте поле «{caption}». Введите дату в формате ГГГГ-ММ-ДД, например 2026-01-31."
                break
        if start_day and end_day and start_day > end_day:
            self._date_error = "Дата «От» не может быть позже даты «До»."
        if self._date_error:
            if show_errors:
                messagebox.showwarning("Период удаления", self._date_error)
            return None
        return [row for row in self.current_place.messages if (day := _iso_day((row[2] or "")[:10]))
                and (not start_day or day >= start_day) and (not end_day or day <= end_day)]

    def _allowed(self):
        if is_private():
            messagebox.showwarning("Приватный режим", "Чтобы удалить сообщения или сохранить данные, выключите приватный режим.")
            return False
        return self.can_start()

    def _accept_delete(self, place):
        # Callback занимает слот операции. Проверяем доступность после диалога, до захвата слота.
        if self.current_place is not place or not self._allowed():
            return False
        return not self.on_delete_start or bool(self.on_delete_start())

    def _confirm_here(self, ids, scope):
        start = self.date_from_var.get().strip()
        end = self.date_to_var.get().strip()
        period = (f"с {start} " if start else "") + (f"по {end}" if end else "")
        place = self.current_place
        return confirm_action(
            self.winfo_toplevel(), "Удаление сообщений",
            f"Безвозвратно удалить {messages(len(ids))} в чате «{place.title or 'Без названия'}» (ID {place.chat_id})?",
            note=f"{self._volume(ids)} {scope} Период: {period.strip() or 'все даты'}. Перед удалением авторство проверяется повторно.",
            danger=True, confirm_text="Удалить",
        )

    def _delete_selected(self):
        self._delete_here(selected=True)

    def _delete_all_here(self):
        self._delete_here(selected=False)

    def _delete_here(self, selected):
        place = self.current_place
        if not place or self._search_job is not None or not self._allowed():
            return
        rows = self._messages_in_date_range(show_errors=True)
        if rows is None:
            return
        ids = self._targets(rows, selected)
        if not ids:
            messagebox.showinfo("Удаление", "Отметьте сообщения для удаления и проверьте, что они попадают в период."
                                if selected else "Нет сообщений в выбранном периоде.")
            return
        scope = ("Только отмеченные сообщения за указанный период." if selected else
                 "Все загруженные за период, включая скрытые. Поиск и галочки не ограничивают удаление.")
        if self._confirm_here(ids, scope) and self._accept_delete(place):
            request_queue.put(("delete_here", place.chat_id, ids))

    def _delete_all_except(self):
        if not self.current_place or not self._allowed():
            return
        # Состав целей фиксируем до открытия модального окна, включая список сообщений каждого чата.
        others = [replace(p, messages=list(p.messages)) for p in self._other_chats()]
        if not others:
            messagebox.showinfo("Удаление", "Нет других чатов с вашими сообщениями.")
            return
        total = sum(len(p.messages) for p in others)
        current = self.current_place
        if not confirm_action(
            self.winfo_toplevel(), "Удаление в остальных чатах",
            f"Безвозвратно удалить {messages(total)} {in_chats(len(others))}? "
            f"Чат «{current.title or 'Без названия'}» (ID {current.chat_id}) останется без изменений.",
            note=f"Видно: 0 · скрыто: {total} · всего в работе: {messages(total)}. "
                 "Все загруженные сообщения в остальных чатах, включая скрытые. "
                 "Даты, поиск и галочки не учитываются.",
            items=[f"{p.title or 'Без названия'} (ID {p.chat_id}) · {messages(len(p.messages))}" for p in others],
            danger=True, confirm_text="Удалить",
        ):
            return
        if not self._accept_delete(current):
            return
        request_queue.put(("delete_all_except", current.chat_id, others))

    def _delete_all_no_scan(self):
        if not self.current_place or not self._allowed():
            return
        place = self.current_place
        if not confirm_action(
            self.winfo_toplevel(), "Удаление без скана",
            f"Безвозвратно удалить ваши сообщения в чате «{place.title or 'Без названия'}» (ID {place.chat_id})?",
            note=f"{self._no_scan_hint()} Сообщения удаляются по мере поиска, даже вне скана. "
                 "Если поиск Telegram недоступен или сразу ничего не нашёл, действует лимит истории из настроек.",
            danger=True, confirm_text="Удалить",
        ):
            return
        if not self._accept_delete(place):
            return
        request_queue.put(("delete_all_no_scan", place.chat_id))

    def remove_deleted_ids(self, deleted_ids):
        if not self.current_place:
            return
        deleted_set = set(deleted_ids)
        self.current_place.messages = [(m[0], m[1], m[2]) for m in self.current_place.messages if m[0] not in deleted_set]
        self.set_place(self.current_place)

    def _export_messages_csv(self):
        self._export_messages("CSV", export_messages_to_csv)

    def _export_messages_json(self):
        self._export_messages("JSON", export_messages_to_json)

    def _export_messages(self, kind, write):
        if not self._allowed():
            return
        place = self.current_place
        if not place or not place.messages:
            messagebox.showinfo("Экспорт", "Откройте чат с результатами скана.")
            return
        extension = "." + kind.lower()
        path = filedialog.asksaveasfilename(title=f"Сохранить весь скан чата в {kind}",
                                            defaultextension=extension, filetypes=[(kind, "*" + extension)])
        if not path or self.current_place is not place or not self._allowed():
            return
        try:
            write(place, path)
        except Exception as exc:
            messagebox.showerror("Ошибка экспорта", personal(f"Не удалось сохранить {kind}.\n{path}\n\n{exc}"))
            return
        messagebox.showinfo("Экспорт", personal(f"Сохранено {messages(len(place.messages))}.\n{path}"))
