"""Lecture / application / restauration du DNS Windows, interface par interface.

* Jamais toutes les interfaces à la fois : une seule interface (index validé en direct).
* Instantané AVANT modification enregistré dans le centre de sauvegarde, avec détection DHCP
  (clé NameServer du registre : vide = automatique) pour restaurer exactement l'état initial.
* Toutes les valeurs variables passent par variables d'environnement (pas d'injection).
"""
from __future__ import annotations

import json
import logging
import re
import socket
import time
from dataclasses import asdict, dataclass, field

from ..core.backup import BackupManager
from ..core.shell import run_powershell
from . import resolver
from .providers import validate_ip

log = logging.getLogger("nexus.dns")


class DnsError(RuntimeError):
    pass


@dataclass
class AdapterDns:
    name: str
    index: int
    guid: str
    description: str
    media: str
    v4: list[str] = field(default_factory=list)
    v4_dhcp: bool = True
    v6: list[str] = field(default_factory=list)
    v6_dhcp: bool = True

    @property
    def kind(self) -> str:
        m = self.media.lower()
        if "802.11" in m or "wi-fi" in m or "wireless" in m:
            return "Wi-Fi"
        if "802.3" in m or "ethernet" in m:
            return "Ethernet"
        return self.media or "Inconnu"

    def describe(self) -> str:
        def fam(servers, dhcp):
            if dhcp:
                return "automatique (DHCP)" + (f" → {', '.join(servers)}" if servers else "")
            return ", ".join(servers) if servers else "aucun"
        return f"IPv4 : {fam(self.v4, self.v4_dhcp)}  |  IPv6 : {fam(self.v6, self.v6_dhcp)}"

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "AdapterDns":
        return AdapterDns(**d)


_LIST_SCRIPT = r"""
$r=@(Get-NetAdapter | Where-Object {$_.Status -eq 'Up'} | ForEach-Object {
  $g=$_.InterfaceGuid; $i=$_.InterfaceIndex
  $s4=(Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\$g" -Name NameServer -ErrorAction SilentlyContinue).NameServer
  $s6=(Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters\Interfaces\$g" -Name NameServer -ErrorAction SilentlyContinue).NameServer
  [pscustomobject]@{
    Name=$_.Name; Index=[int]$i; Guid="$g"; Description=$_.InterfaceDescription; Media="$($_.PhysicalMediaType)"
    D4=@((Get-DnsClientServerAddress -InterfaceIndex $i -AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses)
    D6=@((Get-DnsClientServerAddress -InterfaceIndex $i -AddressFamily IPv6 -ErrorAction SilentlyContinue).ServerAddresses)
    S4="$s4"; S6="$s6"
  }
})
ConvertTo-Json -InputObject $r -Compress -Depth 4
"""

_SET_SCRIPT = r"""
$ErrorActionPreference='Stop'
$addrs=@($env:NX_SERVERS -split ',' | Where-Object {$_})
Set-DnsClientServerAddress -InterfaceIndex ([int]$env:NX_INDEX) -ServerAddresses $addrs
"""

_RESET_SCRIPT = r"""
$ErrorActionPreference='Stop'
Set-DnsClientServerAddress -InterfaceIndex ([int]$env:NX_INDEX) -ResetServerAddresses
"""

_FLUSH_SCRIPT = "Clear-DnsClientCache"


def _as_list(v) -> list[str]:
    if v is None or v == "":
        return []
    return [v] if isinstance(v, str) else [str(x) for x in v]


def parse_adapters(json_text: str) -> list[AdapterDns]:
    if not json_text.strip():
        return []
    data = json.loads(json_text)
    if isinstance(data, dict):
        data = [data]
    out = []
    for d in data:
        static4 = [x for x in re.split(r"[,\s]+", d.get("S4") or "") if x]
        static6 = [x for x in re.split(r"[,\s]+", d.get("S6") or "") if x]
        out.append(AdapterDns(
            name=d["Name"], index=int(d["Index"]), guid=d.get("Guid", ""),
            description=d.get("Description", ""), media=d.get("Media", ""),
            v4=_as_list(d.get("D4")), v4_dhcp=not static4,
            v6=_as_list(d.get("D6")), v6_dhcp=not static6))
    return out


