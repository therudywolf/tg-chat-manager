
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
CLI TG Chat Manager: один чат из конфига (core.chat_id_cli).
Запуск: python script.py --cli
"""
import sys
import argparse
import asyncio
import logging

from ui import __version__

logging.basicConfig(
    level=logging.DEBUG,
    format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
    datefmt="%H:%M:%S",
)
logging.getLogger("pyrogram").setLevel(logging.WARNING)

# Хранилище для CLI (один чат)
scanned_posts = []


def _require_api():
    import core

    core.load_api_config()
    core.load_config()
    if not core.get_api_id() or not core.get_api_hash():
        print("Сначала выполните первоначальную настройку в приложении.")
        sys.exit(1)


async def view_posts():
    import core

    global scanned_posts
    cid = core.get_chat_id_cli()
    limit = core.get_scan_limit()
    if limit:
        print(f"Поиск вернёт до {limit} ваших сообщений. Если он недоступен или пуст, "
              f"проверим последние {limit} сообщений всех авторов. Более старые могут не попасть в список.")
    else:
        print("Если поиск недоступен или пуст, проверим всю доступную историю.")
    scanned_posts = await core.scan_chat(cid)
    if not scanned_posts:
        print("В проверенной части чата ваших сообщений не найдено.")
        return
    print("\n--- Список постов для удаления ---")
    for i, (mid, preview, date_str) in enumerate(scanned_posts, 1):
        print(f"  {i}. ID: {mid} | {date_str} | {preview}")
    print(f"\nИтог: найдено {len(scanned_posts)} твоих сообщений.")
    print("Дальше: точечное удаление (2) или удалить все (3).")


def _apply_delete_report(cid, report):
    global scanned_posts
    removed = set(report["deleted_map"].get(cid, ()))
    scanned_posts = [post for post in scanned_posts if post[0] not in removed]
    if any(report[k] for k in ("failed", "unverified", "skipped", "errors")):
        print(f"\nНе удалено: {report['failed']}. Не удалось проверить: {report['unverified']}. "
              f"Пропущено: {report['skipped']}. Ошибок операции: {report['errors']}.")


async def point_delete():
    import core

    if not scanned_posts:
        print("\nСначала выполните просмотр постов (п. 1).")
        return
    cid = core.get_chat_id_cli()
    valid_ids = {mid for mid, _, _ in scanned_posts}
    prompt = "Введите ID из списка через запятую. Enter без ID - отмена, с ID - удалить безвозвратно: "
    raw = input(prompt).strip()
    if not raw:
        print("Ничего не введено. Отмена.")
        return
    try:
        ids_input = [int(x.strip()) for x in raw.split(",") if x.strip()]
    except ValueError:
        print("Ошибка: введите числа через запятую.")
        return
    to_delete = [i for i in dict.fromkeys(ids_input) if i in valid_ids]
    unknown = set(ids_input) - set(to_delete)
    if unknown:
        print(f"Пропущены ID не из твоего списка: {unknown}")
    if not to_delete:
        print("Нет ни одного ID из списка для удаления.")
        return
    print(f"\n*Удаляю {len(to_delete)} постов...*")
    report = core.new_delete_report()
    deleted_ids = await core.delete_message_ids(cid, to_delete, report=report)
    _apply_delete_report(cid, report)
    print(f"\nУдалено {len(deleted_ids)} из {len(to_delete)}. В списке осталось {len(scanned_posts)} постов.")


async def delete_all():
    import core

    if not scanned_posts:
        print("\nСначала выполните просмотр постов (п. 1).")
        return
    cid = core.get_chat_id_cli()
    n = len(scanned_posts)
    confirm = input(f"Безвозвратно удалить все {n} сообщений из списка в чате {cid}? (y/n): ")
    if confirm.lower() != "y":
        print("Отмена. Оружие на предохранителе.")
        return
    print("\n*Обнажаю клыки. Начинаю стерилизацию сектора...*")
    ids_all = [mid for mid, _, _ in scanned_posts]
    report = core.new_delete_report()
    deleted_ids = await core.delete_message_ids(cid, ids_all, report=report)
    _apply_delete_report(cid, report)
    print(f"\nУдалено {len(deleted_ids)} из {n} сообщений списка.")


async def delete_all_no_scan():
    """Удаляем свои сообщения независимо от списка, с обходом истории при отказе поиска."""
    import core

    cid = core.get_chat_id_cli()
    limit = core.get_scan_limit()
    history = f"последние {limit} сообщений всех авторов" if limit else "вся доступная история"
    print("Список и лимит скана не ограничивают удаление через поиск. "
          f"Если поиск недоступен или сразу пуст, область проверки - {history}.")
    confirm = input(f"Безвозвратно удалить все ваши сообщения в чате {cid}, включая не показанные в списке? (y/n): ")
    if confirm.lower() != "y":
        print("Отмена.")
        return
    print("\n*Обход сектора с зачисткой. Нашёл — удалил...*")
    report = core.new_delete_report()
    count = await core.delete_all_my_in_chat_no_scan(
        cid,
        progress_callback=lambda n: print(f"  Удалено: {n}...", end="\r"),
        report=report,
    )
    _apply_delete_report(cid, report)
    print(f"\nУдалено {count} сообщений.")


async def main_cli(chat_title: str | None = None):
    import core

    while True:
        print("\n" + "=" * 40)
        print(" TG Chat Manager ")
        print("=" * 40)
        print("1. Просмотреть посты (сканировать и показать список)")
        print("2. Точечное удаление (по ID из списка)")
        print("3. Удалить все посты (из сохранённого списка)")
        print("4. Удалить все без скана (обход с удалением по ходу)")
        print("5. Уйти в тень (Выход)")
        print("=" * 40)
        if scanned_posts:
            print(f"   [В памяти: {len(scanned_posts)} постов]")
        cid = core.get_chat_id_cli()
        if cid is not None:
            label = f"{chat_title} ({cid})" if chat_title else str(cid)
            print(f"   Чат/канал: {label}")
        choice = input("Введи команду (1/2/3/4/5): ").strip()
        if choice == "1":
            await view_posts()
        elif choice == "2":
            await point_delete()
        elif choice == "3":
            await delete_all()
        elif choice == "4":
            await delete_all_no_scan()
        elif choice == "5":
            print("*Растворяюсь в цифровом шуме.*")
            break
        else:
            print("Мимо. Жми 1, 2, 3, 4 или 5.")


async def _cli_run(app):
    """Использует переданный клиент app (уже в async with app в вызывающем коде)."""
    import core

    core.set_app(app)
    try:
        try:
            me = await app.get_me()
            me_dict = {
                "id": getattr(me, "id", None),
                "username": (getattr(me, "username", None) or "").strip() or None,
                "first_name": getattr(me, "first_name", None) or None,
                "last_name": getattr(me, "last_name", None) or None,
            }
            core.set_me_from_dict(me_dict)
        except Exception as e:
            core.log.warning("CLI get_me failed: %s", e)
        chat_title = None
        try:
            cid = core.get_chat_id_cli()
            if cid is not None:
                chat_info = await app.get_chat(cid)
                chat_title = getattr(chat_info, "title", None) or str(cid)
        except Exception as e:
            core.log.warning("CLI get_chat title failed: %s", e)
        await main_cli(chat_title=chat_title)
    finally:
        core.set_app(None)


def parse_args():
    parser = argparse.ArgumentParser(description="TG Chat Manager - поиск и удаление своих сообщений, управление участниками и экспорт чатов Telegram")
    parser.add_argument("--version", action="version", version=f"TG Chat Manager {__version__}")
    sub = parser.add_subparsers(dest="command")

    cli_parser = sub.add_parser("cli", help="Режим CLI")
    cli_parser.add_argument("--chat-id", type=int, help="ID чата/канала")

    login_parser = sub.add_parser("login", help="Авторизация сессии")
    login_parser.add_argument("session", help="Имя сессии")

    # Normalize legacy launchers before argparse treats a session or chat ID as a subcommand.
    argv = sys.argv[1:]
    if argv and argv[0] in ("--cli", "--login"):
        argv[0] = argv[0][2:]
    args, _ = parser.parse_known_args(argv)
    return args


async def _run_session(session, *, login=False):
    """Создаём, используем и закрываем клиент в одном работающем цикле."""
    import core

    app = core.create_client(session)
    async with app:
        if login:
            me = await app.get_me()
            name = (getattr(me, "first_name", None) or "").strip()
            print(f"\nВход выполнен: {name}. Сессия «{session}» сохранена.")
        else:
            await _cli_run(app)


def main():
    args = parse_args()
    import core

    if args.command == "login":
        _require_api()
        session = getattr(args, "session", None)
        session = core.normalize_session_name(session)
        if not session:
            print("Укажите безопасное имя сессии: 2-64 символа, только буквы, цифры, _ и -.")
            sys.exit(1)
        try:
            if not core.add_account(session):
                sys.exit("Не удалось добавить аккаунт. Проверьте права на запись в папку.")
            core.set_current_session(session)
        except OSError:
            sys.exit("Не удалось сохранить выбор аккаунта. Подключение отменено.")
        asyncio.run(_run_session(session, login=True))
    elif args.command == "cli":
        _require_api()
        if not core.get_current_session():
            print("Сначала добавьте аккаунт в приложении (Настройки / левая панель).")
            sys.exit(1)
        chat_id_arg = getattr(args, "chat_id", None)
        if chat_id_arg is not None:
            cfg = core.get_api_config()
            cfg["chat_id_cli"] = chat_id_arg
            core.save_api_config(cfg)
        elif core.get_chat_id_cli() is None:
            print("Chat_id канала не задан (в api_config.json или через --chat-id).")
            raw = input("Введи chat_id канала (например -1001234567890): ").strip()
            try:
                cid = int(raw) if raw else None
            except ValueError:
                cid = None
            if cid is None:
                print("Неверный chat_id. Выход.")
                sys.exit(1)
            cfg = core.get_api_config()
            cfg["chat_id_cli"] = cid
            core.save_api_config(cfg)
        core.log.info("CLI режим: chat_id_cli=%s", core.get_chat_id_cli())
        asyncio.run(_run_session(core.get_current_session()))
    else:
        from gui import run_gui
        run_gui()


if __name__ == "__main__":
    main()
