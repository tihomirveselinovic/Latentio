"""Log file for diagnosing problems: Documents/OpenSEM-Studio/logs/opensem.log

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

_logger = None


def log_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), "Documents", "OpenSEM-Studio", "logs")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        import tempfile
        d = tempfile.gettempdir()
    return d


def get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        _logger = logging.getLogger("opensem")
        _logger.setLevel(logging.INFO)
        try:
            h = RotatingFileHandler(os.path.join(log_dir(), "opensem.log"), maxBytes=1_000_000,
                                    backupCount=2, encoding="utf-8")
            h.setFormatter(logging.Formatter("%(asctime)s [%(threadName)s] %(levelname)s %(message)s"))
            _logger.addHandler(h)
        except OSError:
            _logger.addHandler(logging.NullHandler())
        from . import __version__
        _logger.info("---- OpenSEM-Studio %s, Python %s, %s, frozen=%s", __version__, sys.version.split()[0],
                     sys.platform, getattr(sys, "frozen", False))
    return _logger
