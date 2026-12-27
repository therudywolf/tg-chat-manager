# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Переходы между режимами и выбор на вымышленных данных без запуска воркера."""
from threading import Event
from unittest.mock import Mock

import pytest

pytest.importorskip("customtkinter")

from core import AdminContact, MemberActionResult, MemberChat, TargetUser
from tests.conftest import FakeConfirm, FakeMessagebox
from ui import admins_dialog, privacy
from ui import members_frame as members
from ui.admins_dialog import AdminsDialog
from ui.list_window import ListWindow
from ui.theme import SIDEBAR_WIDTH
from ui.window_state import MIN_HEIGHT, MIN_WIDTH


@pytest.fixture
def screen(gui_root, monkeypatch):
    def unexpected(*_):
        pytest.fail("Операция не должна была начаться")

    monkeypatch.setattr(members, "messagebox", FakeMessagebox())
    monkeypatch.setattr(members, "confirm_action", FakeConfirm(answer=False))
    frame = members.MembersFrame(gui_root, unexpected, unexpected, unexpected, unexpected, unexpected,
                                 on_unban=unexpected)
    frame.user_var.set("@demo")
    frame.set_user(TargetUser(user_id=101, username="demo"))
    frame.finish_find_chats([
        MemberChat(-1, "Альфа", "Группа", "owner", "member", True, note="можно удалить"),
        MemberChat(-2, "Бета", "Канал", "owner", "member", True, note="можно удалить"),
    ], stopped=False)
    try:
        yield frame
    finally:
        frame.destroy()


def test_selection_outside_filter_is_shown_and_confirmed(screen):
    screen.search_var.set("бета")
    screen._apply_filter()
    assert "Скрыто в выборе: 1" in screen.counter_label.cget("text")
    screen.deselect_btn.invoke()
    assert screen._selected[members.MODE_REMOVE] == {-1}
    screen.remove_btn.invoke()
    assert members.confirm_action.calls[-1]["items"] == ["Альфа"]
    assert members.confirm_action.calls[-1]["ack_text"]
    screen.clear_btn.invoke()
    assert "Скрыто" not in screen.counter_label.cget("text")
    assert screen._rendered_count() == 2


def test_render_limit_is_counted_as_hidden(screen, monkeypatch):
    monkeypatch.setattr(members, "VISIBLE_LIMIT", 1)
    screen._apply_filter()
    assert "Показано 1 из 2" in screen.counter_label.cget("text")
    assert "Скрыто в выборе: 1" in screen.counter_label.cget("text")
    screen.search_var.set("Бета")
    screen.deselect_btn.invoke()
    assert screen._selected[members.MODE_REMOVE] == {-1}


def test_changing_user_locks_previous_selection_and_retry(screen):
    screen._last_action = ("remove", True)
    screen.finish_action("remove", [MemberActionResult(-1, "Альфа", False, "Нет прав")], stopped=False)
    assert screen.retry_btn.winfo_manager()
    screen.user_var.set("@another")
    screen.remove_btn.invoke()
    assert screen.remove_btn.cget("state") == "disabled"
    assert not members.confirm_action.calls
    assert not screen.retry_btn.winfo_manager()
    screen.set_user(TargetUser(user_id=102, username="another"))
    assert not screen._failed
    assert not screen._selected[members.MODE_REMOVE]
    assert not screen.retry_btn.winfo_manager()


def test_unreadable_journal_is_not_an_empty_journal(screen, monkeypatch):
    def fail(_uid):
        raise OSError("журнал недоступен")

    monkeypatch.setattr(members, "pending_bans", fail)
    screen._on_mode_change(members.MODE_UNBAN)
    screen.load_bans_btn.invoke()
    assert "Ошибка чтения" in screen.status_label.cget("text")
    assert screen.unban_btn.cget("state") == "disabled"
    monkeypatch.setattr(members, "pending_bans", lambda _uid: [])
    screen.load_bans_btn.invoke()
    assert "нет" in screen.status_label.cget("text")


