# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Reject tracked paths matching repository ignore rules, even after git add -f."""
from pathlib import Path
import subprocess
import sys


def main():
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--ignored", "--exclude-per-directory=.gitignore"],
        cwd=Path(__file__).resolve().parents[1], capture_output=True,
    )
    if result.returncode:
        print("Cannot inspect the Git index.", file=sys.stderr)
        return 2
    count = result.stdout.count(b"\0")
    if count:
        print(f"Blocked {count} ignored file(s) in the index. Inspect locally with "
              "git ls-files -ci --exclude-per-directory=.gitignore", file=sys.stderr)
        return 1
    print("No ignored files in the Git index.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
