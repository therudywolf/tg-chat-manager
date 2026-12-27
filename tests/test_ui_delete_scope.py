# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Проверка отбора, экспорта, раскладки и запроса воркеру без Telegram."""
from queue import Queue
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("customtkinter")

from core import Place
from tests.conftest import FakeConfirm, FakeMessagebox
from tests.test_virtual_lists import fake_row, fake_window
from ui import places_frame, posts_frame, privacy


@pytest.fixture
def ui(monkeypatch):
    fake = SimpleNamespace(queue=Queue(), confirm=FakeConfirm(), box=FakeMessagebox(), paused=Event(), stop=Event())
    fake.paused.set()
    fake.stop.set()
    monkeypatch.setattr(places_frame, "scan_paused", fake.paused)
    monkeypatch.setattr(places_frame, "scan_stop_requested", fake.stop)
    for module in (places_frame, posts_frame):
        monkeypatch.setattr(module, "request_queue", fake.queue)
        monkeypatch.setattr(module, "confirm_action", fake.confirm)
        monkeypatch.setattr(module, "messagebox", fake.box)
        monkeypatch.setattr(module, "font", Mock())
        monkeypatch.setattr(module, "ctk", Mock())
    return fake


def var(value):
    field = SimpleNamespace(value=value)
    field.get = lambda: field.value
    field.set = lambda new: setattr(field, "value", new)
    return field


def posts(*rows):
    frame = object.__new__(posts_frame.PostsFrame)
    frame.winfo_toplevel = lambda: None
    frame.current_place = Place(11, "Маяк", "Группа", list(rows))
    frame.date_from_var, frame.date_to_var, frame.posts_search_var = var(""), var(""), var("")
    frame.check_vars = []
    frame._selected_ids = set()
    frame._preview_ids = set()
    frame.scroll = fake_window(frame._viewport_changed, fake_row, frame._update_row)
    frame.search_entry, frame.title_label, frame.subtitle, frame.more_btn = Mock(), Mock(), Mock(), Mock()
    frame.result_label = Mock()
    frame.csv_btn, frame.json_btn, frame.clear_search = Mock(), Mock(), Mock()
    frame.selection, frame.toggle_checks, frame.clear_checks = Mock(), Mock(), Mock()
    frame._expanded = False
    frame._search_job = None
    return frame


def only_confirmation(ui):
    call, = ui.confirm.calls
    assert call["danger"] and not call["ack_text"]
    assert "Безвозвратно" in call["summary"]
    assert call["confirm_text"] == "Удалить"
    return call


@pytest.mark.parametrize("accept", [False, True])
def test_all_here_one_visible_out_of_600(ui, accept):
    frame = posts(*[(i, "Искомое" if i == 599 else "Фон", "2026-01-02 12:00") for i in range(600)])
    frame.posts_search_var = var("искомое")
    frame._refresh_posts_list()
    assert [mid for mid, _ in frame.check_vars] == [599]
    assert "1 из 600" in frame.result_label.configure.call_args.kwargs["text"]
    ui.confirm.answer = accept
    frame._delete_all_here()
    call = only_confirmation(ui)
    assert "600 сообщений" in call["summary"] and "Маяк" in call["summary"]
    assert "скрытые" in call["note"] and "Видно: 1 · скрыто: 599 · всего в работе: 600 сообщений" in call["note"]
    if accept:
        assert ui.queue.get_nowait() == ("delete_here", 11, list(range(600)))
    assert ui.queue.empty()
    assert ui.paused.is_set() and ui.stop.is_set()


@pytest.mark.parametrize("selected, expected", [(True, [2]), (False, [2, 3])])
def test_date_range_inclusive_and_checks(ui, selected, expected):
    frame = posts((1, "До", "2026-01-01 23:59"), (2, "Начало", "2026-01-02 00:00"),
                  (3, "Конец", "2026-01-02 23:59"), (4, "После", "2026-01-03 00:00"))
    frame.date_from_var = frame.date_to_var = var("2026-01-02")
    frame._selected_ids = {1, 2, 4}
    (frame._delete_selected if selected else frame._delete_all_here)()
    call = only_confirmation(ui)
    assert "с 2026-01-02 по 2026-01-02" in call["note"]
    assert ("1 сообщение" if selected else "2 сообщения") in call["summary"]
    assert ui.queue.get_nowait() == ("delete_here", 11, expected)


