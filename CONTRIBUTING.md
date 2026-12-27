# Contributing

[Report a bug](https://github.com/therudywolf/tg-chat-manager/issues/new/choose) or open a pull request. Use [private reporting](SECURITY.md#english) for vulnerabilities. For a bug, give the version (`python script.py --version`), what you did, what you expected and what happened. Do not paste real chat content, ids, usernames, logs or session files: read anything you attach first.

## Development

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-test.txt -r requirements-build.txt
pip install -e . pre-commit
pre-commit install                # gitleaks, private-key and large-file checks on each commit
python tools/check_tracked.py
ruff check .
pytest
```

`ruff check .` and `pytest` must pass; CI runs both on Linux with Python 3.10 and 3.13 and on Windows with Python 3.12.10. GUI tests require `customtkinter` and a display in CI.

Commits: `type(scope): summary` (conventional commits), imperative mood, one line up to 72 characters, in English.

## Privacy rules

Nothing from a real Telegram account goes into the repo, tests and comments included.

- No `api_id` or `api_hash`, and none of these files: `api_config.json`, `config.json`, `accounts_profiles.json`, `*.session*`, `*.sqlite*`, `*.db`, `scan_cache_*.json`, `member_actions_*.jsonl`, logs, exports. `api_config.example.json` is the only config file that belongs in git.
- Test fixtures use invented names, chat titles, usernames and ids (`Иван Петров`, `-1001234567890`). Do not copy a name, title or id from your own chats, not even for a test.

Run `git diff --cached --stat` before committing. The local hook and CI reject files in the Git index that match repository ignore rules, including CSV, JSON and JSONL exports. The tracked configuration example is an exception. Gitleaks also checks for secret patterns. Inspect any screenshots and binary metadata separately.

## Licence

By contributing you license your work under the PolyForm Noncommercial License 1.0.0, like the rest of the project (see [LICENSE](LICENSE)).
