"""Chemins de l'application (données utilisateur et ressources embarquées)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

DATA_DIR_NAME = "NexusOptimizer"


def app_data_dir() -> Path:
    override = os.environ.get("NEXUS_DATA_DIR")
    if override:
        p = Path(override)
    elif os.environ.get("APPDATA"):
        p = Path(os.environ["APPDATA"]) / DATA_DIR_NAME
    else:
        p = Path.home() / ".nexus_optimizer"
    p.mkdir(parents=True, exist_ok=True)
    return p


def logs_dir() -> Path:
    p = app_data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource_path(relative: str) -> Path:
    """Fonctionne en mode script et dans l'EXE PyInstaller (sys._MEIPASS)."""
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) if base else Path(__file__).resolve().parents[2]
    return root / relative
