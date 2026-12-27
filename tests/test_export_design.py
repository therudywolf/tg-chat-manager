# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Экран экспорта с вымышленными диалогами, без воркера и системного выбора папки."""
from threading import Event
from unittest.mock import Mock

import pytest

pytest.importorskip("customtkinter")

from core import Place
from ui import export_frame, privacy
from ui.list_window import ListWindow, PrivateLabel
from ui.progress_strip import ProgressStrip
from ui.theme import SIDEBAR_WIDTH
from ui.window_state import MIN_HEIGHT, MIN_WIDTH


@pytest.fixture
def frame(gui_root, monkeypatch):
    monkeypatch.setattr(export_frame, "scan_paused", Event())
    monkeypatch.setattr(export_frame, "scan_stop_requested", Event())
    monkeypatch.setattr(export_frame, "messagebox", Mock())
    monkeypatch.setattr(export_frame, "filedialog", Mock())
    widget = export_frame.ExportFrame(gui_root, Mock(), Mock())
    try:
        yield widget
    finally:
        widget.destroy()


def test_search_selection_and_export_all_checked(frame):
    frame.set_dialogs([Place(-1, "Альфа", "Группа", []), Place(-2, "Бета", "Канал", [])])
    frame._on_card_click(frame._cards[0])
    frame.search_var.set(" бЕТА ")
    # Клик раньше отложенной перерисовки должен примениться к новому запросу.
    frame.select_btn.invoke()
    assert frame.selected_ids == {-1, -2}
    assert "Скрыто выбранных: 1" in frame.counter_label.cget("text")
    frame.review_btn.invoke()
    assert [card.place.chat_id for card in frame._cards] == [-1, -2]
    frame.search_var.set("-2")
    frame._apply_filter()
    frame.clear_btn.invoke()
    assert frame.selected_ids == {-1}
    assert not frame._cards
    export_frame.filedialog.askdirectory.return_value = ""
    frame.export_btn.invoke()
    frame.on_export_places.assert_not_called()
    export_frame.filedialog.askdirectory.return_value = "Копии"
    frame.export_btn.invoke()
    frame.on_export_places.assert_called_once_with("Копии", [-1], frame.get_export_options())


def test_visible_limit_does_not_select_unrendered_dialogs(frame, monkeypatch):
    monkeypatch.setattr(export_frame, "VISIBLE_LIMIT", 2)
    frame.append_dialogs(Place(i, f"Чат {i}", "Группа", []) for i in range(1, 4))
    frame.select_btn.invoke()
    assert frame.selected_ids == {1, 2}
    assert "Первые 2 из 3" in frame.counter_label.cget("text")
    frame.search_var.set("Чат 3")
    frame._apply_filter()
    assert [card.place.chat_id for card in frame._cards] == [3]
    assert not frame._cards[0].is_checked


def test_load_after_empty_source_and_select_by_checkbox(frame):
    frame.check_groups.set(False)
    frame.check_channels.set(False)
    frame.check_private.set(False)
    frame.load_btn.invoke()
    frame.on_load_dialogs.assert_not_called()
    frame.check_groups.set(True)
    frame.load_btn.invoke()
    frame.on_load_dialogs.assert_called_once_with(True, False, False)
    frame.append_dialogs([Place(-1, "Команда", "Группа", [])])
    frame.set_loading(False)
    frame._cards[0].mark.toggle()
    frame.review_btn.invoke()
    frame._cards[0].mark.toggle()
    assert not frame.selected_ids and not frame._cards
    assert frame.export_btn.cget("state") == "disabled"


def test_invalid_options_and_cancelled_reload_keep_selection(frame):
    frame.set_dialogs([Place(-1, "Группа", "Группа", [])])
    frame.select_btn.invoke()
    frame.include_media_var.set(True)
    for var in frame.media_type_vars.values():
        var.set(False)
    frame.export_btn.invoke()
    export_frame.messagebox.showwarning.assert_called_once()
    export_frame.filedialog.askdirectory.assert_not_called()
    frame.check_groups.set(True)
    export_frame.messagebox.askyesno.return_value = False
    frame.load_btn.invoke()
    export_frame.messagebox.askyesno.assert_called_once()
    frame.on_load_dialogs.assert_not_called()
    assert frame.selected_ids == {-1}


def test_partial_history_and_stop_during_start(frame):
    frame.set_dialogs([Place(-1, "Альфа", "Группа", [])])
    frame.select_btn.invoke()
    frame.start_export_progress(4, 2)
    assert frame._cards[0].mark.cget("state") == "disabled"
    frame._on_card_click(frame._cards[0])
    assert frame.selected_ids == {-1}
    frame.pause_btn.invoke()
    frame.start_export_progress(4, 2)
    assert export_frame.scan_paused.is_set()
    assert frame.pause_btn.cget("text") == "Продолжить"
    frame.update_export_progress({
        "done_chats": 1, "done_messages": 100, "total_messages": 70, "total_messages_known": False,
    })
    assert frame.export_progress.get() == pytest.approx(0.25)
    frame.update_export_progress({"total_messages": 200, "total_messages_known": True})
    frame.update_export_progress({}, current_title="Бета")
    assert frame.export_progress.get() == pytest.approx(0.5)
    frame.stop_btn.invoke()
    assert export_frame.scan_stop_requested.is_set()
    assert not export_frame.scan_paused.is_set()
    frame.finish_export_progress(stopped=True)
    assert frame.export_progress.get() == pytest.approx(0.5)
    assert "прерван" in frame.progress_detail_label.cget("text")
    assert frame.export_btn.cget("state") == "normal"
    assert frame._cards[0].mark.cget("state") == "normal"


