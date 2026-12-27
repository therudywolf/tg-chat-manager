# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Отмена, контроль ID и согласованность списков CLI на вымышленных сообщениях."""
import threading
from types import SimpleNamespace

import pytest
import core
from pyrogram.enums import ChatType
from pyrogram.errors import FloodWait

from tests.fake_telegram import FakeTelegram, FakeMsg, make_history

CID = 77


@pytest.fixture
def tg(monkeypatch):
    fake = FakeTelegram()
    fake.add_chat(CID, "Учебный чат", ChatType.PRIVATE, make_history(4, [1, 2, 3]))
    fake.stop = threading.Event()
    fake.sleeps = []

    async def sleep(seconds, pause_event=None, stop_event=None):
        fake.sleeps.append(seconds)
        return not fake.stop.is_set()

    monkeypatch.setattr(core, "_sleep_responsive", sleep)
    monkeypatch.setattr(core, "get_scan_limit", lambda: None)
    monkeypatch.setattr(core, "get_delay_sec", lambda: 0)
    core.set_me_from_dict({"id": fake.ME})
    core.set_app(fake)
    try:
        yield fake
    finally:
        core.set_app(None)
        core.clear_me()


@pytest.mark.parametrize("route", ["selected", "search", "history"])
async def test_stop_during_partial_ownership_check(tg, monkeypatch, route):
    original = core.check_if_mine

    async def check(msg):
        owned = await original(msg)
        if owned:
            tg.stop.set()
        return owned

    monkeypatch.setattr(core, "check_if_mine", check)
    report = {}
    if route == "selected":
        assert await core.delete_message_ids(CID, [2, 1], stop_event=tg.stop, report=report) == []
        assert report["skipped"] == 2
    else:
        if route == "history":
            tg.search_hides.add(CID)
        assert not await core.delete_all_my_in_chat_no_scan(CID, stop_event=tg.stop, report=report)
    assert not tg.requests["delete"] and not report["deleted_map"]


async def test_ids_rechecked_in_chat_and_deduplicated(tg, monkeypatch):
    read = tg.get_messages

    async def mixed(cid, ids):
        if not tg.delete_calls:
            wrong = FakeMsg(2, out=True)
            wrong.chat = SimpleNamespace(id=cid + 1)
            return [FakeMsg(99, out=True), wrong, FakeMsg(1, out=True), FakeMsg(4)]
        return await read(cid, ids)

    monkeypatch.setattr(tg, "get_messages", mixed)
    report = {}
    assert await core.delete_message_ids(CID, [1, 1, 2, 3, 4], report=report) == [1]
    assert tg.delete_calls == [(CID, [1])]
    assert report["skipped"] == 3 and report["deleted_map"] == {CID: [1]}


@pytest.mark.parametrize("route", ["selected", "search", "history"])
async def test_pts_count_and_silent_noop(tg, monkeypatch, route):
    tg.keep_silently.add(1)
    delete = tg.delete_messages

    async def misleading(cid, ids):
        await delete(cid, ids)
        return 0  # Даже при таком pts_count часть ID исчезла.

    monkeypatch.setattr(tg, "delete_messages", misleading)
    report = {}
    if route == "selected":
        assert await core.delete_message_ids(CID, [3, 1, 2, 4], report=report) == [3, 2]
        assert report["skipped"] == 1
    else:
        if route == "history":
            tg.search_hides.add(CID)
        assert await core.delete_all_my_in_chat_no_scan(CID, report=report) == 2
    assert report["deleted_map"] == {CID: [3, 2]}
    assert report["failed"] == 1 and not report["unverified"]
    assert tg.own_left(CID) == {1}


async def test_unverified_rows_are_not_success(tg, monkeypatch):
    async def partial(cid, ids):
        return [SimpleNamespace(id=2, empty=True), SimpleNamespace(id=99, empty=True), None]

    monkeypatch.setattr(tg, "get_messages", partial)
    report = {}
    assert await core.delete_all_my_in_chat_no_scan(CID, report=report) == 1
    assert report["deleted_map"] == {CID: [2]} and report["unverified"] == 2


async def test_failed_control_read_does_not_skip_next_page(tg, monkeypatch):
    tg.add_chat(CID, "Чат", ChatType.PRIVATE, make_history(102, range(1, 103)))
    read = tg.get_messages

    async def unreliable(cid, ids):
        if len(tg.delete_calls) == 1:
            raise TimeoutError
        return await read(cid, ids)

    monkeypatch.setattr(tg, "get_messages", unreliable)
    report = {}
    assert await core.delete_all_my_in_chat_no_scan(CID, report=report) == 2
    assert report["unverified"] == 100 and report["deleted_map"] == {CID: [2, 1]}
    assert tg.batch_sizes() == [100, 2]


