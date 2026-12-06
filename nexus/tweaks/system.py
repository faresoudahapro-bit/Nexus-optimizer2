"""Petits utilitaires Windows : version du système, redémarrage de l'Explorateur."""
from __future__ import annotations

import logging
import subprocess
import sys
import time

import psutil

log = logging.getLogger("nexus.tweaks")
_CREATE_NO_WINDOW = 0x08000000


def windows_build() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        return int(sys.getwindowsversion().build)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return None


def is_windows11() -> bool:
    build = windows_build()
    return build is not None and build >= 22000


def _explorer_running() -> bool:
    return any((p.info.get("name") or "").lower() == "explorer.exe" for p in psutil.process_iter(["name"]))


def restart_explorer(wait_s: float = 4.0) -> None:
    """Ferme l'Explorateur puis s'assure qu'il revient (Windows le relance souvent seul)."""
    if sys.platform != "win32":
        raise RuntimeError("Disponible uniquement sous Windows.")
    subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], capture_output=True, creationflags=_CREATE_NO_WINDOW,
                   timeout=15)
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if _explorer_running():
            return
        time.sleep(0.25)
    subprocess.Popen(["explorer.exe"], creationflags=_CREATE_NO_WINDOW)
