
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Навигация по результатам скана и выбор нескольких чатов."""
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import (
    Place, get_current_session, get_scan_include_groups, get_scan_include_channels, get_scan_include_private,
    get_api_config, get_scan_limit, save_api_config,
)
from ui.art import icon, empty_folder
from ui.cache_export import export_places_to_csv, export_places_to_json
from ui.chat_card import ChatCard
from ui.confirm_dialog import confirm_action
from ui.plural import in_chats
from ui.privacy import is_private, personal
from ui.virtual_list import VirtualList, saved_position
from ui.queues import request_queue, scan_paused, scan_stop_requested
from ui.theme import (
    ACCENT, ACCENT_HOVER, BLUE_TEXT, BORDER, BTN_SECTION, BTN_SECTION_HOVER, BTN_TEXT, BTN_TEXT_ON_COLOR,
    DANGER_SOFT, DANGER_TEXT, INK, PAD, RADIUS, ROW_BG, SOFT_BLUE, SURFACE, TEXT_MUTED, font,
    accent_style, quiet_style, secondary_style,
)
from ui.tooltip import bind_tooltip
from ui.widgets import PageHeader, PlaceholderEntry, set_accent_enabled

_SORTS = ["По названию", "По числу сообщений", "Сначала новые"]
_SECTIONS = {"all": (), "groups": ("Группа", "Супергруппа"), "channels": ("Канал",), "private": ("Личный", "Бот")}


class _StatusLabel(ctk.CTkLabel):
    """App пишет сюда и статусы с именами чатов и аккаунтов."""
    _original = ""

    def configure(self, **kwargs):
        if "text" in kwargs:
            self._original = kwargs["text"]
            kwargs["text"] = personal(self._original, "Приватный режим. Данные и статусы скрыты.")
        super().configure(**kwargs)

    def refresh_privacy(self):
        self.configure(text=self._original)


class PlacesFrame(ctk.CTkFrame):
    can_start = staticmethod(lambda: True)
    on_delete_start = None

    def __init__(self, parent, on_open_place, on_start_scan=None, on_refresh_cache=None, on_export_places=None, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self.on_open_place = on_open_place
        self.on_start_scan = on_start_scan
        self.on_refresh_cache = on_refresh_cache
        self.on_export_places = on_export_places
        self.places = []
        self._selected_chat_ids = set()
        self._selected_place = self._search_job = None
        self._scanning = self._paused = False
        self.current_section = "all"
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.header = PageHeader(self, "Чаты", "Откройте переписку или отметьте несколько чатов.", icon="chats")
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        actions = self.header.actions
        self._scan_tools = ctk.CTkFrame(actions, fg_color="transparent")
        self._scan_tools.pack(side="left")
        if on_refresh_cache:
            self.cache_btn = ctk.CTkButton(self._scan_tools, text="", image=icon("refresh"), height=38, width=38,
                                         command=lambda: self.can_start() and on_refresh_cache(), **secondary_style())
            self.cache_btn.pack(side="left", padx=(0, 8))
            bind_tooltip(self.cache_btn, "Обновить из кэша  ·  F5. Без подключения к Telegram.")
        self.options_btn = ctk.CTkButton(self._scan_tools, text="Параметры", image=icon("filter"), width=132,
                                         height=38, command=self._toggle_scope, **secondary_style())
        self.options_btn.pack(side="left", padx=(0, 8))
        self._run_tools = ctk.CTkFrame(actions, fg_color="transparent")
        self.pause_btn = ctk.CTkButton(self._run_tools, text="Пауза", image=icon("pause"), width=136,
                                       height=38, command=self._toggle_pause, **secondary_style())
        self.pause_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = ctk.CTkButton(self._run_tools, text="Стоп", image=icon("stop", tone="danger"), width=90,
                                      height=38, command=self._stop_scan, fg_color=DANGER_SOFT,
                                      hover_color=("#FFD6DF", "#602942"), text_color=DANGER_TEXT,
                                      text_color_disabled=TEXT_MUTED)
        self.stop_btn.pack(side="left", padx=(0, 8))
        self.scan_btn = ctk.CTkButton(actions, text="Сканировать", image=icon("search", 18, "white"),
                                      height=38, width=150, font=font(14, "bold"), command=self._start_scan,
                                      **accent_style())
        self.scan_btn.pack(side="right")
        bind_tooltip(self.scan_btn, "Найти свои сообщения в текущих диалогах  ·  Ctrl+S")
        self._build_scope()

        panel = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        panel.grid(row=2, column=0, sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(4, weight=1)
        tools = ctk.CTkFrame(panel, fg_color="transparent")
        tools.grid(row=0, column=0, sticky="ew", padx=PAD, pady=(14, 10))
        tools.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tools, text="", image=icon("search", 20, "blue"), width=24).grid(row=0, column=0, padx=(0, 8))
        self.search_var = ctk.StringVar()
        self.search_entry = PlaceholderEntry(tools, placeholder_text="Поиск по названию или ID чата     Ctrl+F",
                                             textvariable=self.search_var, height=38, font=font(14))
        self.search_entry.grid(row=0, column=1, sticky="ew")
        self.search_entry.bind("<Return>", self._open_match)
        self.search_var.trace_add("write", self._schedule_filter)
        self.clear_btn = ctk.CTkButton(tools, text="", image=icon("close", 16), width=34, height=34,
                                      command=self._reset_filters, **quiet_style())
        self.clear_btn.grid(row=0, column=2, padx=(6, 0))
        bind_tooltip(self.clear_btn, "Сбросить поиск и показать все разделы")
        self.sort_var = ctk.StringVar(value="По названию")
        self.sort_combo = ctk.CTkComboBox(tools, values=_SORTS,
                                         variable=self.sort_var, width=182, height=38, state="readonly",
                                         command=lambda _: self._apply_sort_filter())
        self.sort_combo.grid(row=0, column=3, padx=(12, 0))
        self.view_checked = ctk.BooleanVar(value=False)
        self.checked_filter = ctk.CTkButton(tools, text="Отмеченные", image=icon("check", 16),
                                          command=self._review_selection, width=138, height=38, **quiet_style())
        self.checked_filter.grid(row=0, column=4, padx=(10, 0))
        bind_tooltip(self.checked_filter, "Сверить выбор во всех разделах. Фильтры и поиск будут сброшены.")
        menu = ctk.CTkFrame(panel, fg_color="transparent")
        menu.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, 12))
        self._tabs = {}
        for key, title in (("all", "Все"), ("groups", "Группы"), ("channels", "Каналы"), ("private", "Личные")):
            button = ctk.CTkButton(menu, text=title, command=lambda k=key: self._set_section(k), font=font(13),
                                   width=86, height=31, **quiet_style())
            button.pack(side="left", padx=(0, 5))
            self._tabs[key] = (title, button)
        for label, method in (("JSON", self._export_json), ("CSV", self._export_csv)):
            button = ctk.CTkButton(menu, text=label, command=method, width=58, height=31, font=font(12, "bold"),
                                   **quiet_style())
            button.pack(side="right", padx=(6, 0))
            bind_tooltip(button, "Все чаты, включая скрытые. JSON содержит превью сообщений." if label == "JSON"
                         else "Сохранить весь список чатов и число сообщений, без переписки.")
        ctk.CTkLabel(menu, text="Список", text_color=TEXT_MUTED, font=font(12)).pack(side="right", padx=3)

        strip = ctk.CTkFrame(panel, fg_color=ROW_BG, corner_radius=0)
        strip.grid(row=2, column=0, sticky="ew", padx=2)
        self.select_btn = ctk.CTkButton(strip, text="Выбрать видимые", height=32, width=153, fg_color=ROW_BG,
                                       text_color=BLUE_TEXT, hover_color=SOFT_BLUE, font=font(12, "bold"),
                                       command=self._toggle_visible)
        self.select_btn.pack(side="left", padx=(6, 0))
        bind_tooltip(self.select_btn, "Только строки, середина которых на экране. Остальные отметки сохраняются.")
        self.reset_selection_btn = ctk.CTkButton(strip, text="Снять все", fg_color=ROW_BG, hover_color=SOFT_BLUE,
                                                text_color=BLUE_TEXT, command=self._clear_selection,
                                                height=32, width=88, font=font(12))
        self.reset_selection_btn.pack(side="left")
        self.counter_label = ctk.CTkLabel(strip, text="", height=38, font=font(12), text_color=TEXT_MUTED)
        self.counter_label.pack(side="right", padx=18)
        self.progress = ctk.CTkProgressBar(panel, mode="indeterminate", height=3)
        self.scroll = VirtualList(panel, 64, self._build_place_card, self._update_card, self._update_counter,
                                  fg_color=SURFACE, corner_radius=0)
        self.scroll.grid(row=4, column=0, sticky="nsew", padx=(6, 2), pady=4)
        footer = ctk.CTkFrame(panel, fg_color="transparent")
        footer.grid(row=5, column=0, sticky="ew", padx=PAD, pady=(0, 6))
        ctk.CTkLabel(footer, text="", image=icon("info", 16, "muted")).pack(side="left", padx=(0, 7))
        self.status_label = _StatusLabel(footer, text="", anchor="w", height=30, text_color=TEXT_MUTED,
                                         font=font(12), justify="left", wraplength=800)
        self.status_label.pack(side="left", fill="x", expand=True)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.open_btn = ctk.CTkButton(bottom, text="Открыть", image=icon("arrow", 17, "white"), compound="right",
                                      command=self._open_selected, width=123, height=38, **accent_style())
        self.open_btn.pack(side="left")
        self.selection_hint = ctk.CTkLabel(bottom, text="", anchor="w", font=font(12), text_color=TEXT_MUTED)
        self._bottom = bottom
        self.delete_batch_btn = ctk.CTkButton(bottom, text="Удалить в выбранных чатах", width=227, height=38,
                                              image=icon("trash", 17, "danger"), command=self._delete_in_selected_places,
                                              fg_color=DANGER_SOFT, hover_color=("#FFD6DF", "#602942"),
                                              text_color=DANGER_TEXT, text_color_disabled=TEXT_MUTED)
        self.export_chats_btn = ctk.CTkButton(bottom, text="Экспорт выбранных", image=icon("export", 17, "blue"),
                                              command=self._export_selected_places, width=182, height=38,
                                              **secondary_style())
        bind_tooltip(self.delete_batch_btn, "Без скана во всех отмеченных чатах, включая скрытые. "
                     "Под удаление могут попасть и сообщения за пределами списка.")
        bind_tooltip(self.export_chats_btn, "Сохранить историю всех авторов. Включает скрытые отметки.")
        self.set_places([])
        self.refresh_privacy()

    def refresh_privacy(self):
        self.search_entry.configure(show="•" if is_private() else "")
        self.status_label.refresh_privacy()
        for card in self.scroll.rows.values():
            card.refresh_privacy()

    def view_state(self):
        return {"section": self.current_section, "sort": self.sort_var.get(),
                "query": self.search_var.get(), "position": self.scroll.position()}

    def restore_view(self, state):
        if not isinstance(state, dict):
            return
        self._selected_chat_ids.clear()
        self._selected_place = None
        self.view_checked.set(False)
        section = state.get("section")
        self.current_section = section if isinstance(section, str) and section in _SECTIONS else "all"
        self.sort_var.set(state["sort"] if state.get("sort") in _SORTS else _SORTS[0])
        self.search_var.set(state["query"] if isinstance(state.get("query"), str) else "")
        self._apply_sort_filter(position=saved_position(state))

    def _allowed(self):
        if is_private():
            messagebox.showwarning("Приватный режим", "Чтобы удалить сообщения или сохранить данные, выключите приватный режим.")
            return False
        return self.can_start()

    def _build_scope(self):
        self.scope = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        self.scope.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.scope.grid_remove()
        self.scope.grid_columnconfigure(4, weight=1)
        self.check_groups = ctk.BooleanVar(value=get_scan_include_groups())
        self.check_channels = ctk.BooleanVar(value=get_scan_include_channels())
        self.check_private = ctk.BooleanVar(value=get_scan_include_private())
        ctk.CTkLabel(self.scope, text="Где искать", font=font(13, "bold")).grid(row=0, column=0, padx=PAD, pady=(12, 6))
        self._checks = []
        for i, (text, var) in enumerate((("Группы", self.check_groups), ("Каналы", self.check_channels),
                                        ("Личные", self.check_private)), 1):
            cb = ctk.CTkCheckBox(self.scope, text=text, variable=var, width=94, checkbox_width=20, checkbox_height=20,
                                 command=self._describe_scope)
            cb.grid(row=0, column=i, padx=5, pady=(12, 6))
            self._checks.append(cb)
        ctk.CTkLabel(self.scope, text="Глубина", font=font(13)).grid(row=0, column=5, pady=(12, 6))
        self.depth_options = [("10 моих на чат", 10), ("50 моих на чат", 50), ("Без ограничения", None)]
        depth = get_api_config().get("scan_depth_per_chat", 10)
        default = next((name for name, value in self.depth_options if value == depth), self.depth_options[0][0])
        self.depth_var = ctk.StringVar(value=default)
        self.depth_combo = ctk.CTkComboBox(self.scope, values=[name for name, _ in self.depth_options],
                                            variable=self.depth_var, state="readonly", width=174, height=34,
                                            command=lambda _: self._describe_scope())
        self.depth_combo.grid(row=0, column=6, padx=PAD, pady=(12, 6))
        self._scope_hint = ctk.CTkLabel(self.scope, text="", text_color=TEXT_MUTED, anchor="w",
                                        font=font(12), justify="left", height=22, wraplength=810)
        self._scope_hint.grid(row=1, column=0, columnspan=7, sticky="ew", padx=PAD, pady=(0, 10))
        bind_tooltip(self.depth_combo, "При пустом ответе общего поиска скан переходит к следующему чату. "
                     "При недоступном поиске и в каналах проверяется до 150 или 750 сообщений всех авторов.")
        self._describe_scope()

    def _describe_scope(self):
        depth = dict(self.depth_options).get(self.depth_var.get())
        limit = get_scan_limit()
        mode = f"до {depth} ваших сообщений на чат" if depth else (
            f"лимит из настроек: {limit}" if limit else "без ограничения глубины")
        locations = [name for name, cb in zip(("Группы", "Каналы", "Личные"), self._checks, strict=True) if cb.get()]
        source = "Все диалоги" if len(locations) == 3 else ", ".join(locations)
        self.header.subtitle.configure(text=f"{source}  ·  {mode}" if source else "Выберите, где искать сообщения.")
        if depth:
            text = f"В каналах и при сбое поиска проверим до {depth * 15} последних сообщений всех авторов. Более старые можно пропустить."
        else:
            text = ("Лимит из настроек ограничивает число ваших сообщений при поиске и всех авторов при чтении истории."
                    if limit else "Если поиск недоступен, проверим всю доступную историю. Это может занять больше времени.")
        self._scope_hint.configure(text=text)

    def _toggle_scope(self):
        if self.scope.winfo_manager():
            self.scope.grid_remove()
            self.options_btn.configure(text="Параметры", **secondary_style())
        else:
            self.scope.grid()
            self.options_btn.configure(text="Свернуть", fg_color=SOFT_BLUE, text_color=BLUE_TEXT)

    def _schedule_filter(self, *_):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(180, self._apply_sort_filter)

    def _flush_filter(self):
        if self._search_job is not None:
            self._apply_sort_filter()
        self.scroll.sync_window()

    def _open_match(self, _event=None):
        self._apply_sort_filter()
        if self.scroll.items:
            self.on_open_place(self.scroll.items[0])

    def _reset_filters(self):
        self.current_section = "all"
        self.view_checked.set(False)
        self.search_var.set("")
        self._apply_sort_filter()

    def _review_selection(self):
        enable = not self.view_checked.get()
        self.current_section = "all"
        self.search_var.set("")
        self.view_checked.set(enable)
        self._apply_sort_filter()

    def _set_section(self, key):
        self.current_section = key
        self._apply_sort_filter()

    def _update_section_buttons(self):
        for key, (title, btn) in self._tabs.items():
            n = sum(1 for p in self.places if not _SECTIONS[key] or p.type_str in _SECTIONS[key])
            active = key == self.current_section
            btn.configure(text=f"{title}  {n}", fg_color=ACCENT if active else BTN_SECTION,
                          hover_color=ACCENT_HOVER if active else BTN_SECTION_HOVER,
                          text_color=BTN_TEXT_ON_COLOR if active else BTN_TEXT)
        review = self.view_checked.get()
        self.checked_filter.configure(text="Все чаты" if review else "Отмеченные",
                                      text_color=BLUE_TEXT if review else INK,
                                      fg_color=SOFT_BLUE if review else BTN_SECTION)

    def _start_scan(self):
        if self._scanning:
            return
        if is_private():
            messagebox.showwarning("Приватный режим", "Для сканирования выключите приватный режим.")
            return
        if not self.can_start():
            return
        if not any(cb.get() for cb in self._checks):
            if not self.scope.winfo_manager():
                self._toggle_scope()
            self.status_label.configure(text="Выберите хотя бы один тип чатов.")
            return
        if not get_current_session():
            messagebox.showwarning("Сканирование", "Сначала добавьте аккаунт в левой панели.")
            return
        # После согласия App уже удерживает слот скана.
        if not self.can_start() or (self.on_start_scan and self.on_start_scan() is False):
            return
        self.set_scanning(True, label="Сканирую")
        self.status_label.configure(text="Сканирую диалоги…")
        depth_val = None
        for label, val in self.depth_options:
            if self.depth_var.get() == label:
                depth_val = val
                break
        try:
            c = get_api_config()
            c["scan_include_groups"] = self.check_groups.get()
            c["scan_include_channels"] = self.check_channels.get()
            c["scan_include_private"] = self.check_private.get()
            c["scan_depth_per_chat"] = depth_val
            save_api_config(c)
        except Exception:
            pass
        request_queue.put((
            "scan",
            self.check_groups.get(),
            self.check_channels.get(),
            self.check_private.get(),
            scan_paused,
            depth_val,
            scan_stop_requested,
        ))

    def _toggle_pause(self):
        if not self._scanning:
            return
        if self._paused:
            scan_paused.clear()
            self._paused = False
            self.pause_btn.configure(text="Пауза")
            self.status_label.configure(text="Продолжаю операцию...")
        else:
            scan_paused.set()
            self._paused = True
            self.pause_btn.configure(text="Продолжить")
            self.status_label.configure(text="Пауза. Нажмите «Продолжить» для возобновления.")

    def _stop_scan(self):
        if not self._scanning:
            return
        scan_stop_requested.set()
        scan_paused.clear()
        self.stop_btn.configure(state="disabled")
        self.pause_btn.configure(state="disabled")
        self.status_label.configure(text="Останавливаю операцию...")

    def set_scanning(self, scanning: bool, label: str | None = None):
        self._scanning = scanning
        self._paused = False
        if scanning:
            if self.scope.winfo_manager():
                self._toggle_scope()
            self._scan_tools.pack_forget()
            self._run_tools.pack(side="left")
            set_accent_enabled(self.scan_btn, False, text=label or "Выполняется")
            self.pause_btn.configure(state="normal", text="Пауза")
            self.stop_btn.configure(state="normal")
            self.progress.grid(row=3, column=0, sticky="ew", padx=2)
            self.progress.start()
        else:
            self._run_tools.pack_forget()
            self._scan_tools.pack(side="left")
            set_accent_enabled(self.scan_btn, True, text="Сканировать")
            self.progress.stop()
            self.progress.grid_remove()
        if not self.places:
            self._apply_sort_filter()
        else:
            self._update_counter()

    def set_places(self, places):
        self.places = list(places)
        self._selected_chat_ids.intersection_update(p.chat_id for p in self.places)
        if not self._selected_chat_ids:
            self.view_checked.set(False)
        self._apply_sort_filter(position=self.scroll.position())

    def _build_place_card(self, place: Place):
        return ChatCard(
            self.scroll, place, selected=place.chat_id in self._selected_chat_ids, compact=False,
            on_check=self._on_card_check, on_click=self._on_card_click, on_double_click=self.on_open_place,
        )

    def _update_card(self, card, place):
        card.set_place(place, place.chat_id in self._selected_chat_ids, place is self._selected_place)

    def _on_card_click(self, card: ChatCard):
        for row in self.scroll.rows.values():
            row.set_active(row is card)
        self._selected_place = card.place
        self._update_counter()

    def _matches(self, place):
        types = _SECTIONS[self.current_section]
        if types and place.type_str not in types:
            return False
        if self.view_checked.get() and place.chat_id not in self._selected_chat_ids:
            return False
        query = self.search_var.get().casefold().strip()
        return not query or query in (place.title or "").casefold() or query == str(place.chat_id)

    def append_place(self, place):
        self.places.append(place)
        if self._search_job is None:
            self._search_job = self.after(120, lambda: self._apply_sort_filter(position=self.scroll.position()))

    def _apply_sort_filter(self, position=0):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
            self._search_job = None
        self._update_section_buttons()
        items = [p for p in self.places if self._matches(p)]
        order = self.sort_var.get()
        if order in ("По количеству постов", "По числу сообщений"):
            items.sort(key=lambda p: -len(p.messages))
        elif order == "Сначала новые":
            items.sort(key=lambda p: (p.messages[0][2] or "") if p.messages else "", reverse=True)
        else:
            items.sort(key=lambda p: (p.title or "").casefold())
        self._selected_place = None
        self.scroll.set_items(items, position)
        if not items:
            self._show_empty_places()

    def _show_empty_places(self):
        empty = ctk.CTkFrame(self.scroll, fg_color="transparent")
        empty.pack(fill="x", pady=(28, 12))
        if self.places:
            title = "Чатов по этому запросу нет"
            subtitle = "Сбросьте фильтры, чтобы вернуться ко всем результатам."
            if self.view_checked.get() and not self._selected_chat_ids:
                title = "Пока нет отметок"
            ctk.CTkLabel(empty, text="", image=icon("search", 32, "blue")).pack(pady=(0, 10))
        else:
            title = "Найдите свои сообщения"
            subtitle = "Выберите параметры и нажмите «Сканировать». Здесь появятся чаты из ваших диалогов."
            if self._scanning:
                title = "Ищем ваши сообщения"
                subtitle = "Первые результаты появятся здесь. Можно поставить поиск на паузу."
            ctk.CTkLabel(empty, text="", image=empty_folder()).pack(pady=(0, 12))
        ctk.CTkLabel(empty, text=title, font=font(19, "bold"), anchor="center").pack()
        ctk.CTkLabel(empty, text=subtitle, wraplength=560, justify="center",
                     font=font(13), text_color=TEXT_MUTED).pack(pady=4)
        if self.places:
            ctk.CTkButton(empty, text="Показать все чаты", height=34, command=self._reset_filters,
                          **secondary_style()).pack(pady=8)

    def _toggle_visible(self):
        self._flush_filter()
        self._set_visible_checks(not self._visible_chat_ids().issubset(self._selected_chat_ids))

    def _clear_selection(self):
        self._selected_chat_ids.clear()
        if self.view_checked.get():
            self._reset_filters()
        else:
            self._set_visible_checks(False)

    def _set_visible_checks(self, value):
        visible = self._visible_chat_ids()
        if value:
            self._selected_chat_ids.update(visible)
        else:
            self._selected_chat_ids.difference_update(visible)
        for card in self.scroll.rows.values():
            card.set_checked(card.place.chat_id in self._selected_chat_ids)
        self._selection_changed()

    def _selection_changed(self):
        if self.view_checked.get():
            self._apply_sort_filter(position=self.scroll.position())
        else:
            self._update_counter()

    def _delete_in_selected_places(self):
        if not self._allowed():
            return
        self._flush_filter()
        source = self.places
        selected = sorted(self._selected_chat_ids)
        if not selected:
            messagebox.showinfo("Удаление", "Отметьте чаты для удаления (галочка на карточке).")
            return
        hidden = self._selected_chat_ids - self._visible_chat_ids()
        titles = {p.chat_id: p.title for p in self.places}
        items = [
            f"{'[скрыт] ' if cid in hidden else ''}{titles.get(cid) or 'Без названия'} (ID {cid})"
            for cid in selected
        ]
        if not confirm_action(
            self.winfo_toplevel(), "Удаление в выбранных чатах",
            f"Безвозвратно удалить ваши сообщения {in_chats(len(selected))}? "
            f"Видно: {len(selected) - len(hidden)}. Скрыто среди выбранных: {len(hidden)}. Всего: {len(selected)}.",
            items=items, danger=True, confirm_text="Удалить",
            note="Сообщения удаляются по мере поиска. Число заранее неизвестно. "
                 "Глубина скана, список и даты удаление не ограничивают. "
                 "Если поиск Telegram недоступен или сразу ничего не нашёл, действует лимит истории из настроек.",
        ):
            return
        if self.places is not source or not self._allowed():
            return
        if self.on_delete_start and not self.on_delete_start():
            return
        request_queue.put(("delete_in_places", selected))

    def _export_selected_places(self):
        if not self._allowed():
            return
        self._flush_filter()
        source = self.places
        selected = sorted(self._selected_chat_ids)
        if not selected:
            messagebox.showinfo("Экспорт", "Отметьте чаты для экспорта (галочка на карточке).")
            return
        if not self.on_export_places:
            return
        hidden = self._selected_chat_ids - self._visible_chat_ids()
        if hidden and not confirm_action(
            self.winfo_toplevel(), "Экспорт выбранных чатов",
            f"Сохранить историю всех авторов {in_chats(len(selected))}? Среди выбранных скрыто: {len(hidden)}.",
            items=[f"{'[скрыт] ' if p.chat_id in hidden else ''}{p.title} (ID {p.chat_id})"
                   for p in self.places if p.chat_id in self._selected_chat_ids],
            note="Даты удаления и глубина скана не ограничивают экспорт. Лимит экспорта задаётся в настройках.",
            confirm_text="Выбрать папку",
        ):
            return
        if self.places is not source or not self._allowed():
            return
        folder = filedialog.askdirectory(title="Папка для экспорта")
        if folder and self.places is source and self._allowed():
            self.on_export_places(folder, selected)

    def _on_card_check(self, chat_id, checked):
        if checked:
            self._selected_chat_ids.add(chat_id)
        else:
            self._selected_chat_ids.discard(chat_id)
        self._selection_changed()

    def _visible_chat_ids(self):
        return {p.chat_id for p in self.scroll.visible_items()}

    def _update_counter(self):
        visible = self._visible_chat_ids()
        selected = self._selected_chat_ids
        hidden = len(selected) - len(visible & selected)
        self.counter_label.configure(
            text=f"Чатов: {len(self.places)}  ·  найдено: {len(self.scroll.items)}  ·  видно: {len(visible)}  ·  выбрано: {len(selected)}"
                 + (f"   ·   из них скрыто: {hidden}" if hidden else ""),
            text_color=DANGER_TEXT if hidden else TEXT_MUTED,
        )
        all_visible = visible and visible.issubset(selected)
        if self.places:
            self._bottom.grid()
        else:
            self._bottom.grid_remove()
        self.select_btn.configure(text="Снять с видимых" if all_visible else "Выбрать видимые",
                                  state="normal" if visible else "disabled", text_color_disabled=TEXT_MUTED)
        self.reset_selection_btn.configure(state="normal" if selected else "disabled", text_color_disabled=TEXT_MUTED)
        set_accent_enabled(self.open_btn, self._selected_place is not None)
        if selected:
            self.delete_batch_btn.pack(side="right")
            self.export_chats_btn.pack(side="right", padx=(0, 12))
            for button in (self.export_chats_btn, self.delete_batch_btn):
                button.configure(state="disabled" if self._scanning else "normal")
            text = (f"Видно: {len(selected) - hidden} · скрыто: {hidden} · всего: {len(selected)}\n"
                    "Без скана: число сообщений неизвестно")
        else:
            self.delete_batch_btn.pack_forget()
            self.export_chats_btn.pack_forget()
            text = "Откройте чат по стрелке или отметьте несколько строк для экспорта." if visible else ""
        self.selection_hint.pack(side="left", padx=(12, 0), fill="x", expand=True)
        self.selection_hint.configure(text=text, justify="left", wraplength=250 if selected else 550,
                                      text_color=DANGER_TEXT if hidden else TEXT_MUTED)

    def _open_selected(self):
        self._flush_filter()
        if hasattr(self, "_selected_place") and self._selected_place is not None:
            self.on_open_place(self._selected_place)
            return
        messagebox.showinfo("Выбор", "Выберите чат в списке (клик по карточке) и нажмите «Открыть» или дважды щёлкните по карточке.")

    def _export_csv(self):
        if not self._allowed():
            return
        if not self.places:
            messagebox.showinfo("Экспорт", "Нет данных для экспорта. Выполните скан или загрузите кэш.")
            return
        source = self.places
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path and self.places is source and self._allowed():
            try:
                export_places_to_csv(self.places, path)
                messagebox.showinfo("Экспорт", personal(f"Сохранено: {path}"))
            except Exception as e:
                messagebox.showerror("Ошибка", personal(e))

    def _export_json(self):
        if not self._allowed():
            return
        if not self.places:
            messagebox.showinfo("Экспорт", "Нет данных для экспорта. Выполните скан или загрузите кэш.")
            return
        source = self.places
        path = filedialog.asksaveasfilename(title="Все чаты, включая скрытые, с превью сообщений",
                                             defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path and self.places is source and self._allowed():
            try:
                export_places_to_json(self.places, path)
                messagebox.showinfo("Экспорт", personal(f"Сохранено: {path}"))
            except Exception as e:
                messagebox.showerror("Ошибка", personal(e))
