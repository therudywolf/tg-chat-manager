# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Настройки и вход на вымышленных данных без подключения к Telegram."""

from queue import Queue
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

ctk = pytest.importorskip("customtkinter")

from ui import login_dialog, privacy, settings_frame, sidebar_frame


@pytest.fixture
def settings(gui_app, monkeypatch):
    frame = gui_app.settings_frame
    initial = frame.is_initial_setup
    data = {"scan_depth_per_chat": 50, "delay_sec": 0.0, "scan_delay_between_chats": 0.0}
    with monkeypatch.context() as patch:
        patch.setattr(settings_frame, "get_api_config", data.copy)
        patch.setattr(settings_frame, "load_api_config", lambda: data)
        patch.setattr(settings_frame, "save_api_config", data.update)
        patch.setattr(settings_frame, "set_theme", Mock())
        patch.setattr(frame, "on_saved", Mock())
        frame.set_initial_setup(True)
        frame.refresh_from_config()
        frame.api_id_var.set("123")
        frame.api_hash_var.set("example")
        yield frame, data
    frame.set_initial_setup(initial)
    frame.refresh_from_config()


def test_setup_preserves_zero_and_unrelated_options(settings):
    frame, data = settings
    assert frame.api_hash_entry.cget("show") == "*"
    assert frame.api_id_entry.cget("show") == "*"
    assert not any(card.winfo_manager() for card in frame._advanced)
    frame._more.invoke()
    assert all(card.winfo_manager() == "grid" for card in frame._advanced)
    frame.delay_sec_var.set("0,25")
    frame._on_theme_change("Системная")
    settings_frame.set_theme.assert_called_once_with("system")
    frame._save()
    frame.on_saved.assert_called_once_with()
    assert data["theme"] == "system"
    assert data["scan_depth_per_chat"] == 50
    assert data["scan_delay_between_chats"] == 0
    assert data["delay_sec"] == 0.25
    assert data["scan_limit"] is data["export_message_limit"] is None


def test_failed_write_keeps_previous_keys_and_setup(settings, monkeypatch):
    frame, data = settings
    monkeypatch.setattr(settings_frame, "save_api_config", lambda _config: None)
    frame._save()
    frame.on_saved.assert_not_called()
    assert "api_hash" not in data and "api_id" not in data
    assert frame.is_initial_setup
    assert frame._step == 0
    assert "Не удалось сохранить" in frame.status_label.cget("text")


def test_setup_next_button_and_private_draft(settings, monkeypatch):
    frame, data = settings
    before = frame._has_session, frame._connected, frame._has_results
    private = privacy.is_private()
    monkeypatch.setattr(frame, "on_add_account", Mock())
    monkeypatch.setattr(frame, "on_open_chats", Mock())
    try:
        frame.update_readiness(False, False, False)
        frame._save_btn.invoke()
        assert frame._step == 1
        frame._next_btn.invoke()
        frame.on_add_account.assert_called_once_with()
        frame.update_readiness(True, True, False)
        frame._next_btn.invoke()
        frame.on_open_chats.assert_called_once_with()
        frame.api_hash_var.set("unsaved")
        frame._status("example")
        privacy.set_private(True)
        frame.refresh_privacy()
        assert not frame._scroll._parent_frame.winfo_manager()
        assert "Приватность" in frame.status_label.cget("text")
        assert frame._save_btn.cget("state") == frame._reset_btn.cget("state") == "disabled"
        frame._save()
        assert data["api_hash"] == "example"
        privacy.set_private(False)
        frame.refresh_privacy()
        assert frame._scroll._parent_frame.winfo_manager() == "pack"
        assert frame.api_hash_var.get() == "unsaved"
    finally:
        privacy.set_private(private)
        frame.refresh_privacy()
        frame.update_readiness(*before)


