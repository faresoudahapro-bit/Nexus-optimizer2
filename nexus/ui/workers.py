"""Threads Qt : aucune opération longue ne s'exécute dans le thread de l'interface."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QThread, Signal

from ..dns import benchmark

log = logging.getLogger("nexus.worker")


class FuncWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, parent=None, **kwargs):
        super().__init__(parent)
        self._fn, self._args, self._kwargs = fn, args, kwargs

    def run(self):
        try:
            self.done.emit(self._fn(*self._args, **self._kwargs))
        except Exception as exc:  # noqa: BLE001 - message présenté à l'utilisateur
            log.exception("Erreur dans FuncWorker")
            self.failed.emit(str(exc) or exc.__class__.__name__)


class BenchmarkWorker(QThread):
    progress = Signal(object, int, int)   # ServerResult, fait, total
    finished_all = Signal(object)         # liste de ServerResult
    failed = Signal(str)

    def __init__(self, servers, cfg, parent=None):
        super().__init__(parent)
        self.servers, self.cfg = servers, cfg
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            res = benchmark.run_benchmark(
                self.servers, self.cfg,
                on_result=lambda r, i, t: self.progress.emit(r, i, t),
                cancel=self.cancel_event)
            self.finished_all.emit(res)
        except Exception as exc:  # noqa: BLE001
            log.exception("Erreur benchmark")
            self.failed.emit(str(exc))