async def test_fallback_only_for_remaining_owned_ids(tg, monkeypatch):
    delete = tg.delete_messages
    calls = []

    async def partial(cid, ids):
        calls.append(ids)
        if isinstance(ids, list):
            await delete(cid, [ids[0]])
            raise TimeoutError
        if len(calls) == 2:
            raise FloodWait(value=5)
        return await delete(cid, ids)

    monkeypatch.setattr(tg, "delete_messages", partial)
    tg.after_delete = lambda: tg.stop.set() if len(calls) == 3 else None
    report = {}
    assert await core.delete_message_ids(CID, [3, 2, 1], stop_event=tg.stop, report=report) == [3, 2]
    assert calls == [[3, 2, 1], 2, 2] and 5 in tg.sleeps
    assert report["deleted_map"] == {CID: [3, 2]} and report["skipped"] == 1


@pytest.mark.parametrize("fallback", [False, True])
async def test_stop_after_wait_blocks_retry(tg, monkeypatch, fallback):
    calls = []

    async def fail(cid, ids):
        calls.append(ids)
        if fallback and isinstance(ids, list):
            raise RuntimeError
        raise FloodWait(value=4)

    async def sleep(seconds, *args):
        if seconds == 4:
            tg.stop.set()
        return True

    monkeypatch.setattr(tg, "delete_messages", fail)
    monkeypatch.setattr(core, "_sleep_responsive", sleep)
    assert await core.delete_message_ids(CID, [1, 2], stop_event=tg.stop) == []
    assert calls == ([[1, 2], 1] if fallback else [[1, 2]])


async def test_flood_on_ownership_and_verification(tg):
    tg.read_flood = [3]
    tg.after_delete = lambda: tg.read_flood.append(7)
    assert await core.delete_message_ids(CID, [2]) == [2]
    assert tg.requests["get_messages"] == 4 and tg.requests["delete"] == 1
    assert 3 in tg.sleeps and 7 in tg.sleeps


async def test_stop_with_flood_during_verification(tg):
    def stop():
        tg.stop.set()
        tg.read_flood.append(20)

    tg.after_delete = stop
    report = {}
    assert await core.delete_message_ids(CID, [3, 2], stop_event=tg.stop, report=report) == []
    assert report["unverified"] == 2 and not tg.sleeps
    assert tg.requests["delete"] == 1 and tg.requests["get_messages"] == 2


async def test_search_to_history_does_not_retry_or_double_count(tg):
    tg.add_chat(CID, "Чат", ChatType.PRIVATE, make_history(102, range(1, 103)))
    tg.keep_silently.add(100)

    def search_error():
        tg.search_error = RuntimeError("SEARCH_UNAVAILABLE")

    tg.after_delete = search_error
    report = {}
    assert await core.delete_all_my_in_chat_no_scan(CID, report=report) == 101
    assert report["failed"] == 1 and tg.own_left(CID) == {100}
    assert tg.batch_sizes() == [100, 1, 1]
    assert len(set(report["deleted_map"][CID])) == 101


async def test_history_flood_resumes_inside_limit(tg, monkeypatch):
    history = tg.get_chat_history
    tg.search_hides.add(CID)
    monkeypatch.setattr(core, "get_scan_limit", lambda: 3)

    async def interrupted(cid, **kwargs):
        async for msg in history(cid, **kwargs):
            yield msg
            if msg.id == 3:
                raise FloodWait(value=6)

    monkeypatch.setattr(tg, "get_chat_history", interrupted)
    assert await core.delete_all_my_in_chat_no_scan(CID) == 2
    assert tg.own_left(CID) == {1} and 6 in tg.sleeps


@pytest.mark.parametrize("field", ["delete_flood", "search_flood", "read_flood"])
async def test_bounded_flood(tg, field):
    setattr(tg, field, [5] * 20)
    report = {}
    assert not await core.delete_all_my_in_chat_no_scan(CID, report=report)
    assert report["failed"] + report["unverified"] + report["errors"] > 0
    assert 0 < tg.sleeps.count(5) <= core._DELETE_RETRIES


async def test_frozen_search_page_stops(tg, monkeypatch):
    page = make_history(100, range(1, 101))
    tg.add_chat(CID, "Чат", ChatType.PRIVATE, page)
    tg.keep_silently.update(range(1, 101))
    calls = []

    async def frozen(cid, **kwargs):
        calls.append(kwargs["offset"])
        if len(calls) > 3:
            pytest.fail("Повторяется одна страница")
        for msg in page:
            yield msg

    monkeypatch.setattr(tg, "search_messages", frozen)
    report = {}
    assert not await core.delete_all_my_in_chat_no_scan(CID, report=report)
    assert tg.batch_sizes() == [100] and report["failed"] == 100
    assert report["errors"] == 1


@pytest.mark.parametrize(("action", "reply"), [("point_delete", "1,1,2"), ("delete_all", "y"),
                                               ("delete_all_no_scan", "y")])
async def test_cli_retains_unconfirmed(tg, monkeypatch, capsys, action, reply):
    import script

    tg.keep_silently.add(1)
    monkeypatch.setattr(core, "get_chat_id_cli", lambda: CID)
    monkeypatch.setattr(script, "scanned_posts", [(2, "Два", ""), (1, "Один", "")])
    monkeypatch.setattr("builtins.input", lambda prompt: reply)
    await getattr(script, action)()
    assert script.scanned_posts == [(1, "Один", "")]
    assert "Не удалено: 1" in capsys.readouterr().out
    assert tg.own_left(CID) == ({1, 3} if action != "delete_all_no_scan" else {1})
