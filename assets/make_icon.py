# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Generate the desktop and tray icons with python assets/make_icon.py."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ui.brand import folder_mark  # noqa: E402


def build():
    image = folder_mark(256)
    image.save(HERE / "icon.png")
    sizes = [(n, n) for n in (16, 24, 32, 48, 64, 128, 256)]
    image.save(HERE / "icon.ico", sizes=sizes)


if __name__ == "__main__":
    build()
