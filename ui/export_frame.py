
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Выбор диалогов, параметров и папки экспорта без предварительного скана."""
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import (
    Place, get_export_include_media, get_export_message_limit,
    get_scan_include_channels, get_scan_include_groups, get_scan_include_private,
)
from ui.art import empty_folder, icon
from ui.chat_card import ChatCard
from ui.list_window import PAGE_SIZE, ListWindow, PageBar, PrivateLabel
from ui.privacy import is_private
from ui.queues import scan_paused, scan_stop_requested
from ui.theme import (
    ACCENT, BLUE_TEXT, BORDER, BTN_RADIUS, DANGER_TEXT, INK, PAD, PAD_SM, RADIUS,
    SCROLLBAR_GUTTER, SOFT_BLUE, SUCCESS, SURFACE, TEXT_MUTED,
    accent_style, font, quiet_style, secondary_style,
)
from ui.widgets import PageHeader, PlaceholderEntry, set_accent_enabled

VISIBLE_LIMIT = PAGE_SIZE
SECTIONS = {
    "Все": (),
    "Каналы": ("Канал",),
    "Группы": ("Группа", "Супергруппа"),
    "Личка": ("Личный", "Бот"),
}
MEDIA_TYPES = {
    "photos": "Фото", "videos": "Видео", "documents": "Файлы",
    "audio": "Аудио и голосовые", "stickers": "Стикеры/GIF", "other": "Прочее",
}


class ExportFrame(ctk.CTkFrame):
    """Фильтр меняет только видимый список. В экспорт попадут все отмеченные чаты."""

    can_start = staticmethod(lambda: True)

    def __init__(self, parent, on_load_dialogs, on_export_places, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self.on_load_dialogs = on_load_dialogs
        self.on_export_places = on_export_places
        self.dialogs: list[Place] = []
        self.selected_ids: set[int] = set()
        self._cards: list[ChatCard] = []
        self._matched = 0
        self._loading = False
        self._exporting = False
        self._paused = False
        self._stopping = False
        self._search_job = None
        self._requested_types = None
        self._parallel = None
        self._review = False
        self._views = {False: ListWindow(), True: ListWindow()}
        self._filtered = []

        header = PageHeader(self, "Экспорт", "Сообщения всех авторов в HTML и JSONL. В Telegram ничего не удалится.", icon="export")
        header.pack(fill="x", pady=(0, 12))
        self.review_btn = ctk.CTkButton(
            header.actions, text="Показать выбранные", image=icon("eye", 17), width=192,
            command=self._toggle_review, **secondary_style(),
        )
        self.review_btn.pack(side="right")

        self._build_source()
        self._build_options()
        self._build_status()
        self._build_list()
        self.search_entry.configure(show="•" if is_private() else "")
        self._hide_export_progress()
        self._update_counters()
        self.bind("<Map>", self._refresh_limit)

    def _build_source(self):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(row, text="Включить в список", font=font(13, "bold"), text_color=INK).pack(side="left", padx=(0, PAD))
        self.check_groups = ctk.BooleanVar(value=get_scan_include_groups())
        self.check_channels = ctk.BooleanVar(value=get_scan_include_channels())
        self.check_private = ctk.BooleanVar(value=get_scan_include_private())
        self.source_checks = []
        for label, var in (("Группы", self.check_groups), ("Каналы", self.check_channels), ("Личку", self.check_private)):
            check = ctk.CTkCheckBox(row, text=label, variable=var, width=82, command=self._update_source_hint)
            check.pack(side="left", padx=(0, PAD))
            self.source_checks.append(check)
        self.load_btn = ctk.CTkButton(
            row, text="Загрузить список", image=icon("refresh", 16, "white"), command=self._load_dialogs,
            corner_radius=BTN_RADIUS, width=180, **accent_style(),
        )
        self.load_btn.pack(side="right")
        self.source_hint = ctk.CTkLabel(row, text="", height=20, text_color=BLUE_TEXT, font=font(12))
        self.source_hint.pack(side="right", padx=PAD_SM)
        self._update_source_hint()

    def _build_list(self):
        self.list_area = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        self.list_area.pack(fill="both", expand=True)
        tools = ctk.CTkFrame(self.list_area, fg_color="transparent")
        tools.pack(fill="x", padx=12, pady=10)
        tools.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tools, text="", image=icon("search", 18, "muted"), width=20).grid(row=0, column=0, padx=(0, PAD_SM))
        self.search_var = ctk.StringVar()
        self.search_entry = PlaceholderEntry(
            tools, placeholder_text="Название или ID чата", textvariable=self.search_var, width=170,
        )
        self.search_entry.grid(row=0, column=1, sticky="ew")
        self.search_entry.bind("<Return>", lambda _event: self._apply_filter())
        self.search_var.trace_add("write", lambda *_args: self._schedule_filter())
        self.section_var = ctk.StringVar(value="Все")
        self.section_combo = ctk.CTkComboBox(
            tools, values=list(SECTIONS), variable=self.section_var, width=120, state="readonly",
            command=lambda _value: self._apply_filter(),
        )
        self.section_combo.grid(row=0, column=2, padx=PAD_SM)
        self.reset_btn = ctk.CTkButton(
            tools, text="Сбросить фильтры", width=142, command=self._reset_filters, **quiet_style(),
        )
        self.reset_btn.grid(row=0, column=3, padx=(0, PAD))
        self.select_btn = ctk.CTkButton(
            tools, text="Выбрать видимые", width=145, command=lambda: self._set_visible_checks(True), **secondary_style(),
        )
        self.select_btn.grid(row=0, column=4, padx=(0, PAD_SM))
        self.clear_btn = ctk.CTkButton(
            tools, text="Снять", width=72, command=lambda: self._set_visible_checks(False), **quiet_style(),
        )
        self.clear_btn.grid(row=0, column=5)

        header = ctk.CTkFrame(self.list_area, fg_color=SOFT_BLUE, corner_radius=0, height=28)
        header.pack(fill="x", padx=1)
        header.pack_propagate(False)
        self.pages = PageBar(self.list_area, header, self._go_page)
        # Правая граница совпадает с колонкой компактной ChatCard и при прокрутке.
        ctk.CTkLabel(
            header, text="Тип", width=130, anchor="w", font=font(12, "bold"), text_color=INK,
        ).pack(side="right", padx=(0, PAD_SM + SCROLLBAR_GUTTER))
        ctk.CTkLabel(header, text="Диалог", font=font(12, "bold"), text_color=INK).pack(side="left", padx=(40, PAD))
        self.counter_label = ctk.CTkLabel(header, text="", text_color=BLUE_TEXT, font=font(12))
        self.counter_label.pack(side="left")

        self.scroll = ctk.CTkScrollableFrame(self.list_area, fg_color=SURFACE, border_width=0, corner_radius=0)
        self.empty = ctk.CTkFrame(self.list_area, fg_color="transparent")
        ctk.CTkLabel(self.empty, text="", image=empty_folder(), height=93).pack(pady=(0, PAD_SM))
        self.empty_title = ctk.CTkLabel(self.empty, text="", font=font(17, "bold"), text_color=INK, height=26)
        self.empty_title.pack()
        self.empty_hint = ctk.CTkLabel(self.empty, text="", text_color=TEXT_MUTED, height=24, wraplength=620)
        self.empty_hint.pack(pady=(3, 0))

    def _build_options(self):
        panel = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        panel.pack(side="bottom", fill="x", pady=(PAD_SM, 0))
        options = ctk.CTkFrame(panel, fg_color="transparent")
        options.pack(fill="x", padx=PAD, pady=(10, 0))
        ctk.CTkLabel(options, text="Экспорт медиа:", font=font(13, "bold"), text_color=INK).pack(side="left", padx=(0, PAD))
        self.include_media_var = ctk.BooleanVar(value=get_export_include_media())
        self.media_check = ctk.CTkCheckBox(
            options, text="Скачивать вложения", variable=self.include_media_var, command=self._toggle_media_options,
        )
        self.media_check.pack(side="left")
        self.limit_label = ctk.CTkLabel(options, text="", font=font(12), text_color=TEXT_MUTED)
        self.limit_label.pack(side="right")
        self.media_row = ctk.CTkFrame(panel, fg_color="transparent")
        self.media_type_vars = {}
        self.media_type_checks = []
        for idx, (key, label) in enumerate(MEDIA_TYPES.items()):
            self.media_row.grid_columnconfigure(idx, weight=1)
            var = self.media_type_vars[key] = ctk.BooleanVar(value=True)
            check = ctk.CTkCheckBox(self.media_row, text=label, variable=var, width=64, command=self._update_destination)
            check.grid(row=0, column=idx, sticky="w")
            self.media_type_checks.append(check)

        self.actions = ctk.CTkFrame(panel, fg_color="transparent")
        self.actions.pack(fill="x", padx=PAD, pady=12)
        self.export_btn = ctk.CTkButton(
            self.actions, text="Экспортировать выбранные", image=icon("download", 18, "white"),
            command=self._export_selected, width=250, height=38, corner_radius=BTN_RADIUS, **accent_style(),
        )
        self.export_btn.pack(side="right")
        self.pause_btn = ctk.CTkButton(
            self.actions, text="Пауза", image=icon("pause", 16), command=self._toggle_pause,
            width=148, state="disabled", **secondary_style(),
        )
        self.stop_btn = ctk.CTkButton(
            self.actions, text="Стоп", image=icon("stop", 16, "danger"), command=self._stop,
            width=94, state="disabled", **quiet_style(),
        )
        self.destination = PrivateLabel(
            self.actions, text="", image=icon("folder", 18, "blue"), compound="left", anchor="w",
            justify="left", wraplength=525, font=font(13), text_color=INK,
        )
        self.destination.pack(side="left", fill="x", expand=True, padx=(0, PAD_SM))
        self._folder = ""
        self._toggle_media_options()

    def _build_status(self):
        self.status_label = PrivateLabel(
            self, placeholder="Приватный режим. Персональные данные скрыты.",
            text_color=TEXT_MUTED, anchor="w", justify="left", font=font(12),
            height=20, wraplength=840,
        )
        self.status_label.pack(side="bottom", fill="x", pady=(5, 0))
        self.progress = ctk.CTkProgressBar(self, mode="indeterminate", height=6, fg_color=BORDER, progress_color=ACCENT)
        self.export_progress = ctk.CTkProgressBar(self, mode="determinate", height=7, fg_color=BORDER, progress_color=ACCENT)
        self.progress_detail_label = PrivateLabel(
            self, text="", text_color=BLUE_TEXT, font=font(13, "bold"), anchor="w", justify="left",
            height=22, wraplength=840,
        )
        for label in (self.destination, self.status_label, self.progress_detail_label):
            label.bind("<Configure>", lambda _event, w=label: self._wrap(w))

    def _wrap(self, label):
        gap = 32 if label is self.destination else 4
        width = max(120, int(self._reverse_widget_scaling(label.winfo_width())) - gap)
        if abs(width - label.cget("wraplength")) > 2:
            label.configure(wraplength=width)

    def refresh_privacy(self):
        self.search_entry.configure(show="•" if is_private() else "")
        for label in (self.destination, self.status_label, self.progress_detail_label):
            label.refresh_privacy()
        for card in self._cards:
            card.refresh_privacy()

    def _refresh_limit(self, _event=None):
        if not self._exporting:
            limit = get_export_message_limit()
            self.limit_label.configure(text=f"До {limit} сообщений на чат" if limit else "Вся доступная история")

    def _source_types(self):
        return self.check_groups.get(), self.check_channels.get(), self.check_private.get()

    def _update_source_hint(self):
        types = self._source_types()
        if not any(types):
            hint = "Выберите тип чата"
        elif self._requested_types and types != self._requested_types:
            hint = "Загрузите заново"
        else:
            hint = ""
        self.source_hint.configure(text=hint)

    def _load_dialogs(self):
        if self._loading or not self._allowed():
            return
        types = self._source_types()
        if not any(types):
            messagebox.showwarning("Экспорт", "Выберите хотя бы один тип чата для загрузки.")
            return
        if self.selected_ids:
            if not messagebox.askyesno(
                "Загрузить список", "При повторной загрузке все отметки будут сняты. Загрузить список заново?",
            ):
                return
            if self._loading or not self._allowed():
                return
        self.set_loading(True, "Загружаю список диалогов…")
        if not self._allowed():
            self.set_loading(False)
            return
        self._requested_types = types
        self._update_source_hint()
        self.dialogs = []
        self.selected_ids.clear()
        self._reset_filters()
        self.on_load_dialogs(*types)

    def _toggle_media_options(self):
        show = self.include_media_var.get()
        for cb in self.media_type_checks:
            cb.configure(state="normal" if show and not self._exporting else "disabled")
        if show:
            self.media_row.pack(fill="x", padx=PAD, pady=(PAD_SM, 0), before=self.actions)
        else:
            self.media_row.pack_forget()
        self._update_destination()

    def _update_destination(self):
        if self._exporting:
            text = self._folder if len(self._folder) <= 68 else "…" + self._folder[-67:]
            text = f"Папка: {text}" if text else "Сохраняю выбранные чаты…"
        elif self._loading:
            text = "Загружаю только список, без истории сообщений."
        elif self.include_media_var.get() and not any(v.get() for v in self.media_type_vars.values()):
            self.destination.configure(text="Выберите тип вложений или отключите их скачивание.", text_color=DANGER_TEXT)
            return
        else:
            text = "После нажатия кнопки выберите папку для новой копии."
        self.destination.configure(text=text, text_color=INK)

    def get_export_options(self):
        return {
            "include_media": bool(self.include_media_var.get()),
            "media_types": {key: bool(var.get()) for key, var in self.media_type_vars.items()},
        }

    def _schedule_filter(self):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(200, self._apply_filter)
        self.reset_btn.configure(state="normal")

    def destroy(self):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self.progress.stop()
        super().destroy()

    def _reset_filters(self):
        self._views = {False: ListWindow(), True: ListWindow()}
        self._show_chats(review=False)

    def _toggle_review(self):
        view = self._views[self._review]
        view.remember(self.scroll._parent_canvas)
        view.filter(self.section_var.get(), self.search_var.get())
        self._show_chats(review=not self._review)

    def _show_chats(self, review):
        self._review = review
        view = self._views[review]
        self.section_var.set(view.section)
        self.search_var.set(view.query)
        self._apply_filter(remember=False)

    def set_dialogs(self, dialogs):
        self.dialogs = list(dialogs)
        self.selected_ids.intersection_update(p.chat_id for p in self.dialogs)
        if not self.dialogs:
            self._requested_types = None
            self._folder = ""
            self.status_label.configure(text="")
            self._hide_export_progress()
            self._update_source_hint()
            self._reset_filters()
        else:
            self._apply_filter()

    def append_dialogs(self, dialogs):
        if self._search_job is not None:
            self._apply_filter()
        for place in dialogs:
            self.dialogs.append(place)
            if self._matches(place):
                self._filtered.append(place)
                if len(self._cards) < VISIBLE_LIMIT:
                    self._build_card(place)
        self._update_counters(visible=len(self._filtered))

    def _matches(self, place: Place):
        if self._review and place.chat_id not in self.selected_ids:
            return False
        types = SECTIONS.get(self.section_var.get())
        if types and place.type_str not in types:
            return False
        search = self.search_var.get().strip().casefold()
        return not search or search in (place.title or "").casefold() or search in str(place.chat_id)

    def _apply_filter(self, remember=True):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
            self._search_job = None
        view = self._views[self._review]
        if remember:
            view.remember(self.scroll._parent_canvas)
        view.filter(self.section_var.get(), self.search_var.get())
        self._filtered = [p for p in self.dialogs if self._matches(p)]
        self._filtered.sort(key=lambda p: (p.title or "").casefold())
        self._render_page()

    def _go_page(self, page):
        if self._search_job is not None:
            self._apply_filter()
            return
        view = self._views[self._review]
        view.remember(self.scroll._parent_canvas)
        view.page = page
        self._render_page()

    def _render_page(self):
        view = self._views[self._review]
        start, end = view.bounds(len(self._filtered), VISIBLE_LIMIT)
        while len(self._cards) > end - start:
            self._cards.pop().destroy()
        for index, place in enumerate(self._filtered[start:end]):
            if index < len(self._cards):
                self._cards[index].set_place(place, selected=place.chat_id in self.selected_ids)
            else:
                self._build_card(place)
        self._update_counters(visible=len(self._filtered))
        self.pages.restore_scroll(view, self.scroll._parent_canvas)

    def _build_card(self, place: Place):
        card = ChatCard(
            self.scroll, place, selected=place.chat_id in self.selected_ids, compact=True,
            on_check=self._on_check, on_click=self._on_card_click,
        )
        if self._exporting:
            card.mark.configure(state="disabled")
            card.configure(cursor="")
        card.pack(fill="x", pady=(0, 1))
        self._cards.append(card)
        return card

    def _on_card_click(self, card: ChatCard):
        if not self._exporting:
            card.set_checked(not card.is_checked)
            self._on_check(card.place.chat_id, card.is_checked)

    def _set_visible_checks(self, value: bool):
        if self._exporting:
            return
        if self._search_job is not None:
            self._apply_filter()
        for card in self._cards:
            if card.is_checked != value:
                card.set_checked(value)
            if value:
                self.selected_ids.add(card.place.chat_id)
            else:
                self.selected_ids.discard(card.place.chat_id)
        if self._review and not value:
            self._apply_filter()
        else:
            self._update_counters()

    def _selected_chat_ids(self):
        return list(self.selected_ids)

    def _on_check(self, chat_id, checked):
        if self._exporting:
            return
        if checked:
            self.selected_ids.add(chat_id)
        else:
            self.selected_ids.discard(chat_id)
        if self._review and not checked:
            self._apply_filter()
            return
        self._update_counters()

    def _show_empty(self):
        if self.dialogs and self._review and not self.selected_ids:
            title, hint = "Все отметки сняты", "Вернитесь ко всем чатам, чтобы выбрать другие."
        elif self.dialogs:
            title, hint = "Совпадений нет", "Проверьте название, ID или сбросьте фильтры."
        elif self._loading:
            title, hint = "Загружаю список…", "Чаты появятся здесь по мере загрузки."
        elif self._requested_types:
            title, hint = "Чатов пока нет", "Проверьте типы чатов и повторите загрузку."
        else:
            title, hint = "Начните со списка чатов", "Выберите типы чатов и нажмите «Загрузить список». Затем отметьте нужные строки."
        self.empty_title.configure(text=title)
        self.empty_hint.configure(text=hint)
        self.scroll.pack_forget()
        self.empty.pack(expand=True)

    def _update_counters(self, visible=None):
        if visible is not None:
            self._matched = visible
        count = len(self._cards)
        selected = len(self.selected_ids)
        in_view = len(self.selected_ids.intersection(card.place.chat_id for card in self._cards))
        hidden = selected - in_view
        view = self._views[self._review]
        self.pages.display(view, self._matched, VISIBLE_LIMIT)
        shown = f"Показано {count} из {len(self.dialogs)}"
        if self._matched > VISIBLE_LIMIT:
            shown = f"Первые {count} из {self._matched}" if not view.page else f"Показано {count} из {self._matched}"
        if selected:
            shown += f"   ·   Выбрано: {selected}"
        if hidden:
            shown += f"   ·   Скрыто выбранных: {hidden}"
        self.counter_label.configure(text=shown, text_color=DANGER_TEXT if hidden else BLUE_TEXT)
        if count:
            self.empty.pack_forget()
            self.scroll.pack(fill="both", expand=True, padx=1, pady=(0, PAD_SM))
        else:
            self._show_empty()

        filtered = self._review or self.section_var.get() != "Все" or bool(self.search_var.get())
        self.reset_btn.configure(state="normal" if filtered else "disabled")
        self.review_btn.configure(
            text="Все чаты" if self._review else f"Показать выбранные · {selected}",
            state="normal" if selected or self._review else "disabled",
        )
        self.select_btn.configure(state="normal" if count > in_view and not self._exporting else "disabled")
        self.clear_btn.configure(state="normal" if in_view and not self._exporting else "disabled")
        if selected and not self._loading:
            self.load_btn.configure(state="normal", image=icon("refresh", 16), **secondary_style())
        else:
            self.load_btn.configure(image=icon("refresh", 16, "white"), **accent_style())
            set_accent_enabled(self.load_btn, not self._loading)
        set_accent_enabled(self.export_btn, bool(selected) and not self._loading)

    def _allowed(self):
        if is_private():
            messagebox.showwarning("Экспорт", "Для загрузки списка или экспорта выключите приватный режим.")
            return False
        return self.can_start()

    def _export_selected(self):
        if self._loading or not self._allowed():
            return
        if self._search_job is not None:
            self._apply_filter()
        selected = self._selected_chat_ids()
        if not selected:
            messagebox.showinfo("Экспорт", "Отметьте один или несколько чатов.")
            return
        if self.include_media_var.get() and not any(var.get() for var in self.media_type_vars.values()):
            messagebox.showwarning("Экспорт", "Выберите хотя бы один тип медиа или отключите скачивание вложений.")
            return
        hidden = len(set(selected).difference(card.place.chat_id for card in self._cards))
        if hidden:
            if not messagebox.askyesno(
                "Экспорт скрытых чатов",
                f"Выбрано: {len(selected)}. Скрыто выбранных: {hidden}.\n"
                "В копию попадут и чаты на других страницах или вне фильтра. Экспортировать все выбранные?",
                default="no",
            ):
                return
            if self._loading or not self._allowed() or set(selected) != self.selected_ids:
                return
        folder = filedialog.askdirectory(title=f"Папка для экспорта · выбрано чатов: {len(selected)}")
        if folder and not self._loading and self._allowed() and set(selected) == self.selected_ids:
            self._folder = folder
            self.on_export_places(folder, selected, self.get_export_options())

    def _set_busy(self, loading, exporting=False):
        self._loading = loading
        if exporting != self._exporting:
            for card in self._cards:
                card.mark.configure(state="disabled" if exporting else "normal")
                card.configure(cursor="" if exporting else "hand2")
        self._exporting = exporting
        self._paused = self._stopping = False
        for check in self.source_checks:
            check.configure(state="disabled" if loading else "normal")
        self.media_check.configure(state="disabled" if exporting else "normal")
        self._toggle_media_options()
        self.progress.stop()
        self.progress.pack_forget()
        state = "normal" if loading else "disabled"
        self.pause_btn.configure(state=state, text="Пауза", image=icon("pause", 16))
        self.stop_btn.configure(state=state)
        if loading:
            self.export_btn.pack_forget()
            self.stop_btn.pack(side="right", before=self.destination)
            self.pause_btn.pack(side="right", padx=(0, PAD_SM), before=self.destination)
        else:
            self.stop_btn.pack_forget()
            self.pause_btn.pack_forget()
            self.export_btn.pack(side="right", before=self.destination)
        self._update_counters()

    def set_loading(self, loading: bool, label: str | None = None):
        self._set_busy(loading)
        if loading:
            self._hide_export_progress()
            self.status_label.configure(text=label or "Загружаю список…")
            self.progress.pack(side="bottom", fill="x", pady=(PAD_SM, 0), before=self.list_area)
            self.progress.start()
        else:
            self.status_label.configure(text=label or "")

    def _toggle_pause(self):
        if not self._loading or self._stopping:
            return
        if self._paused:
            scan_paused.clear()
            self._paused = False
            self.pause_btn.configure(text="Пауза", image=icon("pause", 16))
            self.status_label.configure(text="Продолжаю…")
            if not self._exporting:
                self.progress.start()
        else:
            scan_paused.set()
            self._paused = True
            self.progress.stop()
            self.pause_btn.configure(text="Продолжить", image=icon("arrow", 16))
            self.status_label.configure(text="Пауза. Нажмите «Продолжить», чтобы возобновить.")

    def _stop(self):
        if not self._loading or self._stopping:
            return
        self._stopping = True
        scan_stop_requested.set()
        scan_paused.clear()
        self.progress.stop()
        self.pause_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")
        self.status_label.configure(text="Останавливаю…")

    def _hide_export_progress(self):
        self._export_total_chats = 0
        self._export_done_chats = 0
        self._export_total_messages = None
        self._export_messages_known = False
        self._export_done_messages = 0
        self.export_progress.set(0)
        self.export_progress.pack_forget()
        self.progress_detail_label.configure(text="")
        self.progress_detail_label.pack_forget()

    def start_export_progress(self, total_chats, parallel_chats=None):
        # App запускает показ при отправке и повторно при ответе overall_start.
        if not self._exporting:
            self._set_busy(True, exporting=True)
            self._hide_export_progress()
            self.progress_detail_label.pack(side="bottom", fill="x", pady=(4, 0), before=self.list_area)
            self.export_progress.pack(side="bottom", fill="x", pady=(PAD_SM, 0), before=self.list_area)
            self.export_progress.configure(progress_color=ACCENT)
        self._export_total_chats = int(total_chats or 0)
        self._parallel = parallel_chats
        self.update_export_progress({})

    def update_export_progress(self, payload, current_title=None):
        if payload.get("total_chats") is not None:
            self._export_total_chats = int(payload["total_chats"])
        if payload.get("done_chats") is not None:
            self._export_done_chats = int(payload["done_chats"])
        if payload.get("done_messages") is not None:
            self._export_done_messages = int(payload["done_messages"])
        if "total_messages" in payload:
            volume = payload["total_messages"]
            self._export_total_messages = int(volume) if volume is not None else None
            self._export_messages_known = bool(payload.get("total_messages_known"))

        # При недоступном счётчике хотя бы одного чата сумма неполная.
        # Деление на неё покажет 100% задолго до конца экспорта.
        done, total = self._export_done_chats, self._export_total_chats
        count, volume = self._export_done_messages, self._export_total_messages
        if self._export_messages_known and volume:
            ratio = count / volume
            percent = min(100, 100 * count // volume)
            detail = f"{percent}% сообщений   ·   Осталось: {max(0, volume - count)}"
        else:
            ratio = done / total if total else 0
            detail = f"Сообщения: {count}"
        self.export_progress.set(max(0, min(1, ratio)))
        parts = [f"Чаты: {done} из {total}", detail]
        if current_title:
            title = " ".join(str(current_title).split())
            parts.append(title if len(title) <= 35 else title[:34] + "…")
        elif self._parallel:
            parts.append(f"Параллельно: {self._parallel}")
        self.progress_detail_label.configure(text="   ·   ".join(parts), text_color=BLUE_TEXT)

    def finish_export_progress(self, stopped=False):
        if not stopped:
            self.export_progress.set(1)
        color = TEXT_MUTED if stopped else SUCCESS
        self.export_progress.configure(progress_color=color)
        result = "Экспорт прерван" if stopped else "Экспорт завершён"
        self.progress_detail_label.configure(
            text=f"{result}   ·   Чаты: {self._export_done_chats} из {self._export_total_chats}   ·   Сообщения: {self._export_done_messages}",
            text_color=color,
        )
        self._folder = ""
        self.set_loading(False)