@pytest.mark.parametrize("start, kind", [("2026-02-30", "warning"), ("2026-02-01", "info")])
def test_invalid_or_empty_period_does_not_delete(ui, start, kind):
    frame = posts((1, "Текст", "2026-01-01 10:00"))
    frame.date_from_var = var(start)
    frame._delete_all_here()
    assert ui.box.kinds() == [kind]
    assert not ui.confirm.calls and ui.queue.empty()


def test_except_current_ignores_filters_and_skips_empty(ui):
    frame = posts((1, "Оставить", "2026-01-01 10:00"))
    frame.date_from_var = var("ошибка")
    frame.posts_search_var = var("ничего")
    others = [Place(i, f"Архив {i}", "Группа", [(1, "Запись", "2026-01-02 00:00")]) for i in range(20, 40)]
    places = [frame.current_place, Place(12, "Пусто", "Группа"), *others]
    frame.all_places_getter = lambda: places
    frame._delete_all_except()
    call = only_confirmation(ui)
    assert "20 сообщений в 20 чатах" in call["summary"] and "Маяк" in call["summary"]
    assert len(call["items"]) == 20 and "Архив 39" in call["items"][-1]
    assert ui.queue.get_nowait() == ("delete_all_except", 11, others)


def test_except_current_freezes_targets_before_prompt(ui, monkeypatch):
    frame = posts((1, "Оставить", ""))
    other = Place(22, "Архив", "Группа", [(2, "Подтверждено", "")])
    places = [frame.current_place, other]
    frame.all_places_getter = lambda: places

    def while_open(*args, **kwargs):
        assert len(kwargs["items"]) == 1
        other.messages.append((3, "После открытия", ""))
        places.append(Place(33, "Новый", "Группа", [(4, "Не подтверждено", "")]))
        return True

    monkeypatch.setattr(posts_frame, "confirm_action", while_open)
    frame._delete_all_except()
    _, excluded, snapshot = ui.queue.get_nowait()
    assert [(p.chat_id, [m[0] for m in p.messages]) for p in snapshot if p.chat_id != excluded] == [(22, [2])]


def test_search_change_invalidates_checks_before_delayed_refresh(ui):
    frame = posts((1, "Старый", ""), (2, "Новый", ""))
    frame._selected_ids = {1}
    frame.posts_search_var = var("Новый")
    frame._search_job = None
    frame.after = Mock(return_value="scheduled")
    frame._schedule_search()
    frame._delete_selected()
    assert not ui.confirm.calls and ui.queue.empty()


def test_no_scan_does_not_claim_a_count_or_apply_dates(ui):
    frame = posts((1, "Запись", "2026-01-01 10:00"))
    frame.date_to_var = var("2025-01-01")
    frame._delete_all_no_scan()
    call = only_confirmation(ui)
    assert "Маяк" in call["summary"]
    assert "заранее неизвестно" in call["note"] and "лимит истории" in call["note"]
    assert ui.queue.get_nowait() == ("delete_all_no_scan", 11)


@pytest.mark.parametrize("start, end", [("2026-1-2", ""), ("", "2026-1-2"), ("2026-01-03", "2026-01-01")])
def test_invalid_period_cannot_expand_deletion(ui, start, end):
    frame = posts((1, "Январь", "2026-01-02 10:00"), (2, "Февраль", "2026-02-01 10:00"))
    frame.date_from_var, frame.date_to_var = var(start), var(end)
    frame._delete_all_here()
    assert ui.box.kinds() == ["warning"]
    assert not ui.confirm.calls and ui.queue.empty()


