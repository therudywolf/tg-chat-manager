
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Простой всплывающий tooltip по наведению мыши (Enter/Leave).
"""
import customtkinter as ctk

from ui.theme import INK, SURFACE, font


def bind_tooltip(widget, text: str, delay_ms: int = 500):
    """Показать подсказку text при наведении на widget. delay_ms — задержка перед показом."""
    if not text:
        return
    job = [None]
    tw = [None]

    def show():
        if tw[0] is not None:
            return
        root = widget.winfo_toplevel()
        tw[0] = ctk.CTkToplevel(root, fg_color=INK)
        tw[0].withdraw()
        tw[0].overrideredirect(True)
        tw[0].attributes("-topmost", True)
        lbl = ctk.CTkLabel(
            tw[0], text=text, font=font(13), justify="left",
            fg_color=INK, text_color=SURFACE, corner_radius=0,
            padx=12, pady=8, wraplength=310,
        )
        lbl.pack()
        tw[0].update_idletasks()
        w, h = tw[0].winfo_reqwidth(), tw[0].winfo_reqheight()
        x = root.winfo_pointerx() + 14
        y = root.winfo_pointery() + 14
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        if x + w > screen_w:
            x = screen_w - w - 10
        if y + h > screen_h:
            y = root.winfo_pointery() - h - 10
        tw[0].geometry("+%d+%d" % (x, y))
        tw[0].deiconify()

    def hide():
        if job[0] is not None:
            try:
                widget.after_cancel(job[0])
            except Exception:
                pass
            job[0] = None
        if tw[0] is not None:
            try:
                tw[0].destroy()
            except Exception:
                pass
            tw[0] = None

    def on_enter(e):
        if job[0] is not None:
            try:
                widget.after_cancel(job[0])
            except Exception:
                pass
        try:
            job[0] = widget.after(delay_ms, show)
        except Exception:
            pass

    def on_leave(e):
        hide()

    def on_destroy(e):
        hide()

    widget.bind("<Enter>", on_enter)
    widget.bind("<Leave>", on_leave)
    widget.bind("<Destroy>", on_destroy)
