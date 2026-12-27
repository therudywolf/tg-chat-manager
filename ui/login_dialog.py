
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Диалог авторизации Telegram: ввод телефона → код → (опционально) 2FA-пароль.
Использует отдельный asyncio event loop в фоновом потоке.
"""
import asyncio
import threading
import logging
from queue import Queue, Empty

import customtkinter as ctk
from tkinter import messagebox

from core import Client, get_project_root, normalize_session_name
from pyrogram.errors import (
    ApiIdInvalid,
    BadRequest,
    FloodWait,
    PhoneCodeExpired,
    PhoneCodeInvalid,
    PhoneNumberInvalid,
    SessionPasswordNeeded,
)

from ui.art import icon
from ui.privacy import is_private
from ui.theme import (
    ACCENT, BLUE_TEXT, BORDER, CANVAS_BG, DANGER_TEXT, PAD, PAD_SM, RADIUS,
    SURFACE, TEXT_MUTED, accent_style, font, secondary_style,
)
from ui.widgets import PageHeader, PlaceholderEntry, set_accent_enabled

log = logging.getLogger("tg_deleter")

_PRIVATE_NOTICE = "Вход приостановлен. Закройте окно и выключите «Приватность» в боковой панели."


class LoginDialog(ctk.CTkToplevel):
    """
    Пошаговый диалог авторизации:
      Шаг 1 — имя сессии + номер телефона
      Шаг 2 — код из Telegram
      Шаг 3 — облачный пароль 2FA (если включён)
    on_success(session_name) вызывается из главного потока после успешного входа.
    """

    can_start = staticmethod(lambda: True)

    def __init__(self, parent, api_id, api_hash, on_success=None, can_start=None):
        super().__init__(parent)
        if can_start is not None:
            self.can_start = can_start
        self.title("Добавить аккаунт")
        self.transient(parent)
        self.resizable(False, False)
        self.grab_set()
        self.focus_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._api_id = api_id
        self._api_hash = api_hash
        self._on_success = on_success
        self._workdir = get_project_root()

        self._client = None
        self._phone: str = ""
        self._session_name: str = ""
        self._phone_code_hash: str = ""
        self._busy = False

        self._q: Queue = Queue()
        self._poll_job = None

        # Background asyncio loop
        self._loop = asyncio.new_event_loop()
        self._bg_thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._bg_thread.start()

        self._build_ui()
        self.refresh_privacy()
        self._poll()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        self.configure(fg_color=CANVAS_BG)
        self.bind("<Escape>", lambda _event: self._on_close())
        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=22, pady=20)
        self._header = PageHeader(wrap, "Добавить аккаунт", "Вход в Telegram", icon="user")
        self._header.pack(fill="x")

        progress = ctk.CTkFrame(wrap, fg_color="transparent")
        progress.pack(fill="x", pady=(14, 12))
        self._markers = []
        for i in range(3):
            progress.grid_columnconfigure(i, weight=1, uniform="step")
            bar = ctk.CTkFrame(progress, width=1, height=4, corner_radius=2)
            bar.grid(row=0, column=i, sticky="ew", padx=(0 if not i else 5, 0))
            self._markers.append(bar)

        panel = ctk.CTkFrame(wrap, fg_color=SURFACE, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        panel.pack(fill="x")
        self._steps_host = ctk.CTkFrame(panel, fg_color="transparent")
        self._steps_host.pack(fill="x", padx=20, pady=18)
        self._step1 = ctk.CTkFrame(self._steps_host, fg_color="transparent")
        self._step2 = ctk.CTkFrame(self._steps_host, fg_color="transparent")
        self._step3 = ctk.CTkFrame(self._steps_host, fg_color="transparent")

        self._name_var = ctk.StringVar()
        self._phone_var = ctk.StringVar()
        self._name_entry = self._field(
            self._step1, "Имя сессии", self._name_var, "Например, my_account",
            "Имя файла на этом компьютере. От 2 до 64 символов: латинские буквы, цифры, дефис или подчёркивание.",
        )
        self._phone_entry = self._field(
            self._step1, "Номер телефона", self._phone_var, "+ и код страны",
            "После плюса введите от 7 до 15 цифр без пробелов.",
        )
        self._name_entry.bind("<Return>", lambda _e: self._phone_entry.focus_set())
        self._phone_entry.bind("<Return>", lambda _e: self._on_send_code())
        self._btn_send = self._primary(self._step1, "Получить код", "send", self._on_send_code)

        self._code_var = ctk.StringVar()
        self._code_entry = self._field(
            self._step2, "Код из Telegram", self._code_var, "Введите код",
            "Откройте уведомление Telegram. Код нужен только для входа. Никому его не пересылайте.", secret=True,
        )
        self._code_entry.bind("<Return>", lambda _e: self._on_sign_in())
        self._btn_signin = self._primary(self._step2, "Подтвердить", "check", self._on_sign_in)
        self._btn_resend = ctk.CTkButton(
            self._step2, text="Изменить номер", command=self._back_to_step1,
            image=icon("back", 16), height=34, **secondary_style(),
        )
        self._btn_resend.pack(fill="x", pady=(PAD_SM, 0))

        self._pass_var = ctk.StringVar()
        self._pass_entry = self._field(
            self._step3, "Облачный пароль (2FA)", self._pass_var, "Введите пароль",
            "У аккаунта включена двухэтапная проверка. Введите пароль, который вы задали в Telegram.", secret=True,
        )
        self._pass_entry.bind("<Return>", lambda _e: self._on_check_password())
        self._btn_2fa = self._primary(self._step3, "Войти", "lock", self._on_check_password)

        self._status_var = ctk.StringVar()
        self._status_label = ctk.CTkLabel(
            wrap, text="", textvariable=self._status_var, font=font(13), anchor="w", justify="left",
            width=400, height=40, text_color=TEXT_MUTED, wraplength=392,
        )
        self._status_label.pack(fill="x", pady=(PAD_SM, 0))
        ctk.CTkLabel(
            wrap, text="  Файл .session даёт доступ к аккаунту. Храните его в тайне.",
            image=icon("shield", 16, "muted"), compound="left", font=font(12),
            text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=365, height=22,
        ).pack(fill="x", pady=(6, 0))
        self._show_step(1)
        self._set_status("При двухэтапной проверке после кода понадобится облачный пароль.")

    @staticmethod
    def _field(parent, label, variable, placeholder, hint, secret=False):
        ctk.CTkLabel(
            parent, text=label, anchor="w", height=20, font=font(14, "bold"),
        ).pack(fill="x")
        entry = PlaceholderEntry(
            parent, textvariable=variable, placeholder_text=placeholder, show="*" if secret else "",
            width=364, height=38, font=font(14),
        )
        entry.pack(fill="x", pady=(5, 4))
        ctk.CTkLabel(
            parent, text=hint, font=font(12), text_color=TEXT_MUTED,
            height=18, anchor="w", justify="left", wraplength=358,
        ).pack(fill="x", pady=(0, PAD))
        return entry

    @staticmethod
    def _primary(parent, title, symbol, command):
        button = ctk.CTkButton(
            parent, text=title, image=icon(symbol, 17, "white"), command=command,
            height=38, font=font(14, "bold"), **accent_style(),
        )
        button.pack(fill="x")
        return button

    def _show_step(self, step: int):
        steps = (
            (self._step1, self._name_entry, "Шаг 1. Укажите сессию и телефон"),
            (self._step2, self._code_entry, "Шаг 2. Подтвердите вход"),
            (self._step3, self._pass_entry, "Шаг 3. Двухэтапная проверка"),
        )
        for i, (frame, _, _) in enumerate(steps, 1):
            frame.pack_forget()
            self._markers[i - 1].configure(fg_color=ACCENT if i <= step else BORDER)
        frame, entry, subtitle = steps[step - 1]
        self._header.subtitle.configure(text=subtitle)
        frame.pack(fill="x")
        self._active_step = step
        if step == 1 and self._phone_var.get():
            entry = self._phone_entry
        self.after_idle(entry.focus_set)

    def _invalid_input(self, entry, message):
        self._set_status(message, error=True)
        entry.focus_set()
        entry.select_range(0, "end")

    def refresh_privacy(self):
        private = is_private()
        for entry in (self._name_entry, self._phone_entry):
            entry.configure(show="*" if private else "")
        self._set_busy(self._busy)
        if private or self._status_var.get() == _PRIVATE_NOTICE:
            self._set_status("")

    def _allowed(self):
        if is_private() or not self.can_start():
            self._set_status("Сначала завершите текущую операцию.", error=True)
            return False
        return True

    def _on_send_code(self):
        if self._busy or not self._allowed():
            return
        name = self._name_var.get().strip()
        phone = self._phone_var.get().strip()
        if not 2 <= len(name) <= 64:
            self._invalid_input(self._name_entry, "Введите имя сессии длиной от 2 до 64 символов.")
            return
        if not normalize_session_name(name):
            self._invalid_input(self._name_entry, "В имени допустимы только латинские буквы, цифры, _ и -.")
            return
        if not phone.startswith("+") or not phone[1:].isascii() or not phone[1:].isdigit():
            self._invalid_input(self._phone_entry, "Укажите номер с кодом страны. После + нужны только цифры.")
            return
        if not 7 <= len(phone[1:]) <= 15:
            self._invalid_input(self._phone_entry, "Проверьте длину номера. После + должно быть от 7 до 15 цифр.")
            return
        if not self._allowed():
            return
        self._session_name = name
        self._phone = phone
        self._set_busy(True)
        self._set_status("Подключаемся к Telegram…")
        asyncio.run_coroutine_threadsafe(self._async_connect(), self._loop)

    def _on_sign_in(self):
        if self._busy or not self._allowed():
            return
        code = self._code_var.get().strip()
        if not code:
            self._invalid_input(self._code_entry, "Введите код из Telegram.")
            return
        if not self._allowed():
            return
        self._set_busy(True)
        self._code_var.set("")
        self._set_status("Проверяем код…")
        asyncio.run_coroutine_threadsafe(self._async_sign_in(code), self._loop)

    def _on_check_password(self):
        if self._busy or not self._allowed():
            return
        password = self._pass_var.get()
        if not password:
            self._invalid_input(self._pass_entry, "Введите облачный пароль.")
            return
        if not self._allowed():
            return
        self._set_busy(True)
        self._pass_var.set("")
        self._set_status("Проверяем пароль…")
        asyncio.run_coroutine_threadsafe(self._async_check_password(password), self._loop)

    def _back_to_step1(self):
        if self._busy:
            return
        self._code_var.set("")
        self._phone_code_hash = ""
        self._set_status("")
        self._show_step(1)

    # ------------------------------------------------------------------
    # Async methods (run in background loop)
    # ------------------------------------------------------------------

    async def _async_connect(self):
        try:
            if self._client is not None:
                try:
                    await self._client.disconnect()
                except Exception:
                    pass
                self._client = None
            self._client = Client(
                self._session_name,
                api_id=self._api_id,
                api_hash=self._api_hash,
                workdir=self._workdir,
                no_updates=True,
            )
            await self._client.connect()
            self._q.put(("connected", None))
        except ApiIdInvalid:
            self._q.put(("error", "Telegram отклонил ключи. Проверьте API ID и API Hash в настройках."))
        except FloodWait as e:
            self._q.put(("flood", e.value))
        except Exception as e:
            log.warning("LoginDialog connect: %s", type(e).__name__)
            self._q.put(("error", "Не удалось подключиться. Проверьте соединение и настройки API."))

    async def _async_send_code(self):
        try:
            sent = await self._client.send_code(self._phone)
            self._phone_code_hash = sent.phone_code_hash
            self._q.put(("need_code", None))
        except ApiIdInvalid:
            self._q.put(("error", "Telegram отклонил ключи. Закройте окно и проверьте API ID и API Hash в настройках."))
        except PhoneNumberInvalid:
            self._q.put(("error", "Неверный номер телефона."))
        except FloodWait as e:
            self._q.put(("flood", e.value))
        except Exception as e:
            log.warning("LoginDialog send_code: %s", type(e).__name__)
            self._q.put(("error", "Не удалось запросить код. Проверьте соединение и настройки API."))

    async def _async_sign_in(self, code: str):
        try:
            await self._client.sign_in(self._phone, self._phone_code_hash, code)
            try:
                await self._client.disconnect()
            except Exception:
                pass
            self._client = None
            self._q.put(("success", self._session_name))
        except SessionPasswordNeeded:
            self._q.put(("need_2fa", None))
        except PhoneCodeInvalid:
            self._q.put(("error", "Неверный код. Попробуйте ещё раз."))
        except PhoneCodeExpired:
            self._q.put(("expired", None))
        except FloodWait as e:
            self._q.put(("flood", e.value))
        except Exception as e:
            log.warning("LoginDialog sign_in: %s", type(e).__name__)
            self._q.put(("error", "Не удалось подтвердить вход. Проверьте соединение и повторите попытку."))

    async def _async_check_password(self, password: str):
        try:
            await self._client.check_password(password)
            try:
                await self._client.disconnect()
            except Exception:
                pass
            self._client = None
            self._q.put(("success", self._session_name))
        except BadRequest:
            self._q.put(("error", "Неверный облачный пароль."))
        except FloodWait as e:
            self._q.put(("flood", e.value))
        except Exception as e:
            log.warning("LoginDialog check_password: %s", type(e).__name__)
            self._q.put(("error", "Не удалось проверить пароль. Проверьте соединение и повторите попытку."))

    # ------------------------------------------------------------------
    # Queue polling
    # ------------------------------------------------------------------

    def _poll(self):
        self._poll_job = None
        self._drain_queue()
        if self.winfo_exists():
            self._poll_job = self.after(100, self._poll)

    def _drain_queue(self):
        try:
            while True:
                msg = self._q.get_nowait()
                kind = msg[0]
                if kind == "connected":
                    # После сетевого ожидания повторно проверяем разрешение в потоке Tk.
                    if self._allowed():
                        self._set_status("Запрашиваем код в Telegram…")
                        asyncio.run_coroutine_threadsafe(self._async_send_code(), self._loop)
                    else:
                        self._set_busy(False)
                elif kind == "need_code":
                    self._set_busy(False)
                    self._set_status("Код отправлен. Если номер указан неверно, измените его и запросите код снова.")
                    self._show_step(2)
                elif kind == "need_2fa":
                    self._set_busy(False)
                    self._set_status("Код принят. Осталось подтвердить пароль.")
                    self._show_step(3)
                elif kind == "success":
                    session_name = msg[1]
                    self._set_busy(False)
                    if not self._allowed():
                        self._back_to_step1()
                        self._set_status("Вход подтверждён, но профиль не добавлен. Повторите после завершения операции.",
                                         error=True)
                        return
                    self._cleanup_loop()
                    if self._on_success:
                        self._on_success(session_name)
                    self.destroy()
                    return
                elif kind == "expired":
                    self._set_busy(False)
                    self._back_to_step1()
                    self._set_status("Срок действия кода истёк. Нажмите «Получить код» ещё раз.", error=True)
                elif kind == "error":
                    self._set_busy(False)
                    self._set_status(msg[1], error=True)
                elif kind == "flood":
                    secs = msg[1]
                    self._set_busy(False)
                    self._set_status(f"Слишком много попыток. Подождите {secs} сек.", error=True)
        except Empty:
            pass

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_busy(self, busy: bool):
        self._busy = busy
        enabled = not busy and not is_private()
        state = "normal" if enabled else "disabled"
        for entry in (self._name_entry, self._phone_entry, self._code_entry, self._pass_entry):
            entry.configure(state=state)
        self._btn_resend.configure(state=state)
        for button in (self._btn_send, self._btn_signin, self._btn_2fa):
            set_accent_enabled(button, enabled)

    def _set_status(self, text: str, error: bool = False):
        self._status_var.set(_PRIVATE_NOTICE if is_private() else text)
        color = DANGER_TEXT if error else BLUE_TEXT if self._busy else TEXT_MUTED
        self._status_label.configure(text_color=color)
        if error and self._active_step > 1:
            (self._code_entry if self._active_step == 2 else self._pass_entry).focus_set()

    def _cleanup_loop(self):
        """Безопасно останавливает фоновый loop и ждёт завершения потока."""
        if self._client is not None:
            try:
                future = asyncio.run_coroutine_threadsafe(self._client.disconnect(), self._loop)
                future.result(timeout=3)
            except Exception:
                pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        if self._bg_thread.is_alive():
            self._bg_thread.join(timeout=3)

    def _on_close(self):
        # Вложенный цикл askyesno не должен отправлять код или переключать профиль.
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None
        if self._busy:
            if not messagebox.askyesno("Прервать вход?", "Вход ещё не завершён. Закрыть окно?", parent=self, default="no"):
                if self.winfo_exists():
                    self._poll()
                return
            if not self.winfo_exists():
                return
        self._cleanup_loop()
        self.destroy()
