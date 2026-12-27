# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Остановка на границах запросов. Все ответы и участники вымышленные."""
import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import core
from pyrogram import raw
from pyrogram.errors import FloodWait
from pyrogram.session import Session

from tests.fake_telegram import FakeMsg


CHANNEL = -1001234567890
USER = 77


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "get_project_root", lambda: str(tmp_path))
    monkeypatch.setattr(core, "get_cache_session_key", lambda: "demo")
    monkeypatch.setattr(core, "get_delay_sec", lambda: 0)
    monkeypatch.setattr(core, "_MEMBER_REMOVE_DELAY_MIN", 0)
    monkeypatch.setattr(core, "state", core.AppState())


class FakeSession:
    """Штатный цикл повторов установленного Pyrogram, без транспорта и БД."""
    invoke = Session.invoke
    WAIT_TIMEOUT = Session.WAIT_TIMEOUT

    def __init__(self, client):
        self.client = client
        self.is_started = asyncio.Event()
        self.is_started.set()
        self.send = AsyncMock()


@pytest.fixture
async def client(monkeypatch):
    monkeypatch.setattr(core, "get_api_id", lambda: 1)
    monkeypatch.setattr(core, "get_api_hash", lambda: "fake")
    app = core.create_client("demo")
    app.session = FakeSession(app)
    app.is_connected = True
    app.resolve_peer = AsyncMock(return_value=raw.types.InputPeerUser(user_id=USER, access_hash=0))
    app.fetch_peers = AsyncMock()
    app.get_messages = AsyncMock(return_value=[FakeMsg(1, out=True)])
    core.set_app(app)
    yield app
    app.executor.shutdown()


@pytest.mark.parametrize("error", [FloodWait(value=1), OSError("fake")])
async def test_stop_during_library_retry(client, error):
    stop = threading.Event()

    async def send(query, timeout):
        if client.session.send.await_count == 1:
            if isinstance(error, FloodWait):
                asyncio.get_running_loop().call_soon(stop.set)
            else:
                # После сетевой ошибки без повтора ожидания может уже не быть.
                stop.set()
            raise error
        return SimpleNamespace(pts_count=1)

    client.session.send.side_effect = send
    report = {}
    assert await core.delete_message_ids(USER, [1], stop_event=stop, report=report) == []
    assert stop.is_set()
    assert client.session.send.await_count == 1
    assert report["skipped"] == 1 and not report["deleted_map"]


async def test_stop_while_resolving_peer_skips_delete(client):
    stop = threading.Event()

    async def resolve(cid):
        stop.set()
        return raw.types.InputPeerChannel(channel_id=1, access_hash=0)

    client.resolve_peer.side_effect = resolve
    report = {}
    assert await core.delete_message_ids(CHANNEL, [1], stop_event=stop, report=report) == []
    assert report["skipped"] == 1
    client.session.send.assert_not_awaited()


async def test_short_flood_retries_in_core_without_stop(client, monkeypatch):
    sleep = AsyncMock(return_value=True)
    monkeypatch.setattr(core, "_sleep_responsive", sleep)
    client.session.send.side_effect = [FloodWait(value=1), SimpleNamespace(pts_count=1)]
    client.get_messages.side_effect = [[FakeMsg(1, out=True)], [SimpleNamespace(id=1, empty=True)]]
    assert await core.delete_message_ids(USER, [1]) == [1]
    assert client.session.send.await_count == 2
    sleep.assert_any_await(1, None, None)


async def test_stop_during_pyrogram_unban_flood(client):
    stop = threading.Event()
    peer = raw.types.InputPeerChannel(channel_id=1234567890, access_hash=0)
    user = raw.types.InputPeerUser(user_id=USER, access_hash=0)
    client.resolve_peer.side_effect = [peer, user, peer, user]
    client.session.send.side_effect = [SimpleNamespace(updates=[]), FloodWait(value=1)]
    results = await core.remove_user_from_chats(
        USER, [CHANNEL], ban=False, stop_event=stop, flood_callback=lambda _: stop.set(),
    )
    assert stop.is_set() and client.session.send.await_count == 2
    assert not results[0].ok and results[0].unban_pending
    assert [entry.chat_id for entry in core.pending_bans(USER)] == [CHANNEL]


