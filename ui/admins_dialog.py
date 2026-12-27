# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Окно «Кто может удалить»: администраторы чатов, где прав у нас нет.
Клик по строке открывает личку с человеком.
"""
import logging
import os
import sys
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from ui.art import icon
from ui.list_window import PAGE_SIZE, ListWindow, PageBar
from ui.plural import chats, in_chats
from ui.privacy import is_private, personal
from ui.theme import (
    PAD, PAD_SM, RADIUS, BTN_RADIUS, INK, SURFACE, BORDER, BLUE_TEXT, TEXT_MUTED, ROW_HOVER,
    DANGER_TEXT, SUCCESS, PURPLE_TEXT, font, accent_style, secondary_style,
)
from ui.widgets import PlaceholderEntry
from ui.tooltip import bind_tooltip

log = logging.getLogger("tg_deleter")

NAME_MAX = 34
CHATS_PREVIEW_MAX = 78
CHATS_TOOLTIP_MAX = 40


def open_telegram_link(url: str) -> bool:
    """Открыть ссылку в Telegram или браузере. True, если получилось."""
    if not url:
        return False
    try:
        if sys.platform == "win32":
            # startfile понимает и https://, и схему tg://
            os.startfile(url)  # noqa: S606 - ссылку формируем сами, не из внешних данных
            return True
        return bool(webbrowser.open(url))
    except Exception as e:
        log.warning("Не удалось открыть ссылку: %s", personal(e))
        try:
            return bool(webbrowser.open(url))
        except Exception:
            return False


def _shorten(text, limit):
    text = " ".join(str(text or "").split())
    return (text[: limit - 1] + "…") if len(text) > limit else text


def admins_as_text(admins, target_name: str = "") -> str:
    """Список для копирования в мессенджер."""
    lines = []
    if target_name:
        lines.append("Кто может удалить %s:" % target_name)
    for admin in admins:
        handle = "@%s" % admin.username if admin.username else "id %s" % admin.user_id
        lines.append("• %s (%s) — %s, чатов: %s" % (
            admin.display_name, handle, admin.role, len(admin.chats),
        ))
        for _cid, title in admin.chats:
            lines.append("    – %s" % title)
    return "\n".join(lines)


def _identity(admin):
    handle = "@%s" % admin.username if admin.username else "ID %s" % admin.user_id
    role = admin.role + (" · бот" if admin.is_bot else "")
    return handle, role


def _matches_contact(admin, query):
    return not query or query in " ".join((admin.display_name, *_identity(admin), str(admin.user_id))).casefold()


def _allow_contact():
    if is_private():
        messagebox.showwarning("Участники", "Для копирования или открытия контакта выключите приватный режим.")
        return False
    return True


class AdminRow(ctk.CTkFrame):
    """Контакт и список чатов. Нажатие открывает диалог без отправки сообщения."""

    can_start = staticmethod(lambda: True)

    def __init__(self, parent, admin, **kw):
        super().__init__(parent, corner_radius=RADIUS, fg_color=SURFACE, border_color=BORDER,
                         border_width=1, cursor="hand2", **kw)
        self.admin = admin
        self.write_btn = ctk.CTkButton(
            self, text="Написать", image=icon("arrow", 16), compound="right", width=140, height=34,
            corner_radius=BTN_RADIUS, **secondary_style(), command=self._open,
        )
        self.write_btn.pack(side="right", padx=(PAD_SM, 12))
        copy = ctk.CTkFrame(self, fg_color="transparent")
        copy.pack(side="left", fill="x", expand=True, padx=(PAD, 0), pady=10)
        top = ctk.CTkFrame(copy, fg_color="transparent")
        top.pack(fill="x")
        amount = ctk.CTkLabel(
            top, text=chats(len(admin.chats)), font=font(12, "bold"), text_color=BLUE_TEXT,
            height=22, cursor="hand2",
        )
        amount.pack(side="right", padx=(PAD_SM, 0))
        name = ctk.CTkLabel(
            top, text=personal(_shorten(admin.display_name, NAME_MAX)), anchor="w", font=font(15, "bold"),
            text_color=INK, height=22, cursor="hand2",
        )
        name.pack(side="left", fill="x", expand=True)
        handle, role = _identity(admin)
        identity = ctk.CTkLabel(
            copy, text=personal("%s  ·  %s" % (handle, role)), anchor="w", height=20, cursor="hand2",
            font=font(12), text_color=PURPLE_TEXT if admin.owner_of else BLUE_TEXT,
            justify="left", wraplength=320,
        )
        identity.pack(fill="x")
        self.titles = [title for _cid, title in admin.chats]
        self.preview = ctk.CTkLabel(
            copy, text=personal(_shorten(", ".join(self.titles), CHATS_PREVIEW_MAX)), anchor="w", height=20,
            justify="left", wraplength=320, font=font(13), text_color=TEXT_MUTED, cursor="hand2",
        )
        self.preview.pack(fill="x", pady=(3, 0))

        def resize(event):
            width = max(120, int(self._reverse_widget_scaling(event.width)) - 4)
            if abs(width - self.preview.cget("wraplength")) > 2:
                self.preview.configure(wraplength=width)
                identity.configure(wraplength=width)

        copy.bind("<Configure>", resize)
        tip = "\n".join("• %s" % t for t in self.titles[:CHATS_TOOLTIP_MAX])
        if len(self.titles) > CHATS_TOOLTIP_MAX:
            tip += "\n… и ещё %s" % (len(self.titles) - CHATS_TOOLTIP_MAX)
        if not is_private():
            bind_tooltip(self.preview, tip)
            bind_tooltip(name, "%s · ID %s" % (admin.display_name, admin.user_id))
            bind_tooltip(self.write_btn, "Открыть в Telegram: %s" % admin.link)
        for widget in (self, copy, top, amount, name, identity, self.preview):
            widget.bind("<Button-1>", lambda _e: self._open())
            widget.bind("<Enter>", lambda _e: self.configure(fg_color=ROW_HOVER))
            widget.bind("<Leave>", lambda _e: self.configure(fg_color=SURFACE))

    def matches(self, query):
        """Совпавший чат виден даже в длинном перечне."""
        if _matches_contact(self.admin, query):
            titles = self.titles
        else:
            titles = [t for t in self.titles if query in t.casefold()]
            if not titles:
                return False
        self.preview.configure(text=personal(_shorten(", ".join(titles), CHATS_PREVIEW_MAX)))
        return True

    def _open(self):
        if not _allow_contact() or not self.can_start():
            return
        if open_telegram_link(self.admin.link):
            self.write_btn.configure(text="Написать", text_color=INK)
        else:
            self.write_btn.configure(text="Не открылось", text_color=DANGER_TEXT)


class AdminsDialog(ctk.CTkToplevel):
    """Администраторы чатов, где самостоятельное удаление недоступно."""

    can_start = staticmethod(lambda: True)

    def __init__(self, parent, admins, target_name="", chats_count=0, stopped=False):
        super().__init__(parent)
        self.title("Кто может удалить")
        self.geometry("760x560")
        self.minsize(560, 360)
        self.transient(parent)
        self._admins = list(admins)
        self._target_name = target_name or ""

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=PAD, pady=(PAD, PAD_SM))
        self.heading = ctk.CTkLabel(
            head, text="", image=icon("shield", 22, "blue"), compound="left",
            font=font(20, "bold"), anchor="w", text_color=INK, justify="left", wraplength=480,
        )
        self.heading.pack(fill="x")
        if stopped:
            subtitle = "Поиск остановлен. Список может быть неполным."
        elif self._admins:
            subtitle = ("Удаление недоступно %s. " % in_chats(chats_count) if chats_count else "")
            subtitle += "Нажмите на контакт, чтобы открыть диалог в Telegram."
        else:
            subtitle = "Не удалось найти администраторов с правом удаления."
        self._subtitle = subtitle
        self.subtitle = ctk.CTkLabel(
            head, text=subtitle, font=font(13), text_color=DANGER_TEXT if stopped else TEXT_MUTED,
            anchor="w", height=20, wraplength=510, justify="left",
        )
        self.subtitle.pack(fill="x", pady=(3, 0))

        tools = ctk.CTkFrame(self, fg_color="transparent")
        self.search_var = ctk.StringVar()
        self.search_entry = PlaceholderEntry(
            tools, textvariable=self.search_var, placeholder_text="Имя, @username, ID или чат", width=230,
        )
        self.counter = ctk.CTkLabel(tools, text="", font=font(13, "bold"), text_color=BLUE_TEXT)
        if self._admins:
            tools.pack(fill="x", padx=PAD, pady=(0, PAD_SM))
            self.counter.pack(side="right", padx=(PAD_SM, 0))
            self.clear_btn = ctk.CTkButton(
                tools, text="Сбросить", width=96, height=34, **secondary_style(),
                command=lambda: self.search_var.set(""),
            )
            self.clear_btn.pack(side="right", padx=(PAD_SM, 0))
            self.search_entry.pack(side="left", fill="x", expand=True)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=PAD, pady=(PAD_SM, PAD))
        self.copy_btn = ctk.CTkButton(
            bottom, text="Копировать список", command=self._copy, image=icon("copy", 16),
            corner_radius=BTN_RADIUS, width=184, height=34, **secondary_style(),
            state="normal" if self._admins else "disabled",
        )
        self.copy_btn.pack(side="left")
        bind_tooltip(self.copy_btn, "Копирует всех найденных администраторов со всеми их чатами.")
        ctk.CTkButton(
            bottom, text="Закрыть", command=self.destroy, corner_radius=BTN_RADIUS,
            width=106, height=34, **accent_style(),
        ).pack(side="right")
        self.copy_hint = ctk.CTkLabel(bottom, text="", font=font(12), text_color=TEXT_MUTED, wraplength=190)
        self.copy_hint.pack(side="left", padx=PAD_SM)
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.pack(fill="both", expand=True, padx=PAD)
        self._rows = []
        self._view = ListWindow()
        self.pages = PageBar(self, self.scroll._parent_frame, self._go_page)
        self.empty = ctk.CTkLabel(
            self.scroll, text="", text_color=TEXT_MUTED, image=icon("search", 24, "muted"),
            compound="top", font=font(14), wraplength=440, justify="center",
        )
        self.search_var.trace_add("write", self._filter)
        self.refresh_privacy()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(120, self._raise)

    def refresh_privacy(self):
        self._view.remember(self.scroll._parent_canvas)
        self.search_entry.configure(show="•" if is_private() else "")
        title = "Кто может удалить"
        if self._target_name:
            title += " · " + personal(self._target_name)
        self.heading.configure(text=_shorten(title, 60))
        self.subtitle.configure(text=personal(self._subtitle, "Приватный режим. Контакты и копирование недоступны."))
        for row in self._rows:
            row.destroy()
        self._rows.clear()
        self._filter()

    def _go_page(self, page):
        self._view.remember(self.scroll._parent_canvas)
        self._view.page = page
        self._filter()

    def _filter(self, *_):
        query = self.search_var.get().strip().casefold()
        self._view.filter("Все", query)
        matches = [admin for admin in self._admins if _matches_contact(admin, query)
                   or any(query in title.casefold() for _, title in admin.chats)]
        visible = len(matches)
        start, end = self._view.bounds(visible, PAGE_SIZE)
        self.pages.display(self._view, visible, PAGE_SIZE)
        # Небольшие наборы фильтруем без пересоздания строк.
        page = self._admins if len(self._admins) <= PAGE_SIZE else matches[start:end]
        if page != [row.admin for row in self._rows]:
            for row in self._rows:
                row.destroy()
            self._rows = [AdminRow(self.scroll, admin) for admin in page]
            for row in self._rows:
                row.can_start = lambda: self.can_start()
        self.empty.pack_forget()
        for row in self._rows:
            row.pack_forget()
            if row.matches(query):
                row.pack(fill="x", pady=(0, PAD_SM))
        if not visible:
            self.empty.configure(text="Нет совпадений. Сбросьте поиск." if self._admins else
                                 "Список пуст. Проверьте права в чате или повторите поиск.")
            self.empty.pack(fill="x", pady=PAD)
        self.counter.configure(text="%s из %s" % (visible, len(self._admins)))
        if self._admins:
            self.clear_btn.configure(state="normal" if self.search_var.get() else "disabled")
        self.copy_hint.configure(text="Копируется весь список" if not is_private() and (query or visible > PAGE_SIZE) else "")
        self.pages.restore_scroll(self._view, self.scroll._parent_canvas)

    def _raise(self):
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _copy(self):
        if not self._admins or not _allow_contact() or not self.can_start():
            return ""
        text = admins_as_text(self._admins, self._target_name)
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.copy_btn.configure(text="Скопировано", text_color=SUCCESS)
            self.after(1500, lambda: self.copy_btn.configure(text="Копировать список", text_color=INK))
        except Exception as e:
            log.warning("Копирование не удалось: %s", personal(e))
            self.copy_btn.configure(text="Не вышло", text_color=DANGER_TEXT)
        return text
