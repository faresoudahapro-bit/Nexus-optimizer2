"""Accès au registre Windows derrière une petite interface (testable sans Windows).

* WinRegistry : implémentation réelle (module winreg de la bibliothèque standard, pas de PowerShell :
  plus rapide et plus léger).
* Les valeurs gérées sont uniquement des DWORD de la ruche utilisateur (HKCU) : aucun droit administrateur.
"""
from __future__ import annotations

import sys
from typing import Protocol

IS_WINDOWS = sys.platform == "win32"


class RegistryError(RuntimeError):
    pass


class RegistryBackend(Protocol):
    def read(self, hive: str, path: str, name: str) -> int | None: ...
    def write(self, hive: str, path: str, name: str, value: int) -> None: ...
    def delete(self, hive: str, path: str, name: str) -> None: ...
    def notify_change(self, topic: str) -> None: ...


class WinRegistry:
    """Registre réel. Lève RegistryError si une opération échoue (accès refusé, clé protégée...)."""

    def __init__(self) -> None:
        if not IS_WINDOWS:
            raise RegistryError("Le registre Windows n'est disponible que sous Windows.")
        import winreg
        self._w = winreg
        self._hives = {"HKCU": winreg.HKEY_CURRENT_USER}

    def _hive(self, name: str):
        try:
            return self._hives[name]
        except KeyError as exc:
            raise RegistryError(f"Ruche non gérée : {name}") from exc

    def read(self, hive: str, path: str, name: str) -> int | None:
        w = self._w
        try:
            with w.OpenKey(self._hive(hive), path, 0, w.KEY_READ | w.KEY_WOW64_64KEY) as key:
                value, kind = w.QueryValueEx(key, name)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise RegistryError(f"Lecture impossible ({path}\\{name}) : {exc}") from exc
        return int(value) if kind == w.REG_DWORD else None

    def write(self, hive: str, path: str, name: str, value: int) -> None:
        w = self._w
        try:
            with w.CreateKeyEx(self._hive(hive), path, 0, w.KEY_SET_VALUE | w.KEY_WOW64_64KEY) as key:
                w.SetValueEx(key, name, 0, w.REG_DWORD, int(value))
        except OSError as exc:
            raise RegistryError(f"Écriture refusée ({path}\\{name}) : {exc}") from exc

    def delete(self, hive: str, path: str, name: str) -> None:
        w = self._w
        try:
            with w.OpenKey(self._hive(hive), path, 0, w.KEY_SET_VALUE | w.KEY_WOW64_64KEY) as key:
                w.DeleteValue(key, name)
        except FileNotFoundError:
            return  # déjà absent : l'état voulu est atteint
        except OSError as exc:
            raise RegistryError(f"Suppression impossible ({path}\\{name}) : {exc}") from exc

    def notify_change(self, topic: str = "ImmersiveColorSet") -> None:
        """Prévient Windows (WM_SETTINGCHANGE) pour que le changement s'applique sans se déconnecter."""
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_wchar_p,
                                               wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        user32.SendMessageTimeoutW.restype = wintypes.LPARAM
        result = ctypes.c_size_t(0)
        # HWND_BROADCAST = 0xFFFF, WM_SETTINGCHANGE = 0x1A, SMTO_ABORTIFHUNG = 0x2
        user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, topic, 0x0002, 3000, ctypes.byref(result))