@pytest.mark.parametrize("failure", ["stop", "error", "flood", "false"])
async def test_partial_kick_can_be_unbanned_separately(failure):
    stop = threading.Event()
    calls = []

    async def ban(cid, uid):
        calls.append(("ban", cid))
        if failure == "stop":
            stop.set()

    async def unban(cid, uid):
        calls.append(("unban", cid))
        if failure == "flood":
            raise FloodWait(value=1)
        if failure == "false":
            return False
        raise RuntimeError("fake")

    app = SimpleNamespace(ban_chat_member=ban, unban_chat_member=unban)
    core.set_app(app)
    progress = []
    results = await core.remove_user_from_chats(
        USER, [CHANNEL, -45], ban=False, stop_event=stop, flood_callback=lambda _: stop.set(),
        progress_callback=lambda i, total, result: progress.append(result),
    )
    expected = [("ban", CHANNEL)]
    if failure != "stop":
        expected.append(("unban", CHANNEL))
    if failure in ("error", "false"):
        expected.append(("ban", -45))
        assert results[1].ok and not results[1].unban_pending
    assert calls == expected
    assert progress == results
    assert not results[0].ok and results[0].unban_pending and "бан" in results[0].note.lower()
    assert [entry.chat_id for entry in core.pending_bans(USER)] == [CHANNEL]
    assert not any(e.action == "kick" and e.ok and e.chat_id == CHANNEL for e in core.read_action_log())

    if failure == "false":
        retry = await core.unban_user_in_chats(USER, [CHANNEL])
        assert not retry[0].ok and core.pending_bans(USER)
    app.unban_chat_member = AsyncMock(return_value=True)
    restored = await core.unban_user_in_chats(USER, [CHANNEL])
    assert restored[0].ok and not core.pending_bans(USER)
    app.unban_chat_member.assert_awaited_once_with(CHANNEL, USER)


async def test_successful_kick_keeps_normal_journal():
    app = SimpleNamespace(ban_chat_member=AsyncMock(), unban_chat_member=AsyncMock())
    core.set_app(app)
    results = await core.remove_user_from_chats(USER, [CHANNEL], ban=False)
    assert results[0].ok and not core.pending_bans(USER)
    assert [(e.action, e.ok) for e in core.read_action_log()] == [("kick", True)]


@pytest.mark.parametrize("when, expected", [("before", []), ("first", [1]), ("parallel", [1, 2])])
async def test_stop_export_counts(tmp_path, when, expected):
    stop = threading.Event()
    requests = []
    if when == "before":
        stop.set()

    async def count(cid):
        requests.append(cid)
        if when == "parallel":
            await asyncio.sleep(0)
        stop.set()
        return 3

    app = SimpleNamespace(get_chat_history_count=count, get_chat=AsyncMock(), get_chat_history=AsyncMock())
    core.set_app(app)
    options = core.ExportOptions(str(tmp_path), list(range(1, 9)), parallel_chats=2)
    _, manifest = await core.export_chats_streaming(options, stop_event=stop)
    assert requests == expected
    assert manifest["stopped"] and manifest["total_messages"] == 0
    app.get_chat.assert_not_called()
    app.get_chat_history.assert_not_called()


async def test_export_counts_normally_without_stop(tmp_path):
    app = SimpleNamespace(
        get_chat_history_count=AsyncMock(return_value=4),
        get_chat=AsyncMock(return_value=SimpleNamespace(title="Учебный чат", type="private")),
    )

    async def history(cid, limit):
        yield FakeMsg(1)

    app.get_chat_history = history
    core.set_app(app)
    options = core.ExportOptions(str(tmp_path), [1, 2], message_limit=1, include_media=False)
    _, manifest = await core.export_chats_streaming(options)
    assert app.get_chat_history_count.await_count == 2
    assert not manifest["stopped"] and manifest["total_messages"] == 2
    assert all(chat["total_messages"] == 1 and chat["status"] == "ok" for chat in manifest["chats"])