@pytest.mark.parametrize(("scale", "short"), [(1.0, False), (1.25, False), (1.25, True)])
def test_sidebar_privacy_and_bottom_at_minimum(gui_root, monkeypatch, scale, short):
    session = "demo_1"
    profile = {"display_name": "Ж" * 250, "first_name": "Ж" * 250, "username": "demo_name"}
    monkeypatch.setattr(sidebar_frame, "get_current_session", lambda: session)
    monkeypatch.setattr(sidebar_frame, "get_accounts_list", lambda: [session])
    monkeypatch.setattr(sidebar_frame, "get_account_profile", lambda _: profile)
    previous = gui_root.geometry()
    original_scale = ctk.ScalingTracker.widget_scaling
    private = privacy.is_private()
    bar = None
    try:
        gui_root.geometry("1180x680")
        ctk.set_widget_scaling(scale)
        bar = sidebar_frame.SidebarFrame(
            gui_root, on_quit=Mock(), on_show_log=Mock(), on_logout=Mock(), on_clear_cache=Mock(),
            on_show_settings=Mock(), on_show_export=Mock(), on_show_members=Mock(),
        )
        if short:
            # 579 физических пикселей при 125% на рабочем столе Windows CI.
            bar.configure(height=463)
            bar.place(x=0, y=0)
        else:
            bar.place(x=0, y=0, relheight=1)
        bar.update_profile(profile)
        bar.set_active_section("log")
        bar.on_toggle_privacy = lambda: privacy.set_private(not privacy.is_private())
        gui_root.update_idletasks()
        assert bar.name_label.cget("text").endswith("…")
        assert bar._nav_buttons["log"].cget("text") == "Результаты и журнал"
        bar.privacy_btn.invoke()
        bar.refresh_privacy()
        assert bar.name_label.cget("text") == "Профиль скрыт"
        gui_root.update_idletasks()
        assert bar.privacy_btn.winfo_width() >= bar.privacy_btn.winfo_reqwidth() - 1
        assert not bar.avatar_frame.winfo_children()
        assert not any(hasattr(row, "session_name") for row in bar.accounts_scroll.winfo_children())
        bar.privacy_btn.invoke()
        bar.refresh_privacy()
        assert bar.accounts_scroll.winfo_children()[0].session_name == session
        bar.manage_btn.invoke()
        gui_root.update_idletasks()
        for button in (bar.privacy_btn, bar._nav_buttons["log"], bar.manage_btn, *bar.options.winfo_children()):
            assert button.winfo_ismapped()
            assert button.winfo_width() >= button.winfo_reqwidth() - 1
        assert bar.bottom.winfo_y() + bar.bottom.winfo_height() <= bar.winfo_height() + 1
        if short:
            assert not bar._brand.winfo_ismapped()
            bar.configure(height=680)
            gui_root.update_idletasks()
            assert bar._brand.winfo_ismapped() and bar._divider.winfo_ismapped()
    finally:
        privacy.set_private(private)
        if bar is not None:
            bar.destroy()
        ctk.set_widget_scaling(original_scale)
        gui_root.geometry(previous)
        gui_root.update_idletasks()


@pytest.mark.parametrize("field, value", [
    ("delay_sec", "nan"), ("scan_delay", "-1"), ("export_parallel", "7"),
    ("scan_limit", "-10"), ("export_limit", "0"),
])
def test_invalid_hidden_option_is_revealed(settings, field, value):
    frame, data = settings
    getattr(frame, field + "_var").set(value)
    frame._save()
    assert frame._invalid is getattr(frame, field + "_entry")
    assert all(card.winfo_manager() == "grid" for card in frame._advanced)
    frame.on_saved.assert_not_called()
    assert "api_id" not in data


def test_login_expired_code_and_masks(gui_root, monkeypatch, tmp_path):
    monkeypatch.setattr(login_dialog, "get_project_root", lambda: str(tmp_path))
    client = Mock(side_effect=AssertionError("В тесте запрещено подключение"))
    monkeypatch.setattr(login_dialog, "Client", client)
    dialog = login_dialog.LoginDialog(gui_root, 123, "example")
    private = privacy.is_private()
    try:
        assert dialog._code_entry.cget("show") == dialog._pass_entry.cget("show") == "*"
        dialog._name_var.set("demo_1")
        dialog._phone_var.set("+00000000")
        privacy.set_private(True)
        dialog.refresh_privacy()
        assert dialog._name_entry.cget("show") == dialog._phone_entry.cget("show") == "*"
        assert dialog._btn_send.cget("state") == "disabled"
        privacy.set_private(False)
        dialog.refresh_privacy()
        assert dialog._phone_entry.get() == "+00000000" and not dialog._phone_entry.cget("show")
        dialog._phone = "+00000000"
        dialog._q.put(("need_code", None))
        dialog._drain_queue()
        assert dialog._active_step == 2 and dialog._phone not in dialog._status_var.get()
        dialog._code_var.set("00000")
        dialog._q.put(("expired", None))
        dialog._drain_queue()
        assert dialog._active_step == 1 and not dialog._code_var.get()
        assert "Получить код" in dialog._status_var.get()
        gui_root.update_idletasks()
        client.assert_not_called()
    finally:
        privacy.set_private(private)
        dialog._on_close()
        dialog._loop.close()


async def test_login_error_does_not_repeat_input(caplog):
    client = AsyncMock()
    client.check_password.side_effect = RuntimeError("sensitive-example")
    dialog = SimpleNamespace(_client=client, _q=Queue())
    await login_dialog.LoginDialog._async_check_password(dialog, "sensitive-example")
    kind, text = dialog._q.get_nowait()
    assert kind == "error"
    assert "sensitive-example" not in text + caplog.text
