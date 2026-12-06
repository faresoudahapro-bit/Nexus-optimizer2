"""Empreinte minimale : priorité basse + « mode efficacité » Windows pour le processus de l'application.

Objectif : NEXUS OPTIMIZER ne doit jamais prendre de temps CPU à un jeu ou à une autre application.
Tout est facultatif et silencieux en cas d'échec (jamais bloquant). Sans effet hors Windows.
"""
from __future__ import annotations

import logging
import sys

import psutil

log = logging.getLogger("nexus.power")

_PROCESS_POWER_THROTTLING = 4          # ProcessInformationClass de SetProcessInformation
_THROTTLING_EXECUTION_SPEED = 0x1


def _set_efficiency_mode(enabled: bool) -> bool:
    """EcoQoS : Windows place le processus sur les cœurs économes et baisse sa fréquence (Windows 10 1709+)."""
    import ctypes
    from ctypes import wintypes

    class PowerThrottlingState(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    state = PowerThrottlingState(1, _THROTTLING_EXECUTION_SPEED, _THROTTLING_EXECUTION_SPEED if enabled else 0)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetProcessInformation.restype = wintypes.BOOL
    return bool(k32.SetProcessInformation(k32.GetCurrentProcess(), _PROCESS_POWER_THROTTLING,
                                          ctypes.byref(state), ctypes.sizeof(state)))


def set_low_footprint(enabled: bool) -> bool:
    """Active/désactive la priorité basse et le mode efficacité. Retourne True si la priorité a été changée."""
    if sys.platform != "win32":
        return False
    changed = False
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if enabled else psutil.NORMAL_PRIORITY_CLASS)
        changed = True
    except (psutil.Error, AttributeError, OSError):
        log.warning("Impossible de changer la priorité du processus", exc_info=True)
    try:
        _set_efficiency_mode(enabled)
    except Exception:  # noqa: BLE001 - fonctionnalité optionnelle selon la version de Windows
        log.info("Mode efficacité Windows indisponible", exc_info=True)
    return changed
