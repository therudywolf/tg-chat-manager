# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Переходы и блокировки без Tk, дисковых сессий и Telegram."""

from queue import Queue
from unittest.mock import AsyncMock, Mock

import pytest

pytest.importorskip("customtkinter")

from ui import login_dialog, privacy, settings_frame, sidebar_frame


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    before = privacy.is_private()
    privacy.set_private(False)
    monkeypatch.setattr(login_dialog, "Client", Mock(side_effect=AssertionError("Только fake")))
    for module in (sidebar_frame, settings_frame, login_dialog):
        monkeypatch.setattr(module, "messagebox", Mock())
    try:
        yield
    finally:
        privacy.set_private(before)


@pytest.fixture
def settings():
    frame = object.__new__(settings_frame.SettingsFrame)
    frame.is_initial_setup = True
    frame._steps = [Mock() for _ in range(4)]
    frame._next_btn, frame._next_hint, frame.status_label = Mock(), Mock(), Mock()
    frame.api_id_entry, frame._reveal, frame.winfo_toplevel = Mock(), Mock(), Mock()
    frame.on_add_account, frame.on_open_chats = Mock(), Mock()
    return frame


def test_steps_follow_confirmed_state_only(settings):
    frame = settings
    frame.update_readiness(True, True, True)
    frame._next_step()
    frame.api_id_entry.focus_set.assert_called_once_with()
    frame.on_open_chats.assert_not_called()
    frame.is_initial_setup = False
    frame.update_readiness(False, True, True)
    frame._next_step()
    frame.on_add_account.assert_called_once_with()
    frame.update_readiness(True, False, True)
    assert "Дождитесь" in frame._next_hint.configure.call_args.kwargs["text"]
    frame._next_step()
    assert frame._step == 2  # Переход на экран чатов не означает подключения.
    frame.on_open_chats.assert_called_once_with()
    frame.update_readiness(True, True, False)
    assert "Сканировать" in frame._next_hint.configure.call_args.kwargs["text"]
    frame._next_step()
    assert frame.on_open_chats.call_count == 2 and frame._step == 3
    frame.update_readiness(True, True, True)
    assert all(step.configure.call_args.kwargs["text"].startswith("✓") for step in frame._steps)
    frame.update_readiness(True, False, False)
    assert frame._step == 2


def test_guard_after_reset_confirmation(settings, monkeypatch):
    reset = Mock()
    monkeypatch.setattr(settings_frame, "reset_api_config", reset)
    settings.can_start = Mock(side_effect=[True, False])
    settings_frame.messagebox.askyesno.return_value = True
    settings._reset()
    settings_frame.messagebox.askyesno.assert_called_once()
    reset.assert_not_called()


@pytest.fixture
def bar(monkeypatch):
    frame = object.__new__(sidebar_frame.SidebarFrame)
    frame.winfo_toplevel, frame.on_switch_account, frame._refresh_accounts_list = Mock(), Mock(), Mock()
    monkeypatch.setattr(sidebar_frame, "get_current_session", lambda: "demo_1")
    monkeypatch.setattr(sidebar_frame, "get_account_profile", lambda _: {"display_name": "Тест"})
    monkeypatch.setattr(sidebar_frame, "font", lambda _: Mock(measure=len))
    for name in ("remove_account", "add_account", "set_current_session", "LoginDialog"):
        monkeypatch.setattr(sidebar_frame, name, Mock())
    return frame


@pytest.mark.parametrize("private", [False, True])
def test_blocked_actions_do_not_change_settings_or_session(settings, bar, private):
    privacy.set_private(private)
    settings.can_start = bar.can_start = lambda: private
    settings.is_initial_setup = False
    settings.update_readiness(False, False, False)
    settings._next_step()
    settings._save()
    settings._reset()
    settings.on_add_account.assert_not_called()
    settings_frame.messagebox.askyesno.assert_not_called()
    action = Mock()
    bar._run_action(action)
    bar._on_account_click("demo_2")
    bar._add_account()
    bar._on_login_success("demo_2")
    bar._remove_current_account()
    for callback in (bar.on_switch_account, action, sidebar_frame.LoginDialog, sidebar_frame.add_account,
                     sidebar_frame.remove_account, sidebar_frame.set_current_session, sidebar_frame.messagebox.askyesno):
        callback.assert_not_called()
    if private:
        assert "Приватность" in settings.status_label.configure.call_args.kwargs["text"]
        assert "demo_" not in str(sidebar_frame.messagebox.mock_calls)


