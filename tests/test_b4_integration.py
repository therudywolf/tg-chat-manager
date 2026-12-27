# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Диспетчер, результаты, изоляция профилей и показ экрана. Только заглушки."""
from queue import Queue
from threading import Event
from unittest.mock import Mock

import pytest

pytest.importorskip("customtkinter")
from core import Place, new_delete_report
from ui import app as desktop
from ui import places_frame, posts_frame, export_frame, members_frame, privacy
from ui.messages import DeleteBatchDoneMsg, ExportDoneMsg, ScanDoneMsg
from ui.operations import OperationGate
from ui.results import Outcome
from ui.window_state import fit_display, fit_geometry, read_window, save_window


@pytest.fixture
def app(gui_app, monkeypatch, tmp_path):
    for name in ("scan_paused", "scan_stop_requested", "request_queue"):
        obj = Queue() if name == "request_queue" else Event()
        for module in (desktop, places_frame, posts_frame, export_frame, members_frame):
            monkeypatch.setattr(module, name, obj, raising=False)
    monkeypatch.setattr(desktop, "_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(desktop, "load_places_from_cache", lambda _: None)
    monkeypatch.setattr(desktop, "save_places_to_cache", Mock())
    monkeypatch.setattr(places_frame, "messagebox", Mock())
    monkeypatch.setattr(export_frame, "messagebox", Mock())
    gui_app._operation_running = False
    gui_app._deleting = False
    gui_app._pending_switch_session = None
    gui_app._view_owner = desktop.get_current_session()
    gui_app._views = {}
    privacy.set_private(False)
    gui_app._show_places()
    gui_app.root.update()
    try:
        yield gui_app
    finally:
        if gui_app._deleting:
            gui_app._finish_deletion()
        gui_app._operation_running = False
        privacy.set_private(False)
        gui_app._clear_previous_account()
        gui_app._refresh_privacy()
        gui_app._show_members()
        gui_app.root.update()


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 1.75, 2])
def test_work_area_limits(scale):
    fitted, w, h = fit_display(1366, 768 - round(40*scale), scale)
    assert fitted <= scale
    assert w >= 1180 and h >= 680
    assert round(fitted*w) + round(18*scale) <= 1366
    assert round(fitted*h) + round(42*scale) <= 768 - round(40*scale)
    assert fit_geometry("1920x1080+200+100", (w, h)) == f"{w}x{h}"


def test_gate_rejects_conflict_and_stale_completion():
    pause, stop = Event(), Event()
    gate = OperationGate()
    assert gate.begin("delete", pause, stop)
    pause.set()
    assert not gate.begin("scan", pause, stop) and pause.is_set()
    gate.cancel(pause, stop)
    assert stop.is_set() and not pause.is_set()
    assert not gate.finish("scan") and gate.active == "delete"
    assert not gate.begin("export", pause, stop) and stop.is_set()
    assert gate.finish("delete") and stop.is_set()
    assert gate.begin("scan", pause, stop) and not stop.is_set()


@pytest.mark.parametrize("pause_only", [True, False])
def test_export_and_members_cannot_restart_deletion(app, pause_only):
    assert app._begin_deletion()
    desktop.scan_paused.set()
    if not pause_only:
        app._on_escape()
    app._show_export()
    app.export_frame._load_dialogs()
    app._on_load_export_dialogs(True, True, True)
    app._show_members()
    app._on_find_user_chats(77, False, True, False)
    app._on_remove_user_from_chats(77, [(41, "Учебный чат")], True)
    app._show_places()
    app.places_frame._start_scan()
    assert desktop.request_queue.empty()
    assert desktop.scan_stop_requested.is_set() is (not pause_only)
    assert desktop.scan_paused.is_set() is pause_only
    assert app._gate.active == "delete"


def test_stopped_deletion_keeps_unconfirmed_and_untouched_chats(app, monkeypatch):
    chats = [Place(i, str(i), "Группа", [(1, "A", ""), (2, "B", "")]) for i in [11, 22, 33]]
    cached = [Place(p.chat_id, p.title, p.type_str, list(p.messages)) for p in chats]
    monkeypatch.setattr(desktop, "load_places_from_cache", lambda _: cached)
    app.places = chats
    app.places_frame.set_places(chats)
    app._open_place(chats[0])
    report = new_delete_report()
    report.update(deleted_map={11: [1]}, attempted_chat_ids=[11], unverified=1)
    assert app._begin_deletion()
    app._handle_delete_batch_done(DeleteBatchDoneMsg(1, [11, 22, 33], True, report))
    assert [[m[0] for m in p.messages] for p in app.places] == [[2], [1, 2], [1, 2]]
    assert desktop.save_places_to_cache.call_args.args[0] == app.places
    assert not app._operation_running
    outcome = app.log_frame.history[0]
    assert outcome.stopped and outcome.unverified == 1 and outcome.done == 1
    assert "Не начато: 2" in outcome.note


def test_legacy_count_cannot_clear_screen(app):
    app.places = [Place(11, "Тест", "Группа", [(4, "Тест", "")])]
    app._handle_delete_all_no_scan_done(("delete_all_no_scan_done", 11, 1, False))
    assert len(app.places[0].messages) == 1
    outcome = app.log_frame.history[0]
    assert outcome.done == 0 and outcome.unverified == 1


