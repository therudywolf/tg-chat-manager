
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Главное окно приложения.
"""
import os
import re
import sys
import logging
import threading
from queue import Empty
from tkinter import messagebox

import customtkinter as ctk

from core import (
    Place,
    get_current_session,
    get_accounts_list,
    save_account_profile,
    get_export_parallel_chats,
    get_api_id,
    get_api_hash,
    get_api_config,
    load_config,
    load_api_config,
    get_project_root,
)
from ui.plural import messages
from ui.operations import OperationGate
from ui.privacy import is_private, set_private, personal
from ui.results import Outcome, ResultsFrame
from ui.window_state import MIN_WIDTH, MIN_HEIGHT, configure_display, fit_geometry, read_window, save_window
from ui.queues import request_queue, response_queue, log_queue, scan_paused, scan_stop_requested
from ui.art import icon
from ui.theme import (
    CANVAS_BG, DANGER_SOFT, DANGER_TEXT, SIDEBAR_WIDTH, SURFACE, TEXT_MUTED, font, set_theme,
)
from ui.logging_config import setup_file_logging
from ui.cache_export import load_places_from_cache, save_places_to_cache, get_cache_mtime_str, clear_cache, remove_confirmed
from ui.places_frame import PlacesFrame
from ui.posts_frame import PostsFrame
from ui.export_frame import ExportFrame
from ui.members_frame import MembersFrame
from ui.sidebar_frame import SidebarFrame
from ui.settings_frame import SettingsFrame
from ui.worker import worker_loop
from ui.tray import TrayIcon
from ui.messages import (
    LogMsg, MeMsg, SwitchAccountDoneMsg,
    ScanProgressMsg, ScanPlaceMsg, ScanDoneMsg,
    DeleteOpStatusMsg, DeleteDoneMsg, DeleteAllExceptDoneMsg,
    DeleteAllNoScanDoneMsg, DeleteBatchProgressMsg, DeleteBatchDoneMsg,
    ExportProgressMsg, ExportDoneMsg,
    ExportDialogsProgressMsg, ExportDialogsBatchMsg, ExportDialogsDoneMsg,
    ErrorMsg, FloodWaitMsg, ConnectionStatusMsg,
)

log = logging.getLogger("tg_deleter")
_PROJECT_ROOT = get_project_root()
_MAX_LOG_LINES = 1000
_MAX_MSGS_PER_CYCLE = 200
DEFAULT_GEOMETRY = "1280x800"


def resource_path(*parts: str) -> str:
    """Absolute path to a bundled resource, working both from source and a frozen .exe."""
    base = getattr(sys, "_MEIPASS", None) or _PROJECT_ROOT
    return os.path.join(base, *parts)


class QueueLogHandler(logging.Handler):
    """Отправляет записи лога в log_queue для вывода в GUI."""
    def emit(self, record):
        try:
            msg = self.format(record)
            log_queue.put(msg)
        except Exception:
            pass


class App:
    def __init__(self):
        state = read_window(self._geometry_config_path())
        set_private(state.get("privacy") is True)
        self._views = state.get("views") if isinstance(state.get("views"), dict) else {}
        self._gate = OperationGate()
        self._connected = False
        self._pending_count = 0
        self._member_error = False
        load_api_config()
        load_config()
        set_theme(get_api_config().get("theme") or "dark")
        self.root = ctk.CTk()
        self.root.title("TG Chat Manager")
        self._limits = configure_display(self.root)
        self.root.minsize(MIN_WIDTH, MIN_HEIGHT)
        self.root.configure(fg_color=CANVAS_BG)
        self._set_window_icon()

        self._view_owner = get_current_session()
        self._restore_on_reveal = is_private()
        self.me = None
        self.places: list = []
        self._worker_started = False
        self._worker_thread = None
        self._closing = False
        self._operation_running = False
        self._pending_switch_session = None
        self._tray_hint_shown = False

        # System-tray icon for background mode (closing the window hides it here).
        self._tray = TrayIcon(
            resource_path("assets", "icon.png"),
            on_show=lambda: self.root.after(0, self._show_window),
            on_quit=lambda: self.root.after(0, self._quit_app),
            title="TG Chat Manager",
        )

        self._load_window_geometry()

        main = ctk.CTkFrame(self.root, fg_color="transparent")
        main.pack(fill="both", expand=True)

        self.sidebar = SidebarFrame(
            main,
            width=SIDEBAR_WIDTH,
            on_quit=self._quit_app,
            on_switch_account=self._on_switch_account,
            on_show_chats=self._show_places,
            on_show_export=self._show_export,
            on_show_members=self._show_members,
            on_show_settings=self._show_settings,
            on_clear_cache=self._on_clear_cache,
            on_logout=self._on_logout,
            on_show_log=self._toggle_log,
        )
        self.sidebar.pack(side="left", fill="y", padx=0, pady=0)

        content_holder = ctk.CTkFrame(main, fg_color="transparent")
        content_holder.pack(side="left", fill="both", expand=True)

        content = ctk.CTkFrame(content_holder, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=22, pady=(18, 16))

        has_api = get_api_id() and get_api_hash()
        self.settings_frame = SettingsFrame(content, on_saved=self._on_settings_saved, is_initial_setup=not has_api)
        self.places_frame = PlacesFrame(
            content,
            on_open_place=self._open_place,
            on_start_scan=self._on_start_scan,
            on_refresh_cache=self._refresh_cache,
            on_export_places=self._on_export_places,
        )
        self.posts_frame = PostsFrame(content, on_back=self._show_places, all_places_getter=lambda: self.places)
        self.export_frame = ExportFrame(
            content,
            on_load_dialogs=self._on_load_export_dialogs,
            on_export_places=self._on_export_places,
        )
        self.members_frame = MembersFrame(
            content,
            on_resolve_user=self._on_resolve_user,
            on_find_chats=self._on_find_user_chats,
            on_load_chats=self._on_load_member_chats,
            on_remove=self._on_remove_user_from_chats,
            on_add=self._on_add_user_to_chats,
            on_find_admins=self._on_find_chat_admins,
            on_unban=self._on_unban_user_in_chats,
        )

        self.sidebar.on_toggle_privacy = self._toggle_privacy
        self.settings_frame.on_add_account = self.sidebar._add_account
        self.settings_frame.on_open_chats = self._show_places
        for frame in (self.sidebar, self.places_frame, self.posts_frame, self.export_frame,
                      self.members_frame, self.settings_frame):
            frame.can_start = self._can_start
        self._deleting = False
        self.places_frame.on_delete_start = self._begin_deletion
        self.posts_frame.on_delete_start = self._begin_deletion
        self._content = content
        self._deletion_bar = ctk.CTkFrame(content_holder, fg_color=DANGER_SOFT, corner_radius=0)
        self._deletion_status = ctk.CTkLabel(self._deletion_bar, text="", font=font(13, "bold"), anchor="w",
                                             text_color=DANGER_TEXT)
        self._deletion_status.pack(side="left", padx=22, pady=6)
        self._stop_deletion = ctk.CTkButton(self._deletion_bar, text="Остановить   Esc", command=self._on_escape,
                                           image=icon("stop", 16, "danger"), height=32, width=160,
                                           fg_color=SURFACE, hover_color=CANVAS_BG, text_color=DANGER_TEXT,
                                           text_color_disabled=TEXT_MUTED)
        self._stop_deletion.pack(side="right", padx=22, pady=6)
        self._log_visible = False
        self._active_section = "settings" if not has_api else "chats"
        self.log_frame = ResultsFrame(content)
        self.log_text = self.log_frame.log
        self._screens = {
            "chats": self.places_frame, "posts": self.posts_frame, "members": self.members_frame,
            "export": self.export_frame, "settings": self.settings_frame, "log": self.log_frame,
        }

        self._log_handler = QueueLogHandler()
        self._log_handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", datefmt="%H:%M:%S"))
        log.addHandler(self._log_handler)

        self._msg_handlers = {
            # Typed message class names
            "LogMsg": self._handle_log_message,
            "MeMsg": self._handle_me,
            "SwitchAccountDoneMsg": self._handle_switch_account_done,
            "ScanProgressMsg": self._handle_scan_progress,
            "ScanPlaceMsg": self._handle_scan_place,
            "ScanDoneMsg": self._handle_scan_done,
            "DeleteOpStatusMsg": self._handle_delete_op_status,
            "DeleteDoneMsg": self._handle_delete_done,
            "DeleteAllExceptDoneMsg": self._handle_delete_all_except_done,
            "DeleteAllNoScanDoneMsg": self._handle_delete_all_no_scan_done,
            "DeleteBatchProgressMsg": self._handle_delete_batch_progress,
            "DeleteBatchDoneMsg": self._handle_delete_batch_done,
            "ExportProgressMsg": self._handle_export_progress,
            "ExportDoneMsg": self._handle_export_done,
            "ExportDialogsProgressMsg": self._handle_export_dialogs_progress,
            "ExportDialogsBatchMsg": self._handle_export_dialogs_batch,
            "ExportDialogsDoneMsg": self._handle_export_dialogs_done,
            "UserResolvedMsg": self._handle_user_resolved,
            "MemberChatsProgressMsg": self._handle_member_chats_progress,
            "MemberChatFoundMsg": self._handle_member_chat_found,
            "MemberChatsDoneMsg": self._handle_member_chats_done,
            "MemberDialogsProgressMsg": self._handle_member_dialogs_progress,
            "MemberDialogsBatchMsg": self._handle_member_dialogs_batch,
            "MemberDialogsDoneMsg": self._handle_member_dialogs_done,
            "MemberActionProgressMsg": self._handle_member_action_progress,
            "MemberActionDoneMsg": self._handle_member_action_done,
            "AdminsProgressMsg": self._handle_admins_progress,
            "AdminFoundMsg": self._handle_admin_found,
            "AdminsDoneMsg": self._handle_admins_done,
            "ErrorMsg": self._handle_error,
            "FloodWaitMsg": self._handle_flood_wait,
            "ConnectionStatusMsg": self._handle_connection_status,
            # Backward compat with tuple messages
            "log_message": self._handle_log_message,
            "me": self._handle_me,
            "switch_account_done": self._handle_switch_account_done,
            "scan_progress": self._handle_scan_progress,
            "scan_place": self._handle_scan_place,
            "scan_done": self._handle_scan_done,
            "delete_op_status": self._handle_delete_op_status,
            "delete_done": self._handle_delete_done,
            "delete_all_except_done": self._handle_delete_all_except_done,
            "delete_all_no_scan_done": self._handle_delete_all_no_scan_done,
            "delete_batch_progress": self._handle_delete_batch_progress,
            "delete_batch_done": self._handle_delete_batch_done,
            "export_progress": self._handle_export_progress,
            "export_done": self._handle_export_done,
            "export_dialogs_progress": self._handle_export_dialogs_progress,
            "export_dialogs_batch": self._handle_export_dialogs_batch,
            "export_dialogs_done": self._handle_export_dialogs_done,
            "error": self._handle_error,
            "flood_wait": self._handle_flood_wait,
        }

        if has_api:
            self._start_worker()
        if not has_api or not get_accounts_list():
            self.sidebar.update_profile(None)
            self.settings_frame.set_initial_setup(not has_api)
            self._navigate("settings")
        else:
            self._navigate("chats")
            self._load_and_show_cache()
            self._restore_view()
        self._update_readiness()
        if is_private():
            self._refresh_privacy()

        self.root.bind("<Control-Shift-P>", lambda e: self._toggle_privacy())
        self.root.bind("<Control-s>", lambda e: self._on_start_scan_hotkey())
        self.root.bind("<Escape>", lambda e: self._on_escape())
        self.root.bind("<F5>", lambda e: self._refresh_cache() if self._active_section == "chats" else None)
        self.root.bind("<Control-f>", self._focus_search)
        for i, action in enumerate((self._show_places, self._show_export, self._show_members, self._show_settings), 1):
            self.root.bind(f"<Control-Key-{i}>", lambda event, fn=action: fn())

        self.root.after(100, self._check_queue)

    # ------------------------------------------------------------------
    # Worker lifecycle
    # ------------------------------------------------------------------

    def _start_worker(self):
        if self._worker_started:
            return
        self._worker_started = True
        self._worker_thread = threading.Thread(target=worker_loop, daemon=True)
        self._worker_thread.start()

    # ------------------------------------------------------------------
    # Cache loading (deduplicated)
    # ------------------------------------------------------------------

    def _load_and_show_cache(self, session: str | None = None):
        """Load cache for session and update places_frame. Returns True if cache existed."""
        if session is None:
            session = get_current_session()
        cached = load_places_from_cache(session)
        if cached:
            self.places = cached
            self.places_frame.set_places(self.places)
            mtime = get_cache_mtime_str(session)
            if mtime:
                self.places_frame.status_label.configure(
                    text=f"Сохранённые результаты  ·  {mtime}"
                )
            return True
        self.places_frame.status_label.configure(
            text="Здесь появятся чаты с вашими сообщениями. Нажмите «Сканировать», чтобы найти их."
        )
        return False

    # ------------------------------------------------------------------
    # Window geometry persistence
    # ------------------------------------------------------------------

    def _geometry_config_path(self):
        return os.path.join(_PROJECT_ROOT, "window_state.json")

    def _geometry_on_screen(self, geo: str) -> bool:
        """True if a saved geometry string keeps the window title bar reachable."""
        m = re.fullmatch(r"(\d+)x(\d+)(?:([+-]\d+)([+-]\d+))?", (geo or "").strip())
        if not m:
            return False
        w, h = int(m.group(1)), int(m.group(2))
        if w < 200 or h < 200:
            return False
        if m.group(3) is None:
            return True
        x, y = int(m.group(3)), int(m.group(4))
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        if x < -w + 100 or x > screen_w - 100:
            return False
        if y < 0 or y > screen_h - 100:
            return False
        return True

    def _load_window_geometry(self):
        value = read_window(self._geometry_config_path()).get("geometry")
        if not isinstance(value, str) or not self._geometry_on_screen(value):
            value = DEFAULT_GEOMETRY
        self.root.geometry(fit_geometry(value, self._limits) or DEFAULT_GEOMETRY)

    def _remember_view(self):
        if not self._view_owner or is_private():
            return
        section = self._before_log if self._log_visible else self._active_section
        current = self.posts_frame.current_place
        self._views[self._view_owner] = {
            "section": section, "chat_id": current.chat_id if current and section == "posts" else None,
            "chats": self.places_frame.view_state(), "posts": self.posts_frame.view_state(),
        }

    def _restore_view(self):
        if not self._view_owner or is_private():
            return
        state = self._views.get(self._view_owner)
        if not isinstance(state, dict):
            return
        try:
            self.places_frame.restore_view(state.get("chats", {}))
            section = state.get("section")
            if section == "posts":
                chat = next((p for p in self.places if p.chat_id == state.get("chat_id")), None)
                if chat is not None:
                    self._open_place(chat)
                    self.posts_frame.restore_view(state.get("posts", {}))
            elif section in ("chats", "members", "export"):
                self._navigate(section)
        except (ValueError, KeyError, TypeError, AttributeError):
            self._views.pop(self._view_owner, None)
            self.places_frame._reset_filters()

    def _save_window_geometry(self):
        try:
            self._remember_view()
            save_window(self._geometry_config_path(), self.root.geometry(), self._views, is_private())
        except (OSError, ValueError, TypeError):
            log.warning("Не удалось сохранить состояние окна")

    @property
    def _operation_running(self):
        return bool(self._gate.active)

    @_operation_running.setter
    def _operation_running(self, value):
        # Совместимость с прежними контроллерами экрана и изолированными тестами.
        self._gate.active = (self._gate.active or "legacy") if value else ""

    def _can_start(self):
        if is_private():
            messagebox.showinfo("Приватность", "Чтобы выполнить действие, сначала отключите приватный режим.")
            return False
        if self._operation_running or self._deleting or self._pending_switch_session:
            messagebox.showinfo("Операция выполняется", "Дождитесь завершения операции или нажмите Esc для остановки.")
            return False
        return not self._closing

    def _begin(self, name):
        return self._can_start() and self._gate.begin(name, scan_paused, scan_stop_requested)

    def _update_readiness(self):
        self.settings_frame.update_readiness(bool(get_current_session()), self._connected, bool(self.places))

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        if is_private():
            self.log_text.insert("end", "Журнал скрыт. Новые записи отключены на время показа экрана.")
        self.log_text.configure(state="disabled")
        while True:
            try:
                log_queue.get_nowait()
            except Empty:
                break

    def _toggle_privacy(self):
        if self._operation_running or self._pending_switch_session:
            messagebox.showinfo("Приватность", "Сначала дождитесь окончания операции или остановите её клавишей Esc.")
            return
        if not is_private():
            self._remember_view()
        set_private(not is_private())
        self._refresh_privacy()
        if not is_private() and self._restore_on_reveal:
            self._restore_on_reveal = False
            self._restore_view()
        self._save_window_geometry()

    def _refresh_privacy(self):
        self._clear_log()
        for frame in (self.sidebar, self.places_frame, self.posts_frame, self.export_frame,
                      self.members_frame, self.settings_frame):
            frame.refresh_privacy()
        for frame in (self.places_frame, self.export_frame, self.members_frame):
            frame.status_label.configure(text="Приватный режим. Персональные данные скрыты." if is_private() else "")

    def _navigate(self, key):
        previous = self._screens[self._active_section]
        if self._active_section != key:
            previous.pack_forget()
        self._active_section = key
        self._log_visible = key == "log"
        self.sidebar.set_active_section("chats" if key == "posts" else key)
        self._screens[key].pack(fill="both", expand=True)

    def _on_settings_saved(self):
        self.export_frame.include_media_var.set(self.settings_frame.export_media_var.get())
        self.export_frame._toggle_media_options()
        self.export_frame._refresh_limit()
        self._start_worker()
        self._update_readiness()
        if not get_accounts_list():
            self.sidebar.update_profile(None)
            self.settings_frame.set_initial_setup(False)
            return
        self._show_places()
        if not self.places:
            self._load_and_show_cache()

    def _show_settings(self):
        if self._active_section != "settings":
            self.settings_frame.set_initial_setup(not (get_api_id() and get_api_hash()))
            self.settings_frame.refresh_from_config()
        self._update_readiness()
        self._navigate("settings")

    def _toggle_log(self):
        if self._log_visible:
            self._navigate(self._before_log)
        else:
            self._before_log = self._active_section
            self._navigate("log")
            if self.log_frame._show_log:
                self.log_frame.toggle()

    def _show_places(self):
        self.places_frame._describe_scope()
        self._navigate("chats")

    def _show_export(self):
        self._navigate("export")

    def _show_members(self):
        self._navigate("members")

    def _focus_search(self, event=None):
        frame = self._screens[self._active_section]
        entry = getattr(frame, "search_entry", None)
        if entry is not None and entry.winfo_ismapped():
            entry.focus_set()
            entry.select_range(0, "end")
            return "break"

    # ------------------------------------------------------------------
    # Account management
    # ------------------------------------------------------------------

    def _on_switch_account(self, session_name):
        if not self._can_start():
            return
        if not self._worker_started:
            if not (get_api_id() and get_api_hash()):
                self._show_settings()
                self.settings_frame._status("Сначала сохраните ключи API для подключения.")
                return
            self._start_worker()
            if not self._worker_started:
                return
        session_name = (session_name or "").strip() or None
        if not session_name and get_accounts_list():
            return
        self._remember_view()
        self._view_owner = None
        self._gate.begin("switch", scan_paused, scan_stop_requested)
        self._pending_switch_session = session_name
        self._clear_previous_account()
        self.places_frame.status_label.configure(text="Переключение аккаунта…")
        request_queue.put(("switch_account", session_name))

    def _on_clear_cache(self):
        if not self._can_start():
            return
        if not messagebox.askyesno("Сбросить кэш", "Убрать сохранённый список чатов текущего аккаунта? "
                                   "Сообщения в Telegram и папки экспорта сохранятся.", default="no"):
            return
        clear_cache(get_current_session())
        self._views.pop(self._view_owner, None)
        self.posts_frame.set_place(None)
        self.places = []
        self.places_frame.set_places(self.places)
        self.places_frame.status_label.configure(text="Кэш сброшен. Нажмите «Сканировать».")

    def _on_logout(self):
        others = [name for name in get_accounts_list() if name != get_current_session()]
        effect = f"Переключиться на «{others[0]}»?" if others else "Закрыть программу?"
        if not messagebox.askyesno("Выйти из аккаунта", f"{effect} Сессия Telegram сохранится на компьютере."):
            return
        if others:
            self._on_switch_account(others[0])
        else:
            self._quit_app()

    def _refresh_cache(self):
        if not self._can_start():
            return
        session = get_current_session()
        if not self._load_and_show_cache(session):
            self.places_frame.status_label.configure(text="Кэш не найден или пуст.")
        else:
            mtime = get_cache_mtime_str(session)
            self.places_frame.status_label.configure(text=f"Загружено из кэша ({mtime}). Чатов: {len(self.places)}.")
            log.debug("refresh_cache: loaded %s places", len(self.places))

    # ------------------------------------------------------------------
    # Scan / Export triggers
    # ------------------------------------------------------------------

    def _on_start_scan(self):
        if self._worker_started and not self._connected:
            messagebox.showwarning("Сканирование", "Дождитесь подключения аккаунта.")
            return False
        if not self._begin("scan"):
            return False
        self.places = []
        self.places_frame.set_places(self.places)

    def _on_load_export_dialogs(self, include_groups, include_channels, include_private):
        if not get_current_session():
            messagebox.showwarning("Экспорт", "Сначала добавьте аккаунт.")
            self.export_frame.set_loading(False)
            return
        if not self._begin("list_export_dialogs"):
            return
        request_queue.put((
            "list_export_dialogs",
            include_groups,
            include_channels,
            include_private,
            scan_paused,
            scan_stop_requested,
        ))

    def _on_export_places(self, output_dir, chat_ids, export_options=None):
        if not chat_ids:
            messagebox.showinfo("Экспорт", "Отметьте один или несколько чатов для экспорта.")
            return
        if not get_current_session():
            messagebox.showwarning("Экспорт", "Сначала добавьте аккаунт.")
            return
        if not self._begin("export_chats"):
            return
        self._pending_count = len(chat_ids)
        parallel_chats = get_export_parallel_chats()
        self.places_frame.set_scanning(True, label="Экспортирую")
        self.export_frame.start_export_progress(len(chat_ids), parallel_chats)
        self.places_frame.status_label.configure(text=f"Экспорт выбранных чатов: {len(chat_ids)}, параллельно: {parallel_chats}...")
        self.export_frame.status_label.configure(text=f"Экспорт выбранных чатов: {len(chat_ids)}, параллельно: {parallel_chats}...")
        request_queue.put(("export_chats", output_dir, chat_ids, export_options or {}))

    # ------------------------------------------------------------------
    # Участники: удаление из чатов и добавление в чаты
    # ------------------------------------------------------------------

    def _member_op_ready(self, name) -> bool:
        """Проверить аккаунт и подготовить события перед операцией с участником."""
        if not get_current_session():
            messagebox.showwarning("Участники", "Сначала добавьте аккаунт.")
            self.members_frame.set_busy(False)
            return False
        return self._begin(name)

    def _on_resolve_user(self, query):
        if not get_current_session():
            messagebox.showwarning("Участники", "Сначала добавьте аккаунт.")
            self.members_frame.set_user_error("Нет активного аккаунта.")
            return
        if self._begin("resolve_user"):
            request_queue.put(("resolve_user", query))

    def _on_find_user_chats(self, user_id, deep, include_groups, include_channels):
        if not self._member_op_ready("find_user_chats"):
            return
        request_queue.put((
            "find_user_chats", user_id, deep, include_groups, include_channels,
            scan_paused, scan_stop_requested,
        ))

    def _on_load_member_chats(self, include_groups, include_channels):
        if not self._member_op_ready("list_member_chats"):
            return
        request_queue.put((
            "list_member_chats", include_groups, include_channels,
            scan_paused, scan_stop_requested,
        ))

    def _on_remove_user_from_chats(self, user_id, chat_pairs, ban):
        if not self._member_op_ready("remove_user_from_chats"):
            return
        self._member_error = False
        self._pending_count = len(chat_pairs)
        request_queue.put(("remove_user_from_chats", user_id, chat_pairs, ban))

    def _on_add_user_to_chats(self, user_id, chat_pairs):
        if not self._member_op_ready("add_user_to_chats"):
            return
        self._member_error = False
        self._pending_count = len(chat_pairs)
        request_queue.put(("add_user_to_chats", user_id, chat_pairs))

    def _on_unban_user_in_chats(self, user_id, chat_pairs):
        if not self._member_op_ready("unban_user_in_chats"):
            return
        self._member_error = False
        self._pending_count = len(chat_pairs)
        request_queue.put(("unban_user_in_chats", user_id, chat_pairs))

    def _on_find_chat_admins(self, chat_pairs, target_user_id):
        if not self._member_op_ready("find_chat_admins"):
            return
        request_queue.put((
            "find_chat_admins", chat_pairs, target_user_id, scan_paused, scan_stop_requested,
        ))

    def _open_place(self, place: Place):
        self.posts_frame.set_place(place)
        self._navigate("posts")

    # ------------------------------------------------------------------
    # Log
    # ------------------------------------------------------------------

    def _append_log(self, text):
        if is_private():
            return
        try:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", str(text).strip() + "\n")
            line_count = int(self.log_text.index("end-1c").split(".")[0])
            if line_count > _MAX_LOG_LINES:
                self.log_text.delete("1.0", f"{line_count - _MAX_LOG_LINES}.0")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Queue dispatch
    # ------------------------------------------------------------------

    def _check_queue(self):
        if self._closing:
            return
        try:
            try:
                while True:
                    self._append_log(log_queue.get_nowait())
            except Empty:
                pass
            processed = 0
            while processed < _MAX_MSGS_PER_CYCLE:
                msg = response_queue.get_nowait()
                processed += 1
                if self._closing:
                    break
                try:
                    if isinstance(msg, tuple):
                        key = msg[0]
                    else:
                        key = type(msg).__name__
                    handler = self._msg_handlers.get(key)
                    if handler:
                        handler(msg)
                    else:
                        log.warning("Unknown message: %s", key)
                except Exception as e:
                    log.exception("check_queue handler: %s", e)
        except Empty:
            pass
        if not self._closing:
            self.root.after(100, self._check_queue)

    # ------------------------------------------------------------------
    # Message handlers
    # ------------------------------------------------------------------

    def _handle_log_message(self, msg):
        if isinstance(msg, LogMsg):
            self._append_log(msg.text)
        else:
            self._append_log(msg[1] if len(msg) > 1 else "")

    def _handle_me(self, msg):
        if isinstance(msg, MeMsg):
            me, session = msg.me_dict, msg.session
        else:
            me = msg[1]
            session = msg[2] if len(msg) > 2 else None
        log.debug("Got me")
        if self._pending_switch_session or (session and session != get_current_session()):
            return
        self.me = me
        if session and self.me:
            first = (self.me.get("first_name") or "").strip()
            last = (self.me.get("last_name") or "").strip()
            display_name = f"{first} {last}".strip() or self.me.get("username") or "Без имени"
            save_account_profile(session, {
                "display_name": display_name,
                "username": self.me.get("username"),
                "avatar_path": self.me.get("avatar_path"),
            })
        self.sidebar.update_profile(self.me, session)
        self._update_readiness()

    def _handle_switch_account_done(self, msg):
        session = msg.session if isinstance(msg, SwitchAccountDoneMsg) else msg[1]
        log.debug("Got switch_account_done: %s", session)
        if not self._gate.finish("switch"):
            return
        self._pending_switch_session = None
        active = get_current_session()
        if active != session:
            self._clear_previous_account()
            self._view_owner = active
            self.sidebar.set_account(active)
            self.places_frame.status_label.configure(text="Смена профиля не подтверждена. Проверьте активный аккаунт.")
            return
        self._view_owner = session
        self.places_frame.set_scanning(False)
        self.export_frame.set_loading(False)
        self._clear_previous_account()
        self._update_readiness()
        if not session:
            self._show_settings()
            return
        if not self._load_and_show_cache(session):
            self.places_frame.status_label.configure(
                text="Аккаунт: %s. Нажмите «Сканировать» или «Обновить из кэша»." % (get_current_session() or "—")
            )
        self.sidebar.set_account(session)
        self._restore_view()

    def _clear_previous_account(self):
        self._connected = False
        self.log_frame.reset()
        self._clear_log()
        self.me = None
        self.places = []
        self.sidebar.update_profile(None)
        self.places_frame.set_places([])
        self.places_frame.sort_var.set("По названию")
        self.places_frame._reset_filters()
        self.posts_frame.set_place(None)
        self.export_frame.set_dialogs([])
        self.members_frame.reset()
        if self._active_section == "posts":
            self._show_places()
        if self._log_visible:
            self._before_log = "chats"
        self.places_frame.status_label.configure(text="Добавьте аккаунт, чтобы найти свои сообщения.")

    def _handle_scan_progress(self, msg):
        log.debug("Got scan_progress")
        if isinstance(msg, ScanProgressMsg):
            n, title, count = msg.n, msg.title, msg.count
        else:
            n, title = msg[1], msg[2]
            count = msg[3] if len(msg) > 3 else None
        short = (title[:30] + "…") if len(title) > 30 else title
        if count is not None:
            if count == 0:
                status = f"Проверено диалогов: {n}. Текущий: {short} (0 сообщений)"
            else:
                status = f"Проверено диалогов: {n}. Текущий: {short} ({messages(count)})"
        else:
            status = f"Проверено диалогов: {n}. Текущий: {short}"
        self.places_frame.status_label.configure(text=status)

    def _handle_scan_place(self, msg):
        log.debug("Got scan_place")
        place = msg.place if isinstance(msg, ScanPlaceMsg) else msg[1]
        self.places.append(place)
        self.places_frame.append_place(place)
        self.places_frame.status_label.configure(text=f"Найдено чатов: {len(self.places)}…")

    def _handle_scan_done(self, msg):
        log.debug("Got scan_done")
        if isinstance(msg, ScanDoneMsg):
            places = msg.places
            stopped = msg.stopped
            session = msg.session
        else:
            places = msg[1]
            stopped = msg[2] if len(msg) > 2 else False
            session = msg[3] if len(msg) > 3 else get_current_session()
        mtime = get_cache_mtime_str(session)
        if not self._gate.finish("scan"):
            return
        if self._pending_switch_session or session != get_current_session():
            self.places_frame.set_scanning(False)
            self.places_frame.status_label.configure(text="Операция остановлена. Переключаю аккаунт...")
            return
        self.places = places
        self.log_frame.add(Outcome("Сканирование", len(self.places), "Чатов", stopped=stopped,
                                   note=f"Найдено сообщений: {sum(len(p.messages) for p in self.places)}"))
        self._update_readiness()
        if not stopped:
            save_places_to_cache(self.places, session)
            mtime = get_cache_mtime_str(session)
        self.places_frame.set_places(self.places)
        self.places_frame.set_scanning(False)
        if stopped:
            self.places_frame.status_label.configure(
                text=f"Скан остановлен. Найдено чатов: {len(self.places)}. Кэш не обновлялся."
            )
        elif len(self.places) == 0:
            self.places_frame.status_label.configure(
                text="В пределах скана ваших сообщений не найдено. Кэш обновлён (%s)." % (mtime or "")
            )
        else:
            self.places_frame.status_label.configure(
                text=f"Скан завершён  ·  {mtime or 'Результаты загружены'}  ·  Число справа показывает, сколько ваших сообщений найдено."
            )

    def _begin_deletion(self):
        if not self._view_owner or self._view_owner != get_current_session():
            messagebox.showwarning("Удаление", "Проверьте активный аккаунт и заново загрузите список.")
            return False
        if not self._begin("delete"):
            return False
        self._show_deletion("Начинаю удаление…")
        return True

    def _show_deletion(self, text):
        if not self._deleting:
            if self._gate.active not in ("", "legacy", "delete"):
                return
            self._gate.active = "delete"
            self._deleting = True
            self.places_frame.set_scanning(True, label="Удаляю")
            self._stop_deletion.configure(state="normal")
            self._deletion_bar.pack(before=self._content, fill="x")
        if scan_stop_requested.is_set():
            text = "Останавливаю удаление…"
        text = personal(text, "Удаление сообщений")
        self._deletion_status.configure(text=text)
        self.places_frame.status_label.configure(text=text)

    def _finish_deletion(self):
        if not self._gate.finish("delete"):
            return False
        self._deleting = False
        self._deletion_bar.pack_forget()
        self.places_frame.set_scanning(False)
        return True

    def _handle_delete_op_status(self, msg):
        self._show_deletion(msg.text if isinstance(msg, DeleteOpStatusMsg) else msg[1])

    def _handle_delete_batch_progress(self, msg):
        if isinstance(msg, DeleteBatchProgressMsg):
            i, total = msg.current, msg.total
        else:
            i, total = msg[1], msg[2]
        self._show_deletion(f"Удаление в чатах: {i} из {total}…")

    def _handle_delete_done(self, msg):
        if isinstance(msg, DeleteDoneMsg):
            cid, ids, stopped = msg.chat_id, msg.deleted_ids, msg.stopped
        else:
            cid, ids, stopped = msg[1], msg[2], bool(msg[3]) if len(msg) > 3 else False
        self._apply_deletion("Удаление по списку", msg, stopped, {cid: ids})

    def _handle_delete_all_except_done(self, msg):
        if isinstance(msg, DeleteAllExceptDoneMsg):
            removed, stopped = msg.deleted_map, msg.stopped
        else:
            removed, stopped = msg[1], bool(msg[2]) if len(msg) > 2 else False
        self._apply_deletion("Удаление в остальных чатах", msg, stopped, removed)

    def _handle_delete_all_no_scan_done(self, msg):
        if isinstance(msg, DeleteAllNoScanDoneMsg):
            count, stopped = msg.count, msg.stopped
        else:
            count, stopped = msg[2], bool(msg[3]) if len(msg) > 3 else False
        self._apply_deletion("Удаление без скана", msg, stopped, {}, legacy_count=count)

    def _handle_delete_batch_done(self, msg):
        if isinstance(msg, DeleteBatchDoneMsg):
            count, chats, stopped = msg.total_deleted, msg.chat_ids, msg.stopped
        else:
            count, chats, stopped = msg[1], msg[2], bool(msg[3]) if len(msg) > 3 else False
        self._apply_deletion("Удаление в выбранных чатах", msg, stopped, {}, len(chats), count)

    def _apply_deletion(self, action, msg, stopped, legacy_map, selected=0, legacy_count=0):
        if not self._finish_deletion():
            return
        report = getattr(msg, "report", None) or {}
        removed = {cid: set(ids) for cid, ids in report.get("deleted_map", legacy_map).items() if ids}
        done = sum(len(ids) for ids in removed.values())
        # Старые сообщения воркера без списка ID не дают оснований очищать весь чат.
        unknown = report.get("unverified", 0) if report else legacy_count
        touched = len(set(report.get("attempted_chat_ids", removed)))
        notes = []
        if selected:
            notes.append(f"Начато чатов: {touched} из {selected}. Не начато: {max(0, selected-touched)}.")
        if report.get("errors"):
            notes.append(f"Сбоев при чтении или проверке: {report['errors']}.")
        if stopped or unknown or report.get("failed") or report.get("errors"):
            notes.append("Неподтверждённые сообщения оставлены в списке. Обновите результаты сканированием.")
        result = Outcome(action, done, "Удалено", skipped=report.get("skipped", 0),
                         failed=report.get("failed", 0), unverified=unknown, stopped=stopped,
                         errors=report.get("errors", 0), note=" ".join(notes))
        self.log_frame.add(result)
        if removed:
            self.places = remove_confirmed(self.places, removed)
            current = self.posts_frame.current_place
            if current and current.chat_id in removed:
                self.posts_frame.remove_deleted_ids(removed[current.chat_id])
            self.places_frame.set_places(self.places)
            session = get_current_session()
            if session:
                cached = load_places_from_cache(session)
                if cached:
                    save_places_to_cache(remove_confirmed(cached, removed), session)
        self.places_frame.status_label.configure(text=f"{result.status}  ·  {result.summary()}")
        messagebox.showinfo(result.status, result.summary() + ("\n" + result.note if result.note else ""))

    def _handle_export_progress(self, msg):
        if isinstance(msg, ExportProgressMsg):
            kind, payload = msg.kind, msg.payload
        else:
            kind = msg[1]
            payload = msg[2] if len(msg) > 2 else {}
        current_title = payload.get("title")
        if kind in ("overall_start", "overall_progress", "chat_start", "chat_progress", "chat_done"):
            if kind == "overall_start":
                self.export_frame.start_export_progress(payload.get("total_chats", 0), payload.get("parallel_chats"))
            self.export_frame.update_export_progress(payload, current_title=current_title)
        if kind == "overall_start":
            self.places_frame.status_label.configure(
                text="Экспорт: чаты 0/%s, параллельно: %s..." % (
                    payload.get("total_chats", 0),
                    payload.get("parallel_chats", get_export_parallel_chats()),
                )
            )
            self.export_frame.status_label.configure(text="Считаю объём истории перед экспортом...")
        elif kind == "overall_progress":
            if payload.get("total_messages") is not None:
                status = "Экспорт: чаты %s/%s, сообщения %s/%s" % (
                    payload.get("done_chats", 0),
                    payload.get("total_chats", 0),
                    payload.get("done_messages", 0),
                    payload.get("total_messages", 0),
                )
            else:
                status = "Экспорт: чаты %s/%s, сообщения %s" % (
                    payload.get("done_chats", 0),
                    payload.get("total_chats", 0),
                    payload.get("done_messages", 0),
                )
            self.places_frame.status_label.configure(text=status)
            self.export_frame.status_label.configure(text=status)
        elif kind == "chat_start":
            self.places_frame.status_label.configure(text="Экспорт: %s..." % payload.get("title", payload.get("chat_id", "")))
            self.export_frame.status_label.configure(text="Экспорт: %s..." % payload.get("title", payload.get("chat_id", "")))
        elif kind == "chat_progress":
            chat_total = payload.get("chat_total_messages")
            messages = payload.get("messages", 0)
            msg_part = f"{messages}/{chat_total}" if chat_total is not None else str(messages)
            status = "Экспорт: %s, сообщений: %s, медиа: %s" % (
                payload.get("title", ""),
                msg_part,
                payload.get("media", 0),
            )
            self.places_frame.status_label.configure(text=status)
            self.export_frame.status_label.configure(text=status)
        elif kind == "chat_done":
            status = "Готов чат: %s, сообщений: %s" % (payload.get("title", ""), payload.get("messages", 0))
            self.places_frame.status_label.configure(text=status)
            self.export_frame.status_label.configure(text=status)

    def _handle_export_done(self, msg):
        if isinstance(msg, ExportDoneMsg):
            root, manifest, stopped = msg.root, msg.manifest, msg.stopped
        else:
            root, manifest = msg[1], msg[2]
            stopped = msg[3] if len(msg) > 3 else False
        if not self._gate.finish("export_chats"):
            return
        self.places_frame.set_scanning(False)
        self.export_frame.finish_export_progress(stopped)
        total_messages = manifest.get("total_messages", 0)
        total_media = manifest.get("total_media", 0)
        errors = sum(1 for item in manifest.get("chats", []) if item.get("status") in ("error", "flood_retry", "flood_wait"))
        title = "Экспорт остановлен" if stopped else "Экспорт с ошибками" if errors else "Экспорт готов"
        chats = manifest.get("chats", [])
        completed = sum(1 for c in chats if c.get("status") in ("ok", "done"))
        self.log_frame.add(Outcome("Экспорт", completed, "Чатов", failed=errors,
                                   skipped=max(0, self._pending_count - completed - errors), stopped=stopped,
                                   note=f"Сообщений: {total_messages}. Вложений: {total_media}."))
        root = personal(root, "Путь скрыт")
        status = f"{title}  ·  {messages(total_messages)}  ·  {root}"
        self.places_frame.status_label.configure(text=status)
        self.export_frame.status_label.configure(text=status)
        messagebox.showinfo(
            title,
            "Папка: %s\nСообщений: %s\nМедиа: %s" % (root, total_messages, total_media),
        )

    def _handle_export_dialogs_progress(self, msg):
        if isinstance(msg, ExportDialogsProgressMsg):
            n, title = msg.n, msg.title
        else:
            n, title = msg[1], msg[2]
        short = (title[:40] + "…") if len(title) > 40 else title
        self.export_frame.status_label.configure(text=f"Загружено диалогов: {n}. Текущий: {short}")

    def _handle_export_dialogs_batch(self, msg):
        batch = msg.batch if isinstance(msg, ExportDialogsBatchMsg) else msg[1]
        self.export_frame.append_dialogs(batch)

    def _handle_export_dialogs_done(self, msg):
        if isinstance(msg, ExportDialogsDoneMsg):
            dialogs, stopped = msg.dialogs, msg.stopped
        else:
            dialogs = msg[1]
            stopped = msg[2] if len(msg) > 2 else False
        if not self._gate.finish("list_export_dialogs"):
            return
        self.log_frame.add(Outcome("Загрузка диалогов", len(dialogs), "Чатов", stopped=stopped))
        self.export_frame.set_loading(False)
        self.export_frame.set_dialogs(dialogs)
        self.export_frame.status_label.configure(
            text=("Список остановлен." if stopped else "Список загружен.") + f" Диалогов: {len(dialogs)}."
        )

    def _handle_user_resolved(self, msg):
        log.debug("Got user_resolved: %s", msg.user.user_id)
        if self._gate.finish("resolve_user"):
            self.members_frame.set_user(msg.user)

    def _handle_member_chats_progress(self, msg):
        self.members_frame.update_search_progress(msg.n, msg.total, msg.title)

    def _handle_member_chat_found(self, msg):
        self.members_frame.add_found_chat(msg.chat)

    def _handle_member_chats_done(self, msg):
        log.debug("Got member_chats_done: %s", len(msg.chats))
        if not self._gate.finish("find_user_chats"):
            return
        self.log_frame.add(Outcome("Поиск участника", len(msg.chats), "Чатов", stopped=msg.stopped))
        self.members_frame.finish_find_chats(msg.chats, msg.stopped)

    def _handle_member_dialogs_progress(self, msg):
        self.members_frame.update_dialogs_progress(msg.n, msg.title)

    def _handle_member_dialogs_batch(self, msg):
        self.members_frame.append_dialogs(msg.batch)

    def _handle_member_dialogs_done(self, msg):
        log.debug("Got member_dialogs_done: %s", len(msg.dialogs))
        if not self._gate.finish("list_member_chats"):
            return
        self.log_frame.add(Outcome("Чаты для приглашения", len(msg.dialogs), "Чатов", stopped=msg.stopped))
        self.members_frame.finish_load_chats(msg.dialogs, msg.stopped)

    def _handle_member_action_progress(self, msg):
        self.members_frame.update_action_progress(msg.action, msg.current, msg.total, msg.result)

    def _handle_member_action_done(self, msg):
        log.debug("Got member_action_done: %s, %s чатов", msg.action, len(msg.results))
        if self._member_error and not msg.results:
            self._member_error = False
            return
        request, title = {
            "remove": ("remove_user_from_chats", "Удаление участника"),
            "add": ("add_user_to_chats", "Приглашение участника"),
            "unban": ("unban_user_in_chats", "Снятие бана"),
        }[msg.action]
        if not self._gate.finish(request):
            return
        done = sum(1 for r in msg.results if r.ok)
        pending = sum(1 for r in msg.results if getattr(r, "unban_pending", False))
        note = f"Остались блокировки: {pending}. Участники → Снять бан → Показать баны." if pending else ""
        self.log_frame.add(Outcome(title, done, "Успешно", skipped=max(0, self._pending_count-len(msg.results)),
                                   failed=len(msg.results)-done, stopped=msg.stopped, note=note))
        self.members_frame.finish_action(msg.action, msg.results, msg.stopped)

    def _handle_admins_progress(self, msg):
        self.members_frame.update_admins_progress(msg.n, msg.total, msg.title)

    def _handle_admin_found(self, msg):
        log.debug("Got admin_found: %s", msg.admin.user_id)

    def _handle_admins_done(self, msg):
        log.debug("Got admins_done: %s человек", len(msg.admins))
        if not self._gate.finish("find_chat_admins"):
            return
        self.log_frame.add(Outcome("Поиск администраторов", len(msg.admins), "Найдено", stopped=msg.stopped))
        self.members_frame.finish_admins(msg.admins, msg.stopped)

    def _handle_error(self, msg):
        if isinstance(msg, ErrorMsg):
            op, err = msg.operation, msg.error
        else:
            op = msg[1] if len(msg) > 1 else ""
            err = msg[2] if len(msg) > 2 else (msg[1] if len(msg) > 1 else "Неизвестная ошибка")
        log.debug("Got error in %s: %s", op, err)
        err = personal(err, "Сведения об ошибке скрыты")
        if op in ("delete_here", "delete_all_no_scan", "delete_all_except", "delete_in_places"):
            if not self._finish_deletion():
                return
        elif not self._gate.finish("switch" if op == "switch_account" else op):
            return
        if op in ("remove_user_from_chats", "add_user_to_chats", "unban_user_in_chats"):
            self._member_error = True
        if op == "switch_account":
            self._pending_switch_session = None
            self._view_owner = get_current_session()
            self._clear_previous_account()
            self.sidebar.set_account(self._view_owner)
            if self._view_owner:
                self._load_and_show_cache(self._view_owner)
                self._restore_view()
            self._update_readiness()
        self.log_frame.add(Outcome("Ошибка операции", 0, "Подтверждено", failed=1,
                                   note="Выполнение прервано. Проверьте состояние перед повтором."))
        if op == "scan":
            self.places_frame.set_scanning(False)
            self.places_frame.status_label.configure(text="Ошибка сканирования")
        if op == "export_chats":
            self.places_frame.set_scanning(False)
            self.export_frame.finish_export_progress(stopped=True)
            self.places_frame.status_label.configure(text="Ошибка экспорта")
            self.export_frame.status_label.configure(text="Ошибка экспорта")
        if op == "list_export_dialogs":
            self.export_frame.set_loading(False)
            self.export_frame.status_label.configure(text="Ошибка загрузки списка")
        if op == "resolve_user":
            # Причина уже видна в карточке пользователя — отдельное окно не нужно.
            self.members_frame.set_user_error(err)
            return
        if op in ("find_user_chats", "list_member_chats", "remove_user_from_chats",
                  "add_user_to_chats", "find_chat_admins", "unban_user_in_chats"):
            self.members_frame.set_busy(False)
            self.members_frame.status_label.configure(text="Ошибка: %s" % err)
        messagebox.showerror("Ошибка", err)

    def _handle_connection_status(self, msg):
        connected = msg.connected if isinstance(msg, ConnectionStatusMsg) else bool(msg[1])
        self._connected = bool(connected)
        self.sidebar.set_connection_status(connected)
        self._update_readiness()

    def _handle_flood_wait(self, msg):
        if isinstance(msg, FloodWaitMsg):
            seconds, operation = msg.seconds, msg.operation
        else:
            seconds = msg[1] if len(msg) > 1 else 0
            operation = msg[2] if len(msg) > 2 else ""
        self.places_frame.status_label.configure(
            text=f"Telegram просит подождать: {seconds} сек... ({operation})"
        )
        self.export_frame.status_label.configure(
            text=f"Telegram просит подождать: {seconds} сек..."
        )
        self.members_frame.status_label.configure(
            text=f"Telegram просит подождать: {seconds} сек..."
        )

    # ------------------------------------------------------------------
    # Hotkeys
    # ------------------------------------------------------------------

    def _on_start_scan_hotkey(self):
        if self._active_section == "chats" and not self._operation_running:
            self.places_frame._start_scan()

    def _on_escape(self):
        if self._operation_running or self._deleting:
            self._gate.cancel(scan_paused, scan_stop_requested)
            if self._deleting:
                self._stop_deletion.configure(state="disabled")
                self._deletion_status.configure(text="Останавливаю удаление…")
            return
        if self._active_section == "posts":
            if self.posts_frame._expanded:
                self.posts_frame._toggle_panel()
            else:
                self._show_places()
        elif self._log_visible:
            self._toggle_log()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _set_window_icon(self):
        """Set the taskbar / title-bar icon (best-effort, cross-platform)."""
        ico = resource_path("assets", "icon.ico")
        png = resource_path("assets", "icon.png")
        try:
            if os.path.isfile(ico):
                self.root.iconbitmap(ico)
                return
        except Exception:
            pass
        try:
            if os.path.isfile(png):
                import tkinter as tk
                self._icon_image = tk.PhotoImage(file=png)
                self.root.iconphoto(True, self._icon_image)
        except Exception:
            pass

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)
        if self._tray.available:
            self._tray.start()
        self.root.mainloop()

    def _on_window_close(self):
        """X button: hide to the system tray and keep running in the background."""
        if self._closing:
            return
        if self._tray.available:
            self._save_window_geometry()
            self.root.withdraw()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self._tray.notify(
                    "Приложение свёрнуто в трей и продолжает работать в фоне. "
                    "«Открыть» — вернуть окно, «Выход» — закрыть полностью.",
                    "TG Chat Manager",
                )
            log.debug("window minimized to tray")
            return
        # No tray available — fall back to a full quit.
        self._quit_app()

    def _show_window(self):
        """Restore the window from the tray."""
        if self._closing:
            return
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception as e:
            log.debug("show_window failed: %s", e)

    def _quit_app(self):
        if self._closing:
            return
        self._closing = True
        log.removeHandler(self._log_handler)
        scan_stop_requested.set()
        scan_paused.clear()
        try:
            self._save_window_geometry()
        except Exception:
            pass
        request_queue.put(("quit",))
        try:
            self.root.deiconify()
        except Exception:
            pass
        self.root.title("TG Chat Manager — закрываюсь…")
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=5.0)
            if self._worker_thread.is_alive():
                log.warning("Worker thread did not stop in time")
        self._tray.stop()
        self.root.destroy()


def run_gui():
    set_private(read_window(os.path.join(_PROJECT_ROOT, "window_state.json")).get("privacy") is True)
    try:
        log.setLevel(logging.DEBUG)
        log_path = setup_file_logging(_PROJECT_ROOT)
        log.debug("file logging enabled: %s", log_path)
    except Exception:
        pass
    a = App()
    a.run()