def test_privacy_enabled_while_confirming_removal(bar):
    def confirm(*args, **kwargs):
        privacy.set_private(True)
        return True

    sidebar_frame.messagebox.askyesno.side_effect = confirm
    bar._remove_current_account()
    sidebar_frame.messagebox.askyesno.assert_called_once()
    sidebar_frame.remove_account.assert_not_called()
    bar.on_switch_account.assert_not_called()


def test_switch_uses_app_callback_and_preserves_session_name(bar, monkeypatch):
    bar._on_account_click("demo_1")
    bar.on_switch_account.assert_not_called()
    bar._on_login_success("demo_2")
    sidebar_frame.add_account.assert_called_once_with("demo_2")
    bar.on_switch_account.assert_called_once_with("demo_2")
    monkeypatch.setattr(sidebar_frame, "get_accounts_list", list)
    bar.update_profile = Mock()
    bar._remove_current_account()
    sidebar_frame.remove_account.assert_called_once_with("demo_1")
    bar.on_switch_account.assert_called_with("")
    sidebar_frame.set_current_session.assert_not_called()


@pytest.fixture
def login():
    dialog = object.__new__(login_dialog.LoginDialog)
    dialog._busy = False
    dialog._active_step = 1
    dialog._q = Queue()
    dialog._name_entry, dialog._phone_entry = Mock(), Mock()
    dialog._name_var, dialog._phone_var = Mock(), Mock()
    dialog._name_var.get.return_value = "d" * 64
    dialog._phone_var.get.return_value = "+00000000"
    dialog._set_busy, dialog._status_var, dialog._status_label = Mock(), Mock(), Mock()
    dialog._loop, dialog._on_success, dialog._back_to_step1 = Mock(), Mock(), Mock()
    return dialog


def test_login_session_length_and_guard_after_connect(login, monkeypatch):
    submit = Mock()
    monkeypatch.setattr(login_dialog.asyncio, "run_coroutine_threadsafe", submit)
    login._async_connect = Mock()
    login._name_var.get.return_value = "d" * 65
    login._on_send_code()
    submit.assert_not_called()
    assert "64" in login._status_var.set.call_args.args[0]
    login._name_var.get.return_value = "d" * 64
    login._on_send_code()
    submit.assert_called_once_with(login._async_connect.return_value, login._loop)
    login.can_start = lambda: False
    login._q.put(("connected", None))
    login._drain_queue()
    login._set_busy.assert_called_with(False)
    submit.assert_called_once()
    login_dialog.Client.assert_not_called()


async def test_login_fake_client_waits_for_permission_to_send_code(login, monkeypatch):
    fake = AsyncMock()
    monkeypatch.setattr(login_dialog, "Client", Mock(return_value=fake))
    login._client, login._session_name, login._phone = None, "demo_2", "+00000000"
    login._api_id, login._api_hash, login._workdir = 123, "test", "example"
    await login._async_connect()
    fake.connect.assert_awaited_once()
    fake.send_code.assert_not_awaited()
    submitted = []
    monkeypatch.setattr(login_dialog.asyncio, "run_coroutine_threadsafe", lambda coro, loop: submitted.append(coro))
    login._drain_queue()
    await submitted.pop()
    fake.send_code.assert_awaited_once_with("+00000000")
    assert login._q.get_nowait() == ("need_code", None)


def test_login_privacy_masks_late_errors_and_blocks_completion(login):
    privacy.set_private(True)
    login.refresh_privacy()
    for entry in (login._name_entry, login._phone_entry):
        entry.configure.assert_called_with(show="*")
    login._on_send_code()
    login._on_sign_in()
    login._on_check_password()
    login._q.put(("error", "demo_2 +00000000"))
    login._q.put(("success", "demo_2"))
    login._drain_queue()
    assert "demo_2" not in str(login._status_var.set.mock_calls)
    login._on_success.assert_not_called()
    login_dialog.Client.assert_not_called()