def test_admin_search_shows_matching_chat_and_copy_scope(gui_root):
    dialog = AdminsDialog(gui_root, [
        AdminContact(10, first_name="Ира", chats=[(-1, "А" * 100), (-2, "Клуб")]),
        AdminContact(11, first_name="Олег", username="demo", chats=[(-3, "Демо")]),
    ])
    try:
        dialog.search_var.set("клУб")
        assert dialog.counter.cget("text") == "1 из 2"
        assert dialog._rows[0].preview.cget("text") == "Клуб"
        assert "весь список" in dialog.copy_hint.cget("text")
        dialog.search_var.set("@DEMO")
        assert dialog._rows[1].winfo_manager()
        assert not dialog._rows[0].winfo_manager()
        dialog.search_var.set("пусто")
        assert dialog.empty.winfo_manager()
        dialog.clear_btn.invoke()
        assert dialog.counter.cget("text") == "2 из 2"
    finally:
        dialog.destroy()


@pytest.fixture
def fake_members(monkeypatch):
    """Обработчики настоящего экрана с вымышленными данными и заменой виджетов."""
    for name in ("scan_paused", "scan_stop_requested"):
        event = Event()
        event.set()
        monkeypatch.setattr(members, name, event)
    monkeypatch.setattr(privacy, "_enabled", Event())
    monkeypatch.setattr(members, "messagebox", FakeMessagebox())
    monkeypatch.setattr(members, "confirm_action", FakeConfirm())
    f = object.__new__(members.MembersFrame)
    f.mode = members.MODE_REMOVE
    f._views = {mode: ListWindow() for mode in members.MODES}
    f._items = {mode: [] for mode in members.MODES}
    f._selected = {mode: set() for mode in members.MODES}
    f._busy = f._resolving = False
    f._last_action = f._search_job = None
    f._failed = []
    f._resolved_query = "@demo"
    f.target = TargetUser(user_id=101, username="demo")
    f._empty = {}
    f._results = {}
    for field in ("user_var", "section_var", "search_var", "ban_var", "scope_var", "scroll", "pages",
                  "user_entry", "mode_switch", "ban_check", "scope_combo", "clear_user_btn", "find_user_btn",
                  "find_chats_btn", "load_chats_btn", "load_bans_btn", "remove_btn", "add_btn", "unban_btn",
                  "admins_btn", "pause_btn", "stop_btn", "status_label", "progress", "table", "_pack_actions",
                  "_sync_buttons", "on_remove", "on_add", "on_unban", "on_find_chats", "on_find_admins",
                  "on_load_chats", "on_resolve_user", "counter_label", "clear_btn", "select_btn",
                  "deselect_btn", "winfo_toplevel"):
        setattr(f, field, Mock())
    f.user_var.get.return_value = f._resolved_query
    f.ban_var.get.return_value = True
    f.section_var.get.return_value = "Группы"
    f.search_var.get.return_value = "чат"
    f.scope_var.get.return_value = members.SCOPE_DEEP
    f.pages.restore_scroll.side_effect = ListWindow.restore
    f.scroll._parent_canvas.yview.return_value = (0.32, 0.41)
    rows = []
    f.scroll.winfo_children.side_effect = rows.copy

    def build(item):
        row = object.__new__(members.MemberRow)
        row.chat_id = item.chat_id
        row.destroy = lambda: rows.remove(row)
        row.set_checked = lambda _value: None
        rows.append(row)

    f._build_row = build
    f._items[f.mode] = [MemberChat(1, "Чат один", "Группа", can_manage=True), MemberChat(2, "Без прав", "Группа")]
    f._selected[f.mode] = {1}
    f._apply_filter()
    return f


