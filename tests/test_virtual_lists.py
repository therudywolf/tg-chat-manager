# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Окно строк, прокрутка до конца, масштаб и переиспользование без запуска Tk."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("customtkinter")
from ui.virtual_list import VirtualList, saved_position, window_ranges


def fake_window(changed, create, update, size=6):
    """Настоящий VirtualList с заменой только Tk и геометрии Canvas на вымышленные."""
    window = object.__new__(VirtualList)
    window.items, window.rows = [], {}
    window._visible = range(0)
    window._step = 48
    window._changed = changed
    window._create = create
    window._update_row = update
    window._create_window_id = 1
    window._scrollbar = Mock()
    window.winfo_children = lambda: list(window.rows.values())
    window.grid = window.grid_forget = Mock()
    canvas = window._parent_canvas = Mock()
    canvas.top = 0
    canvas.winfo_height.return_value = window._step * size
    canvas.canvasy.side_effect = lambda _: canvas.top

    def scroll(fraction):
        full = len(window.items) * window._step
        canvas.top = max(0, min(round(fraction * full), full - canvas.winfo_height()))

    canvas.yview_moveto.side_effect = scroll
    return window


def fake_row(*_):
    return SimpleNamespace(tk=Mock(), _w="row", _options=lambda *_: (), destroy=Mock(),
                           var=Mock(), when=Mock(), preview=Mock(), configure=Mock(), set_checked=Mock())


@pytest.mark.parametrize("scale", [0.8, 1, 1.25, 1.5, 2])
@pytest.mark.parametrize("step", [48, 64])
def test_scroll_to_last_row_at_scale_and_minimum_height(scale, step):
    window = fake_window(Mock(), fake_row, lambda row, item: setattr(row, "value", item))
    window._step = round(step * scale)
    height = round(137 * scale)
    window._parent_canvas.winfo_height.return_value = height
    window.set_items(range(100_001))
    assert window.visible_items()[0] == 0
    for fraction in (0.01, 0.5, 0.99, 1):
        window._parent_canvas.yview_moveto(fraction)
        window._scrolled(fraction, 1)
        assert len(window.rows) <= height // window._step + 5
        assert all(i == row.value for i, row in window.rows.items())
    assert window.visible_items()[-1] == 100_000
    assert window.rows[100_000].value == 100_000
    window.set_items([], 700)
    assert not window.rows and not window.visible_items()


def test_recycles_rows_and_excludes_buffer():
    window = fake_window(Mock(), fake_row, lambda row, item: setattr(row, "value", item))
    window.set_items(range(1000), 400)
    old = {id(row) for row in window.rows.values()}
    assert list(window.visible_items()) == list(range(400, 406))
    assert set(window.rows) == set(range(398, 408))
    window._parent_canvas.yview_moveto(.7)
    window._scrolled(.7, .706)
    assert {id(row) for row in window.rows.values()} == old
    assert list(window.visible_items()) == list(range(700, 706))
    assert window.position() == 700
    assert window_ranges(20, 64, 33, 128)[0] == range(1, 3)


def test_window_follows_first_layout_and_pending_scroll_before_select():
    window = fake_window(Mock(), fake_row, lambda row, item: setattr(row, "value", item))
    canvas = window._parent_canvas
    canvas.winfo_height.return_value = 1
    canvas.update_idletasks.side_effect = lambda: setattr(canvas.winfo_height, "return_value", 137)
    window.set_items(range(603))
    window.sync_window()
    assert list(window.visible_items()) == [0, 1, 2]
    canvas.yview_moveto(1)
    window.sync_window()
    assert list(window.visible_items()) == [600, 601, 602]
    window.set_items(window.items, window.position())
    assert window.visible_items()[-1] == 602


@pytest.mark.parametrize("value", [True, -1, 0.5, "12", None, {}, []])
def test_bad_position(value):
    assert saved_position({"position": value}) == 0
