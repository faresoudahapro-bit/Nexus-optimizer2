"""Configuration utilisateur (JSON, fusionnée avec des valeurs par défaut)."""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any

from .paths import app_data_dir

DEFAULTS: dict[str, Any] = {
    "language": "fr",
    "animations": True,
    "eco_mode": True,          # mode économe : pas d'animations, actualisation lente, pas d'ombre de fenêtre
    "low_priority": True,      # priorité basse + mode efficacité Windows pour ne jamais gêner un jeu
    "notifications": True,
    "notification_duration_s": 5,
    "refresh_interval_ms": 2000,
    "dns": {
        "disabled_providers": [],
        "timeout_s": 2.0,
        "warm_repetitions": 3,
        "cold_per_domain": 1,
        "parallel": 1,
        "include_ipv6": False,
        "icmp": False,
        "domains": ["google.com", "cloudflare.com", "microsoft.com", "github.com", "wikipedia.org"],
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or (app_data_dir() / "config.json")
        self._lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        with self._lock:
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data = _merge(DEFAULTS, loaded)
            except (OSError, ValueError):
                self.data = copy.deepcopy(DEFAULTS)

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)

    def animations_on(self) -> bool:
        """Les animations ne tournent que si elles sont activées ET que le mode économe est désactivé."""
        return bool(self.get("animations", True)) and not bool(self.get("eco_mode", True))

    def refresh_ms(self) -> int:
        """Intervalle d'actualisation effectif (2 s minimum en mode économe)."""
        ms = int(self.get("refresh_interval_ms", 2000))
        return max(ms, 2000) if self.get("eco_mode", True) else ms

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value: Any, save: bool = True) -> None:
        with self._lock:
            parts = dotted.split(".")
            node = self.data
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value
            if save:
                self.save()
