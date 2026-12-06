"""Droits administrateur : demandés uniquement quand une modification système l'exige."""
from __future__ import annotations

import ctypes
import sys


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """Relance l'application avec élévation UAC (l'utilisateur voit l'invite Windows)."""
    if sys.platform != "win32":
        return False
    frozen = getattr(sys, "frozen", False)
    exe = sys.executable
    params = "" if frozen else f'"{sys.argv[0]}"'
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        return rc > 32
    except Exception:
        return False
