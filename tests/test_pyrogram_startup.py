# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Проверка первого импорта в отдельном интерпретаторе. Нет аккаунтов, сети или клиента Telegram."""
import asyncio
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import core
import script


@pytest.mark.parametrize("scenario", [
    "import core",
    "import ui.login_dialog",
    "asyncio.set_event_loop(None); import core",
    "asyncio.run(asyncio.sleep(0)); import core",
    "from concurrent.futures import ThreadPoolExecutor\nwith ThreadPoolExecutor(1) as pool:\n"
    "    pool.submit(__import__, 'core').result()",
    "loop = asyncio.new_event_loop()\nasyncio.set_event_loop(loop)\nimport core\n"
    "assert asyncio.get_event_loop() is loop and not loop.is_closed()\nloop.close()\nasyncio.set_event_loop(None)",
    "async def check():\n    loop = asyncio.get_running_loop()\n    import core\n"
    "    assert asyncio.get_running_loop() is loop and not loop.is_closed()\nasyncio.run(check())",
])
def test_first_import_preserves_loop(scenario, tmp_path):
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-IB", "-W", "error::DeprecationWarning", "-c",
         "import asyncio, sys\nsys.path.insert(0, sys.argv[1])\n" + scenario, str(root)],
        cwd=tmp_path, capture_output=True, timeout=60, encoding="utf-8", errors="replace",
    )
    assert result.returncode == 0, result.stderr
    assert "DeprecationWarning" not in result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("arg", ["--help", "--version"])
def test_info_commands_do_not_import_client(tmp_path, arg):
    root = Path(__file__).resolve().parents[1]
    code = (
        "import sys\nsys.path.insert(0, sys.argv.pop(1))\nimport script\n"
        "try: script.main()\nexcept SystemExit as exc: assert exc.code == 0\n"
        "assert 'pyrogram' not in sys.modules and 'core' not in sys.modules"
    )
    result = subprocess.run([sys.executable, "-IB", "-X", "utf8", "-Werror", "-c", code, str(root), arg],
                            cwd=tmp_path, capture_output=True, timeout=30)
    assert result.returncode == 0 and not result.stderr, result.stderr
    assert b"TG Chat Manager" in result.stdout
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("login", [True, False])
async def test_cli_client_lifetime_stays_on_one_loop(login, monkeypatch):
    loop = asyncio.get_running_loop()
    seen = []

    class Fake:
        def __init__(self, session):
            seen.append((session, asyncio.get_running_loop()))

        async def __aenter__(self):
            assert asyncio.get_running_loop() is loop
            return self

        async def get_me(self):
            return SimpleNamespace(first_name="Демо")

        async def __aexit__(self, *_):
            seen.append(("closed", asyncio.get_running_loop()))

    handler = AsyncMock()
    monkeypatch.setattr(core, "create_client", Fake)
    monkeypatch.setattr(script, "_cli_run", handler)
    await script._run_session("synthetic", login=login)
    assert handler.await_count == int(not login)
    assert seen == [("synthetic", loop), ("closed", loop)]