def list_adapters() -> list[AdapterDns]:
    return parse_adapters(run_powershell(_LIST_SCRIPT, timeout=45).stdout)


def find_adapter(index: int) -> AdapterDns | None:
    return next((a for a in list_adapters() if a.index == index), None)


def validate_servers(servers: list[str]) -> list[str]:
    try:
        return [validate_ip(s) for s in servers]
    except ValueError as exc:
        raise DnsError(str(exc)) from exc


def flush_dns_cache() -> None:
    run_powershell(_FLUSH_SCRIPT)


def _set_family(index: int, servers: list[str]) -> None:
    if servers:
        run_powershell(_SET_SCRIPT, {"INDEX": index, "SERVERS": ",".join(servers)})


def verify(adapter_index: int, v4: list[str]) -> dict:
    """Vérifie que la config relue correspond et que le DNS répond réellement."""
    flush_dns_cache()
    live = find_adapter(adapter_index)
    answers = {s: resolver.query(s, "example.com", 2.5).ok for s in v4}
    try:
        t0 = time.perf_counter()
        socket.getaddrinfo("example.com", 443)
        system_ok = True
        system_ms = (time.perf_counter() - t0) * 1000
    except OSError:
        system_ok, system_ms = False, None
    config_ok = bool(live) and (not v4 or all(s in live.v4 for s in v4))
    return {"config_ok": config_ok, "server_answers": answers, "system_resolution_ok": system_ok,
            "system_ms": system_ms, "adapter": live.to_dict() if live else None,
            "success": config_ok and (any(answers.values()) if answers else True) and system_ok}


def apply_dns(adapter_index: int, v4: list[str], v6: list[str], backup: BackupManager,
              label: str = "") -> dict:
    v4, v6 = validate_servers(v4), validate_servers(v6)
    if not v4 and not v6:
        raise DnsError("Aucun serveur DNS à appliquer.")
    live = find_adapter(adapter_index)  # index validé en direct : une seule interface
    if live is None:
        raise DnsError("Interface réseau introuvable ou inactive.")
    entry = backup.record("dns", live.name, f"Application du DNS {label}".strip(),
                          before=live.to_dict(), after={"v4": v4, "v6": v6})
    log.info("Application DNS %s sur %s (index %s)", v4 + v6, live.name, live.index)
    try:
        _set_family(live.index, v4)
        _set_family(live.index, v6)
    except Exception as exc:
        backup.update(entry, status="failed", error=str(exc))
        log.exception("Échec application DNS")
        raise DnsError(f"Échec de l'application du DNS : {exc}") from exc
    result = verify(live.index, v4)
    backup.update(entry, verification=result)
    return result


def restore_snapshot(snapshot: dict, backup: BackupManager, source_entry: str | None = None) -> dict:
    """Remet exactement la configuration précédente (y compris le mode automatique DHCP)."""
    snap = AdapterDns.from_dict(snapshot)
    live = find_adapter(snap.index)
    if live is None or live.name != snap.name:
        raise DnsError("L'interface d'origine est introuvable (nom ou index différent).")
    rec = backup.record("dns", live.name, "Restauration de l'ancienne configuration DNS",
                        before=live.to_dict(), after=snap.to_dict(), status="restoration")
    try:
        if snap.v4_dhcp or snap.v6_dhcp:
            run_powershell(_RESET_SCRIPT, {"INDEX": snap.index})
        if not snap.v4_dhcp:
            _set_family(snap.index, validate_servers(snap.v4))
        if not snap.v6_dhcp:
            _set_family(snap.index, validate_servers(snap.v6))
    except Exception as exc:
        backup.update(rec, status="failed", error=str(exc))
        raise DnsError(f"Échec de la restauration : {exc}") from exc
    flush_dns_cache()
    if source_entry:
        backup.update(source_entry, status="restored")
    after = find_adapter(snap.index)
    return {"adapter": after.to_dict() if after else None}
