"""Bibliothèque de fournisseurs DNS.

Chaque ENTRÉE = un fournisseur + une VARIANTE (filtrante ou non). On ne mélange jamais des
serveurs filtrants et non filtrants dans la même entrée. Rien n'est supposé sur les
fonctionnalités d'un serveur : seul le benchmark établit sa disponibilité réelle.
Ajout : via add_custom() ou le fichier custom_providers.json (même structure).
"""
from __future__ import annotations

import ipaddress
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

FILTERING_LABELS = {
    "none": "Non filtrant",
    "malware": "Malwares / phishing",
    "ads": "Pubs / traqueurs",
    "adult": "Contenu adulte",
    "family": "Famille",
    "variable": "Selon le compte",
}


@dataclass(frozen=True)
class DnsProvider:
    id: str
    name: str
    variant: str
    filtering: str
    ipv4: tuple[str, ...]
    ipv6: tuple[str, ...] = ()
    notes: str = ""
    custom: bool = False

    @property
    def filtering_label(self) -> str:
        return FILTERING_LABELS.get(self.filtering, self.filtering)

    def addresses(self, include_ipv6: bool = False) -> list[str]:
        return list(self.ipv4) + (list(self.ipv6) if include_ipv6 else [])


def _p(id, name, variant, filtering, v4, v6=(), notes=""):
    return DnsProvider(id, name, variant, filtering, tuple(v4), tuple(v6), notes)


BUILTIN_PROVIDERS: tuple[DnsProvider, ...] = (
    _p("cloudflare", "Cloudflare", "Standard", "none", ["1.1.1.1", "1.0.0.1"],
       ["2606:4700:4700::1111", "2606:4700:4700::1001"]),
    _p("google", "Google Public DNS", "Standard", "none", ["8.8.8.8", "8.8.4.4"],
       ["2001:4860:4860::8888", "2001:4860:4860::8844"]),
    _p("quad9-secure", "Quad9", "Recommandé (sécurisé)", "malware", ["9.9.9.9", "149.112.112.112"],
       ["2620:fe::fe", "2620:fe::9"]),
    _p("quad9-unsecured", "Quad9", "Non filtré", "none", ["9.9.9.10", "149.112.112.10"],
       ["2620:fe::10", "2620:fe::fe:10"]),
    _p("opendns", "OpenDNS", "Standard", "variable", ["208.67.222.222", "208.67.220.220"],
       notes="Le filtrage dépend de la configuration du compte OpenDNS."),
    _p("adguard", "AdGuard DNS", "Par défaut (blocage pubs)", "ads", ["94.140.14.14", "94.140.15.15"]),
    _p("cleanbrowsing-security", "CleanBrowsing", "Security", "malware",
       ["185.228.168.9", "185.228.169.9"]),
    _p("cleanbrowsing-adult", "CleanBrowsing", "Variante .10 (filtre adulte)", "adult",
       ["185.228.168.10", "185.228.169.10"],
       notes="Adresses fournies telles quelles : à vérifier dans la documentation CleanBrowsing."),
    _p("comodo", "Comodo Secure DNS", "Standard", "malware", ["8.26.56.26", "8.20.247.20"]),
    _p("dnssb", "DNS.SB", "Standard", "none", ["185.222.222.222", "45.11.45.11"]),
    _p("mullvad-standard", "Mullvad DNS", "Standard", "none", ["194.242.2.2"],
       notes="Variante à vérifier dans la documentation Mullvad."),
    _p("mullvad-adblock", "Mullvad DNS", "Blocage pubs", "ads", ["194.242.2.3"],
       notes="Variante à vérifier dans la documentation Mullvad."),
    _p("controld", "Control D", "Non filtré", "none", ["76.76.2.0", "76.76.10.0"]),
    _p("alternate", "Alternate DNS", "Blocage pubs", "ads", ["76.76.19.19", "76.223.122.150"]),
    _p("verisign", "Verisign", "Public DNS", "none", ["64.6.64.6", "64.6.65.6"]),
    _p("dns4eu", "DNS4EU", "Protection", "malware", ["86.54.11.1", "86.54.11.201"]),
)


def validate_ip(value: str) -> str:
    """Retourne l'IP normalisée ou lève ValueError."""
    ip = ipaddress.ip_address(value.strip())
    if ip.is_unspecified or ip.is_multicast or ip.is_loopback:
        raise ValueError(f"Adresse DNS non valide : {value}")
    return str(ip)


class ProviderCatalog:
    def __init__(self, disabled: list[str] | None = None, custom_path: Path | None = None):
        self.disabled: set[str] = set(disabled or [])
        self.custom_path = custom_path
        self.custom: list[DnsProvider] = self._load_custom()

    def _load_custom(self) -> list[DnsProvider]:
        if not self.custom_path or not self.custom_path.exists():
            return []
        out = []
        try:
            for d in json.loads(self.custom_path.read_text(encoding="utf-8")):
                out.append(DnsProvider(
                    id=d["id"], name=d["name"], variant=d.get("variant", "Personnalisé"),
                    filtering=d.get("filtering", "none"),
                    ipv4=tuple(validate_ip(a) for a in d.get("ipv4", [])),
                    ipv6=tuple(validate_ip(a) for a in d.get("ipv6", [])),
                    notes=d.get("notes", ""), custom=True))
        except (OSError, ValueError, KeyError, TypeError):
            return []
        return out

    def _save_custom(self) -> None:
        if not self.custom_path:
            return
        tmp = self.custom_path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(p) for p in self.custom], indent=2), encoding="utf-8")
        os.replace(tmp, self.custom_path)

    def add_custom(self, provider: DnsProvider) -> None:
        if any(p.id == provider.id for p in self.all()):
            raise ValueError("Un fournisseur avec cet identifiant existe déjà.")
        self.custom.append(DnsProvider(**{**asdict(provider), "custom": True,
                                          "ipv4": tuple(validate_ip(a) for a in provider.ipv4),
                                          "ipv6": tuple(validate_ip(a) for a in provider.ipv6)}))
        self._save_custom()

    def all(self) -> list[DnsProvider]:
        return list(BUILTIN_PROVIDERS) + list(self.custom)

    def enabled(self) -> list[DnsProvider]:
        return [p for p in self.all() if p.id not in self.disabled]

    def get(self, provider_id: str) -> DnsProvider | None:
        return next((p for p in self.all() if p.id == provider_id), None)

    def servers(self, include_ipv6: bool = False) -> list[tuple[DnsProvider, str]]:
        return [(p, a) for p in self.enabled() for a in p.addresses(include_ipv6)]