def test_end_date_only_excludes_unknown_dates(ui):
    frame = posts((1, "Без даты", ""), (2, "Конец", "2026-01-02 23:59"))
    frame.date_to_var = var("2026-01-02")
    frame._delete_all_here()
    assert "1 сообщение" in only_confirmation(ui)["summary"]
    assert ui.queue.get_nowait() == ("delete_here", 11, [2])


def test_change_mode_shows_actual_scope_before_review(ui):
    frame = posts((1, "Виден", "2026-01-01 12:00"), (2, "Скрыт", "2026-01-02 13:15"))
    frame._expanded = True
    frame.period, frame.scope_label, frame.review_btn = Mock(), Mock(), Mock()
    frame._selected_ids = {1}
    frame.date_from_var = var("2026-01-02")
    frame.mode = var(posts_frame.SELECTED)
    frame._sync_scope()
    assert frame.review_btn.configure.call_args.kwargs["state"] == "disabled"
    frame.mode = var(posts_frame.ALL_HERE)
    frame._sync_scope()
    assert frame.review_btn.configure.call_args.kwargs["state"] == "normal"
    assert "1 сообщение" in frame.scope_label.configure.call_args.kwargs["text"]
    frame._review()
    assert ui.queue.get_nowait() == ("delete_here", 11, [2])
    frame.mode = var(posts_frame.NO_SCAN)
    frame._sync_scope()
    frame.period.pack_forget.assert_called_once()
    ui.confirm.answer = False
    frame._review()
    assert "заранее неизвестно" in ui.confirm.calls[-1]["note"]
    assert ui.queue.empty()


@pytest.mark.parametrize("kind", ["csv", "json"])
def test_export_whole_scan_despite_filters_and_selection(ui, monkeypatch, kind):
    frame = posts((1, "Виден", "2026-01-02 10:00"), (2, "Скрыт", "2026-01-01 11:00"))
    frame.posts_search_var = var("виден")
    frame._selected_ids = {1}
    frame.date_from_var = var("2026-01-02")
    choose = Mock(side_effect=["", f"report.{kind}"])
    write = Mock()
    monkeypatch.setattr(posts_frame.filedialog, "asksaveasfilename", choose)
    monkeypatch.setattr(posts_frame, f"export_messages_to_{kind}", write)
    export = getattr(frame, f"_export_messages_{kind}")
    export()
    write.assert_not_called()
    export()
    write.assert_called_once_with(frame.current_place, f"report.{kind}")
    assert len(frame.current_place.messages) == 2 and ui.box.kinds() == ["info"]
    assert not ui.confirm.calls and ui.queue.empty()


def assert_inside(window, *controls):
    for control in controls:
        assert control.winfo_ismapped()
        x = control.winfo_rootx() - window.winfo_rootx()
        y = control.winfo_rooty() - window.winfo_rooty()
        assert x >= 0 and x + control.winfo_width() <= window.winfo_width() + 1
        assert y >= 0 and y + control.winfo_height() <= window.winfo_height() + 1
        assert control.winfo_width() >= control.winfo_reqwidth() - 1


def test_message_actions_fit_at_minimum_size(gui_app):
    from ui.app import MIN_HEIGHT, MIN_WIDTH

    root = gui_app.root
    before = root.geometry()
    frame = gui_app.posts_frame
    previous = frame.current_place
    try:
        root.geometry(f"{MIN_WIDTH}x{MIN_HEIGHT}")
        gui_app._show_places()
        gui_app._open_place(Place(11, "Название " * 14, "Группа", [(1, "Текст", "2026-01-02 12:00")]))
        frame.more_btn.invoke()
        root.update()
        assert frame.review_btn.cget("state") == "disabled"
        frame.toggle_checks.invoke()
        root.update()
        assert frame.review_btn.cget("state") == "normal" and frame.check_vars[0][1].get()
        assert_inside(frame, frame.csv_btn, frame.json_btn, frame.toggle_checks, frame.more_btn,
                      frame.mode, frame.period, frame.review_btn)
        frame.posts_search_var.set("Новый запрос")
        assert not frame.check_vars and frame.review_btn.cget("state") == "disabled"
    finally:
        frame.set_place(previous)
        root.geometry(before)
        gui_app._show_members()
        root.update()


