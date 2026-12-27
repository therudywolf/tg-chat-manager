# Guide

[Русский](GUIDE.md) · **English**

TG Chat Manager 0.9.0-beta.4 · [Download and first sign-in](../README.en.md#first-sign-in)

## Verify the ZIP

Download the [Windows ZIP](https://github.com/therudywolf/tg-chat-manager/releases/download/v0.9.0-beta.4/TGChatManager-0.9.0-beta.4-windows-x64.zip) and [SHA-256 file](https://github.com/therudywolf/tg-chat-manager/releases/download/v0.9.0-beta.4/TGChatManager-0.9.0-beta.4-windows-x64.zip.sha256) to the same folder. Open PowerShell in that folder.

```powershell
$zip = 'TGChatManager-0.9.0-beta.4-windows-x64.zip'
$expected = (Get-Content -LiteralPath "$zip.sha256" -Raw).Split(' ')[0]
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw 'SHA-256 mismatch' }
$actual
```

The expected SHA-256 for the ZIP is `889891cc15a7a10057d05763c7d91c4ca77f4b894dfbbd2b95ad953ccd9d9a89`. Do not run the program if the hashes differ. The executables are unsigned. The checksum verifies file integrity. See the [release notes](https://github.com/therudywolf/tg-chat-manager/releases/tag/v0.9.0-beta.4) for the update procedure and Windows terms.

## Accounts

Several Pyrogram sessions in one window, switched from the sidebar. Each account has its own profile, scan cache and ban journal. Login is phone, code, then the 2FA password if one is set.

## Scan

The scan covers current dialogs of the selected types. In groups and private chats, Telegram searches by sender. **An empty result ends the general scan for that chat** without a history check. For broadcast channels or when search is unavailable, the app reads history from newest to oldest.

- At N = 10 (default) or 50, the scan keeps up to N of your messages per chat. When reading history, it checks at most the latest `max(100, 15*N)` messages **from all senders** - 150 or 750 respectively. Older messages can be missed.
- “Без ограничения” (Unlimited) removes N. If set, `scan_limit` in Settings still caps the number of search results or history entries read per chat. Leave it blank to remove that cap.

For example, at N = 10 a channel post with 150 newer messages falls outside the history window. Sender search in a group can still find a message that far back. An empty scan does not prove that you never posted.

**Single-chat CLI scan.** If search is unavailable or no messages pass the authorship check, the CLI also reads history. Here `scan_limit` applies separately to search results and to history entries.

Open “Параметры” (Scan options) to set the chat types and depth. Search the loaded results by name or exact chat ID with `Ctrl+F`. Press Enter to open the first match, or use the arrow in a row. Checkboxes select chats for batch actions. “Отмеченные” (Checked) shows the whole selection across filters. “Снять все” (Clear all) also clears hidden selections.

On the Chats screen, CSV saves chat names, IDs, types and counts. **JSON includes message previews for all loaded chats, even hidden ones.** In an open chat, CSV and JSON both save the entire loaded scan for that chat, regardless of search or checkboxes.

In an open chat, search checks previews (the first 50 characters of text or caption). Scroll through all matches. Changing the query clears message checkboxes. In Chats and Messages, selecting visible items includes rows whose center is on screen. Export and Members use pages of 40 rows for long lists.

## Delete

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

The last two buttons delete as they search, without a preview list. Text, dates, message checkboxes and N do not limit deletion. If search is unavailable or **the first page is empty**, the app checks history. Only this history check uses `scan_limit`.

Scan-based deletion fetches up to 100 messages at a time and skips those it cannot verify as yours. “Удалить кроме этого” (Delete except here) takes a snapshot of chats and messages before asking for confirmation. Later results from a running scan are excluded.

After a deletion request, the app checks each message ID again. Only confirmed removals disappear from the list and cache. Incomplete responses leave unverified messages in place. Stopping cannot recall a request that was already sent. Run a fresh scan to check what remains, keeping the scan limits in mind.

## Results and screen privacy

“Результаты и журнал” (Results and log) keeps up to 50 operation summaries in memory for the current profile. It separates successful, skipped, failed and unverified items. Only one operation can run at a time. Press `Esc` to request a stop, then wait for the outcome.

Use “Приватность” (Privacy) or `Ctrl+Shift+P` before sharing your screen. It hides names, IDs, avatars, phone numbers, previews and the log. Finish or stop the active operation before switching. Turn privacy off to start new actions. Privacy mode does not encrypt existing logs, settings, exports or session files.

On exit, the app saves filters, search text, sort order, scroll positions and the open chat to `window_state.json` per account. It reopens a chat only when it is still in that profile’s cache. Deletion selections are never restored.

## Members

Find a person by `@username`, numeric ID, `+phone` or a `t.me` link. Quick search asks Telegram for shared chats. Full search also checks accessible dialogs. If you lack removal rights, you can look up admins who have them.

In “Участники” (Members), chats where you can remove the person are preselected for removal. **Banning is on by default.** Check the person, chat list and mode. In supergroups and channels, removal without a ban requires a second step to lift the ban. An error or interruption can leave it in place. Check each chat’s result.

“Снять бан” (Unban) uses the current account’s journal. Lifting a ban does not bring the person back. Inviting them to selected groups and channels is a separate action. The journal (`member_actions_<session>.jsonl`) may differ from Telegram’s current state. Privacy settings can block invitations, and bulk invites can lead to account restrictions.

A ban, removal from more than 5 chats or invitations to more than 5 chats require an extra checkbox. You can retry failed chats separately. The app waits at least 0.5 s between removals and 1 s between invites.

## Export

“Экспорт” (Export) reads accessible history **from all senders** without a prior scan. Scan results, text search and deletion dates do not restrict it. Check the selected chats, attachments and separate per-chat limit in Settings (`export_message_limit`, blank for all available history).

Each new `TG_Chat_Manager_export_<session>_<time>/` folder contains a shared `manifest.json`. Each chat has `messages.html` for the browser and `messages.jsonl` with one record per message. Attachments go into `media/`. Existing `TG_Deleter_export_*` archives stay in place.

Select chats and attachment types, then press “Экспортировать выбранные” (Export selected). The app writes messages as it reads them, newest first. It processes 1 to 6 chats in parallel (default 2).

## Control and tray

Use `Ctrl+1` through `Ctrl+4` for Chats, Export, Members and Settings. On Chats, `Ctrl+S` starts a scan and `F5` reloads the cache. Use `Ctrl+F` to focus the current search. During an operation, `Esc` requests a stop, including from the log. Otherwise it closes the deletion panel or returns to the previous screen. The “Аккаунт и кэш” (Account and cache) menu manages local profiles. Removing a profile from the list keeps its session file.

The close button hides the window to the system tray and keeps the worker connected. «Выход» in the tray menu or in the sidebar quits. Without a tray backend, the close button quits.

## Terminal and Docker

Running by hand, without `run.bat`:

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python script.py
```

`TgCrypto is missing!` refers to an optional Pyrogram speedup. The standard build uses `pyaes`. `--version` and `--help` run without loading Pyrogram.

After `python -m pip install .`, the `tg-chat-manager` package provides the `tg-chat-manager` command. The old `tg-deleter` command accepts the same arguments.

The CLI handles one chat at a time. Use `login` to sign in and `cli` to scan or delete messages. The following examples run directly from source.

```bash
python script.py login my_account            # phone and code in the terminal
python script.py cli --chat-id -1001234567890
```

The CLI reads `api_config.json`; create it first: `cp api_config.example.json api_config.json` and fill in `api_id` and `api_hash`. The same two commands run in Docker (CLI only). The image holds code and dependencies, no data; the repository folder is mounted over `/app`, so `api_config.json` and the sessions survive between runs:

```bash
docker build -t tg-chat-manager .
docker run -it -v "$(pwd):/app" tg-chat-manager login my_account
docker run -it -v "$(pwd):/app" tg-chat-manager cli --chat-id -1001234567890
```

Windows is the primary platform. Automated GUI tests on Linux run under Xvfb.

## Your own .exe

```powershell
.\build.ps1
```

After building, run `python tools/release_notices.py --output dist/notices` with the same Python 3.12.10 environment and the dependencies from `requirements-build.txt` installed. The tool checks both executable names and the Python runtime. Include `THIRD_PARTY_LICENSES.txt` and `REBUILD.zip` alongside the executables, `LICENSE`, `NOTICE`, [WINDOWS.txt](licenses/WINDOWS.txt) and the [component notices](../THIRD_PARTY_NOTICES.md).

The build produces `TGChatManager.exe` and a copy named `TGDeleter.exe` for existing shortcuts. To update, quit via “Выход” (Exit) and make a secure backup of the application folder. Extract the entire ZIP into that folder, replacing the program files. Run only one of them. Settings, sessions and the `tg_deleter.log` file stay there.

After the build, `tools/check_exe.py` unpacks the `.exe` and looks inside for paths of this machine: the home folder, the project folder, stray `.pyc` files. The build fails if it finds any. To look for your own list of words that must not be in a release: `venv\Scripts\python tools\check_exe.py --words words.txt`.

## What the program keeps next to itself

`api_config.json`, `config.json`, `accounts_profiles.json`, `*.session`, `scan_cache_<session>.json`, `window_state.json`, `member_actions_<session>.jsonl`, `temp/`, `tg_deleter.log` with its rotated copies (DEBUG level: chat titles, ids, your username, local paths), and the export folders. All of them are in `.gitignore`. More in [SECURITY.md](../SECURITY.md).

## For developers

```
core.py            Telegram logic: config, scan, delete, members, export
script.py          Entry point: GUI by default, `cli` and `login` subcommands
gui.py             Re-export of ui.app.run_gui
ui/                CustomTkinter interface
  app.py           Main window, queue dispatch, tray and background mode
  worker.py        Background asyncio + Pyrogram thread
  *_frame.py       Screens: chats, messages, export, members, settings, sidebar
  *_dialog.py      Login, confirmation, "who can remove"
  progress_strip.py  One strip for stage, counter, time and estimate
assets/            App icon and its generator (make_icon.py)
tests/             pytest suite; conftest.py points the program's data folder at a temp dir
tools/             make_screenshots.py: README pictures on invented data
                   check_exe.py: what is inside the built .exe, any paths of the build machine
build.ps1, build_exe.py   Windows .exe build (PyInstaller)
run.bat            Windows launcher
```

```bash
pip install -r requirements-test.txt
ruff check .
pytest
python -m tests.bench_big_history     # before/after of the scan on a fake Telegram
```

[CI](../.github/workflows/tests.yml) defines Linux tests on Python 3.10 and 3.13 under Xvfb and Windows checks on 3.12.10, including both EXEs. Use `requirements-test.txt` for tests and `requirements-build.txt` for Windows builds. Run `python tools/check_layout.py` on Windows for an offline layout check. The separate workflow runs Gitleaks.

With 12 synthetic dialogs, a scan at depth 10 found 82 messages. Unlimited search and history traversal both found 142 messages in 24 and 474 requests respectively. Deleting 1,000 of the account’s messages from a 10,000-message chat used 11 searches, 10 deletion calls and 10 verification calls. No live Telegram timings were measured.
