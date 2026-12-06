"""Exécution sécurisée de PowerShell.

Règle anti-injection : les scripts sont des CONSTANTES du code. Toute donnée variable
(index d'interface, adresses IP...) est transmise par variables d'environnement NX_*,
jamais concaténée dans la commande.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from dataclasses import dataclass

log = logging.getLogger("nexus.shell")
IS_WINDOWS = sys.platform == "win32"
_CREATE_NO_WINDOW = 0x08000000


class ShellError(RuntimeError):
    pass


@dataclass
class ShellResult:
    returncode: int
    stdout: str
    stderr: str


def run_powershell(script: str, env: dict[str, object] | None = None, timeout: int = 30) -> ShellResult:
    if not IS_WINDOWS:
        raise ShellError("PowerShell n'est disponible que sous Windows.")
    full_env = os.environ.copy()
    for k, v in (env or {}).items():
        full_env[f"NX_{k.upper()}"] = str(v)
    prefix = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';"
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", prefix + script]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, env=full_env,
                              creationflags=_CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise ShellError("La commande PowerShell a dépassé le délai autorisé.") from exc
    except OSError as exc:
        raise ShellError(f"Impossible de lancer PowerShell : {exc}") from exc
    res = ShellResult(proc.returncode, proc.stdout.decode("utf-8", "replace").strip(),
                      proc.stderr.decode("utf-8", "replace").strip())
    if res.returncode != 0:
        log.error("PowerShell rc=%s : %s", res.returncode, res.stderr)
        raise ShellError(res.stderr or f"Code de retour {res.returncode}")
    return res
