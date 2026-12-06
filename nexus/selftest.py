"""Auto-test de packaging : `NEXUS_OPTIMIZER.exe --selftest`.

Vérifie que tous les modules et ressources sont bien présents dans l'application (compilée ou non),
sans ouvrir de fenêtre. Utilisé par le workflow GitHub avant de publier l'installateur.
"""
from __future__ import annotations

import importlib

MODULES = (
    "nexus",
    "nexus.core.admin", "nexus.core.backup", "nexus.core.config", "nexus.core.logger", "nexus.core.paths",
    "nexus.core.power", "nexus.core.shell", "nexus.core.sysinfo",
    "nexus.dns.benchmark", "nexus.dns.history", "nexus.dns.icmp", "nexus.dns.providers", "nexus.dns.resolver",
    "nexus.dns.stats", "nexus.dns.windows_dns",
    "nexus.tweaks.catalog", "nexus.tweaks.engine", "nexus.tweaks.registry", "nexus.tweaks.system",
    "nexus.ui.context", "nexus.ui.main_window", "nexus.ui.notifications", "nexus.ui.theme", "nexus.ui.widgets",
    "nexus.ui.workers", "nexus.ui.pages.dashboard", "nexus.ui.pages.dns_page", "nexus.ui.pages.history_page",
    "nexus.ui.pages.personalization_page", "nexus.ui.pages.settings_page",
)
RESOURCES = ("resources/icons/nexus.png", "resources/icons/nexus.ico", "config/default_config.json")


def run() -> list[str]:
    """Retourne la liste des problèmes (vide = tout est présent)."""
    from .core.paths import resource_path

    errors = []
    for name in MODULES:
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"module {name} : {exc!r}")
    for rel in RESOURCES:
        if not resource_path(rel).exists():
            errors.append(f"ressource manquante : {rel}")
    return errors
