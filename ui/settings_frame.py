
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Настройка приложения Telegram, сканирования, экспорта и темы."""

import math
from tkinter import TclError, messagebox

import customtkinter as ctk

from core import _API_DEFAULTS, get_api_config, load_api_config, reset_api_config, save_api_config
from ui.art import icon
from ui.privacy import is_private
from ui.theme import (
    ACCENT, BLUE_TEXT, BORDER, CANVAS_BG, DANGER_TEXT, INK, PAD, PAD_SM, RADIUS,
    SUCCESS, SURFACE, TEXT_MUTED, accent_style, font, secondary_style,
    segment_style, set_theme, tertiary_style,
)
from ui.tooltip import bind_tooltip
from ui.widgets import PageHeader, PlaceholderEntry, set_accent_enabled

_THEMES = {"dark": "Тёмная", "light": "Светлая", "system": "Системная"}
_PRIVATE_NOTICE = "Настройки скрыты. Чтобы изменить их, выключите «Приватность» в боковой панели."


def _positive_number(text, default=None):
    value = text.strip()
    if not value:
        return default
    if not value.isdecimal() or not (number := int(value)):
        raise ValueError
    return number


def _delay(text, default):
    seconds = float(text.strip().replace(",", ".") or default)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError
    return seconds


class SettingsFrame(ctk.CTkFrame):
    """Форма настроек API и скана (api_config.json)."""

    can_start = staticmethod(lambda: True)
    on_add_account = None
    on_open_chats = None

    def __init__(self, parent, on_saved=None, is_initial_setup=False, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self.on_saved = on_saved
        self._invalid = None
        self._has_session = self._connected = self._has_results = False
        self._header = PageHeader(self, "Настройки", "Настройте подключение к Telegram.", icon="settings")
        self._header.pack(fill="x", pady=(0, 12))
        self.title_label = self._header.title
        self._save_btn = ctk.CTkButton(
            self._header.actions, text="Сохранить", command=self._save,
            image=icon("check", 17, "white"), width=136, height=36, **accent_style(),
        )
        self._save_btn.pack(side="right")

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", pady=(10, 0))
        self._reset_btn = ctk.CTkButton(
            footer, text="Сбросить настройки", width=176, height=34, command=self._reset, **tertiary_style(),
        )
        self._reset_btn.pack(side="right")
        self.status_label = ctk.CTkLabel(
            footer, text="", anchor="w", justify="left", wraplength=560, font=font(13), text_color=TEXT_MUTED,
        )
        self.status_label.pack(side="left", fill="x", expand=True, padx=(0, PAD_SM))

        self._scroll = ctk.CTkScrollableFrame(self, fg_color=CANVAS_BG, corner_radius=0)
        self._scroll.pack(fill="both", expand=True)
        for column in (0, 1):
            self._scroll.grid_columnconfigure(column, weight=1, uniform="section")
        self._build_steps()
        self._build_api()
        self._advanced = (self._build_scan(), self._build_export())
        self._more = ctk.CTkButton(
            self._scroll, text="Настроить сканирование и экспорт", image=icon("plus", 16),
            height=36, command=self._expand_options, **secondary_style(),
        )
        self.set_initial_setup(is_initial_setup)
        self._build_theme()
        self.refresh_from_config()
        self.refresh_privacy()

    def _build_steps(self):
        steps = ctk.CTkFrame(self._scroll, fg_color=SURFACE, corner_radius=RADIUS)
        steps.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._steps = []
        for i in range(4):
            steps.grid_columnconfigure(i, weight=1, uniform="step")
            label = ctk.CTkLabel(steps, text="", height=24, font=font(14, "bold"), anchor="w")
            label.grid(row=0, column=i, sticky="ew", padx=PAD, pady=(10, 0))
            self._steps.append(label)
        self._next_hint = ctk.CTkLabel(
            steps, text="", font=font(13), anchor="w", justify="left", wraplength=540, text_color=INK,
        )
        self._next_hint.grid(row=1, column=0, columnspan=3, sticky="ew", padx=PAD, pady=(4, 10))
        self._next_btn = ctk.CTkButton(
            steps, text="", width=150, height=34, command=self._next_step, **secondary_style(),
        )
        self._next_btn.grid(row=1, column=3, sticky="ew", padx=PAD, pady=(4, 10))

    def update_readiness(self, has_session, connected, has_results):
        """Состояние активного профиля передаёт App. Кэш сам по себе не подтверждает связь."""
        self._has_session = bool(has_session)
        self._connected = bool(connected)
        self._has_results = bool(has_results)
        self._render_steps()

    def _render_steps(self):
        ready = (not self.is_initial_setup, self._has_session, self._connected, self._has_results)
        self._step = next((i for i, done in enumerate(ready) if not done), 4)
        titles = ("Ключи API", "Профиль", "Подключение", "Первый скан")
        for i, (label, title) in enumerate(zip(self._steps, titles, strict=True)):
            done = i < self._step
            label.configure(
                text=f"{'✓' if done else i + 1}  {title}",
                text_color=SUCCESS if done else BLUE_TEXT if i == self._step else TEXT_MUTED,
            )
        hint, action = (
            ("Введите API ID и API Hash ниже и нажмите «Сохранить».", "К полям API"),
            ("Ключи сохранены. Добавьте аккаунт и подтвердите вход в Telegram.", "Добавить аккаунт"),
            ("Дождитесь статуса «Подключён». Если связи нет, проверьте сеть. Сканирование пока недоступно.", "Открыть чаты"),
            ("Связь установлена. В «Чатах» выберите параметры и нажмите «Сканировать».", "К первому скану"),
            ("Всё готово. Перейдите к результатам сканирования.", "Открыть чаты"),
        )[self._step]
        self._next_hint.configure(text=hint)
        self._next_btn.configure(text=action)

    def _next_step(self):
        if not self._allowed():
            return
        if self._step == 0:
            self.api_id_entry.focus_set()
            self._reveal(self.api_id_entry)
            return
        callback = self.on_add_account if self._step == 1 else self.on_open_chats
        if callback:
            callback()
        else:
            self._status("Переход недоступен. Используйте боковую панель.", DANGER_TEXT)

    def refresh_privacy(self):
        private = is_private()
        set_accent_enabled(self._save_btn, not private)
        self._reset_btn.configure(state="disabled" if private else "normal")
        if private:
            if self.winfo_ismapped():
                self.focus_set()
            self._scroll.pack_forget()
        else:
            self._scroll.pack(fill="both", expand=True)
        self._status("")

    def _allowed(self):
        if is_private() or not self.can_start():
            self._status("Сначала завершите текущую операцию.", DANGER_TEXT)
            return False
        return True

    def _expand_options(self):
        self._more.grid_forget()
        for column, card in enumerate(self._advanced):
            card.grid(row=2, column=column, sticky="nsew", padx=(6, 0) if column else (0, 6), pady=(12, 0))

    def _section(self, title, symbol, row=None):
        card = ctk.CTkFrame(
            self._scroll, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER,
        )
        if row is not None:
            card.grid(row=row, column=0, columnspan=2, sticky="nsew", pady=(12 if row else 0, 0))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=PAD, pady=14)
        ctk.CTkLabel(
            inner, text="  " + title, image=icon(symbol, 19, "blue"), compound="left",
            font=font(16, "bold"), text_color=INK, height=24, anchor="w",
        ).grid(row=0, column=0, sticky="w")
        inner.grid_columnconfigure(0, weight=1)
        return inner

    @staticmethod
    def _hint(parent, text, row, width):
        ctk.CTkLabel(
            parent, text=text, font=font(12), text_color=TEXT_MUTED, anchor="w",
            justify="left", height=18, wraplength=width,
        ).grid(row=row, column=0, columnspan=2, sticky="ew", pady=(6, 0))

    def _entry(self, parent, variable, placeholder="", submit=True, **kw):
        entry = PlaceholderEntry(parent, textvariable=variable, placeholder_text=placeholder, width=116, **kw)
        entry.bind("<FocusIn>", lambda _e: self._reveal(entry))
        if submit:
            entry.bind("<Return>", lambda _e: self._save())
        variable.trace_add("write", lambda *_: self._clear_error(entry))
        return entry

    def _build_api(self):
        api = self._section("Доступ к Telegram", "lock", row=1)
        copy = ctk.CTkButton(
            api, text="Скопировать адрес", image=icon("copy", 16), width=166, height=30,
            command=self._copy_address, **secondary_style(),
        )
        copy.grid(row=0, column=1, sticky="e")
        self._hint(api, "Создайте приложение на my.telegram.org/apps и перенесите сюда оба значения.", 1, 680)
        fields = ctk.CTkFrame(api, fg_color="transparent")
        fields.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 2))
        fields.grid_columnconfigure(0, weight=1, uniform="api")
        fields.grid_columnconfigure(1, weight=2, uniform="api")
        self.api_id_var = ctk.StringVar()
        self.api_hash_var = ctk.StringVar()
        self.api_id_entry = self._entry(fields, self.api_id_var, "Только цифры", submit=False, show="*")
        self.api_hash_entry = self._entry(fields, self.api_hash_var, "Вставьте API Hash", show="*")
        self.api_id_entry.bind("<Return>", lambda _e: self.api_hash_entry.focus_set())
        for col, (text, entry) in enumerate((("API ID", self.api_id_entry), ("API Hash", self.api_hash_entry))):
            gap = (0, PAD_SM) if col == 0 else (PAD_SM, 0)
            ctk.CTkLabel(fields, text=text, height=18, font=font(13, "bold")).grid(
                row=0, column=col, sticky="w", padx=gap,
            )
            entry.grid(row=1, column=col, sticky="ew", padx=gap, pady=(4, 0))
        self._hint(api, "Ключи хранятся в api_config.json без шифрования. Никому не передавайте этот файл.", 3, 680)

    def _number_row(self, parent, row, title, variable, placeholder=""):
        ctk.CTkLabel(parent, text=title, font=font(13), anchor="w").grid(
            row=row, column=0, sticky="w", pady=(10, 0), padx=(0, PAD_SM),
        )
        entry = self._entry(parent, variable, placeholder)
        entry.grid(row=row, column=1, sticky="e", pady=(10, 0))
        return entry

    def _build_scan(self):
        scan = self._section("Сканирование и удаление", "search")
        self._hint(scan, "Лимит действует при глубине «Без ограничения». Оставьте поле пустым, чтобы снять лимит.", 1, 338)
        self.scan_limit_var = ctk.StringVar()
        self.scan_delay_var = ctk.StringVar()
        self.delay_sec_var = ctk.StringVar()
        self.scan_limit_entry = self._number_row(scan, 2, "Сообщений на чат", self.scan_limit_var, "Без лимита")
        bind_tooltip(
            self.scan_limit_entry,
            "При поиске по автору считаются ваши сообщения, при чтении истории - все. "
            "При удалении без скана лимит действует только при чтении истории.",
        )
        self.scan_delay_entry = self._number_row(scan, 3, "Пауза между чатами, с", self.scan_delay_var, "2")
        self.delay_sec_entry = self._number_row(scan, 4, "Между удалениями, с", self.delay_sec_var, "0,2")
        return scan.master

    def _build_export(self):
        export = self._section("Экспорт", "export")
        self._hint(export, "Экспорт включает сообщения всех авторов. Пустой лимит - вся доступная история чата.", 1, 338)
        self.export_limit_var = ctk.StringVar()
        self.export_parallel_var = ctk.StringVar()
        self.export_media_var = ctk.BooleanVar()
        self.export_limit_entry = self._number_row(export, 2, "Сообщений на чат", self.export_limit_var, "Вся история")
        self.export_parallel_entry = self._number_row(
            export, 3, "Чатов одновременно (1-6)", self.export_parallel_var, "2",
        )
        ctk.CTkCheckBox(
            export, text="Скачивать медиа", variable=self.export_media_var, height=34,
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
        return export.master

    def _build_theme(self):
        panel = self._section("Тема оформления", "eye", row=3)
        self.theme_var = ctk.StringVar()
        self._theme_switch = ctk.CTkSegmentedButton(
            panel, values=list(_THEMES.values()), command=self._on_theme_change,
            height=34, width=316, font=font(13), **segment_style(),
        )
        self._theme_switch.grid(row=0, column=1, rowspan=2, sticky="e")
        ctk.CTkLabel(
            panel, text="Применяется сразу. Сохраните выбор для следующего запуска.",
            font=font(12), text_color=TEXT_MUTED, height=18, wraplength=380, justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(3, 0))

    def _copy_address(self):
        if not self._allowed():
            return
        try:
            self.clipboard_clear()
            self.clipboard_append("https://my.telegram.org/apps")
        except TclError:
            self._status("Не удалось скопировать адрес. Откройте my.telegram.org/apps.", DANGER_TEXT)
            return
        self._status("Адрес скопирован. Вставьте его в адресную строку браузера.", BLUE_TEXT)

    def _reveal(self, entry):
        canvas = self._scroll._parent_canvas
        if self._invalid is entry:
            entry.configure(border_color=DANGER_TEXT)
        top = entry.winfo_rooty() - canvas.winfo_rooty()
        if top < 0 or top + entry.winfo_height() > canvas.winfo_height():
            target = canvas.canvasy(top) - canvas.winfo_height() / 2
            canvas.yview_moveto(max(0, target) / max(1, self._scroll.winfo_height()))

    def _status(self, text, color=TEXT_MUTED):
        if is_private():
            text, color = _PRIVATE_NOTICE, BLUE_TEXT
        self.status_label.configure(text=text, text_color=color)

    def _clear_error(self, entry):
        if self._invalid is not None and self._invalid is entry:
            entry.configure(border_color=ACCENT if entry.focus_get() == entry._entry else BORDER)
            self._invalid = None
            self._status("")

    def _error(self, entry, text):
        if self._more.winfo_manager() and entry not in (self.api_id_entry, self.api_hash_entry):
            self._expand_options()
            self.update_idletasks()
        self._invalid = entry
        entry.configure(border_color=DANGER_TEXT)
        self._status(text, DANGER_TEXT)
        self._reveal(entry)
        entry.focus_set()
        entry.select_range(0, "end")

    def _save(self):
        if not self._allowed():
            return
        self._clear_error(self._invalid)
        try:
            api_id = _positive_number(self.api_id_var.get())
        except ValueError:
            api_id = None
        if not api_id:
            self._error(self.api_id_entry, "Введите API ID с my.telegram.org/apps. Нужны только цифры.")
            return
        api_hash = self.api_hash_var.get().strip()
        if not api_hash:
            self._error(self.api_hash_entry, "Вставьте API Hash из настроек приложения Telegram.")
            return
        try:
            scan_limit = _positive_number(self.scan_limit_var.get())
        except ValueError:
            self._error(self.scan_limit_entry, "Лимит скана - целое число от 1. Для снятия лимита очистите поле.")
            return
        try:
            scan_delay = _delay(self.scan_delay_var.get(), 2.0)
        except ValueError:
            self._error(self.scan_delay_entry, "Пауза между чатами - число от 0 в секундах.")
            return
        try:
            delay = _delay(self.delay_sec_var.get(), 0.2)
        except ValueError:
            self._error(self.delay_sec_entry, "Пауза между удалениями - число от 0 в секундах.")
            return
        try:
            export_limit = _positive_number(self.export_limit_var.get())
        except ValueError:
            self._error(self.export_limit_entry, "Лимит экспорта - целое число от 1 или пустое поле.")
            return
        try:
            parallel = _positive_number(self.export_parallel_var.get(), 2)
            if parallel > 6:
                raise ValueError
        except ValueError:
            self._error(self.export_parallel_entry, "Укажите от 1 до 6 чатов для одновременного экспорта.")
            return

        # load_api_config возвращает сам кэш. Меняем копию, чтобы сбой записи не подменил действующие ключи.
        config = dict(load_api_config())
        config.update(
            api_id=api_id, api_hash=api_hash, delay_sec=delay, scan_delay_between_chats=scan_delay,
            scan_limit=scan_limit, export_parallel_chats=parallel, export_include_media=self.export_media_var.get(),
            export_message_limit=export_limit, theme=self.theme_var.get().lower(),
        )
        if not self._allowed():
            return
        save_api_config(config)
        if load_api_config() != config:
            self._status("Не удалось сохранить api_config.json. Проверьте права на запись в папку программы.", DANGER_TEXT)
            return
        self.set_initial_setup(False)
        if not self._has_session:
            self._scroll._parent_canvas.yview_moveto(0)
        self._status("Настройки сохранены.", SUCCESS)
        if self.on_saved and self._allowed():
            self.on_saved()

    def _on_theme_change(self, value):
        if not self._allowed():
            self._theme_switch.set(_THEMES.get(self.theme_var.get().lower(), _THEMES["dark"]))
            return
        mode = next((key for key, label in _THEMES.items() if value == label), value.lower())
        self.theme_var.set(mode.capitalize())
        self._theme_switch.set(_THEMES.get(mode, _THEMES["dark"]))
        set_theme(mode)

    def _reset(self):
        if not self._allowed():
            return
        if not messagebox.askyesno(
            "Сбросить настройки",
            "Удалить ключи API и вернуть настройки скана, удаления, экспорта и темы к исходным?\n\n"
            "Аккаунты и файлы сессий сохранятся. Для подключения снова понадобятся API ID и API Hash.",
            parent=self.winfo_toplevel(), default="no",
        ):
            return
        if not self._allowed():
            return
        reset_api_config()
        if load_api_config() != _API_DEFAULTS:
            self._status("Сброс не выполнен. Проверьте права на запись в папку программы.", DANGER_TEXT)
            return
        self.refresh_from_config()
        set_theme("dark")
        self.set_initial_setup(True)
        self._status("Настройки сброшены. Введите ключи и нажмите «Сохранить».", SUCCESS)
        self.api_id_entry.focus_set()

    def refresh_from_config(self):
        """Обновить поля из api_config, сохранив явно заданные нулевые задержки."""
        cfg = get_api_config()
        try:
            has_id = bool(_positive_number(str(cfg.get("api_id") or "")))
        except ValueError:
            has_id = False
        needs_api = not (has_id and (cfg.get("api_hash") or "").strip())
        if self.is_initial_setup != needs_api:
            self.set_initial_setup(needs_api)
        self.api_id_var.set(str(cfg.get("api_id") or ""))
        self.api_hash_var.set(cfg.get("api_hash") or "")
        self.scan_limit_var.set(str(cfg.get("scan_limit") or ""))
        for var, key, default in (
            (self.delay_sec_var, "delay_sec", 0.2), (self.scan_delay_var, "scan_delay_between_chats", 2.0),
        ):
            value = cfg.get(key)
            var.set(str(default if value is None else value))
        self.export_parallel_var.set(str(cfg.get("export_parallel_chats") or "2"))
        self.export_media_var.set(cfg.get("export_include_media", True) is not False)
        self.export_limit_var.set(str(cfg.get("export_message_limit") or ""))
        mode = (cfg.get("theme") or "dark").lower()
        self.theme_var.set(mode.capitalize())
        self._theme_switch.set(_THEMES.get(mode, _THEMES["dark"]))
        self._clear_error(self._invalid)
        self._status("")
        self._scroll._parent_canvas.yview_moveto(0)

    def set_initial_setup(self, is_initial_setup):
        self.is_initial_setup = is_initial_setup
        if is_initial_setup:
            for card in self._advanced:
                card.grid_forget()
            self._more.grid(row=2, column=0, columnspan=2, sticky="w", pady=(12, 0))
        else:
            self._expand_options()
        self.title_label.configure(text="Первоначальная настройка" if is_initial_setup else "Настройки")
        self._header.subtitle.configure(
            text="Четыре шага от настройки API до первого сканирования."
            if is_initial_setup else "Ключи API, параметры работы с чатами и внешний вид.",
        )
        self._render_steps()
