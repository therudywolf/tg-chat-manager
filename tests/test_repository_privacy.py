# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Regression checks with generated names, no account or working Git index."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_test_session_ignores_telegram_credentials():
    assert os.getenv("PYTHONDOTENV_DISABLED") == "1"
    for name in ("API_ID", "API_HASH", "CHAT_ID_CLI", "SCAN_LIMIT", "DELAY_SEC", "SCAN_DELAY_BETWEEN_CHATS"):
        assert name not in os.environ


@pytest.mark.parametrize("filename", [
    "private/demo.session", "private/demo.session-wal", "demo.session.bak", ".env",
    "reports/demo.json", "data/demo.csv", "events.jsonl", "reports/DEMO.CSV", ".codex/private/sample.txt",
    "TG_Deleter_export_demo/media/image.png", "TG_Chat_Manager_export_demo/media/image.png",
])
def test_forced_add_is_rejected_without_printing_the_path(tmp_path, filename):
    # A Git hook can export an index path. Never let a test write to that index.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, env=env, capture_output=True, check=True)

    def check():
        return subprocess.run([sys.executable, "-IB", "tools/check_tracked.py"], env=env,
                              cwd=tmp_path, capture_output=True, text=True)

    git("init", "--quiet")
    (tmp_path / "tools").mkdir()
    shutil.copyfile(ROOT / "tools/check_tracked.py", tmp_path / "tools/check_tracked.py")
    shutil.copyfile(ROOT / ".gitignore", tmp_path / ".gitignore")
    (tmp_path / "api_config.example.json").write_text("{}")
    git("add", ".gitignore", "api_config.example.json")
    assert check().returncode == 0
    data = tmp_path / filename
    data.parent.mkdir(parents=True, exist_ok=True)
    data.write_bytes(b"synthetic")
    git("add", "-f", "--", filename)
    result = check()
    assert result.returncode == 1
    assert "Blocked 1" in result.stderr
    assert data.name not in result.stderr + result.stdout
