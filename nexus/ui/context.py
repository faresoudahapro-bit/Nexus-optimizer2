from __future__ import annotations

from dataclasses import dataclass

from ..core.backup import BackupManager
from ..core.config import Config
from ..core.paths import app_data_dir
from ..dns.history import BenchmarkHistory
from ..dns.providers import ProviderCatalog


@dataclass
class AppContext:
    config: Config
    backup: BackupManager
    history: BenchmarkHistory
    catalog: ProviderCatalog
    toasts: object = None  # ToastManager (défini après création de la fenêtre)

    @staticmethod
    def create() -> "AppContext":
        cfg = Config()
        return AppContext(
            config=cfg, backup=BackupManager(), history=BenchmarkHistory(),
            catalog=ProviderCatalog(cfg.get("dns.disabled_providers", []),
                                    app_data_dir() / "custom_providers.json"))

    def notify(self, level: str, title: str, message: str = "") -> None:
        if self.toasts:
            self.toasts.notify(level, title, message)
