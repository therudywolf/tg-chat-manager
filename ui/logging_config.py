
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Logging configuration with file rotation."""
import os
import logging
from logging.handlers import RotatingFileHandler

from ui.privacy import is_private


def allow_log(record):
    """В режиме показа не отправляем чувствительные записи ни в файл, ни в консоль."""
    return not is_private()


def setup_file_logging(log_dir: str, level: int = logging.DEBUG):
    """Add a rotating file handler to the tg_deleter logger.
    
    Creates log files in log_dir with max 5MB per file, 3 backups.
    """
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "tg_deleter.log")
    
    handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,  # 5 MB
        backupCount=3,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(
        "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    
    logger = logging.getLogger("tg_deleter")
    logger.addFilter(allow_log)
    logger.addHandler(handler)
    
    return log_path
