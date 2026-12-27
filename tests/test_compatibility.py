# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Local upgrade paths and exports, using synthetic data only."""
import json
import re
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
import core
from pyrogram.enums import ChatType

import script
import ui
from tests.fake_telegram import FakeTelegram, make_history
from ui import cache_export


def test_release_versions_agree(monkeypatch, capsys):
    root = Path(__file__).resolve().parents[1]
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    assert core.__version__ == ui.__version__ == version
    project = (root / "pyproject.toml").read_text(encoding="utf-8")
    package_version = re.search(r'^version\s*=\s*"([^"]+)"', project, re.MULTILINE).group(1)
    assert package_version == version.replace("-beta.", "b").replace("-alpha.", "a").replace("-rc.", "rc")
    monkeypatch.setattr(sys, "argv", ["tg-chat-manager", "--version"])
    with pytest.raises(SystemExit) as result:
        script.main()
    assert result.value.code == 0
    assert capsys.readouterr().out.strip() == f"TG Chat Manager {version}"


def test_legacy_profile_and_cache(tmp_path, monkeypatch):
    session = "demo_001"
    config = {"accounts": [session], "current_session": session}
    cache = [{"chat_id": 41, "title": "Учебный чат", "messages": [[7, "Тест", "2026-01-01 10:00"]]}]
    files = {
        "config.json": json.dumps(config),
        "api_config.json": json.dumps({"scan_limit": 17}),
        f"scan_cache_{session}.json": json.dumps(cache),
        f"{session}.session": "synthetic placeholder",
    }
    for name, value in files.items():
        (tmp_path / name).write_text(value, encoding="utf-8")
    monkeypatch.setattr(core, "get_project_root", lambda: str(tmp_path))
    monkeypatch.setattr(cache_export, "_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(core, "_app_config_cache", None)
    monkeypatch.setattr(core, "_api_config_cache", None)
    assert core.get_current_session() == session
    assert core.get_scan_limit() == 17
    places = cache_export.load_places_from_cache()
    assert places[0].messages == [(7, "Тест", "2026-01-01 10:00")]
    for name, value in files.items():
        assert (tmp_path / name).read_text(encoding="utf-8") == value


@pytest.mark.parametrize("original", ['{"accounts":', '[]'])
def test_legacy_migration_leaves_unreadable_profile_alone(tmp_path, monkeypatch, original):
    profile = tmp_path / "config.json"
    profile.write_text(original, encoding="utf-8")
    monkeypatch.setattr(core, "get_project_root", lambda: str(tmp_path))
    core._migrate_app_config_from_legacy()
    assert profile.read_text(encoding="utf-8") == original


def test_legacy_account_files_migrate_once(tmp_path, monkeypatch):
    profile = tmp_path / "config.json"
    profile.write_text('{"extra": "keep"}', encoding="utf-8")
    (tmp_path / "accounts.json").write_text('["demo_001", "demo_002"]', encoding="utf-8")
    (tmp_path / "current_account.json").write_text('{"session": "demo_002"}', encoding="utf-8")
    monkeypatch.setattr(core, "get_project_root", lambda: str(tmp_path))
    core._migrate_app_config_from_legacy()
    contents = profile.read_bytes()
    data = json.loads(contents)
    assert data["extra"] == "keep"
    assert data["accounts"] == ["demo_001", "demo_002"]
    assert data["current_session"] == "demo_002"
    core._migrate_app_config_from_legacy()
    assert profile.read_bytes() == contents


async def test_new_export_next_to_legacy_archive(tmp_path, monkeypatch):
    old = tmp_path / "TG_Deleter_export_demo_001_20260101"
    old.mkdir()
    (old / "manifest.json").write_bytes(b"{}")
    fake = FakeTelegram()
    fake.add_chat(41, "Учебный чат", ChatType.SUPERGROUP, make_history(3, own_ids=(3,)))
    fake.get_chat = AsyncMock(return_value=fake.chats[41])
    monkeypatch.setattr(core, "get_app", lambda: fake)
    monkeypatch.setattr(core, "get_cache_session_key", lambda: "demo_001")
    options = core.ExportOptions(str(tmp_path), [41], include_media=False, message_limit=2)
    path, manifest = await core.export_chats_streaming(options)
    root = Path(path)
    assert root.name.startswith("TG_Chat_Manager_export_demo_001_")
    assert json.loads((root / "manifest.json").read_text(encoding="utf-8")) == manifest
    assert manifest["total_messages"] == 2
    records = next(root.glob("*/messages.jsonl")).read_text(encoding="utf-8").splitlines()
    assert [json.loads(row)["id"] for row in records] == [3, 2]
    assert "Учебный чат" in next(root.glob("*/messages.html")).read_text(encoding="utf-8")
    assert (old / "manifest.json").read_bytes() == b"{}"
    assert not fake.delete_calls


def test_window_and_tray_name(gui_app):
    assert gui_app.root.title() == "TG Chat Manager"
    assert gui_app._tray._title == "TG Chat Manager"


@pytest.mark.parametrize("command", ["cli", "--cli"])
def test_cli_flags(monkeypatch, command):
    monkeypatch.setattr(sys, "argv", ["tg-deleter", command, "--chat-id", "-1001234567890"])
    args = script.parse_args()
    assert args.command == "cli"
    assert args.chat_id == -1001234567890


@pytest.mark.parametrize("command", ["login", "--login"])
def test_login_flags(monkeypatch, command):
    monkeypatch.setattr(sys, "argv", ["tg-deleter", command, "demo_001"])
    args = script.parse_args()
    assert args.command == "login"
    assert args.session == "demo_001"


async def test_no_scan_cancel(monkeypatch, capsys):
    prompts = []
    delete = AsyncMock()
    monkeypatch.setattr(core, "get_chat_id_cli", lambda: 41)
    monkeypatch.setattr(core, "get_scan_limit", lambda: 17)
    monkeypatch.setattr(core, "delete_all_my_in_chat_no_scan", delete)
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "n")
    await script.delete_all_no_scan()
    assert "17 сообщений всех авторов" in capsys.readouterr().out
    assert "41" in prompts[0] and "не показанные" in prompts[0]
    delete.assert_not_awaited()