def test_long_confirmation_keeps_cancel_and_ack_visible(gui_root):
    from ui.confirm_dialog import ConfirmDialog

    dialog = ConfirmDialog(gui_root, "Удаление участника", "Длинное имя " * 32,
                           items=[f"Чат {i}" for i in range(501)], note="Условия " * 64, danger=True,
                           ack_text="Понимаю, что это затронет других людей", confirm_text="Удалить и забанить")
    try:
        dialog.geometry("460x410")
        # На Windows Tk повторно отображает модальное окно после установки масштаба монитора.
        mapped = posts_frame.ctk.BooleanVar(master=dialog, value=False)
        dialog.after(350, lambda: mapped.set(True))
        dialog.wait_variable(mapped)
        dialog.update()
        assert_inside(dialog, dialog.ack_check, dialog.cancel_btn, dialog.confirm_btn)
        assert dialog.confirm_btn.cget("state") == "disabled"
        assert dialog.scroll.winfo_ismapped() and "Чат 500" in dialog.scroll.get("1.0", "end-1c")
    finally:
        dialog.cancel_btn.invoke()
    assert not dialog.result


def chat_list(monkeypatch, places):
    frame = object.__new__(places_frame.PlacesFrame)
    frame.winfo_toplevel = lambda: None
    frame.on_open_place = None
    frame.places = places
    frame._selected_chat_ids = {p.chat_id for p in places}
    frame.current_section = "all"
    frame.search_var = var("")
    frame.sort_var = var("По названию")
    frame._selected_place = None
    frame.scroll = fake_window(frame._update_counter, fake_row, lambda row, place: setattr(row, "place", place))
    frame.counter_label = Mock()
    frame._bottom = Mock()
    frame._search_job = None
    frame._update_section_buttons = Mock()
    frame._scanning = False
    frame.view_checked = var(False)
    for attr in ("select_btn", "reset_selection_btn", "open_btn", "selection_hint", "delete_batch_btn", "export_chats_btn"):
        setattr(frame, attr, Mock())
    return frame


def test_counter_tracks_window_through_last_chat(ui, monkeypatch):
    frame = chat_list(monkeypatch, [Place(i, f"Остров {i:03}", "Группа") for i in range(401)])
    frame._apply_sort_filter()
    counter = frame.counter_label.configure.call_args.kwargs["text"]
    assert "видно: 6" in counter and "из них скрыто: 395" in counter
    frame._set_visible_checks(False)
    assert frame._selected_chat_ids == set(range(6, 401))
    frame._clear_selection()
    frame.scroll._parent_canvas.yview_moveto(1)
    frame.scroll._scrolled(.98, 1)
    assert frame._visible_chat_ids() == set(range(395, 401))
    frame._on_card_check(400, True)
    frame.scroll._parent_canvas.yview_moveto(0)
    frame.scroll._scrolled(0, .02)
    frame._set_visible_checks(False)
    frame._delete_in_selected_places()
    assert only_confirmation(ui)["items"] == ["[скрыт] Остров 400 (ID 400)"]
    assert ui.queue.get_nowait() == ("delete_in_places", [400])
    assert ui.paused.is_set() and ui.stop.is_set()


@pytest.mark.parametrize("accept", [False, True])
def test_batch_includes_hidden_selection_in_one_dialog(ui, monkeypatch, accept):
    places = [Place(1, "Маяк", "Группа")] + [Place(i, f"Остров {i}", "Личный") for i in range(2, 203)]
    frame = chat_list(monkeypatch, places)
    frame.search_var = var("маяк")
    frame._apply_sort_filter()
    assert "из них скрыто: 201" in frame.counter_label.configure.call_args.kwargs["text"]
    frame._set_visible_checks(False)
    assert frame._selected_chat_ids == set(range(2, 203))
    frame._set_visible_checks(True)
    ui.confirm.answer = accept
    frame._delete_in_selected_places()
    call = only_confirmation(ui)
    assert "202 чатах" in call["summary"] and "выбранных: 201" in call["summary"]
    assert "лимит истории" in call["note"] and "заранее неизвестно" in call["note"]
    assert len(call["items"]) == 202
    assert "Маяк (ID 1)" in call["items"] and "[скрыт] Остров 202 (ID 202)" in call["items"]
    if accept:
        action, ids = ui.queue.get_nowait()
        assert action == "delete_in_places" and set(ids) == set(range(1, 203))
    assert ui.queue.empty()


