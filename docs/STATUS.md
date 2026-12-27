# TG Chat Manager · проверка выпуска

**[Скачать для Windows x64](https://github.com/therudywolf/tg-chat-manager/releases/download/v0.9.0-beta.4/TGChatManager-0.9.0-beta.4-windows-x64.zip)** · [Выпуск v0.9.0-beta.4](https://github.com/therudywolf/tg-chat-manager/releases/tag/v0.9.0-beta.4) · [Руководство](GUIDE.md) · [English](GUIDE.en.md#verify-the-zip)

Версия 0.9.0-beta.4 опубликована 27 декабря 2026 года как предварительная. Переходите по ссылке на конкретную версию. Метка Latest указывает на прежний выпуск TG Deleter.

## Проверка архива

1. Сохраните [ZIP](https://github.com/therudywolf/tg-chat-manager/releases/download/v0.9.0-beta.4/TGChatManager-0.9.0-beta.4-windows-x64.zip) и [файл SHA-256](https://github.com/therudywolf/tg-chat-manager/releases/download/v0.9.0-beta.4/TGChatManager-0.9.0-beta.4-windows-x64.zip.sha256) в одну папку.
2. Откройте PowerShell в этой папке и выполните команды ниже. При несовпадении сумм не запускайте программу.
3. Сравните результат со значением под примером. Контрольная сумма подтверждает совпадение файлов. Цифровой подписи издателя у EXE нет.

```powershell
$zip = 'TGChatManager-0.9.0-beta.4-windows-x64.zip'
$expected = (Get-Content -LiteralPath "$zip.sha256" -Raw).Split(' ')[0]
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
if ($actual -ne $expected) { throw 'SHA-256 mismatch' }
$actual
```

| Файл | SHA-256 |
| --- | --- |
| ZIP для Windows | `889891cc15a7a10057d05763c7d91c4ca77f4b894dfbbd2b95ad953ccd9d9a89` |
| `TGChatManager.exe` и `TGDeleter.exe` | `9321bf419d0ee6d021a81b70ad314cd57a67dc536cda9f8a705a565a75b924b7` |

При обновлении закройте приложение через «Выход», сделайте защищённую копию прежней папки и распакуйте весь комплект в рабочую папку. Прочитайте [условия сборки](licenses/WINDOWS.txt). Открывайте только одну копию. Старые ярлыки могут по-прежнему запускать `TGDeleter.exe`.

## Что проверено

[Коммит выпуска e7bd97d](https://github.com/therudywolf/tg-chat-manager/commit/e7bd97d3cb99793f81d8e05a9d85328d7f710938) · [Тесты и сборка](https://github.com/therudywolf/tg-chat-manager/actions/runs/52043592804) · [Поиск секретов](https://github.com/therudywolf/tg-chat-manager/actions/runs/52043592834)

| Среда | Результат для v0.9.0-beta.4 |
| --- | --- |
| Windows, Python 3.12.10 | 690 тестов прошли. Собраны обе копии EXE, проверены ресурсы версий, состав и уведомления. |
| Ubuntu, Python 3.10 и 3.13 | По 689 тестов прошли. В каждой среде пропущена одна проверка ресурсов Windows. |
| Чистая установка и обновление | Проверены запуск, копия для старых ярлыков и сохранность восьми файлов вымышленного профиля. |
| Интерфейс | Проверена прокрутка до последней строки среди 10 001 чата и 100 001 сообщения. Проверены малая высота панели и масштабы от 100 до 200%. |

Данные вымышленные. Эти проверки не подтверждают вход в Telegram, полноту серверного поиска или удаление в реальных чатах. [Ограничения скана](GUIDE.md#скан) · [Что именно удаляется](GUIDE.md#удаление).

## Сборка и прежние версии

В распакованном ZIP суммы файлов перечислены в `SHA256SUMS.txt`. Архив `REBUILD.zip` содержит исходники приложения и библиотек Pyrogram и pystray с инструкцией. Для проверки своего EXE запустите в корне исходников `python tools/check_exe.py TGChatManager.exe` тем же Python с PyInstaller, которым собрали программу.

В версии 0.9.0-beta.1 данные сборки содержали локальный путь. Исполняемый файл и его контрольная сумма сняты с распространения. Тег, исходный код и лицензии сохранены. Для ранее скачанных копий рекомендуется обновление.

[История изменений](../CHANGELOG.md) · [Состав поставки](../THIRD_PARTY_NOTICES.md) · [Сообщить об уязвимости](../SECURITY.md)
