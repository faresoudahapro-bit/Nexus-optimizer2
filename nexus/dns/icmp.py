"""Ping ICMP (mesure SÉPARÉE de la résolution DNS, jamais utilisée pour classer)."""
from __future__ import annotations

import ipaddress
import re
import subprocess
import sys

_WIN_AVG = re.compile(r"(?:Average|Moyenne|Durchschnitt|Promedio|Media)\s*=\s*(\d+)\s*ms", re.I)
_WIN_EACH = re.compile(r"(?:time|temps|Zeit|tiempo|tempo)\s*[=<]\s*(\d+)\s*ms", re.I)
_NIX_AVG = re.compile(r"=\s*[\d.]+/([\d.]+)/")


def parse_ping_output(text: str) -> float | None:
    m = _WIN_AVG.search(text) or _NIX_AVG.search(text)
    if m:
        return float(m.group(1))
    vals = [float(x) for x in _WIN_EACH.findall(text)]
    return sum(vals) / len(vals) if vals else None


def ping_avg_ms(address: str, count: int = 3, timeout_ms: int = 1000) -> float | None:
    ip = ipaddress.ip_address(address)  # validation : jamais de chaîne arbitraire
    if sys.platform == "win32":
        cmd = ["ping.exe", "-n", str(count), "-w", str(timeout_ms), str(ip)]
        flags = 0x08000000
    else:
        cmd = ["ping", "-c", str(count), "-W", str(max(1, timeout_ms // 1000)), str(ip)]
        flags = 0
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=count * (timeout_ms / 1000 + 1) + 2,
                             creationflags=flags).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_ping_output(out)
