# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Автономная проверка рабочего окна на вымышленных данных без подключения клиента."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_screenshots as demo  # noqa: E402
from ui.window_state import fit_display  # noqa: E402
from ui.privacy import is_private  # noqa: E402

ctk = demo.ctk


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def check_controls(root, name):
    failures = []
    for btn in descendants(root):
        if not isinstance(btn, ctk.CTkButton) or not btn.winfo_viewable():
            continue
        parent = btn.master
        x, width = btn.winfo_x(), btn.winfo_width()
        if x < -1 or x + width > parent.winfo_width() + 2 or width < btn.winfo_reqwidth() - 2:
            failures.append((btn.cget("text"), x, width, btn.winfo_reqwidth(), parent.winfo_width()))
    assert not failures, (name, failures[:5])


def check_workspace(app, w, h, dpi):
    scale, max_w, max_h = fit_display(w, h - round(40*dpi), dpi)
    ctk.set_widget_scaling(scale)
    ctk.set_window_scaling(scale)
    root = app.root
    root.geometry(f"{min(1280,max_w)}x{min(800,max_h)}+0+0")
    demo.settle(root, 0.65)
    assert root.winfo_width() <= w and root.winfo_height() <= h - round(40*dpi)
    for name in ("chats", "posts", "members", "export", "settings", "log"):
        app._navigate(name)
        demo.settle(root, 0.08)
        assert app._screens[name].winfo_viewable(), name
        check_controls(root, name)
    app._show_places()
    app.sidebar.manage_btn.invoke()
    demo.settle(root, 0.1)
    assert app.sidebar.bottom.winfo_y() + app.sidebar.bottom.winfo_height() <= app.sidebar.winfo_height()+1
    app.sidebar.manage_btn.invoke()
    for listing in (app.places_frame.scroll, app.posts_frame.scroll):
        listing._parent_canvas.yview_moveto(1)
        demo.settle(root, 0.08)
        listing.sync_window()
        assert len(listing.rows) < 40 and listing.items[-1] in listing.visible_items()
    print(f"{w}x{h} @ {dpi:.0%}, fit {scale:.1%}, {root.winfo_width()}x{root.winfo_height()} OK", flush=True)


def main():
    demo.seed_config()
    demo.uiapp.App._start_worker = lambda self: None
    app = demo.uiapp.App()
    root = app.root
    try:
        problems = []
        root.report_callback_exception = lambda cls, exc, tb: problems.append((cls.__name__, str(exc)))
        app._show_places()
        app.places = [demo.Place(i, f"Демо {i:06}", "Группа", [(1, "Текст", "2026-01-03 15:10")])
                      for i in range(1, 10002)]
        app.places_frame.set_places(app.places)
        demo.settle(root, 0.2)
        chat = app.places[-1]
        chat.messages = [(i, f"Превью {i}", "2026-01-03 15:10") for i in range(1, 100002)]
        app._open_place(chat)
        app.posts_frame._toggle_panel()
        demo.settle(root, 0.2)
        for screen, variants in (((1366, 768), (1, 1.25, 1.5, 1.75, 2)), ((2880, 1800), (1.25, 1.5, 1.75, 2))):
            for dpi in variants:
                check_workspace(app, *screen, dpi)
        app._toggle_privacy()
        assert is_private()
        app._navigate("posts")
        demo.settle(root, 0.15)
        assert all("Превью" not in row.preview.cget("text") for row in app.posts_frame.scroll.rows.values())
        assert not problems, problems[:3]
        print("10001 chats and 100001 messages, final rows visible, privacy OK")
    finally:
        app._closing = True
        root.destroy()
        demo.shutil.rmtree(demo.WORKDIR, ignore_errors=True)


if __name__ == "__main__":
    start = time.monotonic()
    main()
    print(f"Layout checked in {time.monotonic()-start:.1f} s")
