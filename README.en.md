# TG Chat Manager

[Русский](README.md) · **English** · [Guide](docs/GUIDE.en.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

<p align="center">
  <img src="docs/readme/cover.en.webp" width="720" alt="A selected conversation becomes an export file">
</p>

Find your own Telegram messages, review your selection and export conversations with attachments. Switch accounts and manage group members in the same window.

**[Download for Windows x64](https://github.com/therudywolf/tg-chat-manager/releases/download/v0.9.0-beta.4/TGChatManager-0.9.0-beta.4-windows-x64.zip)** · [0.9.0-beta.4](https://github.com/therudywolf/tg-chat-manager/releases/tag/v0.9.0-beta.4) · [Verify the ZIP](docs/GUIDE.en.md#verify-the-zip)

Windows 10 and 11 · Russian interface · Portable app

[Sign in](#first-sign-in) · [Search and export](#search-review-and-export) · [Deletion](#deleting-messages) · [Members](#members-and-limits) · [Build](#run-from-source)

<details>
<summary>See the interface with fictional accounts and chats</summary>

All screenshots use fictional accounts and chats. Search was tested with a simulated Telegram client. Results on a live account may differ.

![Chats where the scan found your messages](docs/img/main.png)

[Light theme](docs/img/main-light.png) · [Settings](docs/img/preferences.png) · [Review deletion](docs/img/actions.png)

| Chat messages | Members |
|---|---|
| ![Search and date range in a chat](docs/img/messages.png) | ![Shared chats and available actions](docs/img/members.png) |
| **Export** | **Confirmation** |
| ![Selected chats, attachment types and export progress](docs/img/export.png) | ![Confirming an action in multiple chats](docs/img/confirm.png) |

</details>

## First sign-in

1. Compare the ZIP’s SHA-256 checksum with the release page. Extract the archive to a private, writable folder. Review the [Windows build terms](docs/licenses/WINDOWS.txt). If you agree, run `TGChatManager.exe`. No installer is needed. Windows may warn because the executables are unsigned.
2. Create an app at [my.telegram.org/apps](https://my.telegram.org/apps). Enter your `api_id` and `api_hash` during setup or in “Настройки” (Settings) and press “Сохранить” (Save).
3. Add an account in the sidebar. Enter your phone number, login code and two-step verification password if enabled.

**Upgrading from TG Deleter.** Quit via “Выход” (Exit) and make a secure backup of the application folder. Extract the entire ZIP into the same folder and replace the program files. Existing settings and sessions stay in place. The archive includes an identical `TGDeleter.exe` for old shortcuts. Run only one EXE at a time.

**Keep the app folder private.** It contains `api_config.json` with credentials in plain text, sessions and a log. A `.session` file grants account access. If one leaks, end that session in Telegram under Settings → Devices. [Files to protect](SECURITY.md).

## Search, review and export

Press “Сканировать” (Scan) or `Ctrl+S`. The scan covers current dialogs of the selected types. In groups and private chats, Telegram searches by sender. **An empty result ends the general scan for that chat** without a history check. For broadcast channels or when search is unavailable, the app reads history from newest to oldest.

- At N = 10 (default) or 50, the scan keeps up to N of your messages per chat. When reading history, it checks at most the latest `max(100, 15*N)` messages **from all senders** - 150 or 750 respectively. Older messages can be missed.
- “Без ограничения” (Unlimited) removes N. If set, `scan_limit` in Settings still caps the number of search results or history entries read per chat. Leave it blank to remove that cap.
- The single-chat CLI scan also checks history if search fails or no messages pass the authorship check. Both checks use `scan_limit`.

Open “Параметры” (Scan options) to set the chat types and depth. Search the loaded results by name or exact chat ID with `Ctrl+F`. Press Enter to open the first match, or use the arrow in a row. Checkboxes select chats for batch actions. “Отмеченные” (Checked) shows the whole selection across filters. “Снять все” (Clear all) also clears hidden selections.

On the Chats screen, CSV saves chat names, IDs, types and counts. **JSON includes message previews for all loaded chats, even hidden ones.** In an open chat, CSV and JSON both save the entire loaded scan for that chat, regardless of search or checkboxes.

In an open chat, search checks previews (the first 50 characters of text or caption). Scroll through all matches. Changing the query clears message checkboxes. In Chats and Messages, selecting visible items includes rows whose center is on screen. Export and Members use pages of 40 rows for long lists.

In “Экспорт” (Export), select chats and optionally enable “Скачивать вложения” (Download attachments). Check the per-chat limit in Settings (`export_message_limit`, blank for all available history), then press “Экспортировать выбранные” (Export selected). The app reads accessible history **from all senders** without a prior scan. Scan results, text search and deletion dates do not restrict it.

Each new `TG_Chat_Manager_export_<session>_<time>/` folder contains a shared `manifest.json`. Each chat has `messages.html` for the browser and `messages.jsonl` with one record per message. Attachments go into `media/`. Existing `TG_Deleter_export_*` archives stay in place.

## Deleting messages

**Deleted messages cannot be restored.** Stopping leaves completed actions in place. Check the account and chats before confirming. If you need a readable copy, export it first and open it to verify the contents.

In a chat, choose “Другие действия” (More actions), pick one of the first four modes below, then choose “Проверить удаление” (Review deletion). Review the scope before confirming. The last action appears on the Chats screen when you check at least one chat.

| Button | Which of your messages it affects |
|---|---|
| Удалить выбранные (Delete selected) | Only checked messages in the open chat that fall within the date range. |
| Удалить всё здесь (Delete all here) | All loaded scan results in the open chat within the date range, including rows hidden by text search or outside the current view. |
| Удалить кроме этого (Delete except here) | All loaded scan results in every other chat, even unchecked or filtered-out chats. The open chat stays intact. |
| Без скана (Without scan) | All your accessible messages in the open chat, including those outside the scan. |
| Удалить в выбранных чатах (Delete in selected chats) | The same no-scan operation in **every checked chat**, even those hidden by filters. “Снять с видимых” (Clear visible) keeps hidden selections. Check rows marked `[скрыт]` (hidden) before confirming. |

Dates (`YYYY-MM-DD`) include both endpoints and apply only to the first two buttons. Blank fields leave the range open. When deleting scan results, the app rechecks authorship before each batch.

The last two buttons delete as they search, without a preview list. **If a chat contains 102 of your messages and the scan showed 10, all 102 can be deleted.** Text search, dates, message checkboxes and scan depth do not limit deletion. If search is unavailable or **the first page is empty**, the app checks history. Only this history check uses `scan_limit`.

![Two chats selected. The second is hidden by a filter and still included in the operation](docs/img/delete-confirm.png)

After a deletion request, the app checks each message ID again. Only confirmed removals disappear from the list and cache. Incomplete responses leave unverified messages in place. Stopping cannot recall a request that was already sent. Run a fresh scan to check what remains, keeping the scan limits in mind.

## Results and screen privacy

“Результаты и журнал” (Results and log) keeps up to 50 operation summaries in memory for the current profile. It separates successful, skipped, failed and unverified items. Only one operation can run at a time. Press `Esc` to request a stop, then wait for the outcome.

Use “Приватность” (Privacy) or `Ctrl+Shift+P` before sharing your screen. It hides names, IDs, avatars, phone numbers, previews and the log. Finish or stop the active operation before switching. Turn privacy off to start new actions. Privacy mode does not encrypt existing logs, settings, exports or session files.

On exit, the app saves filters, search text, sort order, scroll positions and the open chat to `window_state.json` per account. It reopens a chat only when it is still in that profile’s cache. Deletion selections are never restored.

[Private view](docs/img/privacy.png) · [Results](docs/img/results.png)

## Members and limits

In “Участники” (Members), chats where you can remove the person are preselected for removal. **Banning is on by default.** Check the person, chat list and mode. In supergroups and channels, removal without a ban requires a second step to lift the ban. An error or interruption can leave it in place. Check each chat’s result.

“Снять бан” (Unban) uses the current account’s journal. Lifting a ban does not bring the person back. Inviting them to selected groups and channels is a separate action. If you lack removal rights, you can look up admins who have them.

Respect privacy settings and Telegram’s [API Terms of Service](https://core.telegram.org/api/terms). Bulk invitations can lead to account restrictions. The project is independent of Telegram.

Each account has a separate cache and ban journal. Pause or stop long operations and watch the countdown during a `FloodWait`. When the tray is available, closing the window hides the app. Choose “Выход” (Exit) to quit.

## Run from source

Install Git and put Python 3.10+ on your `PATH`.

```powershell
git clone https://github.com/therudywolf/tg-chat-manager.git
cd tg-chat-manager
.\run.bat
```

`run.bat` creates `venv\`, installs dependencies and opens the window. Build with `.\build.ps1`. With the build dependencies installed, `python build_exe.py --preview` puts both copies in `dist/ui-preview/` without replacing the executables in the project root.

After `python -m pip install .`, the `tg-chat-manager` package provides the `tg-chat-manager` command. The old `tg-deleter` command accepts the same arguments.

[Guide](docs/GUIDE.en.md) · [Terminal and Docker for one chat](docs/GUIDE.en.md#terminal-and-docker)

## Checks

[![Tests](https://github.com/therudywolf/tg-chat-manager/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/therudywolf/tg-chat-manager/actions/workflows/tests.yml) [![Secret scan](https://github.com/therudywolf/tg-chat-manager/actions/workflows/gitleaks.yml/badge.svg?branch=main)](https://github.com/therudywolf/tg-chat-manager/actions/workflows/gitleaks.yml)

```bash
python -m pip install -r requirements-test.txt
python -m ruff check .
python -m pytest -q
```

The [CI workflow](.github/workflows/tests.yml) defines Linux checks on Python 3.10 and 3.13 and a Windows build and checks on Python 3.12.10. [Release checks](docs/STATUS.md) · [Changelog](CHANGELOG.md)

## Licence

The Windows package includes [third-party notices](THIRD_PARTY_NOTICES.md). `REBUILD.zip` contains application, Pyrogram and pystray sources and rebuild instructions. Redistribute the complete Windows package, including `LICENSE`, `NOTICE`, `WINDOWS.txt`, both third-party notice files and `REBUILD.zip`.

[Rudy Wolf](https://github.com/therudywolf) provides the original work in this version under [PolyForm Noncommercial 1.0.0](LICENSE). You may study, run, modify and share the code for noncommercial purposes. Commercial use requires separate permission from the rights holder.

**When sharing any part of the software**, including a modified version, give each recipient the licence text or [its URL](https://polyformproject.org/licenses/noncommercial/1.0.0) and keep both lines from [NOTICE](NOTICE) intact.

```text
Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
```

If you use this code in your project, please credit [Rudy Wolf](https://github.com/therudywolf) and link to [the original repository](https://github.com/therudywolf/tg-chat-manager) in your README.

[Third-party notices](THIRD_PARTY_NOTICES.md) · [Report a vulnerability](SECURITY.md)

[How to contribute](CONTRIBUTING.md)
