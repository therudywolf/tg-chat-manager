# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Единственный владелец сигналов рабочего потока. Методы вызываются из потока Tk."""
from dataclasses import dataclass
from threading import Event


@dataclass
class OperationGate:
    active: str = ""

    def begin(self, name: str, pause: Event, stop: Event) -> bool:
        if self.active or not name:
            return False
        self.active = name
        pause.clear()
        stop.clear()
        return True

    def finish(self, name: str) -> bool:
        if self.active and self.active not in (name, "legacy"):
            return False
        self.active = ""
        # Сигнал отмены сохраняется до принятия новой операции.
        return True

    def cancel(self, pause: Event, stop: Event):
        if self.active:
            stop.set()
            pause.clear()
