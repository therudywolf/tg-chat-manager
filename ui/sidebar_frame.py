# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Навигация, выбор профиля и управление локальным списком аккаунтов."""
import os
import time
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps

from core import (
    add_account, get_account_profile, get_accounts_list, get_api_hash, get_api_id, get_current_session,
    get_project_root, remove_account, set_current_session,
)
from ui import __version__
from ui.art import icon, signature
from ui.login_dialog import LoginDialog
from ui.privacy import is_private
from ui.theme import (
    ACCENT, ACCENT_HOVER, BTN_NAV_HOVER, NAV_INK, NAV_MUTED, SIDEBAR_BG, SIDEBAR_BORDER,
    SIDEBAR_WIDTH, font,
)
from ui.tooltip import bind_tooltip

_PROJECT_ROOT = get_project_root()
ACCOUNT_STEP = 46


def _get_cached_avatar(session_name):
    path = get_account_profile(session_name).get("avatar_path")
    if not path:
        return None
    path = os.path.realpath(os.path.join(_PROJECT_ROOT, path))
    try:
        base = os.path.realpath(_PROJECT_ROOT)
        if os.path.commonpath((base, path)) == base and time.time() - os.path.getmtime(path) <= 86400:
            return path
    except (OSError, ValueError):
        pass
    return None


def _avatar_image(path, size):
    with Image.open(path) as source:
        image = ImageOps.fit(source.convert("RGBA"), (size * 3, size * 3), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).ellipse((0, 0, image.width-1, image.height-1), fill=255)
    image.putalpha(mask)
    return ctk.CTkImage(light_image=image, size=(size, size))


def _short(text, face, width):
    line = " ".join(text.split())
    if len(line) <= 40 and face.measure(line) <= width:
        return line
    prefix = line[:40]
    while prefix and face.measure(prefix + "…") > width:
        prefix = prefix[:-1]
    return prefix + "…"