def test_stopped_strip_clears_eta_and_can_restart(gui_root):
    strip = ProgressStrip(gui_root)
    try:
        strip.start("Загрузка", total=4)
        strip.update_progress(done=1, detail="Строка\nчата")
        strip.finish("Остановлено", ok=False)
        assert strip.percent_label.cget("text") == "25%"
        assert "осталось" not in strip.timer_label.cget("text")
        strip.start("Повтор")
        assert strip.percent_label.cget("text") == ""
        assert strip.detail_label.cget("text") == ""
        assert strip.bar.cget("mode") == "indeterminate"
    finally:
        strip.destroy()


@pytest.fixture
def fake_export(monkeypatch):
    """Штатные обработчики без Tk, системных диалогов и воркера."""
    for name in ("scan_paused", "scan_stop_requested"):
        event = Event()
        event.set()
        monkeypatch.setattr(export_frame, name, event)
    monkeypatch.setattr(export_frame, "messagebox", Mock())
    monkeypatch.setattr(export_frame, "filedialog", Mock())
    monkeypatch.setattr(export_frame, "icon", Mock())
    monkeypatch.setattr(export_frame, "set_accent_enabled", Mock())
    widget = object.__new__(export_frame.ExportFrame)
    widget._loading = widget._exporting = widget._review = False
    widget._folder = ""
    widget._search_job = None
    widget._views = {False: ListWindow(), True: ListWindow()}
    widget._cards = []
    widget._matched = 0
    widget._filtered = []
    widget.selected_ids = set()
    widget.dialogs = []
    widget.source_checks = []
    widget._requested_types = None
    widget._source_types = lambda: (True, False, False)
    widget.include_media_var = Mock(get=lambda: False)
    widget.media_type_vars = {}
    for field in ("search_var", "section_var", "pages", "counter_label", "source_hint", "scroll",
                  "reset_btn", "review_btn", "select_btn", "clear_btn", "load_btn", "export_btn",
                  "media_check", "stop_btn", "pause_btn", "progress", "status_label", "destination",
                  "list_area", "empty", "empty_title", "empty_hint", "_hide_export_progress",
                  "_toggle_media_options", "on_load_dialogs", "on_export_places"):
        setattr(widget, field, Mock())
    widget.section_var.get.return_value = "Группы"
    widget.search_var.get.return_value = "чат"
    for var in (widget.search_var, widget.section_var):
        var.set.side_effect = lambda value, v=var: setattr(v.get, "return_value", value)
    widget.scroll._parent_canvas.yview.return_value = (0.25, 0.4)
    widget.pages.restore_scroll.side_effect = ListWindow.restore

    def card(_parent, place, selected, **kw):
        row = Mock(place=place, is_checked=selected)
        row.set_checked.side_effect = lambda value: setattr(row, "is_checked", value)

        def move(item, selected):
            row.place = item
            row.is_checked = selected

        row.set_place.side_effect = move
        return row

    monkeypatch.setattr(export_frame, "ChatCard", card)
    return widget


def test_fake_pages_review_and_hidden_export(fake_export):
    f = fake_export
    f.set_dialogs([Place(i, f"Чат {i:04d} " + "Я" * 250, "Группа") for i in range(527)])
    f._on_card_click(f._cards[0])
    f._go_page(1)
    assert f._cards[0].place.chat_id == export_frame.VISIBLE_LIMIT
    f._go_page(0)
    f.scroll._parent_canvas.yview_moveto.assert_called_with(0.25)
    assert f._cards[0].is_checked
    f._go_page(999)
    assert len(f._cards) <= export_frame.VISIBLE_LIMIT < 400
    assert f._cards[-1].place.chat_id == 526
    f._on_card_click(f._cards[-1])
    f._toggle_review()
    assert [c.place.chat_id for c in f._cards] == [0, 526]
    f._toggle_review()
    assert f.search_var.get() == "чат" and f.section_var.get() == "Группы"
    assert f._cards[-1].place.chat_id == 526
    assert "Скрыто выбранных: 1" in f.counter_label.configure.call_args.kwargs["text"]
    export_frame.messagebox.askyesno.return_value = False
    f._export_selected()
    assert "Скрыто выбранных: 1" in export_frame.messagebox.askyesno.call_args.args[1]
    export_frame.filedialog.askdirectory.assert_not_called()
    export_frame.messagebox.askyesno.return_value = True
    export_frame.filedialog.askdirectory.return_value = "Вымышленная папка"
    f._export_selected()
    assert set(f.on_export_places.call_args.args[1]) == {0, 526}