def test_fake_members_pages_and_hidden_confirmation(fake_members):
    f = fake_members
    data = [MemberChat(i, f"Чат {i:04d} " + "Ш" * 250, "Группа", can_manage=True) for i in range(527)]
    f._items[f.mode] = []
    f._selected[f.mode].clear()
    f.finish_find_chats(data, stopped=False)
    f._go_page(999)
    assert f._rendered_count() <= members.VISIBLE_LIMIT < 400
    assert f.scroll.winfo_children()[-1].chat_id == 526
    f._set_visible_checks(False)
    keep = len(data) // members.VISIBLE_LIMIT * members.VISIBLE_LIMIT
    assert f._selected[f.mode] == set(range(keep))
    assert f"Скрыто в выборе: {keep}" in f.counter_label.configure.call_args.kwargs["text"]
    members.confirm_action.answer = False
    f._remove_selected()
    confirm = members.confirm_action.calls[-1]
    assert f"Скрыто в выборе: {keep}" in confirm["note"]
    assert confirm["ack_text"] and len(confirm["items"]) == keep
    f.on_remove.assert_not_called()
    f._go_page(0)
    f.scroll._parent_canvas.yview_moveto.assert_called_with(0.32)
    assert f.search_var.get() == "чат" and f.section_var.get() == "Группы"


@pytest.mark.parametrize("operation", ["_remove_selected", "_add_selected", "_unban_selected",
                                       "_retry_failed", "_find_chats"])
def test_fake_guard_after_member_confirmation(fake_members, operation):
    f = fake_members
    if operation in ("_add_selected", "_unban_selected"):
        f.mode = members.MODE_ADD if operation == "_add_selected" else members.MODE_UNBAN
        f._items[f.mode] = f._items[members.MODE_REMOVE]
        f._selected[f.mode] = {1}
    f._failed = [(1, "Чат один")]
    f._last_action = ("remove", True)
    f.can_start = Mock(side_effect=[True, False])
    getattr(f, operation)()
    assert len(members.confirm_action.calls) == 1
    assert not f._busy and f._failed and f._selected[f.mode] == {1}
    for callback in (f.on_remove, f.on_add, f.on_unban, f.on_find_chats):
        callback.assert_not_called()
    assert members.scan_paused.is_set() and members.scan_stop_requested.is_set()


def test_fake_members_busy_guard_and_preserved_events(fake_members, monkeypatch):
    f = fake_members
    read_bans = Mock()
    monkeypatch.setattr(members, "pending_bans", read_bans)
    f.can_start = lambda: False
    f._resolve_user()
    f._find_chats()
    f._load_chats()
    f._find_admins()
    f.load_pending_bans()
    f._remove_selected()
    assert not members.confirm_action.calls and not f._busy and not f._resolving
    for callback in (f.on_resolve_user, f.on_find_chats, f.on_load_chats, f.on_find_admins, read_bans, f.on_remove):
        callback.assert_not_called()
    f.can_start = lambda: True
    f._remove_selected()
    f.on_remove.assert_called_once_with(101, [(1, "Чат один")], True)
    assert members.scan_paused.is_set() and members.scan_stop_requested.is_set()
    f.set_busy(False)
    assert members.scan_paused.is_set() and members.scan_stop_requested.is_set()
    f._find_admins()
    f.on_find_admins.assert_called_once_with([(2, "Без прав")], 101)
    assert members.scan_paused.is_set() and members.scan_stop_requested.is_set()


def test_fake_last_check_preserves_retry_and_selection(fake_members):
    f = fake_members
    f._failed = [(1, "Чат один")]
    f._last_action = ("remove", True)
    f.can_start = Mock(side_effect=[True, True, False])
    f._retry_failed()
    f.on_remove.assert_not_called()
    assert not f._busy and f._failed == [(1, "Чат один")]
    assert f._selected[f.mode] == {1}
    f.can_start = Mock(side_effect=[True, False])
    f._find_admins()
    assert not f._busy
    f.on_find_admins.assert_not_called()


