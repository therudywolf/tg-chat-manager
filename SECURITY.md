# Безопасность · Security

**Русский** · [English](#english)

## Сообщить об уязвимости

[Открыть приватный отчёт на GitHub](https://github.com/therudywolf/tg-chat-manager/security/advisories/new). Для отчёта достаточно версии, места сбоя, ожидаемого результата и шагов на вымышленных данных. Не публикуйте уязвимости в Issues. Исправления выходят для актуальной версии.

### Что хранить в тайне

| Данные | Риск |
| --- | --- |
| `*.session` и сопутствующие файлы | Доступ к аккаунту без повторного входа. |
| `api_config.json`, прежний `.env` | Ключи приложения могут храниться открытым текстом. |
| `config.json`, `accounts_profiles.json`, `window_state.json`, `temp/` | Профили, аватары, открытый чат и запросы поиска. |
| Кэш скана, журнал участников, `tg_deleter.log` и его копии | Имена, идентификаторы, фрагменты сообщений и пути. |
| Экспорт, включая файлы CSV, JSON и вложения | Переписка и данные других участников, в том числе скрытые фильтром. |

Держите папку программы и резервные копии в закрытом месте. Не прикладывайте их к отчётам. Режим приватности скрывает сведения на экране, файлы на диске остаются.

Если файл сессии стал доступен посторонним, завершите соответствующую сессию в официальном клиенте Telegram через «Настройки» → «Устройства». Удаление файла на компьютере само по себе не отзывает доступ.

## English

[Report a vulnerability privately on GitHub](https://github.com/therudywolf/tg-chat-manager/security/advisories/new). Include the affected version, what went wrong, what you expected and steps using invented data. Keep security reports out of public issues. Fixes target the current release.

Keep the application folder and backups private. A session file can grant account access. API credentials in `api_config.json` or an old `.env` can be plain text. Profiles, saved searches, caches, avatars, logs, member records and exports may reveal names, chat IDs, local paths and messages. Screen privacy leaves these files on disk.

Do not upload account data, keys, raw logs or exports. If a session file was exposed, terminate that session in the official Telegram client under Settings → Devices. Deleting the local file alone does not revoke access.