@pytest.mark.parametrize("kind", ["selected", "all_here", "all_except", "all_no_scan", "batch"])
@pytest.mark.parametrize("blocked", ["before", "after", "callback"])
def test_gate_veto_preserves_events(ui, monkeypatch, kind, blocked):
    frame = posts((1, "Текст", ""))
    frame._selected_ids = {1}
    frame.all_places_getter = lambda: [frame.current_place, Place(22, "Лес", "Канал", [(2, "Два", "")])]
    if kind == "batch":
        frame = chat_list(monkeypatch, [frame.current_place])
        frame._apply_sort_filter()
        action = frame._delete_in_selected_places
    else:
        action = getattr(frame, "_delete_" + kind)
    frame.can_start = lambda: blocked != "before" and not (blocked == "after" and ui.confirm.calls)
    frame.on_delete_start = Mock(return_value=False)
    action()
    assert len(ui.confirm.calls) == (0 if blocked == "before" else 1)
    assert frame.on_delete_start.call_count == int(blocked == "callback")
    assert ui.queue.empty() and ui.stop.is_set() and ui.paused.is_set()


def test_private_blocks_all_deletes_and_exports(ui, monkeypatch):
    frame = posts((1, "Текст", ""))
    frame._selected_ids = {1}
    chats = chat_list(monkeypatch, [frame.current_place])
    dialogs = Mock()
    monkeypatch.setattr(places_frame, "filedialog", dialogs)
    monkeypatch.setattr(posts_frame, "filedialog", dialogs)
    monkeypatch.setattr(privacy, "_enabled", Event())
    privacy.set_private(True)
    for action in (frame._delete_selected, frame._delete_all_here, frame._delete_all_except, frame._delete_all_no_scan,
                   chats._delete_in_selected_places, chats._export_selected_places, chats._export_csv,
                   chats._export_json, frame._export_messages_csv, frame._export_messages_json):
        action()
    assert len(ui.box.calls) == 10 and all("Приватный режим" in c for c in ui.box.calls)
    assert not dialogs.mock_calls and not ui.confirm.calls and ui.queue.empty()


def test_privacy_refresh_masks_recycled_rows_and_long_title(ui, monkeypatch):
    monkeypatch.setattr(privacy, "_enabled", Event())
    frame = posts(*[(i, f"Номер {i}", "2026-03-04 10:00") for i in range(600)])
    frame.current_place.title = "Пример\n" * 100
    frame.posts_search_var.set("Номер")
    frame._refresh_posts_list()
    frame._selected_ids.add(0)
    privacy.set_private(True)
    frame.refresh_privacy()
    frame.scroll._parent_canvas.yview_moveto(1)
    frame.scroll._scrolled(.99, 1)
    assert frame.title_label.configure.call_args.kwargs["text"] == "Чат скрыт"
    assert frame.subtitle.configure.call_args.kwargs["text"] == "Приватный режим"
    assert frame.search_entry.configure.call_args.kwargs["show"]
    assert all(r.preview.configure.call_args.kwargs["text"] == "Скрыто" for r in frame.scroll.rows.values())
    privacy.set_private(False)
    frame.refresh_privacy()
    assert frame._selected_ids == {0} and frame.posts_search_var.get() == "Номер"
    assert frame.scroll.rows[599].preview.configure.call_args.kwargs["text"] == "Номер 599"
    subtitle = frame.subtitle.configure.call_args.kwargs["text"]
    assert "Пример" in subtitle and "ID 11" in subtitle and len(subtitle) < 110 and "\n" not in subtitle


