# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Проверки переходов и действий в изолированном окне без работающей сессии."""
from threading import Event
from unittest.mock import Mock

import pytest

pytest.importorskip("customtkinter")
from core import Place
from ui import app as uiapp
from ui import places_frame


@pytest.fixture
def app(gui_app, monkeypatch):
    for name in ("scan_paused", "scan_stop_requested"):
        flag = Event()
        for module in (uiapp, places_frame):
            monkeypatch.setattr(module, name, flag)
    gui_app._operation_running = False
    gui_app._pending_switch_session = None
    gui_app._show_places()
    gui_app.places_frame._reset_filters()
    gui_app.root.update_idletasks()  # видимая часть виртуального списка известна после расчёта размеров
    yield gui_app
    if gui_app._deleting:
        gui_app._finish_deletion()
    gui_app._clear_previous_account()
    gui_app._show_members()
    gui_app.root.update()


def test_selection_filters_and_clear(app):
    frame = app.places_frame
    frame.set_places([Place(11, "Первый", "Группа"), Place(22, "Второй", "Канал")])
    frame.search_var.set("22")
    frame._toggle_visible()
    assert frame._selected_chat_ids == {22}
    frame.search_var.set("Первый")
    frame._apply_sort_filter()
    assert "из них скрыто: 1" in frame.counter_label.cget("text")
    frame.checked_filter.invoke()
    assert frame._visible_chat_ids() == {22}
    frame.reset_selection_btn.invoke()
    assert not frame._selected_chat_ids and frame._visible_chat_ids() == {11, 22}
    assert not frame.delete_batch_btn.winfo_manager()


def test_log_switch_and_escape_during_batch(app):
    app._handle_delete_batch_progress(("delete_batch_progress", 1, 3, 11))
    app._toggle_log()
    app.root.update()
    assert app._deletion_bar.winfo_ismapped() and app._log_visible
    uiapp.scan_paused.set()
    app._on_escape()
    assert uiapp.scan_stop_requested.is_set() and not uiapp.scan_paused.is_set()
    assert app._log_visible
    assert "Останавливаю" in app._deletion_status.cget("text")
    app._handle_delete_batch_done(("delete_batch_done", 1, [11, 22, 33], True))
    assert not app._operation_running and not app._deletion_bar.winfo_manager()
    app._on_escape()
    assert app._active_section == "chats"


def test_new_account_does_not_inherit_results(app):
    p = Place(11, "Закрытый чат", "Группа", [(1, "Тест", "2026-01-02 12:00")])
    app.places = [p]
    app.places_frame.set_places([p])
    app.places_frame._toggle_visible()
    app.export_frame.set_dialogs([p])
    app.export_frame.selected_ids.add(11)
    app._open_place(p)
    app._toggle_log()
    app._clear_previous_account()
    app._toggle_log()
    assert app._active_section == "chats"
    assert not app.places and not app.places_frame._selected_chat_ids
    assert not app.export_frame.selected_ids and app.posts_frame.current_place is None


def test_delete_result_cannot_remove_same_id_in_another_chat(app):
    one, two = [Place(i, str(i), "Группа", [(1, "Сообщение", "")]) for i in (11, 22)]
    app.places = [one, two]
    app._open_place(two)
    app._handle_delete_done(("delete_done", 11, [1], False))
    assert app.places == [two] and len(two.messages) == 1


def test_saved_preference_updates_export_immediately(app, monkeypatch):
    monkeypatch.setattr(app, "_start_worker", Mock())
    monkeypatch.setattr(app, "_load_and_show_cache", Mock())
    before = app.settings_frame.export_media_var.get()
    try:
        app.settings_frame.export_media_var.set(False)
        app._on_settings_saved()
        assert not app.export_frame.get_export_options()["include_media"]
    finally:
        app.settings_frame.export_media_var.set(before)
        app._on_settings_saved()


def test_stopped_export_is_not_announced_as_complete(app):
    app._handle_export_done(("export_done", "Учебная копия", {"total_messages": 7}, True))
    assert app.export_frame.status_label.cget("text").startswith("Экспорт остановлен")
    assert app.places_frame.status_label.cget("text").startswith("Экспорт остановлен")


def test_account_commands_fit_and_collapse(app):
    bar = app.sidebar
    app.root.geometry("1180x680")
    bar.manage_btn.invoke()
    try:
        app.root.update()
        assert bar.options.winfo_ismapped()
        assert bar.bottom.winfo_y() + bar.bottom.winfo_height() <= bar.winfo_height() + 1
    finally:
        if bar._menu_open:
            bar.manage_btn.invoke()
    app.root.update()
    assert not bar.options.winfo_ismapped()