class SidebarFrame(ctk.CTkFrame):
    can_start = staticmethod(lambda: True)
    on_toggle_privacy = None

    def __init__(self, parent, on_quit=None, on_switch_account=None, on_show_chats=None, on_show_export=None,
                 on_show_members=None, on_show_settings=None, on_show_log=None, on_clear_cache=None,
                 on_logout=None, **kw):
        kw.pop("width", None)
        super().__init__(parent, width=SIDEBAR_WIDTH, fg_color=SIDEBAR_BG, corner_radius=0, **kw)
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.on_switch_account = on_switch_account
        self.on_show_settings = on_show_settings
        self._nav_buttons = {}
        self._compact = False
        self._tight = False
        self._short_layout = False
        self._menu_open = False
        self._profile_data = None
        self._connected = False

        brand = self._brand = ctk.CTkFrame(self, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))
        ctk.CTkLabel(brand, image=signature(), text="").pack(side="left", padx=(0, 9))
        product = ctk.CTkFrame(brand, fg_color="transparent")
        product.pack(side="left")
        ctk.CTkLabel(product, text="TG Chat Manager", font=font(17, "bold"), anchor="w",
                     height=23, text_color="#FFFDF7").pack(fill="x")
        ctk.CTkLabel(product, text=__version__, anchor="w", font=font(11), text_color=NAV_MUTED,
                     height=17).pack(fill="x")

        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew", padx=8)
        for key, title, action in (
            ("chats", "Чаты", on_show_chats), ("export", "Экспорт", on_show_export),
            ("members", "Участники", on_show_members), ("settings", "Настройки", on_show_settings),
            ("log", "Результаты и журнал", on_show_log),
        ):
            if action is None and key != "chats":
                continue
            btn = self._rail_button(nav, key, title, action, height=40)
            btn.pack(fill="x", pady=2)
            self._nav_buttons[key] = btn
        self.btn_chats = self._nav_buttons["chats"]
        self.set_active_section("chats")
        self.privacy_btn = self._rail_button(nav, "shield", "Приватность", self._toggle_privacy, height=36)
        self.privacy_btn.pack(fill="x", pady=(6, 0))

        self._divider = ctk.CTkFrame(self, height=1, fg_color=SIDEBAR_BORDER)
        self._divider.grid(row=2, column=0, sticky="ew", padx=20, pady=10)
        heading = ctk.CTkFrame(self, fg_color="transparent")
        heading.grid(row=3, column=0, sticky="ew", padx=(21, 14), pady=(0, 6))
        ctk.CTkLabel(heading, text="АККАУНТЫ", font=font(11, "bold"), text_color=NAV_MUTED).pack(side="left")
        self.add_btn = ctk.CTkButton(heading, text="Добавить", image=icon("plus", 15, "white"),
                                    width=94, height=29, fg_color=BTN_NAV_HOVER, hover_color=ACCENT,
                                    text_color="#FFFFFF", font=font(12), command=self._add_account)
        self.add_btn.pack(side="right")
        self.accounts_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0, height=68,
                                                     scrollbar_button_color="#34517A")
        self.accounts_scroll._scrollbar.configure(height=0)
        self.grid_rowconfigure(4, weight=1)
        self.accounts_scroll.grid(row=4, column=0, sticky="nsew", padx=(12, 4))
        self.bottom = ctk.CTkFrame(self, fg_color="transparent")
        self.bottom.grid(row=5, column=0, sticky="ew", padx=12, pady=(8, 12))

        self.profile = ctk.CTkFrame(self.bottom, fg_color=("#0C2A55", "#12233E"), corner_radius=11)
        self.profile.pack(fill="x", pady=(0, 8))
        self.profile.columnconfigure(1, weight=1)
        self.avatar_frame = ctk.CTkFrame(self.profile, width=40, height=40, corner_radius=20, fg_color="transparent")
        self.avatar_frame.grid(row=0, column=0, rowspan=3, padx=(10, 0), pady=8)
        self.avatar_frame.grid_propagate(False)
        self.name_label = ctk.CTkLabel(self.profile, text="Нет аккаунта", text_color="white",
                                       anchor="w", height=20, font=font(13, "bold"))
        self.name_label.grid(row=0, column=1, sticky="ew", padx=10, pady=(9, 0))
        self.username_label = ctk.CTkLabel(self.profile, text="", anchor="w", font=font(12),
                                           height=17, text_color=NAV_INK)
        self.username_label.grid(row=1, column=1, sticky="ew", padx=10)
        self.phone_label = ctk.CTkLabel(self.profile, text="", anchor="w", font=font(11),
                                        height=17, text_color=NAV_MUTED)
        self.phone_label.grid(row=2, column=1, sticky="ew", padx=10)
        self.status_text = ctk.CTkLabel(self.profile, text="", anchor="w", font=font(12), height=19)
        self.status_text.grid(row=3, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 9))

        self.options = ctk.CTkFrame(self.bottom, fg_color="transparent")
        for glyph, label, action in (
            ("refresh", "Сбросить кэш", on_clear_cache), ("logout", "Выйти из аккаунта", on_logout),
        ):
            if action:
                self._rail_button(self.options, glyph, label, lambda fn=action: self._run_action(fn),
                                  height=31).pack(fill="x", pady=1)
        self._rail_button(self.options, "minus", "Убрать из списка", self._remove_current_account,
                          height=31).pack(fill="x", pady=1)
        self.manage_btn = self._rail_button(self.bottom, "more", "Аккаунт и кэш", self._toggle_options, height=34)
        self.manage_btn.pack(fill="x")
        if on_quit:
            self._rail_button(self.bottom, "power", "Выход", on_quit, height=34).pack(fill="x")
        self.refresh_privacy()
        self.bind("<Configure>", self._on_resize, add="+")

    def _toggle_privacy(self):
        if self.on_toggle_privacy:
            self.on_toggle_privacy()

    def refresh_privacy(self):
        private = is_private()
        self.privacy_btn.configure(
            text="Приватность включена" if private else "Приватность выкл.",
            fg_color=ACCENT if private else BTN_NAV_HOVER,
            hover_color=ACCENT_HOVER if private else ACCENT,
            text_color="white",
        )
        self._refresh_accounts_list()
        self._render_profile()
        for child in self.winfo_toplevel().winfo_children():
            if isinstance(child, LoginDialog):
                child.refresh_privacy()

    def _allowed(self):
        if is_private():
            messagebox.showinfo("Приватность", "Чтобы управлять аккаунтами и кэшем, выключите «Приватность».",
                                parent=self.winfo_toplevel())
            return False
        if not self.can_start():
            messagebox.showinfo("Аккаунты", "Сначала завершите текущую операцию.", parent=self.winfo_toplevel())
            return False
        return True

    def _run_action(self, action):
        if self._allowed():
            action()

    @staticmethod
    def _rail_button(parent, glyph, label, action, height):
        return ctk.CTkButton(
            parent, text=label, command=action, image=icon(glyph, 18, "nav"), anchor="w",
            border_spacing=10 if height == 40 else 6, height=height, font=font(14 if height == 40 else 13),
            fg_color=SIDEBAR_BG, hover_color=BTN_NAV_HOVER, text_color=NAV_INK,
        )

    def _toggle_options(self):
        self._menu_open = not self._menu_open
        if self._menu_open:
            self.profile.pack_forget()
            self.options.pack(before=self.manage_btn, fill="x", pady=(0, 4))
        else:
            self.options.pack_forget()
            self.profile.pack(before=self.manage_btn, fill="x", pady=(0, 8))
        self.manage_btn.configure(fg_color=BTN_NAV_HOVER if self._menu_open else SIDEBAR_BG)
        self._on_resize()

    def _on_resize(self, event=None):
        # На низком экране сначала освобождаем место под действия аккаунта и «Выход».
        short = self.winfo_height() < self._apply_widget_scaling(540)
        if self._short_layout != short:
            self._short_layout = short
            for decoration in (self._brand, self._divider):
                if short:
                    decoration.grid_remove()
                else:
                    decoration.grid()
        tight = self.winfo_height() < self._apply_widget_scaling(620)
        if self._tight != tight:
            self._tight = tight
            for button in self._nav_buttons.values():
                button.configure(height=30 if tight else 40, border_spacing=5 if tight else 10)
        compact = self.winfo_height() < self._apply_widget_scaling(722) or self._menu_open
        if self._compact != compact:
            self._compact = compact
            for w in (self.avatar_frame, self.username_label, self.phone_label):
                w.grid_remove() if compact else w.grid()

    def set_connection_status(self, connected):
        self._connected = connected
        if is_private():
            self.status_text.configure(text="Данные скрыты", text_color=NAV_MUTED)
            return
        self.status_text.configure(text="●  Подключён" if connected else "○  Не подключён",
                                   text_color="#71E6C6" if connected else NAV_MUTED)

    def set_active_section(self, key):
        for section, btn in self._nav_buttons.items():
            active = section == key
            btn.configure(fg_color=ACCENT if active else SIDEBAR_BG,
                          hover_color=ACCENT_HOVER if active else BTN_NAV_HOVER,
                          image=icon(section, 18, "white" if active else "nav"),
                          text_color="#FFFFFF" if active else NAV_INK, font=font(14, "bold" if active else "normal"))

    def _refresh_accounts_list(self):
        for widget in self.accounts_scroll.winfo_children():
            widget.destroy()
        if is_private():
            ctk.CTkLabel(self.accounts_scroll, text="Список аккаунтов скрыт", text_color=NAV_MUTED,
                         font=font(12)).pack(anchor="w", padx=9, pady=8)
            return
        current = get_current_session()
        accounts = get_accounts_list()
        if not accounts:
            label = ctk.CTkLabel(self.accounts_scroll, text="Добавьте аккаунт, чтобы\nзагрузить список чатов.",
                                 text_color=NAV_MUTED, font=font(12), justify="left", anchor="w")
            label.pack(anchor="w", padx=9, pady=8)
        for session in accounts:
            profile = get_account_profile(session)
            name = profile.get("display_name") or profile.get("username") or session
            active = session == current
            row = ctk.CTkFrame(self.accounts_scroll, height=ACCOUNT_STEP-4, cursor="hand2",
                               fg_color=BTN_NAV_HOVER if active else SIDEBAR_BG, corner_radius=9)
            row.pack_propagate(False)
            row.pack(fill="x", pady=2)
            image = self._get_avatar(_get_cached_avatar(session), 30)
            avatar = ctk.CTkLabel(row, text="" if image else name.strip()[:1].upper(), image=image, width=30, height=30,
                                  corner_radius=0 if image else 8, text_color="white",
                                  fg_color="transparent" if image else "#325FBD", font=font(13, "bold"))
            avatar.pack(side="left", padx=(8, 9))
            if active:
                tick = ctk.CTkLabel(row, text="", image=icon("check", 16, "white"), width=18)
                tick.pack(side="right", padx=(0, 9))
            face = font(13, "bold" if active else "normal")
            label = ctk.CTkLabel(row, text=_short(name, face, 120 if active else 146), font=face,
                                 anchor="w", text_color="white" if active else NAV_INK)
            label.pack(side="left", fill="x", expand=True, padx=(0, 5))
            bind_tooltip(label, f"{name} · {session}")
            for child in (row, label, avatar):
                child.bind("<Button-1>", lambda _, s=session: self._on_account_click(s))
            row.session_name = session

    def _remove_current_account(self):
        if not self._allowed():
            return
        current = get_current_session()
        if not current:
            messagebox.showinfo("Аккаунты", "Нет выбранного аккаунта.")
            return
        profile = get_account_profile(current)
        name = _short(profile.get("display_name") or current, font(13), 340)
        if not messagebox.askyesno("Убрать из списка", f"Убрать «{name}» из списка на этом компьютере?\n"
                                    "Файл сессии сохранится. Аккаунт Telegram и переписка останутся на месте.",
                                    parent=self.winfo_toplevel(), default="no"):
            return
        if not self._allowed() or get_current_session() != current:
            return
        if not remove_account(current):
            messagebox.showwarning("Аккаунты", "Не удалось убрать аккаунт из списка.", parent=self.winfo_toplevel())
            return
        remaining = get_accounts_list()
        self._refresh_accounts_list()
        if not remaining:
            self.update_profile(None)
        self._switch_account(remaining[0] if remaining else "")

    def _switch_account(self, session_name):
        if not self._allowed():
            return
        if self.on_switch_account:
            self.on_switch_account(session_name)
        else:
            set_current_session(session_name or None)
            self._refresh_accounts_list()

    def _on_account_click(self, session_name):
        if self.on_switch_account and session_name != get_current_session():
            self._switch_account(session_name)

    def _add_account(self):
        if not self._allowed():
            return
        if not get_api_id() or not get_api_hash():
            if self.on_show_settings:
                self.on_show_settings()
            messagebox.showinfo("Первый вход", "Сначала укажите API ID и API Hash в настройках и сохраните их.",
                                parent=self.winfo_toplevel())
            return
        LoginDialog(self.winfo_toplevel(), api_id=get_api_id(), api_hash=get_api_hash(),
                    on_success=self._on_login_success, can_start=self.can_start)

    def _on_login_success(self, session_name):
        if not self._allowed():
            return
        if not add_account(session_name):
            messagebox.showwarning("Аккаунты", "Не удалось добавить аккаунт.", parent=self.winfo_toplevel())
            return
        self._refresh_accounts_list()
        self._switch_account(session_name)

    def set_account(self, session_name):
        self._refresh_accounts_list()

    @staticmethod
    def _get_avatar(path, size):
        if path:
            try:
                return _avatar_image(path, size)
            except (OSError, ValueError):
                pass
        return None

    def update_profile(self, me_dict, session=None):
        if session is not None:
            self.set_account(session)
        self._profile_data = me_dict
        self._connected = bool(me_dict)
        self._render_profile()

    def _render_profile(self):
        for widget in self.avatar_frame.winfo_children():
            widget.destroy()
        self.set_connection_status(self._connected)
        if is_private():
            self.name_label.configure(text="Профиль скрыт")
            self.username_label.configure(text="")
            self.phone_label.configure(text="")
            return
        data = self._profile_data or {}
        name = " ".join(str(data.get(k) or "").strip() for k in ("first_name", "last_name")).strip()
        name = name or get_current_session() or "Нет аккаунта"
        img = self._get_avatar(data.get("avatar_path"), 40)
        ctk.CTkLabel(self.avatar_frame, text="" if img else name[:1].upper() if data else "",
                     image=img or (None if data else icon("user", 22, "white")),
                     font=font(16, "bold"), text_color="white").place(relx=0.5, rely=0.5, anchor="center")
        self.name_label.configure(text=_short(name, self.name_label.cget("font"), 140))
        username = data.get("username")
        self.username_label.configure(text=_short(f"@{username}", self.username_label.cget("font"), 140) if username else "")
        phone = data.get("phone_number") or ""
        self.phone_label.configure(text=phone[:4] + " ···· " + phone[-2:] if len(phone) > 6 else "")
