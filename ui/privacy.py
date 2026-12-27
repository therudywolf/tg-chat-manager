# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Режим демонстрации скрывает персональные данные в интерфейсе и журнале."""
from threading import Event

_enabled = Event()


def is_private() -> bool:
    return _enabled.is_set()


def set_private(enabled: bool):
    if enabled:
        _enabled.set()
    else:
        _enabled.clear()


def personal(value, placeholder="Скрыто") -> str:
    return placeholder if is_private() else str(value or "")


def chat_label(title, cid) -> str:
    return "Чат скрыт" if is_private() else str(title or f"Чат {cid}")