@pytest.mark.parametrize("accept", [False, True])
def test_scan_callback_before_side_effects_and_no_event_reset(ui, monkeypatch, accept):
    frame = chat_list(monkeypatch, [])
    frame._checks = [var(True)]
    frame.check_groups, frame.check_channels, frame.check_private = var(True), var(False), var(False)
    frame.depth_options, frame.depth_var = [("10", 10)], var("10")
    frame.status_label, frame.set_scanning = Mock(), Mock()
    save = Mock()
    monkeypatch.setattr(places_frame, "get_api_config", dict)
    monkeypatch.setattr(places_frame, "save_api_config", save)
    monkeypatch.setattr(places_frame, "get_current_session", lambda: "fake")

    def start():
        assert ui.queue.empty() and not save.called and not frame.set_scanning.called
        return accept

    frame.on_start_scan = start
    frame._start_scan()
    assert save.called == frame.set_scanning.called == accept
    if accept:
        assert ui.queue.get_nowait() == ("scan", True, False, False, ui.paused, 10, ui.stop)
    assert ui.queue.empty() and ui.stop.is_set() and ui.paused.is_set()


def test_view_state_restores_only_matching_chat_and_never_selection(ui, monkeypatch):
    frame = posts(*[(i, "Искомое", "") for i in range(800)])
    frame.posts_search_var.set("иск")
    frame._refresh_posts_list(position=623)
    frame._toggle_visible()
    assert frame._selected_ids == set(range(623, 629))
    state = frame.view_state()
    assert state == {"query": "иск", "position": 623, "chat_id": 11}
    frame.restore_view(state)
    assert frame.scroll.position() == 623 and not frame._selected_ids
    frame.set_place(Place(12, "Другой", "Группа", [(1, "Другой", "")]))
    frame.restore_view(state)
    assert frame.current_place.chat_id == 12 and frame.posts_search_var.get() == ""
    frame.set_place(None)
    frame.restore_view(state)
    assert frame.current_place is None

    chats = chat_list(monkeypatch, [Place(i, f"Чат {i}", "Группа") for i in range(800)])
    chats.current_section = "groups"
    chats.search_var.set("чат")
    chats.sort_var.set("Сначала новые")
    chats._apply_sort_filter(position=524)
    state = chats.view_state()
    chats._reset_filters()
    chats.restore_view(state)
    assert chats.view_state() == {"query": "чат", "sort": "Сначала новые", "section": "groups", "position": 524}
    assert not chats._selected_chat_ids and not chats.view_checked.get()


def test_selected_ids_survive_scrolling_and_do_not_expand_during_confirmation(ui, monkeypatch):
    frame = posts(*[(i, "Сообщение", "") for i in range(700)])
    frame._refresh_posts_list()
    frame._toggle_visible()
    frame.scroll._parent_canvas.yview_moveto(1)
    frame.scroll._scrolled(.99, 1)
    frame._toggle_visible()
    frame._toggle_visible()
    assert frame._selected_ids == set(range(6))

    def confirm(*args, **kwargs):
        assert "Видно: 0 · скрыто: 6 · всего в работе: 6 сообщений" in kwargs["note"]
        frame._toggle_visible()
        return True

    monkeypatch.setattr(posts_frame, "confirm_action", confirm)
    frame._delete_selected()
    assert ui.queue.get_nowait() == ("delete_here", 11, list(range(6)))


def test_save_dialog_rechecks_gate(ui, monkeypatch):
    frame = posts((1, "Текст", ""))
    save = Mock(return_value="fake.csv")
    write = Mock()
    monkeypatch.setattr(posts_frame.filedialog, "asksaveasfilename", save)
    frame.can_start = lambda: not save.called
    frame._export_messages("CSV", write)
    save.assert_called_once()
    write.assert_not_called()


