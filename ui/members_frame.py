# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Экран «Участники»: убрать человека из чатов, добавить в выбранные
и откатить собственный бан по журналу операций.
"""
import logging

import customtkinter as ctk
from tkinter import messagebox

from core import (
    MY_STATUS_LABELS,
    TARGET_STATUS_LABELS,
    MemberChat,
    _peer_kind,
    pending_bans,
)
from ui.plural import chats, in_chats, of_chats
from ui.art import icon
from ui.list_window import PAGE_SIZE, ListWindow, PageBar, PrivateLabel
from ui.privacy import chat_label, is_private, personal
from ui.theme import (
    PAD, PAD_SM, RADIUS, BTN_RADIUS, BORDER, SCROLLBAR_GUTTER,
    INK, SURFACE, SOFT_BLUE, BLUE_TEXT, TEXT_MUTED, SUCCESS, DANGER_TEXT,
    font, segment_style, accent_style, danger_style, secondary_style, quiet_style, pause_style,
)
from ui.widgets import PageHeader, PlaceholderEntry
from ui.queues import scan_paused, scan_stop_requested
from ui.tooltip import bind_tooltip
from ui.admins_dialog import AdminsDialog
from ui.confirm_dialog import confirm_action
from ui.progress_strip import ProgressStrip

log = logging.getLogger("tg_deleter")

VISIBLE_LIMIT = PAGE_SIZE
MODE_REMOVE = "Удалить из чатов"
MODE_ADD = "Добавить в чаты"
MODE_UNBAN = "Снять бан"
MODES = (MODE_REMOVE, MODE_ADD, MODE_UNBAN)

SCOPE_QUICK = "Общие чаты (быстро)"
SCOPE_DEEP = "Все диалоги (долго)"

OK_COLOR = SUCCESS
FAIL_COLOR = DANGER_TEXT

TITLE_MAX = 52
STATUS_MAX = 30
STATUS_WIDTH = 246
TYPE_WIDTH = 100

# С какого числа чатов операция считается массовой и требует явной отметки.
BULK_THRESHOLD = 5


def _shorten(text, limit):
    text = " ".join(str(text or "").split())
    return (text[: limit - 1] + "…") if len(text) > limit else text


def _chat_kind_label(chat_id) -> str:
    kind = _peer_kind(chat_id)
    if kind == "channel":
        return "Супергруппа"
    if kind == "chat":
        return "Группа"
    return ""


def ban_entries_as_chats(entries, with_names=False):
    """Записи журнала → строки списка, чтобы переиспользовать всю таблицу."""
    items = []
    for entry in entries:
        note = "забанен %s" % entry.when
        if with_names:
            note = "%s · %s" % (entry.user_name, note)
        items.append(MemberChat(
            chat_id=entry.chat_id,
            title=entry.chat_title or str(entry.chat_id),
            type_str=_chat_kind_label(entry.chat_id),
            my_status="unknown",
            target_status="banned",
            can_manage=True,
            note=note,
        ))
    items.sort(key=lambda i: (i.title or "").lower())
    return items


class MemberRow(ctk.CTkFrame):
    """Строка списка: галочка, название чата, короткий статус и тип."""

    def __init__(
        self, parent, chat_id, title, type_str,
        status="", status_color=None, detail="", selected=False, on_check=None, **kw,
    ):
        super().__init__(parent, corner_radius=0, fg_color=SOFT_BLUE if selected else SURFACE,
                         height=40, cursor="hand2", **kw)
        self.pack_propagate(False)
        self.chat_id = chat_id
        self._check_var = ctk.BooleanVar(value=selected)
        self._on_check = on_check
        self.check = ctk.CTkCheckBox(
            self, text="", variable=self._check_var, width=24, height=24,
            checkbox_width=20, checkbox_height=20, command=self._checked,
        )
        self.check.pack(side="left", padx=PAD_SM)

        # У правых колонок приоритет: даже длинное название не сдвигает статус и тип.
        type_label = ctk.CTkLabel(
            self, text=personal(type_str, "Чат"), width=TYPE_WIDTH, anchor="w", font=font(12),
            text_color=TEXT_MUTED, cursor="hand2",
        )
        type_label.pack(side="right", padx=(0, PAD_SM))
        status_label = ctk.CTkLabel(
            self, text=_shorten(personal(status), STATUS_MAX), width=STATUS_WIDTH, anchor="w", font=font(12),
            text_color=TEXT_MUTED if is_private() else status_color or BLUE_TEXT, cursor="hand2",
        )
        status_label.pack(side="right", padx=(0, PAD_SM))
        title_label = ctk.CTkLabel(
            self, text=_shorten(chat_label(title, chat_id), TITLE_MAX), anchor="w", font=font(13),
            text_color=INK, cursor="hand2",
        )
        title_label.pack(side="left", fill="x", expand=True, padx=(0, PAD_SM))
        for widget in (self, title_label, status_label, type_label):
            widget.bind("<Button-1>", self.check.toggle)
        if not is_private():
            bind_tooltip(title_label, "%s · ID %s" % (title or chat_id, chat_id))
            bind_tooltip(status_label, detail)

    def _checked(self):
        self.configure(fg_color=SOFT_BLUE if self.is_checked else SURFACE)
        if self._on_check:
            self._on_check(self.chat_id, self.is_checked)

    @property
    def is_checked(self) -> bool:
        return self._check_var.get()

    def set_checked(self, value: bool):
        if value != self.is_checked:
            self._check_var.set(value)
            self.configure(fg_color=SOFT_BLUE if value else SURFACE)


class MembersFrame(ctk.CTkFrame):
    """Поиск человека и массовые операции с его участием в чатах."""

    can_start = staticmethod(lambda: True)

    def __init__(self, parent, on_resolve_user, on_find_chats, on_load_chats, on_remove, on_add,
                 on_find_admins=None, on_unban=None, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self.on_resolve_user = on_resolve_user
        self.on_find_chats = on_find_chats
        self.on_load_chats = on_load_chats
        self.on_remove = on_remove
        self.on_add = on_add
        self.on_find_admins = on_find_admins
        self.on_unban = on_unban

        self.target = None
        self.mode = MODE_REMOVE
        self._busy = False
        self._paused = False
        self._search_job = None
        self._admins_chats = 0
        self._failed = []          # чаты, где операция не прошла
        self._last_action = None   # ("remove"|"add"|"unban", ban_flag)
        # Свои списки и выбор для каждого режима, чтобы переключение их не сбрасывало.
        self._items = {mode: [] for mode in MODES}
        self._selected = {mode: set() for mode in MODES}
        self._views = {mode: ListWindow() for mode in MODES}
        self._filtered = []
        self._progress_stage = ""
        self._progress_detail = ""
        self._results = {}

        self._resolving = False
        self._resolved_query = ""
        self._empty = {}
        self._build_controls()
        self._build_list()
        self._mask_inputs()
        self._on_mode_change(MODE_REMOVE)

    def _mask_inputs(self):
        for entry in (self.search_entry, self.user_entry):
            entry.configure(show="•" if is_private() else "")

    def refresh_privacy(self):
        self._mask_inputs()
        self.user_label.refresh_privacy()
        self.status_label.refresh_privacy()
        if self.progress.is_running:
            self.progress.update_progress(stage=personal(self._progress_stage), detail=personal(self._progress_detail))
        for child in self.winfo_toplevel().winfo_children():
            if isinstance(child, AdminsDialog):
                child.refresh_privacy()
        self._apply_filter()

    def _build_controls(self):
        self.head = PageHeader(self, "Участники", "Выберите действие и найдите человека.", icon="members")
        self.head.pack(fill="x", pady=(0, 12))
        self.mode_switch = ctk.CTkSegmentedButton(
            self.head.actions, values=list(MODES), command=self._on_mode_change, height=36,
            width=448, dynamic_resizing=False, font=font(13), text_color_disabled="#FFFFFF", **segment_style(),
        )
        self.mode_switch.set(MODE_REMOVE)
        self.mode_switch.pack(side="right")

        panel = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        panel.pack(fill="x", pady=(0, PAD_SM))
        user_row = ctk.CTkFrame(panel, fg_color="transparent")
        user_row.pack(fill="x", padx=PAD, pady=(12, PAD_SM))
        ctk.CTkLabel(user_row, text="Участник", font=font(13, "bold"), text_color=INK).pack(
            side="left", padx=(0, PAD_SM)
        )
        self.user_var = ctk.StringVar()
        self.user_entry = PlaceholderEntry(
            user_row, placeholder_text="@username, ID, телефон или t.me", width=250, textvariable=self.user_var,
        )
        self.user_entry.pack(side="left")
        self.user_entry.bind("<Return>", lambda _e: self._resolve_user())
        self.find_user_btn = ctk.CTkButton(
            user_row, text="Найти", command=self._resolve_user, width=98, height=34, corner_radius=BTN_RADIUS,
            **accent_style(),
        )
        self.find_user_btn.pack(side="left", padx=PAD_SM)
        self.clear_user_btn = ctk.CTkButton(
            user_row, text="", image=icon("close", 16), command=self._clear_user,
            width=34, height=34, corner_radius=BTN_RADIUS, **quiet_style(),
        )
        self.clear_user_btn.pack(side="left", padx=(0, PAD))
        bind_tooltip(self.clear_user_btn, "Сбросить участника, его общие чаты и баны на экране.")
        self.user_label = PrivateLabel(
            user_row, text="", anchor="w", justify="left", wraplength=345, height=20, font=font(13),
            text_color=TEXT_MUTED,
        )
        self.user_label.pack(side="left", fill="x", expand=True)

        self.remove_options = ctk.CTkFrame(panel, fg_color="transparent")
        self.scope_var = ctk.StringVar(value=SCOPE_QUICK)
        self.scope_combo = ctk.CTkComboBox(
            self.remove_options, values=[SCOPE_QUICK, SCOPE_DEEP], variable=self.scope_var,
            width=210, height=34, state="readonly",
        )
        self.scope_combo.pack(side="left", padx=(0, PAD))
        bind_tooltip(
            self.scope_combo,
            "Общие чаты - один запрос, до 100 чатов. Полный поиск проверяет каждый диалог отдельно.",
        )
        self.ban_var = ctk.BooleanVar(value=True)
        self.ban_check = ctk.CTkCheckBox(
            self.remove_options, text="Забанить, чтобы не вернулся", variable=self.ban_var,
            checkbox_width=20, checkbox_height=20, font=font(13),
        )
        self.ban_check.pack(side="left", padx=(0, PAD))
        self.ban_hint = ctk.CTkLabel(
            self.remove_options, text="", anchor="w", justify="left", wraplength=360,
            height=20, font=font(12), text_color=DANGER_TEXT,
        )
        self.ban_hint.pack(side="left", fill="x", expand=True)
        self.ban_var.trace_add("write", self._explain_ban)
        self._explain_ban()

        self.add_options = ctk.CTkFrame(panel, fg_color="transparent")
        self.unban_options = ctk.CTkFrame(panel, fg_color="transparent")
        for parent, symbol, hint in (
            (self.add_options, "warning", "Приватность может помешать добавлению. "
             "За массовые приглашения Telegram может ограничить аккаунт."),
            (self.unban_options, "log", "Только ваши баны из журнала этого аккаунта. "
             "После разблокировки человек сможет войти по ссылке."),
        ):
            explanation = ctk.CTkLabel(
                parent, text="  " + hint, image=icon(symbol, 16, "muted"), compound="left", anchor="w",
                wraplength=790, justify="left", font=font(13), text_color=TEXT_MUTED,
            )
            explanation.pack(fill="x")
            explanation.bind("<Configure>", lambda _event, w=explanation: self._wrap(w, 28))

        self.actions = ctk.CTkFrame(panel, fg_color="transparent")
        self.actions.pack(fill="x", padx=PAD, pady=(PAD_SM, 12))

        def button(text, command, width, symbol=None):
            return ctk.CTkButton(
                self.actions, text=text, command=command, width=width, height=34, corner_radius=BTN_RADIUS,
                image=icon(symbol, 16) if symbol else None, state="disabled", **secondary_style(),
            )

        self.find_chats_btn = button("Найти чаты", self._find_chats, 140)
        self.remove_btn = button("Удалить из выбранных", self._remove_selected, 200)
        self.admins_btn = button("Кто может удалить", self._find_admins, 178, "shield")
        bind_tooltip(
            self.admins_btn, "Найти администраторов всех чатов, где удаление недоступно. "
            "Отметки и фильтры на этот поиск не влияют.",
        )
        self.load_chats_btn = button("Загрузить чаты", self._load_chats, 150)
        self.add_btn = button("Добавить в выбранные", self._add_selected, 200)
        self.load_bans_btn = button("Показать баны", self.load_pending_bans, 150)
        self.unban_btn = button("Снять бан в выбранных", self._unban_selected, 200)
        self.retry_btn = button("Повторить неудачные", self._retry_failed, 222, "refresh")
        bind_tooltip(
            self.retry_btn, "Повторить прошлую операцию с прежними параметрами только для чатов с ошибкой. "
            "Новые отметки не учитываются.",
        )
        self.pause_btn = button("Пауза", self._toggle_pause, 130)
        self.stop_btn = button("Стоп", self._stop, 98, "stop")

        info = ctk.CTkFrame(self, fg_color="transparent")
        info.pack(fill="x", pady=(0, PAD_SM))
        self.counter_label = ctk.CTkLabel(info, text="", text_color=BLUE_TEXT, font=font(13, "bold"), height=22)
        self.counter_label.pack(side="right", padx=(PAD_SM, 0))
        self.status_label = PrivateLabel(
            info, placeholder="Приватный режим. Персональные данные скрыты.",
            text_color=TEXT_MUTED, anchor="w", justify="left", font=font(13),
            height=22, wraplength=510,
        )
        self.status_label.pack(side="left", fill="x", expand=True)
        for label in (self.status_label, self.user_label, self.ban_hint):
            label.bind("<Configure>", lambda _event, w=label: self._wrap(w))
        self.progress = ProgressStrip(self)

    def _wrap(self, label, gap=4):
        # CTkLabel передаёт события и текста, и холста. Доступную ширину даёт сам виджет.
        limit = max(120, int(self._reverse_widget_scaling(label.winfo_width())) - gap)
        if abs(limit - label.cget("wraplength")) > 2:
            label.configure(wraplength=limit)

    def _explain_ban(self, *_):
        self.ban_hint.configure(
            text="Для повторного входа придётся снять бан."
            if self.ban_var.get() else
            "В каналах и супергруппах при сбое или остановке бан может остаться. Проверьте результат.",
        )

    def _build_list(self):
        self.table = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        self.table.pack(fill="both", expand=True)
        tools = ctk.CTkFrame(self.table, fg_color="transparent")
        tools.pack(fill="x", padx=12, pady=(10, PAD_SM))
        self.section_var = ctk.StringVar(value="Все")
        section = ctk.CTkComboBox(
            tools, values=["Все", "Группы", "Каналы"], variable=self.section_var, width=130, height=34,
            state="readonly", command=lambda _v: self._apply_filter(),
        )
        tools.grid_columnconfigure(1, weight=1)
        section.grid(row=0, column=0, padx=(0, PAD_SM))
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_a: self._schedule_filter())
        self.search_entry = PlaceholderEntry(
            tools, placeholder_text="Поиск по названию чата", width=200, textvariable=self.search_var,
        )
        self.search_entry.grid(row=0, column=1, sticky="ew")
        self.search_entry.bind("<Escape>", lambda _e: self._clear_filters())
        self.search_entry.bind("<Return>", lambda _e: self._apply_filter())
        self.clear_btn = ctk.CTkButton(
            tools, text="Сбросить фильтры", command=self._clear_filters,
            corner_radius=BTN_RADIUS, width=144, height=34, **quiet_style(),
        )
        self.clear_btn.grid(row=0, column=2, padx=(PAD_SM, PAD))
        self.select_btn = ctk.CTkButton(
            tools, text="Выбрать видимые", command=lambda: self._set_visible_checks(True),
            corner_radius=BTN_RADIUS, width=150, height=34, **secondary_style(),
        )
        self.select_btn.grid(row=0, column=3)
        self.deselect_btn = ctk.CTkButton(
            tools, text="Снять", command=lambda: self._set_visible_checks(False),
            corner_radius=BTN_RADIUS, width=78, height=34, **secondary_style(),
        )
        self.deselect_btn.grid(row=0, column=4, padx=(PAD_SM, 0))
        bind_tooltip(self.deselect_btn, "Снять отметки только с показанных строк. Скрытые останутся в выборе.")
        bind_tooltip(self.select_btn, "Отметить все показанные чаты, включая чаты без подтверждённых прав.")

        header = ctk.CTkFrame(self.table, fg_color=SURFACE, corner_radius=0, height=28)
        header.pack(fill="x", padx=2)
        header.pack_propagate(False)
        self.pages = PageBar(self.table, header, self._go_page)
        ctk.CTkLabel(header, text="", width=SCROLLBAR_GUTTER).pack(side="right")
        for label, width in (("Тип", TYPE_WIDTH), ("Статус", STATUS_WIDTH)):
            ctk.CTkLabel(
                header, text=label, width=width, anchor="w", font=font(12, "bold"), text_color=TEXT_MUTED,
            ).pack(side="right", padx=(0, PAD_SM))
        ctk.CTkLabel(header, text="Чат", anchor="w", font=font(12, "bold"), text_color=TEXT_MUTED).pack(
            side="left", fill="x", expand=True, padx=(24 + 2 * PAD_SM, PAD_SM),
        )
        ctk.CTkFrame(self.table, height=1, corner_radius=0, fg_color=BORDER).pack(fill="x", padx=2)
        self.scroll = ctk.CTkScrollableFrame(self.table, fg_color=SURFACE, corner_radius=0)
        self.scroll.pack(fill="both", expand=True, padx=2, pady=(0, PAD_SM))
        self.user_var.trace_add("write", self._query_changed)

    # ------------------------------------------------------------------
    # Пользователь
    # ------------------------------------------------------------------

    def _query_changed(self, *_):
        if self._resolving or self._busy:
            return
        if self.target:
            self.user_label.configure(
                text=_shorten(self.target.summary, 82) if self._current_user() else "Запрос изменён. Нажмите «Найти» ещё раз.",
                text_color=BLUE_TEXT if self._current_user() else TEXT_MUTED,
            )
        else:
            self._user_hint()
        self._sync_buttons()

    def _clear_user(self):
        if self._busy or self._resolving:
            return
        self.user_var.set("")
        self._finish_lookup(None)
        self._user_hint()
        self._mode_hint()
        self.user_entry.focus_set()

    def _current_user(self):
        return self.target is not None and self.user_var.get().strip() == self._resolved_query

    def _user_hint(self):
        hint = "Введите данные и нажмите Enter."
        if self.mode == MODE_UNBAN:
            hint = "Без участника можно просмотреть все свои баны."
        self.user_label.configure(text=hint, text_color=TEXT_MUTED)

    def _allowed(self):
        if is_private():
            messagebox.showwarning("Участники", "Для работы с участниками выключите приватный режим.")
            return False
        return self.can_start()

    def _resolve_user(self):
        if self._busy or self._resolving or not self._allowed():
            return
        query = self.user_var.get().strip()
        if not query:
            self.user_entry.focus_set()
            messagebox.showinfo("Участники", "Введите @username, ID, телефон или ссылку t.me.")
            return
        self._resolving = True
        self.user_entry.configure(state="disabled")
        self.user_label.configure(text="Ищу пользователя…", text_color=TEXT_MUTED)
        self._sync_buttons()
        if not self._allowed():
            self._resolving = False
            self.user_entry.configure(state="normal")
            self._query_changed()
            return
        self.on_resolve_user(query)

    def _finish_lookup(self, target):
        self._resolving = False
        self.user_entry.configure(state="normal")
        if not target or not self.target or self.target.user_id != target.user_id:
            self._failed = []
            self._last_action = None
        self.target = target
        self._resolved_query = self.user_var.get().strip()
        # Общий список для приглашений не привязан к человеку.
        for mode in (MODE_REMOVE, MODE_UNBAN):
            self._items[mode] = []
            self._selected[mode].clear()
            self._views[mode] = ListWindow()
            self._empty.pop(mode, None)
        self._results = {}
        self._apply_filter(remember=self.mode == MODE_ADD)

    def set_user(self, target):
        """Показать найденного пользователя и разблокировать операции."""
        self._finish_lookup(target)
        self.user_label.configure(text=_shorten(target.summary, 82), text_color=BLUE_TEXT)
        self._mode_hint()

    def set_user_error(self, text):
        self._finish_lookup(None)
        self.user_label.configure(text=_shorten(text, 100), text_color=FAIL_COLOR)
        self.status_label.configure(text="Проверьте данные участника и повторите поиск.", text_color=TEXT_MUTED)

    def _mode_hint(self):
        hint = {
            MODE_REMOVE: "После поиска отметим чаты, где вы можете удалить участника.",
            MODE_ADD: "Загрузите чаты и отметьте нужные. Добавление потребует подтверждения.",
            MODE_UNBAN: "В журнале заранее отмечены все найденные баны. Для снятия укажите участника.",
        }[self.mode]
        if self._items[self.mode]:
            hint = "Проверьте выбор. Скрытые фильтром чаты сохраняют отметки."
        self.status_label.configure(text=hint, text_color=TEXT_MUTED)

    def _on_mode_change(self, value):
        previous = self._views[self.mode]
        previous.remember(self.scroll._parent_canvas)
        previous.filter(self.section_var.get(), self.search_var.get())
        self.mode = value
        view = self._views[value]
        self.section_var.set(view.section)
        self.search_var.set(view.query)
        for panel in (self.remove_options, self.add_options, self.unban_options):
            panel.pack_forget()
        options = {
            MODE_REMOVE: self.remove_options,
            MODE_ADD: self.add_options,
            MODE_UNBAN: self.unban_options,
        }[value]
        options.pack(fill="x", padx=PAD, before=self.actions)
        self.head.subtitle.configure(text={
            MODE_REMOVE: "Найдите участника и проверьте права в чатах.",
            MODE_ADD: "Выберите участника и чаты для приглашения.",
            MODE_UNBAN: "Проверьте свои баны в журнале операций.",
        }[value])
        if not self.target and not self._resolving:
            self._user_hint()
        if not self._busy:
            self._mode_hint()
        self._pack_actions()
        self._results = {}
        self._apply_filter(remember=False)

    def _pack_actions(self):
        for btn in self.actions.pack_slaves():
            btn.pack_forget()
        if self._busy:
            self.stop_btn.pack(side="right")
            self.pause_btn.pack(side="right", padx=(0, PAD_SM))
            return
        load, apply = {
            MODE_REMOVE: (self.find_chats_btn, self.remove_btn),
            MODE_ADD: (self.load_chats_btn, self.add_btn),
            MODE_UNBAN: (self.load_bans_btn, self.unban_btn),
        }[self.mode]
        load.pack(side="left")
        if self.mode == MODE_REMOVE:
            self.admins_btn.pack(side="left", padx=(PAD_SM, 0))
        apply.pack(side="right")

    def _sync_buttons(self):
        if self._busy:
            return
        has_user = self._current_user()
        ready = not self._resolving and (not self.target or has_user)
        selected = bool(self._selected[self.mode])
        can_apply = ready and has_user and selected

        def style(btn, enabled, primary=False, danger=False):
            colors = secondary_style()
            if enabled and primary:
                colors = danger_style() if danger else accent_style()
            btn.configure(state="normal" if enabled else "disabled", **colors)

        style(self.find_user_btn, not self._resolving, not has_user)
        self.clear_user_btn.configure(
            state="normal" if not self._resolving and (self.target or self.user_var.get()) else "disabled"
        )
        style(self.find_chats_btn, ready and has_user, not selected)
        style(self.load_chats_btn, ready, has_user and not selected)
        style(self.load_bans_btn, ready, has_user and not selected)
        style(self.remove_btn, can_apply and self.mode == MODE_REMOVE, True, danger=True)
        style(self.add_btn, can_apply and self.mode == MODE_ADD, True)
        style(self.unban_btn, can_apply and self.mode == MODE_UNBAN and self.on_unban, True)
        style(self.admins_btn, ready and self.on_find_admins and any(
            not c.can_manage for c in self._items[MODE_REMOVE]
        ))
        self._sync_retry_button()

    def _sync_retry_button(self):
        """Ошибки относятся к конкретному участнику и действию."""
        action = {MODE_REMOVE: "remove", MODE_ADD: "add", MODE_UNBAN: "unban"}[self.mode]
        if (self._failed and self._last_action and self._last_action[0] == action
                and self._current_user() and not self._busy and not self._resolving):
            self.retry_btn.configure(
                state="normal", text="Повторить неудачные (%s)" % len(self._failed),
            )
            if not self.retry_btn.winfo_manager():
                self.retry_btn.pack(side="right", padx=(0, PAD_SM))
        else:
            self.retry_btn.pack_forget()

    def _retry_failed(self):
        if self._busy or self._resolving or not self._failed or not self._last_action:
            return
        action, ban = self._last_action
        if not self.target:
            messagebox.showinfo("Участники", "Сначала найдите человека.")
            return
        pairs = list(self._failed)
        verb = {"remove": "Повторить удаление", "add": "Повторить добавление",
                "unban": "Повторить снятие бана"}.get(action, "Повторить")
        if not self._confirm_operation(
            action, pairs, "Повтор", "%s %s?\n%s" % (verb, in_chats(len(pairs)), self.target.summary),
            retry=True, note="Повтор только для чатов с ошибкой. Новые отметки не учитываются.",
            danger=action == "remove",
            ack_text="Подтверждаю повтор операции" if ban or len(pairs) > BULK_THRESHOLD else None,
            confirm_text="Повторить",
        ):
            return
        self._run_confirmed(action, pairs, ban)

    # ------------------------------------------------------------------
    # Запуск операций
    # ------------------------------------------------------------------

    def _confirm_operation(self, action, pairs, title, summary, *, note, retry=False, **options):
        target = self.target
        mode = {"remove": MODE_REMOVE, "add": MODE_ADD, "unban": MODE_UNBAN}[action]

        def ready():
            return (not self._busy and not self._resolving and self.mode == mode
                    and self.target is target and self._current_user() and self._allowed())

        if not ready():
            return False
        if self._search_job is not None:
            self._apply_filter()
        shown = {row.chat_id for row in self.scroll.winfo_children() if isinstance(row, MemberRow)}
        hidden = sum(cid not in shown for cid, _ in pairs)
        if hidden:
            note = f"Скрыто в выборе: {hidden} из {len(pairs)}. Действие коснётся и этих чатов.\n" + note
        if not confirm_action(self.winfo_toplevel(), title, summary,
                              items=[t for _cid, t in pairs], note=note, **options):
            return False
        return ready() and pairs == (self._failed if retry else self._selected_pairs())

    def _find_chats(self):
        if self._busy or self._resolving or not self._current_user() or not self._allowed():
            return
        target = self.target
        deep = self.scope_var.get() == SCOPE_DEEP
        if deep and not confirm_action(
            self.winfo_toplevel(),
            "Полный обход",
            "Проверить каждый диалог по отдельности?",
            note="Это может занять много минут, а Telegram — притормозить аккаунт. "
                 "Быстрый поиск по общим чатам обычно находит всё то же самое.",
            confirm_text="Обойти всё",
        ):
            return
        if (self._busy or self._resolving or self.target is not target
                or not self._current_user() or not self._allowed()):
            return
        if not self._prepare_search("Ищу чаты"):
            return
        self._empty[MODE_REMOVE] = "Здесь появятся общие чаты и ваши права на удаление."
        self._items[MODE_REMOVE] = []
        self._selected[MODE_REMOVE].clear()
        self._results = {}
        self._apply_filter()
        self.status_label.configure(text="Ищу чаты, где состоит %s…" % _shorten(self.target.display_name, 42))
        # Ищем везде; «Раздел» ниже фильтрует только показ найденного.
        self.on_find_chats(self.target.user_id, deep, True, True)

    def _prepare_search(self, title, total=None):
        self.set_busy(True, title, total=total)
        if self._allowed():
            return True
        self.set_busy(False)
        return False

    def _load_chats(self):
        if self._busy or self._resolving or not self._allowed() or not self._prepare_search("Загружаю чаты"):
            return
        self._empty[MODE_ADD] = "Здесь появятся доступные группы и каналы."
        self._items[MODE_ADD] = []
        self._selected[MODE_ADD].clear()
        self._results = {}
        self._apply_filter()
        self.status_label.configure(text="Загружаю список групп и каналов…")
        self.on_load_chats(True, True)

    def load_pending_bans(self):
        """Показать собственные баны из журнала: только их и можно откатить."""
        if self._busy or self._resolving or not self._allowed():
            return
        user_id = self.target.user_id if self.target else None
        read_error = False
        try:
            entries = pending_bans(user_id)
        except Exception as e:
            log.warning("Журнал не прочитан: %s", personal(e))
            read_error = True
            entries = []
        self._empty[MODE_UNBAN] = (
            "Не удалось прочитать журнал. Повторите попытку." if read_error else "В журнале нет подходящих банов."
        )
        self._items[MODE_UNBAN] = ban_entries_as_chats(entries, with_names=user_id is None)
        self._selected[MODE_UNBAN] = {i.chat_id for i in self._items[MODE_UNBAN]}
        self._results = {}
        self._apply_filter()
        self.status_label.configure(text_color=FAIL_COLOR if read_error else TEXT_MUTED)
        if read_error:
            self.status_label.configure(text="Ошибка чтения журнала. Проверьте доступ к файлу.")
        elif not entries:
            whose = "у %s" % _shorten(self.target.display_name, 42) if self.target else "в журнале"
            self.status_label.configure(text="Незакрытых банов %s нет." % whose)
        else:
            self.status_label.configure(
                text=("Банов в журнале: %s. Все отмечены. Проверьте выбор." % len(entries)
                      if self.target else "Только просмотр. Найдите участника и снова нажмите «Показать баны».")
            )

    def _selected_pairs(self):
        selected = self._selected[self.mode]
        return [(item.chat_id, item.title) for item in self._items[self.mode] if item.chat_id in selected]

    def _remove_selected(self):
        if self._busy or not self.target:
            return
        pairs = self._selected_pairs()
        if not pairs:
            messagebox.showinfo("Участники", "Отметьте хотя бы один чат.")
            return
        ban = bool(self.ban_var.get())
        # Имя человека отдельной строкой: в предложении ему нужен падеж, а он зависит от имени.
        summary = "%s %s?\n%s" % (
            "Удалить и забанить" if ban else "Удалить", in_chats(len(pairs)), self.target.summary,
        )
        note = ("Человек не сможет вернуться, пока действует бан. На вкладке «Снять бан» можно "
                "снять ограничение по журналу. Это не вернёт человека в чат автоматически."
                if ban else
                "В супергруппах и каналах сначала ставится бан, затем он снимается. "
                "При остановке или ошибке бан может остаться. Проверьте результат по каждому чату.")
        ack = None
        if ban or len(pairs) > BULK_THRESHOLD:
            ack = "Понимаю, что это затронет других людей"
        if not self._confirm_operation(
            "remove", pairs, "Удаление участника", summary, note=note, danger=True,
            ack_text=ack, confirm_text="Удалить" if not ban else "Удалить и забанить",
        ):
            return
        self._run_confirmed("remove", pairs, ban)

    def _add_selected(self):
        if self._busy or not self.target:
            return
        pairs = self._selected_pairs()
        if not pairs:
            messagebox.showinfo("Участники", "Отметьте хотя бы один чат.")
            return
        ack = "Понимаю риск ограничений за массовые приглашения" if len(pairs) > BULK_THRESHOLD else None
        if not self._confirm_operation(
            "add", pairs, "Добавление участника",
            "Добавить в %s?\n%s" % (chats(len(pairs)), self.target.summary),
            note="Telegram может отказать из-за настроек приватности человека, "
                 "а массовые приглашения — привести к ограничениям аккаунта.",
            ack_text=ack, confirm_text="Добавить",
        ):
            return
        self._run_confirmed("add", pairs)

    def _unban_selected(self):
        if self._busy or not self.on_unban:
            return
        pairs = self._selected_pairs()
        if not pairs:
            messagebox.showinfo("Участники", "Отметьте хотя бы один чат.")
            return
        target_id = self.target.user_id if self.target else None
        if target_id is None:
            messagebox.showinfo(
                "Участники",
                "Сначала найдите человека — снимать бан нужно у конкретного пользователя.",
            )
            return
        whose = self.target.summary
        if not self._confirm_operation(
            "unban", pairs, "Снятие бана",
            "Снять бан %s?\n%s" % (in_chats(len(pairs)), whose),
            note="Человек не вернётся сам: бан снимается, но зайти он должен по ссылке.",
            confirm_text="Снять бан",
        ):
            return
        self._run_confirmed("unban", pairs)

    def _run_confirmed(self, action, pairs, ban=False):
        target = self.target
        previous = self._failed, self._results
        stage = {"remove": "Удаляю", "add": "Добавляю", "unban": "Снимаю бан"}[action]
        self._start_action(stage, len(pairs))
        if self.target is not target or not self._current_user() or not self._allowed():
            if self.target is target:
                self._failed, self._results = previous
            self.set_busy(False)
            self._mode_hint()
            return
        self._last_action = (action, ban)
        if action == "remove":
            self.on_remove(target.user_id, pairs, ban)
        elif action == "add":
            self.on_add(target.user_id, pairs)
        else:
            self.on_unban(target.user_id, pairs)

    def _start_action(self, stage, total):
        self._failed = []
        self._results = {}
        self.set_busy(True, stage, total=total)
        self.status_label.configure(text="%s: 0/%s…" % (stage, total))

    def _chats_without_rights(self):
        """Чаты, где удалить сами не можем, — именно там нужен чужой админ."""
        return [(c.chat_id, c.title) for c in self._items[MODE_REMOVE] if not c.can_manage]

    def _find_admins(self):
        if self._busy or self._resolving or not self.on_find_admins or not self._allowed():
            return
        pairs = self._chats_without_rights()
        if not pairs:
            messagebox.showinfo(
                "Участники",
                "Нет чатов, где вам не хватает прав. Сначала нажмите «Найти чаты».",
            )
            return
        if not self._prepare_search("Ищу админов", total=len(pairs)):
            return
        self._admins_chats = len(pairs)
        self.status_label.configure(text="Собираю админов: 0/%s…" % len(pairs))
        self.on_find_admins(pairs, self.target.user_id if self.target else None)

    def update_admins_progress(self, n, total, title):
        self._progress_update(done=n, total=total, detail=title)

    def finish_admins(self, admins, stopped):
        self.set_busy(False)
        prefix = "Поиск остановлен." if stopped else "Готово."
        self.progress.finish("Админы собраны" if not stopped else "Остановлено", ok=not stopped)
        self.status_label.configure(
            text="%s Людей, которые могут удалить: %s." % (prefix, len(admins))
        )
        dialog = AdminsDialog(
            self.winfo_toplevel(),
            admins,
            target_name=self.target.display_name if self.target else "",
            chats_count=getattr(self, "_admins_chats", 0),
            stopped=stopped,
        )
        dialog.can_start = self.can_start

    # ------------------------------------------------------------------
    # Состояние выполнения
    # ------------------------------------------------------------------

    def set_busy(self, busy: bool, label: str | None = None, total=None):
        self._busy = busy
        self._paused = False
        self._pack_actions()
        self.user_entry.configure(state="disabled" if busy or self._resolving else "normal")
        self.mode_switch.configure(state="disabled" if busy else "normal")
        self.ban_check.configure(state="disabled" if busy else "normal")
        self.scope_combo.configure(state="disabled" if busy else "readonly")
        if busy:
            self.clear_user_btn.configure(state="disabled")
            for btn in (self.find_user_btn, self.find_chats_btn, self.load_chats_btn, self.load_bans_btn,
                        self.remove_btn, self.add_btn, self.unban_btn, self.admins_btn):
                btn.configure(state="disabled", **secondary_style())
            self.pause_btn.configure(state="normal", text="Пауза", **pause_style())
            self.stop_btn.configure(state="normal")
            self.status_label.configure(text_color=TEXT_MUTED)
            self.progress.pack(fill="x", pady=(0, PAD_SM), before=self.table)
            self._progress_stage = label or "Выполняется"
            self._progress_detail = ""
            self.progress.start(personal(self._progress_stage), total)
        else:
            self.progress.hide()
            self.pause_btn.configure(state="disabled", text="Пауза", **secondary_style())
            self.stop_btn.configure(state="disabled")
            self._sync_buttons()

    def _toggle_pause(self):
        if not self._busy:
            return
        if self._paused:
            scan_paused.clear()
            self._paused = False
            self.pause_btn.configure(text="Пауза")
            self.status_label.configure(text="Продолжаю…")
        else:
            scan_paused.set()
            self._paused = True
            self.pause_btn.configure(text="Продолжить")
            self.status_label.configure(text="Пауза.")

    def _stop(self):
        if not self._busy:
            return
        scan_stop_requested.set()
        scan_paused.clear()
        self.pause_btn.configure(state="disabled")
        self.stop_btn.configure(state="disabled")
        self.status_label.configure(text="Останавливаю…")

    # ------------------------------------------------------------------
    # Приём данных от воркера
    # ------------------------------------------------------------------

    def _progress_update(self, *, detail, stage=None, **counts):
        if stage is not None:
            self._progress_stage = stage
        self._progress_detail = detail
        self.progress.update_progress(detail=personal(detail), stage=personal(stage) if stage else None, **counts)

    def update_search_progress(self, n, total, title):
        """Ход поиска чатов: n=0 — это этап, а не конкретный чат."""
        if not n:
            self._progress_update(total=total, detail="", stage=title or "Ищу чаты")
            return
        self._progress_update(done=n, total=total, detail=title)

    def add_found_chat(self, mc: MemberChat):
        self._items[MODE_REMOVE].append(mc)
        if mc.can_manage:
            self._selected[MODE_REMOVE].add(mc.chat_id)
        if self.mode == MODE_REMOVE:
            self._append_match(mc)
        self._update_counters()

    def _append_match(self, item):
        if self._matches(item):
            self._filtered.append(item)
            if len(self._filtered) <= (self._views[self.mode].page + 1) * VISIBLE_LIMIT:
                self._drop_placeholder()
                self._build_row(item)

    def finish_find_chats(self, chats, stopped):
        self._empty[MODE_REMOVE] = ("Поиск остановлен." if stopped else
                                    "Общих чатов не найдено. Проверьте участника и область поиска.")
        # Отметки, изменённые во время поиска, важнее автоматического выбора по правам.
        seen = {c.chat_id for c in self._items[MODE_REMOVE]}
        chosen = self._selected[MODE_REMOVE]
        self._items[MODE_REMOVE] = list(chats)
        self._selected[MODE_REMOVE] = {
            c.chat_id for c in chats if c.chat_id in chosen or (c.chat_id not in seen and c.can_manage)
        }
        self.set_busy(False)
        self._apply_filter()
        manageable = sum(1 for c in chats if c.can_manage)
        prefix = "Поиск остановлен." if stopped else "Поиск завершён."
        self.progress.finish("Остановлено" if stopped else "Поиск завершён", ok=not stopped)
        if not chats:
            self.status_label.configure(text=prefix + " Общих чатов с этим человеком не нашлось.")
        else:
            hint = "Доступные отмечены." if manageable else "Проверьте «Кто может удалить»."
            self.status_label.configure(
                text="%s Чатов: %s, удалить можно из %s. %s" % (prefix, len(chats), manageable, hint)
            )

    def update_dialogs_progress(self, n, title):
        self._progress_update(done=n, detail=title)

    def append_dialogs(self, batch):
        for place in batch:
            self._items[MODE_ADD].append(place)
            if self.mode == MODE_ADD:
                self._append_match(place)
        self._update_counters()

    def finish_load_chats(self, dialogs, stopped):
        self._empty[MODE_ADD] = "Загрузка остановлена." if stopped else "Доступных групп и каналов нет."
        self._items[MODE_ADD] = list(dialogs)
        self._selected[MODE_ADD].intersection_update({p.chat_id for p in dialogs})
        self.set_busy(False)
        self._apply_filter()
        prefix = "Загрузка остановлена." if stopped else "Список загружен."
        self.progress.finish("Остановлено" if stopped else "Список загружен", ok=not stopped)
        hint = " Отметьте нужные." if dialogs else ""
        self.status_label.configure(text="%s Чатов: %s.%s" % (prefix, len(dialogs), hint))

    def update_action_progress(self, action, current, total, result):
        self._results[result.chat_id] = result
        verb = {"remove": "Удаляю", "add": "Добавляю", "unban": "Снимаю бан"}.get(action, "Работаю")
        self._progress_update(
            done=current, total=total, stage=verb,
            detail="%s — %s" % (_shorten(result.title, 28), result.note),
        )
        log.info("%s: %s — %s", verb, personal(result.title), personal(result.note))

    def finish_action(self, action, results, stopped):
        self.set_busy(False)
        for result in results:
            self._results[result.chat_id] = result
        if not results:
            # Причину уже показал обработчик ошибки — статус не затираем.
            self.progress.finish("Не выполнено", ok=False)
            return
        ok = sum(1 for r in results if r.ok)
        failed = len(results) - ok
        pending = {r.chat_id for r in results if getattr(r, "unban_pending", False)}
        self._failed = [(r.chat_id, r.title) for r in results if not r.ok and r.chat_id not in pending]
        if action == "remove":
            done_ids = {r.chat_id for r in results if r.ok} | pending
            self._items[MODE_REMOVE] = [c for c in self._items[MODE_REMOVE] if c.chat_id not in done_ids]
            self._selected[MODE_REMOVE].difference_update(done_ids)
        elif action == "unban":
            done_ids = {r.chat_id for r in results if r.ok}
            self._items[MODE_UNBAN] = [c for c in self._items[MODE_UNBAN] if c.chat_id not in done_ids]
            self._selected[MODE_UNBAN].difference_update(done_ids)
        else:
            self._selected[MODE_ADD].difference_update({r.chat_id for r in results if r.ok})
        if not self._items[self.mode]:
            self._empty[self.mode] = "Список обработан. Обновите его для повторной проверки."
        self._apply_filter()
        title = "Остановлено" if stopped else "Проверьте итог" if failed else "Готово"
        verb = {"remove": "Удалено", "add": "Добавлено", "unban": "Бан снят"}.get(action, "Обработано")
        summary = "%s: %s %s." % (verb, ok, of_chats(len(results)))
        if pending:
            summary += f" Не снят бан в {len(pending)} чатах. Откройте «Снять бан» и нажмите «Показать баны»."
        self.progress.finish(title, ok=not stopped and not failed)
        status = "Остановлено. " + summary if stopped else summary
        if failed:
            status += " Ошибок: %s." % failed
        self.status_label.configure(text=status, text_color=FAIL_COLOR if failed else TEXT_MUTED)
        details = "\n".join("• %s — %s" % (r.title, r.note) for r in results if not r.ok)
        if failed and is_private():
            summary += f"\nОшибок: {failed}. Подробности скрыты в приватном режиме."
        elif failed and details:
            summary += "\n\nНе получилось (%s):\n%s" % (failed, details[:1500])
        messagebox.showinfo(title, summary)

    def reset(self):
        """Сброс при смене аккаунта."""
        self._views = {mode: ListWindow() for mode in MODES}
        self._progress_stage = self._progress_detail = ""
        for child in self.winfo_toplevel().winfo_children():
            if isinstance(child, AdminsDialog):
                child.destroy()
        self.target = None
        self._items = {mode: [] for mode in MODES}
        self._selected = {mode: set() for mode in MODES}
        self._results = {}
        self._admins_chats = 0
        self._failed = []
        self._last_action = None
        self._resolving = False
        self._resolved_query = ""
        self._empty.clear()
        self.user_var.set("")
        self.set_busy(False)
        self._user_hint()
        self._clear_filters()
        self._mode_hint()

    # ------------------------------------------------------------------
    # Список чатов
    # ------------------------------------------------------------------

    def _clear_filters(self):
        self._views[self.mode] = ListWindow()
        self.section_var.set("Все")
        self.search_var.set("")
        self._apply_filter(remember=False)

    def _schedule_filter(self):
        if self._search_job is not None:
            try:
                self.after_cancel(self._search_job)
            except Exception:
                pass
        self.clear_btn.configure(state="normal")
        self._search_job = self.after(200, self._apply_filter)

    def destroy(self):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
            self._search_job = None
        super().destroy()

    def _matches(self, item):
        section = self.section_var.get()
        type_str = getattr(item, "type_str", "")
        if section == "Каналы" and type_str != "Канал":
            return False
        if section == "Группы" and type_str not in ("Группа", "Супергруппа"):
            return False
        search = (self.search_var.get() or "").strip().lower()
        return not search or search in (getattr(item, "title", "") or "").lower()

    def _rendered_count(self):
        return len([w for w in self.scroll.winfo_children() if isinstance(w, MemberRow)])

    def _drop_placeholder(self):
        """Убрать «Список пуст», иначе он повиснет над приходящими строками."""
        for widget in self.scroll.winfo_children():
            if not isinstance(widget, MemberRow):
                widget.destroy()

    def _row_status(self, item):
        """Короткий статус, его цвет и подробности для подсказки."""
        result = self._results.get(item.chat_id)
        if result is not None:
            return result.note, (OK_COLOR if result.ok else FAIL_COLOR), "%s — %s" % (item.title, result.note)
        if not isinstance(item, MemberChat):
            return "", None, ""
        if self.mode == MODE_UNBAN:
            return item.note, None, "%s · %s" % (item.title, item.note)
        detail = " · ".join(p for p in (
            "Он: " + TARGET_STATUS_LABELS.get(item.target_status, item.target_status),
            MY_STATUS_LABELS.get(item.my_status, "ваш статус неизвестен").capitalize(),
            item.note,
        ) if p)
        return item.note, (None if item.can_manage else TEXT_MUTED), detail

    def _build_row(self, item):
        status, color, detail = self._row_status(item)
        if not status and self.mode == MODE_ADD:
            status, color = "Для приглашения", TEXT_MUTED
        row = MemberRow(
            self.scroll,
            chat_id=item.chat_id,
            title=item.title,
            type_str=item.type_str,
            status=status,
            status_color=color,
            detail=detail,
            selected=item.chat_id in self._selected[self.mode],
            on_check=self._on_check,
        )
        row.pack(fill="x", pady=(0, 1))
        return row

    def _empty_hint(self):
        if self._items[self.mode]:
            return "Нет совпадений. Сбросьте фильтры, чтобы увидеть остальные чаты."
        if self.mode in self._empty:
            return self._empty[self.mode]
        if self.mode == MODE_REMOVE:
            return ("Нажмите «Найти чаты», чтобы проверить права на удаление."
                    if self.target else "Найдите участника, чтобы проверить общие чаты.")
        if self.mode == MODE_ADD:
            return "Нажмите «Загрузить чаты», затем выберите группы и каналы."
        return "Нажмите «Показать баны», чтобы прочитать журнал."

    def _apply_filter(self, remember=True):
        if self._search_job is not None:
            self.after_cancel(self._search_job)
            self._search_job = None
        view = self._views[self.mode]
        if remember:
            view.remember(self.scroll._parent_canvas)
        view.filter(self.section_var.get(), self.search_var.get())
        self._filtered = [i for i in self._items[self.mode] if self._matches(i)]
        self._filtered.sort(key=lambda i: ((not getattr(i, "can_manage", True)), (i.title or "").lower()))
        self._render_page()

    def _go_page(self, page):
        if self._search_job is not None:
            self._apply_filter()
            return
        view = self._views[self.mode]
        view.remember(self.scroll._parent_canvas)
        view.page = page
        self._render_page()

    def _render_page(self):
        view = self._views[self.mode]
        start, end = view.bounds(len(self._filtered), VISIBLE_LIMIT)
        for widget in self.scroll.winfo_children():
            widget.destroy()
        if not self._filtered:
            empty = ctk.CTkFrame(self.scroll, fg_color="transparent")
            empty.pack(fill="x", pady=PAD)
            symbol = "filter" if self._items[self.mode] else ("log" if self.mode == MODE_UNBAN else "chats")
            ctk.CTkLabel(empty, text="", image=icon(symbol, 28, "blue"), height=30).pack()
            ctk.CTkLabel(
                empty, text=self._empty_hint(), font=font(14), text_color=TEXT_MUTED,
                wraplength=600, justify="center",
            ).pack(pady=(4, 0))
            self._update_counters()
            return
        for item in self._filtered[start:end]:
            self._build_row(item)
        self._update_counters()
        self.pages.restore_scroll(view, self.scroll._parent_canvas)

    def _on_check(self, chat_id, checked):
        if checked:
            self._selected[self.mode].add(chat_id)
        else:
            self._selected[self.mode].discard(chat_id)
        # В общем журнале один чат может встречаться у нескольких участников.
        if self.mode == MODE_UNBAN and not self.target:
            for row in self.scroll.winfo_children():
                if isinstance(row, MemberRow) and row.chat_id == chat_id:
                    row.set_checked(checked)
        self._update_counters()

    def _set_visible_checks(self, value: bool):
        if self._search_job is not None:
            self._apply_filter()
        for row in self.scroll.winfo_children():
            if isinstance(row, MemberRow):
                row.set_checked(value)
                if value:
                    self._selected[self.mode].add(row.chat_id)
                else:
                    self._selected[self.mode].discard(row.chat_id)
        self._update_counters()

    def _update_counters(self, visible=None):
        rows = [w.chat_id for w in self.scroll.winfo_children() if isinstance(w, MemberRow)]
        if visible is None:
            visible = len(rows)
        selected = self._selected[self.mode]
        # Операция охватывает весь выбор, включая строки за пределами VISIBLE_LIMIT.
        shown = set(rows)
        hidden = len(selected) - len(shown & selected)
        self.pages.display(self._views[self.mode], len(self._filtered), VISIBLE_LIMIT)
        summary = "Показано %s из %s  ·  Выбрано: %s" % (visible, len(self._items[self.mode]), len(selected))
        if hidden:
            summary += "  ·  Скрыто в выборе: %s" % hidden
        self.counter_label.configure(text=summary, text_color=DANGER_TEXT if hidden else BLUE_TEXT)
        filtered = self.search_var.get() or self.section_var.get() != "Все"
        self.clear_btn.configure(state="normal" if filtered else "disabled")
        self.select_btn.configure(state="normal" if shown - selected else "disabled")
        self.deselect_btn.configure(state="normal" if shown & selected else "disabled")
        self._sync_buttons()