def test_log_and_profile_boundaries(app):
    app._append_log("SECRET_NAME 8800")
    app.log_frame.add(Outcome("Сканирование", 3, "Чатов"))
    app._toggle_privacy()
    assert privacy.is_private() and not app._begin_deletion()
    app._append_log("ANOTHER_SECRET")
    assert "SECRET" not in app.log_text.get("1.0", "end")
    assert read_window(app._geometry_config_path())["privacy"]
    app._toggle_privacy()
    assert not privacy.is_private()
    app._clear_previous_account()
    assert not app.log_frame.history and "SECRET" not in app.log_text.get("1.0", "end")


def test_view_recovery_does_not_restore_marks_or_cross_accounts(app):
    p = Place(441, "Тест", "Группа", [(i, f"макет {i}", "") for i in range(5000)])
    app.places = [p]
    app.places_frame.set_places([p])
    app.places_frame.search_var.set("Тест")
    app.places_frame._toggle_visible()
    app._open_place(p)
    app.posts_frame.set_place(p, query="макет", position=3500)
    app.root.update()
    app._save_window_geometry()
    saved = read_window(app._geometry_config_path())["views"]
    assert saved["test_session"]["posts"]["position"] >= 3499
    app._clear_previous_account()
    app.places = [p]
    app.places_frame.set_places([p])
    app._view_owner = "someone_else"
    app._restore_view()
    assert not app.posts_frame.current_place
    app._view_owner = "test_session"
    app._views = saved
    app._restore_view()
    app.root.update()
    assert app.posts_frame.current_place.chat_id == 441
    assert app.posts_frame.posts_search_var.get() == "макет"
    assert app.posts_frame.scroll.position() >= 3499
    assert not app.places_frame._selected_chat_ids and not app.posts_frame._selected_ids
    assert len(app.posts_frame.scroll.rows) < 40


def test_export_result_has_partial_and_failed_counts(app):
    app._pending_count = 4
    app._handle_export_done(ExportDoneMsg("demo", {"chats": [{"status": "ok"}, {"status": "error"}]}, True))
    outcome = app.log_frame.history[0]
    assert (outcome.done, outcome.failed, outcome.skipped, outcome.stopped) == (1, 1, 2, True)
    app._handle_scan_done(ScanDoneMsg([], False, "test_session"))
    assert app.log_frame.history[0].action == "Сканирование"


def test_window_state_legacy_and_corrupt(tmp_path):
    path = tmp_path / "window_state.json"
    path.write_text('{"geometry":"1280x800","extra":3}', encoding="utf-8")
    save_window(path, "1180x680", {}, False)
    assert read_window(path)["extra"] == 3
    path.write_text("{", encoding="utf-8")
    assert read_window(path) == {}



def test_private_restart_can_recover_saved_filters(app, monkeypatch):
    chat = Place(75, "Маяк", "Группа", [(1, "Макет", "")])
    app.places = [chat]
    app.places_frame.set_places([chat])
    app._views = {app._view_owner: {"chats": {"sort": "Сначала новые", "query": "Маяк", "section": "groups"},
                                    "section": "chats"}}
    app._restore_on_reveal = True
    privacy.set_private(True)
    app._refresh_privacy()
    app._toggle_privacy()
    assert app.places_frame.search_var.get() == "Маяк"
    assert app.places_frame.sort_var.get() == "Сначала новые"
    app._clear_previous_account()
    assert app.places_frame.sort_var.get() == "По названию"
    assert not app.places_frame.search_var.get()


def test_no_worker_no_switch_deadlock(app, monkeypatch):
    monkeypatch.setattr(desktop, "get_api_id", lambda: None)
    monkeypatch.setattr(app, "_worker_started", False)
    app._on_switch_account("demo_other")
    assert app._active_section == "settings"
    assert not app._operation_running and not app._pending_switch_session
    assert desktop.request_queue.empty()


def test_switch_confirmation_never_loads_another_cache(app, monkeypatch):
    lookup = Mock(return_value=None)
    monkeypatch.setattr(desktop, "load_places_from_cache", lookup)
    app._gate.active = "switch"
    app._pending_switch_session = "demo_other"
    app._handle_switch_account_done(("switch_account_done", "demo_other"))
    assert app._view_owner == desktop.get_current_session()
    assert not app._operation_running and not app._pending_switch_session
    lookup.assert_not_called()
    app._view_owner = "demo_other"
    assert app._begin_deletion() is False


def test_legacy_config_write_denied_preserves_original(monkeypatch, tmp_path):
    import core

    config = {"current_session": "demo_a", "accounts": ["demo_a", "demo_b"]}
    monkeypatch.setattr(core, "get_project_root", lambda: str(tmp_path))
    monkeypatch.setattr(core, "_app_config_cache", None)
    core.save_config(config)
    original = (tmp_path / "config.json").read_bytes()
    monkeypatch.setattr(core.os, "replace", Mock(side_effect=PermissionError("read-only")))
    with pytest.raises(OSError):
        core.set_current_session("demo_b")
    assert core.get_current_session() == "demo_a"
    assert (tmp_path / "config.json").read_bytes() == original
    assert not core.remove_account("demo_a")
    assert core.get_current_session() == "demo_a"


async def test_late_avatar_cannot_replace_new_session(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import ui.worker as worker

    account = ["demo_a"]
    monkeypatch.setattr(worker, "_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(worker, "get_current_session", lambda: account[0])
    monkeypatch.setattr(worker, "response_queue", Queue())

    class AvatarClient:
        async def get_chat_photos(self, uid, limit):
            yield SimpleNamespace(file_id="demo")

        async def download_media(self, file_id, file_name):
            from pathlib import Path
            Path(file_name).write_bytes(b"synthetic avatar")
            account[0] = "demo_b"

    await worker._download_avatar(AvatarClient(), "demo_a", 77, {"id": 77})
    assert worker.response_queue.empty()