def test_scrolling_with_panel_open_uses_preview_then_rechecks_before_delete(ui):
    frame = posts(*[(i, "Пример", "2026-02-02") for i in range(600)])
    frame._refresh_posts_list()
    frame._expanded = True
    frame.period, frame.scope_label, frame.review_btn = Mock(), Mock(), Mock()
    frame.mode = var(posts_frame.SELECTED)
    frame._messages_in_date_range = Mock(wraps=frame._messages_in_date_range)
    frame._toggle_visible()
    assert "Видно: 6 · скрыто: 0" in frame.scope_label.configure.call_args.kwargs["text"]
    frame.scroll._parent_canvas.yview_moveto(1)
    frame.scroll._scrolled(.99, 1)
    assert "Видно: 0 · скрыто: 6" in frame.scope_label.configure.call_args.kwargs["text"]
    assert frame._messages_in_date_range.call_count == 1
    frame._review()
    assert frame._messages_in_date_range.call_count == 2
    assert ui.queue.get_nowait() == ("delete_here", 11, list(range(6)))
    frame._clear_selection()
    assert not frame._selected_ids and frame.review_btn.configure.call_args.kwargs["state"] == "disabled"


def test_changed_chat_source_cannot_receive_old_batch(ui, monkeypatch):
    chats = chat_list(monkeypatch, [Place(1, "Один", "Группа")])
    chats._apply_sort_filter()

    def switch_source(*args, **kwargs):
        chats.set_places([Place(1, "Другой", "Группа")])
        return True

    monkeypatch.setattr(places_frame, "confirm_action", switch_source)
    chats._delete_in_selected_places()
    assert ui.queue.empty() and ui.stop.is_set() and ui.paused.is_set()


def test_manual_pause_resume_stop_and_finish(ui, monkeypatch):
    frame = chat_list(monkeypatch, [Place(1, "Один", "Группа")])
    frame._scanning, frame._paused = True, True
    frame.pause_btn, frame.stop_btn, frame.status_label = Mock(), Mock(), Mock()
    frame._run_tools, frame._scan_tools, frame.scan_btn, frame.progress = Mock(), Mock(), Mock(), Mock()
    frame._toggle_pause()
    assert not ui.paused.is_set() and ui.stop.is_set()
    frame._toggle_pause()
    assert ui.paused.is_set()
    frame._stop_scan()
    assert ui.stop.is_set() and not ui.paused.is_set()
    ui.paused.set()
    frame.set_scanning(False)
    assert ui.stop.is_set() and ui.paused.is_set()


def test_mask_chat_card_status_and_search_without_model_changes(ui, monkeypatch):
    from ui.chat_card import ChatCard

    monkeypatch.setattr(privacy, "_enabled", Event())
    card = object.__new__(ChatCard)
    card._compact = False
    for field in ("avatar", "monogram", "title", "kind", "sub", "date", "count"):
        setattr(card, field, Mock())
    item = card.place = Place(123456, "Маяк " * 80, "Группа", [(1, "Номер +70000000000", "2026-03-01")])
    label = object.__new__(places_frame._StatusLabel)
    configured = Mock()
    monkeypatch.setattr(places_frame._StatusLabel.__bases__[0], "configure", configured)
    frame = chat_list(monkeypatch, [item])
    frame.scroll.rows[0] = card
    frame.search_entry, frame.status_label = Mock(), label
    frame.search_var.set("Маяк")
    label.configure(text="Маяк 123456")
    privacy.set_private(True)
    frame.refresh_privacy()
    assert frame.search_entry.configure.call_args.kwargs["show"]
    assert "Маяк" not in configured.call_args.kwargs["text"]
    assert card.title.configure.call_args.kwargs["text"] == "Чат скрыт"
    assert card.sub.configure.call_args.kwargs["text"] == "Скрыто"
    assert card.monogram.configure.call_args.kwargs["text"] == "#"
    label.configure(text="E:/fake/123456")
    assert "123456" not in configured.call_args.kwargs["text"]
    privacy.set_private(False)
    frame.refresh_privacy()
    assert configured.call_args.kwargs["text"] == "E:/fake/123456"
    assert frame.search_var.get() == "Маяк" and card.place is item
    assert card.title.configure.call_args.kwargs["text"].endswith("…")
    assert card.sub.configure.call_args.kwargs["text"] == item.messages[0][1]
