"""Informations système réelles (psutil + PowerShell/CIM). Rien n'est inventé : None = indisponible."""
from __future__ import annotations

import platform
import socket
import urllib.request

import psutil

from .shell import IS_WINDOWS, ShellError, run_powershell


def local_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("203.0.113.1", 9))  # aucun paquet envoyé : sert à choisir la route
            return s.getsockname()[0]
    except OSError:
        return None


def interface_for_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    for name, addrs in psutil.net_if_addrs().items():
        if any(a.address == ip for a in addrs):
            return name
    return None


def static_info() -> dict:
    info = {"cpu_name": platform.processor() or None, "gpu_names": [], "ram_total": psutil.virtual_memory().total,
            "cores": psutil.cpu_count(logical=False), "threads": psutil.cpu_count(logical=True)}
    if IS_WINDOWS:
        try:
            out = run_powershell("(Get-CimInstance Win32_Processor | Select-Object -First 1).Name", timeout=20).stdout
            info["cpu_name"] = out.strip() or info["cpu_name"]
            out = run_powershell("Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }", timeout=20).stdout
            info["gpu_names"] = [l.strip() for l in out.splitlines() if l.strip()]
        except ShellError:
            pass
    ip = local_ip()
    info["local_ip"] = ip
    info["interface"] = interface_for_ip(ip)
    return info


def public_ip(timeout: float = 5.0) -> str:
    """Exécuté uniquement sur demande de l'utilisateur."""
    with urllib.request.urlopen("https://api.ipify.org", timeout=timeout) as r:  # noqa: S310
        return r.read().decode().strip()


def human_bytes(n: float) -> str:
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or unit == "To":
            return f"{n:.0f} {unit}" if unit == "o" else f"{n:.1f} {unit}"
        n /= 1024