def test_fake_recheck_after_question_and_folder(fake_export):
    f = fake_export
    f.set_dialogs([Place(1, "Чат", "Группа"), Place(2, "Канал", "Канал")])
    f.selected_ids = {1, 2}
    export_frame.messagebox.askyesno.return_value = True
    f.can_start = Mock(side_effect=[True, False])
    f._load_dialogs()
    assert f.selected_ids == {1, 2} and len(f.dialogs) == 2
    f.on_load_dialogs.assert_not_called()
    f.can_start = Mock(side_effect=[True, False])
    f._export_selected()
    export_frame.filedialog.askdirectory.assert_not_called()
    f.can_start = Mock(side_effect=[True, True, False])
    export_frame.filedialog.askdirectory.return_value = "Папка"
    f._export_selected()
    f.on_export_places.assert_not_called()
    assert not f._folder


def test_fake_load_and_finish_preserve_both_events(fake_export):
    f = fake_export
    f._load_dialogs()
    f.on_load_dialogs.assert_called_once_with(True, False, False)
    assert export_frame.scan_paused.is_set() and export_frame.scan_stop_requested.is_set()
    f.set_loading(False)
    assert export_frame.scan_paused.is_set() and export_frame.scan_stop_requested.is_set()


def test_fake_final_guard_before_reload_preserves_selection(fake_export):
    f = fake_export
    f.set_dialogs([Place(1, "Чат", "Группа")])
    f.selected_ids = {1}
    f.can_start = Mock(side_effect=[True, True, False])
    f._load_dialogs()
    f.on_load_dialogs.assert_not_called()
    assert not f._loading and f.selected_ids == {1} and len(f.dialogs) == 1


def test_fake_private_export_and_late_status(fake_export, monkeypatch):
    f = fake_export
    f.selected_ids = {1}
    monkeypatch.setattr(privacy, "_enabled", Event())
    privacy.set_private(True)
    f._export_selected()
    export_frame.messagebox.showwarning.assert_called_once()
    export_frame.filedialog.askdirectory.assert_not_called()
    f.on_export_places.assert_not_called()
    label = object.__new__(PrivateLabel)
    label._mask = "Скрыто"
    update = Mock()
    monkeypatch.setattr(export_frame.ctk.CTkLabel, "configure", update)
    label.configure(text="Чат 12345 / Вымышленная папка")
    update.assert_called_with(text="Скрыто")
    privacy.set_private(False)
    label.refresh_privacy()
    update.assert_called_with(text="Чат 12345 / Вымышленная папка")


@pytest.mark.parametrize("scale", [0.85, 1, 1.25, 1.5])
def test_fake_minimum_export_width_and_scaled_folder(fake_export, scale):
    f = fake_export
    logical_width = MIN_WIDTH - SIDEBAR_WIDTH - 44
    f._reverse_widget_scaling = lambda width: width / scale
    for label, width, gap in ((f.status_label, logical_width, 4), (f.destination, logical_width - 300, 32)):
        label.winfo_width.return_value = int(width * scale)
        label.cget.return_value = 0
        f._wrap(label)
        assert width - gap - 2 <= label.configure.call_args.kwargs["wraplength"] <= width - gap
    f._folder = "Папка/" * 100
    f._exporting = True
    f._update_destination()
    text = f.destination.configure.call_args.kwargs["text"]
    assert text.startswith("Папка: …") and len(text) <= 75


def test_export_minimum_pager_and_private_review(frame, monkeypatch):
    monkeypatch.setattr(privacy, "_enabled", Event())
    monkeypatch.setattr(export_frame, "VISIBLE_LIMIT", 2)
    frame.configure(width=MIN_WIDTH - SIDEBAR_WIDTH - 44, height=MIN_HEIGHT - 34)
    frame.pack_propagate(False)
    frame.place(x=0, y=0)
    frame.set_dialogs([Place(i, f"Демо {i}" + "Ш" * 250, "Группа") for i in range(3)])
    frame.include_media_var.set(True)
    frame._toggle_media_options()
    frame.search_var.set("Демо")
    frame._apply_filter()
    frame.update_idletasks()
    for btn in (frame.pages.next, frame.select_btn, frame.load_btn, frame.export_btn):
        assert btn.winfo_ismapped() and btn.winfo_width() >= btn.winfo_reqwidth() - 1
    frame.pages.next.invoke()
    assert "3-3 из 3" in frame.pages.range_label.cget("text")
    frame.select_btn.invoke()
    frame.review_btn.invoke()
    frame.start_export_progress(1)
    frame.update_export_progress({}, current_title="Демо")
    privacy.set_private(True)
    frame.refresh_privacy()
    assert frame.search_entry.cget("show")
    assert "Демо" not in frame.progress_detail_label.cget("text")
    assert "Демо" not in frame._cards[0].title.cget("text")
    assert frame.selected_ids == {2} and frame._review
    privacy.set_private(False)
    frame.refresh_privacy()
    frame.finish_export_progress(stopped=True)
    frame.review_btn.invoke()
    assert frame.search_var.get() == "Демо" and frame._cards[0].place.chat_id == 2
