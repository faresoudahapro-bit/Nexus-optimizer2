"""Journalisation dans %APPDATA%\\NexusOptimizer\\logs\\nexus.log (rotation)."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from .paths import logs_dir


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    log = logging.getLogger("nexus")
    if log.handlers:
        return log
    log.setLevel(level)
    handler = RotatingFileHandler(
        logs_dir() / "nexus.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    log.addHandler(handler)
    return log
