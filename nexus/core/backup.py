"""Centre de sauvegarde : chaque modification persistante est enregistrée AVANT d'être appliquée.

Chaque entrée contient : date, catégorie, cible, valeurs avant, valeurs après, statut.
Statuts : applied (restaurable), failed, restored (déjà annulée), restoration (entrée de restauration).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import app_data_dir

log = logging.getLogger("nexus.backup")


class BackupManager:
    def __init__(self, path: Path | None = None):
        self.path = path or (app_data_dir() / "backups.json")
        self._lock = threading.RLock()

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save(self, entries: list[dict]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def record(self, category: str, target: str, description: str,
               before: Any, after: Any = None, status: str = "applied") -> str:
        entry = {
            "id": uuid.uuid4().hex[:12],
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "category": category,
            "target": target,
            "description": description,
            "before": before,
            "after": after,
            "status": status,
        }
        with self._lock:
            entries = self._load()
            entries.append(entry)
            self._save(entries)
        log.info("Sauvegarde %s [%s] %s", entry["id"], category, description)
        return entry["id"]

    def update(self, entry_id: str, **fields: Any) -> None:
        with self._lock:
            entries = self._load()
            for e in entries:
                if e["id"] == entry_id:
                    e.update(fields)
            self._save(entries)

    def entries(self, category: str | None = None) -> list[dict]:
        """Plus récentes en premier."""
        with self._lock:
            items = [e for e in self._load() if category in (None, e.get("category"))]
        return list(reversed(items))

    def get(self, entry_id: str) -> dict | None:
        return next((e for e in self.entries() if e["id"] == entry_id), None)

    def last_restorable(self, category: str | None = None, target: str | None = None) -> dict | None:
        for e in self.entries(category):
            if e.get("status") == "applied" and (target is None or e.get("target") == target):
                return e
        return None