def test_fake_private_member_actions_admins_and_progress(fake_members, monkeypatch):
    f = fake_members
    privacy.set_private(True)
    f._remove_selected()
    assert not members.confirm_action.calls
    assert "приватный режим" in members.messagebox.calls[-1][-1]
    f.on_remove.assert_not_called()
    f.update_search_progress(1, 2, "Вымышленный чат")
    assert f.progress.update_progress.call_args.kwargs["detail"] == "Скрыто"
    dialog = object.__new__(AdminsDialog)
    dialog._admins = [AdminContact(101, username="demo")]
    dialog.clipboard_clear = Mock()
    row = object.__new__(admins_dialog.AdminRow)
    row.admin = dialog._admins[0]
    monkeypatch.setattr(admins_dialog, "messagebox", FakeMessagebox())
    monkeypatch.setattr(admins_dialog, "open_telegram_link", Mock())
    assert dialog._copy() == ""
    row._open()
    privacy.set_private(False)
    dialog.can_start = row.can_start = lambda: False
    assert dialog._copy() == ""
    row._open()
    dialog.clipboard_clear.assert_not_called()
    admins_dialog.open_telegram_link.assert_not_called()


@pytest.mark.parametrize("scale", [0.85, 1, 1.25, 1.5])
def test_fake_minimum_member_width_and_long_title(fake_members, scale):
    f = fake_members
    f._reverse_widget_scaling = lambda width: width / scale
    label = f.status_label
    width = MIN_WIDTH - SIDEBAR_WIDTH - 44 - 440
    label.winfo_width.return_value = int(width * scale)
    label.cget.return_value = 0
    f._wrap(label)
    assert width - 6 <= label.configure.call_args.kwargs["wraplength"] <= width - 4
    title = members._shorten("Демо\n" + "Ш" * 250, members.TITLE_MAX)
    assert len(title) == members.TITLE_MAX and title.endswith("…") and "\n" not in title


def test_members_minimum_pager_privacy_and_mode_restore(screen, monkeypatch):
    monkeypatch.setattr(privacy, "_enabled", Event())
    monkeypatch.setattr(members, "VISIBLE_LIMIT", 2)
    screen.configure(width=MIN_WIDTH - SIDEBAR_WIDTH - 44, height=MIN_HEIGHT - 34)
    screen.pack_propagate(False)
    screen.place(x=0, y=0)
    screen.set_user(TargetUser(user_id=101, username="demo", first_name="Ш" * 200))
    screen.finish_find_chats([
        MemberChat(i, f"Демо {i}" + "Ш" * 250, "Группа", can_manage=True) for i in range(3)
    ], False)
    screen.section_var.set("Группы")
    screen.search_var.set("Демо")
    screen._apply_filter()
    screen.update_idletasks()
    for btn in (screen.pages.next, screen.deselect_btn, screen.admins_btn, screen.remove_btn):
        assert btn.winfo_ismapped() and btn.winfo_width() >= btn.winfo_reqwidth() - 1
    screen.pages.next.invoke()
    screen._on_mode_change(members.MODE_ADD)
    screen._on_mode_change(members.MODE_REMOVE)
    assert screen.section_var.get() == "Группы" and screen.search_var.get() == "Демо"
    assert screen._rendered_count() == 1 and screen._views[screen.mode].page == 1
    dialog = AdminsDialog(screen.winfo_toplevel(), [AdminContact(99, username="demo", chats=[(2, "Демо")])],
                          target_name="Демо")
    try:
        dialog.search_var.set("Демо")
        privacy.set_private(True)
        screen.refresh_privacy()
        assert screen.user_entry.cget("show") and screen.search_entry.cget("show")
        assert screen.user_label.cget("text") == "Скрыто"
        assert dialog.search_entry.cget("show") and "Демо" not in dialog.heading.cget("text")
        assert "Демо" not in dialog._rows[0].preview.cget("text")
        assert screen._selected[screen.mode] == {0, 1, 2}
        privacy.set_private(False)
        screen.refresh_privacy()
        assert dialog._rows[0].preview.cget("text") == "Демо"
    finally:
        dialog.destroy()