@pytest.mark.parametrize("method", ["_on_send_code", "_on_sign_in", "_on_check_password"])
def test_login_rechecks_before_submitting(login, monkeypatch, method):
    submit = Mock()
    monkeypatch.setattr(login_dialog.asyncio, "run_coroutine_threadsafe", submit)
    login._code_var, login._pass_var = Mock(), Mock()
    login._code_var.get.return_value = "00000"
    login._pass_var.get.return_value = "fake"
    login.can_start = Mock(side_effect=[True, False])
    getattr(login, method)()
    submit.assert_not_called()
    login._code_var.set.assert_not_called()
    login._pass_var.set.assert_not_called()
    login._set_busy.assert_not_called()


@pytest.mark.parametrize("close", [False, True])
def test_cancel_prompt_pauses_delivery(login, close):
    login._busy = True
    login._poll_job = "fake"
    login._poll, login._cleanup_loop, login.destroy = Mock(), Mock(), Mock()
    login.after_cancel, login.winfo_exists = Mock(), Mock(return_value=True)

    def answer(*args, **kwargs):
        login.after_cancel.assert_called_once_with("fake")
        return close

    login_dialog.messagebox.askyesno.side_effect = answer
    login._on_close()
    assert login.destroy.called == login._cleanup_loop.called == close
    assert login._poll.called != close


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 2])
def test_long_names_fit_without_changing_original(scale):
    face = Mock(measure=lambda text: len(text) * 13 * scale)
    name = "Ж" * 500 + "\nТест"
    result = sidebar_frame._short(name, face, 120 * scale)
    assert result.endswith("…") and face.measure(result) <= 120 * scale
    assert sidebar_frame._short("Имя\nТест", face, 120 * scale) == "Имя Тест"


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 2])
def test_min_height_uses_scaled_thresholds(bar, scale):
    bar._compact = bar._tight = bar._menu_open = bar._short_layout = False
    bar._brand, bar._divider = Mock(), Mock()
    bar.avatar_frame, bar.username_label, bar.phone_label = Mock(), Mock(), Mock()
    bar._nav_buttons = {"chats": Mock()}
    bar._apply_widget_scaling = lambda n: n * scale
    bar.winfo_height = Mock(return_value=680 * scale)
    bar._on_resize()
    assert bar._compact and not bar._tight
    bar.avatar_frame.grid_remove.assert_called_once()
    bar.winfo_height.return_value = 800 * scale
    bar._on_resize()
    assert not bar._compact
    bar.winfo_height.return_value = 600 * scale
    bar._on_resize()
    assert bar._tight
    bar._nav_buttons["chats"].configure.assert_called_with(height=30, border_spacing=5)
    assert not bar._short_layout
    bar.winfo_height.return_value = 539 * scale
    bar._on_resize()
    assert bar._short_layout
    for decoration in (bar._brand, bar._divider):
        decoration.grid_remove.assert_called_once_with()
    bar.winfo_height.return_value = 540 * scale
    bar._on_resize()
    assert not bar._short_layout
    for decoration in (bar._brand, bar._divider):
        decoration.grid.assert_called_once_with()


def test_profile_and_list_do_not_render_sensitive_data_when_private(bar, monkeypatch):
    privacy.set_private(True)
    bar.privacy_btn, bar.accounts_scroll, bar.avatar_frame = Mock(), Mock(), Mock()
    bar.name_label, bar.username_label, bar.phone_label, bar.status_text = Mock(), Mock(), Mock(), Mock()
    bar.winfo_toplevel.return_value.winfo_children.return_value = []
    bar.avatar_frame.winfo_children.return_value = [Mock()]
    bar.accounts_scroll.winfo_children.return_value = [Mock()]
    bar._get_avatar = Mock()
    del bar._refresh_accounts_list
    monkeypatch.setattr(sidebar_frame.ctk, "CTkLabel", Mock())
    bar.update_profile({"first_name": "secret", "username": "secret", "phone_number": "+00000000",
                        "avatar_path": "secret.png"})
    bar.refresh_privacy()
    bar.accounts_scroll.winfo_children.return_value[0].destroy.assert_called_once()
    bar._get_avatar.assert_not_called()
    for label in (bar.name_label, bar.username_label, bar.phone_label, bar.status_text):
        assert "secret" not in str(label.mock_calls) and "000" not in str(label.mock_calls)
    assert sidebar_frame.ctk.CTkLabel.call_args.kwargs["text"] == "Список аккаунтов скрыт"
    assert "включена" in bar.privacy_btn.configure.call_args.kwargs["text"]
    bar.on_toggle_privacy = Mock()
    bar._toggle_privacy()
    bar.on_toggle_privacy.assert_called_once_with()
