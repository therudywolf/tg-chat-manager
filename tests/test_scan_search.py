# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Скан и удаление своих сообщений в больших чатах: серверный фильтр по отправителю вместо чтения истории.

Главный сценарий: сообщения владельца лежат глубоко под тысячами чужих. Прежний скан читал только последние
~150 сообщений чата (или всю историю, если глубина не ограничена) и фильтровал на клиенте.
"""
import threading

import pytest
import core
from pyrogram.enums import ChatType
from pyrogram.errors import ChatAdminRequired

from tests.fake_telegram import FakeTelegram, make_history

SUPERGROUP = -1001234567890
CHANNEL = -1002500000000
PRIVATE = 555


@pytest.fixture
def tg(monkeypatch):
    """Поддельный Telegram как текущий клиент; паузы не спят, а записываются."""
    fake = FakeTelegram()
    fake.sleeps = []

    async def fake_sleep(seconds, pause_event=None, stop_event=None, step=0.2):
        fake.sleeps.append(seconds)
        fake.seconds += seconds
        return stop_event is None or not stop_event.is_set()

    monkeypatch.setattr(core, "_sleep_responsive", fake_sleep)
    core.set_me_from_dict({"id": FakeTelegram.ME, "username": "me"})
    core.set_app(fake)
    yield fake
    core.set_app(None)


class TestScanFindsOldMessages:
    """Сообщения, которых прежний скан не видел."""

    @pytest.mark.parametrize(("depth", "window"), [(10, 150), (50, 750), (None, 25)])
    async def test_history_window_counts_all_senders(self, tg, monkeypatch, depth, window):
        monkeypatch.setattr(core, "get_scan_limit", lambda: 25)
        tg.add_chat(CHANNEL, "Учебный канал", ChatType.CHANNEL, make_history(window + 1, own_ids=(1, 2)))
        places = await core.scan_all_dialogs(max_my_messages_per_chat=depth)
        assert [m[0] for m in places[0].messages] == [2]

    async def test_empty_search_scopes_differ(self, tg, monkeypatch):
        tg.add_chat(SUPERGROUP, "Учебный чат", ChatType.SUPERGROUP, make_history(26, own_ids=(1, 2)))
        tg.search_hides.add(SUPERGROUP)
        monkeypatch.setattr(core, "get_scan_limit", lambda: 25)
        assert await core.scan_all_dialogs(max_my_messages_per_chat=10) == []
        assert tg.requests["history"] == 0
        assert [m[0] for m in await core.scan_chat(SUPERGROUP)] == [2]
        assert await core.delete_all_my_in_chat_no_scan(SUPERGROUP) == 1
        assert tg.own_left(SUPERGROUP) == {1}

    async def test_no_scan_server_search_is_not_capped_by_scan_limits(self, tg, monkeypatch):
        tg.add_chat(SUPERGROUP, "Учебный чат", ChatType.SUPERGROUP, make_history(210, own_ids=range(1, 205, 2)))
        monkeypatch.setattr(core, "get_scan_limit", lambda: 5)
        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)
        assert len(places[0].messages) == 10
        assert await core.delete_all_my_in_chat_no_scan(SUPERGROUP) == 102
        assert tg.batch_sizes() == [100, 2]
        assert all(not m.out for m in tg.history[SUPERGROUP])
        assert len(tg.history[SUPERGROUP]) == 108

    @pytest.mark.asyncio
    async def test_own_messages_under_ten_thousand_foreign_ones(self, tg):
        tg.add_chat(SUPERGROUP, "Большой чат", ChatType.SUPERGROUP, make_history(10_003, own_ids=(3, 5, 9)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [p.chat_id for p in places] == [SUPERGROUP]
        assert [m[0] for m in places[0].messages] == [9, 5, 3]
        assert tg.requests["history"] == 0, "историю читать не нужно"
        assert tg.requests["search"] <= 2

    @pytest.mark.asyncio
    async def test_the_old_history_walk_misses_them(self, tg, monkeypatch):
        # Фиксируем, что именно чинили: при глубине 10 читалось только max(100, 15*10) последних сообщений.
        monkeypatch.setattr(core, "_can_search_own", lambda client, chat=None: False)
        tg.add_chat(SUPERGROUP, "Большой чат", ChatType.SUPERGROUP, make_history(10_003, own_ids=(3, 5, 9)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert places == []
        assert tg.requests["history"] == 2

    @pytest.mark.asyncio
    async def test_depth_keeps_the_newest_of_mine(self, tg):
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(300, own_ids=range(5, 300, 10)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [m[0] for m in places[0].messages] == list(range(295, 195, -10))

    @pytest.mark.asyncio
    async def test_unlimited_depth_returns_all_of_mine_in_pages(self, tg):
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(5_000, own_ids=range(2, 5_001, 10)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=None)

        assert len(places[0].messages) == 500
        assert tg.requests["history"] == 0
        assert tg.requests["search"] == 6   # пять полных страниц и один пустой запрос в конце

    @pytest.mark.asyncio
    async def test_scan_limit_caps_my_messages_when_depth_is_unlimited(self, tg, monkeypatch):
        monkeypatch.setattr(core, "get_scan_limit", lambda: 5)
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(300, own_ids=range(5, 300, 10)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=None)

        assert len(places[0].messages) == 5

    @pytest.mark.asyncio
    async def test_private_chats_use_the_filter_too(self, tg):
        tg.add_chat(PRIVATE, "Личка", ChatType.PRIVATE, make_history(2_000, own_ids=(7,)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [m[0] for m in places[0].messages] == [7]
        assert tg.requests["history"] == 0


class TestScanCost:
    """Чат, где вас нет, стоит один запрос."""

    @pytest.mark.asyncio
    async def test_chat_without_my_messages_costs_one_request(self, tg):
        tg.add_chat(SUPERGROUP, "Чужой чат", ChatType.SUPERGROUP, make_history(10_000))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert places == []
        assert tg.requests["search"] == 1
        assert tg.requests["history"] == 0

    @pytest.mark.asyncio
    async def test_pause_between_search_probes_is_short(self, tg):
        tg.add_chat(SUPERGROUP, "Один", ChatType.SUPERGROUP, make_history(50))
        tg.add_chat(PRIVATE, "Два", ChatType.PRIVATE, make_history(50))

        await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert tg.sleeps == [0.4, 0.4]


class TestScanFallsBackToHistory:
    """Там, где поиск по отправителю не годится, работает прежний обход."""

    @pytest.mark.asyncio
    async def test_broadcast_channels_are_walked(self, tg):
        tg.add_chat(CHANNEL, "Канал", ChatType.CHANNEL, make_history(120, own_ids=(110, 60)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [m[0] for m in places[0].messages] == [110, 60]
        assert tg.requests["search"] == 0
        assert tg.requests["history"] >= 1
        assert tg.sleeps == [2.0], "для каналов остаётся пауза между чатами из настроек"

    @pytest.mark.asyncio
    async def test_search_error_falls_back_for_that_chat(self, tg):
        tg.search_error = ChatAdminRequired("[400 CHAT_ADMIN_REQUIRED]")
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(90, own_ids=(40,)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [m[0] for m in places[0].messages] == [40]
        assert tg.requests["history"] == 1

    @pytest.mark.asyncio
    async def test_client_without_search_uses_history(self, tg, monkeypatch):
        monkeypatch.delattr(FakeTelegram, "search_messages")
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(90, own_ids=(40,)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [m[0] for m in places[0].messages] == [40]

    @pytest.mark.asyncio
    async def test_flood_wait_during_search_is_waited_out(self, tg):
        tg.search_flood = [7]
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(500, own_ids=(3,)))

        places = await core.scan_all_dialogs(max_my_messages_per_chat=10)

        assert [m[0] for m in places[0].messages] == [3]
        assert 7 in tg.sleeps


class TestScanChat:
    """Один чат (режим CLI)."""

    @pytest.mark.asyncio
    async def test_finds_deep_messages(self, tg):
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(10_000, own_ids=(2, 8)))

        result = await core.scan_chat(SUPERGROUP)

        assert [m[0] for m in result] == [8, 2]
        assert tg.requests["history"] == 0

    @pytest.mark.asyncio
    async def test_empty_search_is_double_checked_against_the_history(self, tg):
        # Посты своего канала поиск по отправителю не видит; пустой ответ не повод считать, что их нет.
        tg.search_hides = {CHANNEL}
        tg.add_chat(CHANNEL, "Канал", ChatType.CHANNEL, make_history(60, own_ids=(30,)))

        result = await core.scan_chat(CHANNEL)

        assert [m[0] for m in result] == [30]


class TestDeleteNoScan:
    """«Без скана»: страницы своих с сервера и удаление пачками по 100."""

    @staticmethod
    def _big_chat(tg):
        tg.add_chat(SUPERGROUP, "Большой чат", ChatType.SUPERGROUP,
                    make_history(10_000, own_ids=range(4, 10_001, 40)))   # 250 своих

    @pytest.mark.asyncio
    async def test_deletes_in_batches_of_a_hundred(self, tg):
        self._big_chat(tg)
        progress = []

        deleted = await core.delete_all_my_in_chat_no_scan(SUPERGROUP, progress_callback=progress.append)

        assert deleted == 250
        assert tg.batch_sizes() == [100, 100, 50]
        assert progress == [100, 200, 250]
        assert tg.own_left(SUPERGROUP) == set()
        assert tg.requests["history"] == 0
        assert tg.requests["search"] <= 6
        assert tg.requests["get_messages"] == 3  # контроль ID каждой отправленной пачки

    @pytest.mark.asyncio
    async def test_stopped_run_is_continued_by_running_again(self, tg):
        self._big_chat(tg)
        stop = threading.Event()
        tg.after_delete = stop.set

        first = await core.delete_all_my_in_chat_no_scan(SUPERGROUP, stop_event=stop)
        assert first == 100
        assert len(tg.own_left(SUPERGROUP)) == 150

        stop.clear()
        tg.after_delete = None
        second = await core.delete_all_my_in_chat_no_scan(SUPERGROUP, stop_event=stop)

        assert second == 150
        assert tg.own_left(SUPERGROUP) == set()
        ids = [i for _cid, batch in tg.delete_calls for i in batch]
        assert len(ids) == len(set(ids)) == 250, "ничего не удалялось дважды"

    @pytest.mark.asyncio
    async def test_flood_wait_on_delete_is_waited_out(self, tg):
        self._big_chat(tg)
        tg.delete_flood = [3]

        deleted = await core.delete_all_my_in_chat_no_scan(SUPERGROUP)

        assert deleted == 250
        assert 3 in tg.sleeps

    @pytest.mark.asyncio
    async def test_undeletable_messages_do_not_make_it_loop(self, tg):
        self._big_chat(tg)
        tg.refuse = {9964, 9924}   # два самых свежих своих

        deleted = await core.delete_all_my_in_chat_no_scan(SUPERGROUP)

        assert deleted == 248
        assert tg.own_left(SUPERGROUP) == {9964, 9924}
        assert tg.requests["delete"] <= 110

    @pytest.mark.asyncio
    async def test_a_delete_that_silently_does_nothing_does_not_loop(self, tg):
        self._big_chat(tg)
        tg.keep_silently = {9964}

        report = {}
        assert await core.delete_all_my_in_chat_no_scan(SUPERGROUP, report=report) == 249
        assert report["failed"] == 1
        assert 9964 not in report["deleted_map"][SUPERGROUP]
        assert tg.own_left(SUPERGROUP) == {9964}
        assert tg.requests["delete"] == 3

    @pytest.mark.asyncio
    async def test_channel_posts_fall_back_to_the_history_walk(self, tg):
        tg.search_hides = {CHANNEL}
        tg.add_chat(CHANNEL, "Канал", ChatType.CHANNEL, make_history(200, own_ids=range(5, 200, 10)))   # 20 своих

        deleted = await core.delete_all_my_in_chat_no_scan(CHANNEL)

        assert deleted == 20
        assert tg.own_left(CHANNEL) == set()
        assert tg.requests["history"] >= 1

    @pytest.mark.asyncio
    async def test_search_error_falls_back_to_the_history_walk(self, tg):
        tg.search_error = ChatAdminRequired("[400 CHAT_ADMIN_REQUIRED]")
        tg.add_chat(SUPERGROUP, "Чат", ChatType.SUPERGROUP, make_history(100, own_ids=(10, 20)))

        deleted = await core.delete_all_my_in_chat_no_scan(SUPERGROUP)

        assert deleted == 2
        assert tg.own_left(SUPERGROUP) == set()
