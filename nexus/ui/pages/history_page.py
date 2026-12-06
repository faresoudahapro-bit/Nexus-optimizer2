"""Historique : modifications (centre de sauvegarde), benchmarks DNS et notifications."""
from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...core.admin import is_admin
from ...dns import windows_dns
from ...tweaks import engine as tweak_engine
from ...tweaks.registry import WinRegistry
from ..workers import FuncWorker

STATUS_FR = {"applied": "Appliquée", "failed": "Échec", "restored": "Annulée", "restoration": "Restauration"}


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


class HistoryPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self._keep = []
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Sauvegardes et historique")
        title.setObjectName("H1")
        sub = QLabel("Aucune modification n'est cachée : tout est listé ici avec les valeurs avant et après.")
        sub.setObjectName("Muted")
        root.addWidget(title)
        root.addWidget(sub)
        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        w1 = QWidget()
        l1 = QVBoxLayout(w1)
        self.t_changes = _table(["Date", "Catégorie", "Cible", "Description", "Avant", "Après", "Statut"])
        l1.addWidget(self.t_changes)
        row = QHBoxLayout()
        self.btn_restore = QPushButton("Restaurer la ligne sélectionnée")
        self.btn_restore.clicked.connect(self.restore_selected)
        self.btn_undo = QPushButton("Annuler la dernière modification")
        self.btn_undo.clicked.connect(self.undo_last)
        row.addWidget(self.btn_restore)
        row.addWidget(self.btn_undo)
        row.addStretch(1)
        l1.addLayout(row)
        tabs.addTab(w1, "Modifications")

        self.t_bench = _table(["Date", "Interface", "Serveurs testés", "Le plus rapide", "Le plus stable", "Le plus fiable"])
        tabs.addTab(self.t_bench, "Benchmarks DNS")
        self.t_notif = _table(["Heure", "Niveau", "Titre", "Détail"])
        tabs.addTab(self.t_notif, "Notifications")
        tabs.currentChanged.connect(lambda _: self.refresh())
        self.refresh()

    def refresh(self):
        self._entries = self.ctx.backup.entries()
        t = self.t_changes
        t.setRowCount(len(self._entries))
        for r, e in enumerate(self._entries):
            b, a = e.get("before"), e.get("after")
            vals = [e["timestamp"].replace("T", " "), e["category"], e["target"], e["description"],
                    self._brief(b), self._brief(a), STATUS_FR.get(e["status"], e["status"])]
            for c, v in enumerate(vals):
                t.setItem(r, c, QTableWidgetItem(v))
        runs = list(reversed(self.ctx.history.runs()))
        self.t_bench.setRowCount(len(runs))
        for r, run in enumerate(runs):
            best = run.get("best", {})
            vals = [run["timestamp"].replace("T", " "), run.get("interface", ""), str(len(run["results"])),
                    best.get("fastest") or "—", best.get("stable") or "—", best.get("reliable") or "—"]
            for c, v in enumerate(vals):
                self.t_bench.setItem(r, c, QTableWidgetItem(v))
        hist = list(reversed(self.ctx.toasts.history)) if self.ctx.toasts else []
        self.t_notif.setRowCount(len(hist))
        for r, h in enumerate(hist):
            for c, v in enumerate([h["time"], h["level"], h["title"], h["message"]]):
                self.t_notif.setItem(r, c, QTableWidgetItem(v))

    @staticmethod
    def _brief(d):
        if not d:
            return "—"
        if "values" in d:
            return ", ".join(f"{i['name']}={'absent' if i['value'] is None else i['value']}" for i in d["values"])
        if "v4_dhcp" in d:
            return windows_dns.AdapterDns.from_dict(d).describe()
        if "v4" in d:
            return "IPv4 : " + ", ".join(d["v4"]) + (" | IPv6 : " + ", ".join(d["v6"]) if d.get("v6") else "")
        return str(d)

    def _restore(self, entry):
        if entry["category"] not in ("dns", "personnalisation") or entry["status"] != "applied":
            self.ctx.notify("info", "Non restaurable", "Seules les modifications appliquées (DNS, personnalisation) sont restaurables.")
            return
        if QMessageBox.question(self, "Restaurer", f"Restaurer l'état d'avant « {entry['description']} » ?") != QMessageBox.Yes:
            return
        if entry["category"] == "personnalisation":  # registre utilisateur : pas besoin d'être administrateur
            w = FuncWorker(self._restore_tweak, entry["before"], entry["id"], parent=self)
            w.done.connect(lambda _: (self.ctx.notify("success", "Réglage restauré", entry["target"]), self.refresh()))
            w.failed.connect(lambda m: self.ctx.notify("error", "Restauration impossible", m))
            self._keep.append(w)
            w.start()
            return
        if not is_admin():
            self.ctx.notify("warning", "Droits administrateur requis",
                            "Relancez NEXUS OPTIMIZER en administrateur (page DNS → Restaurer).")
            return
        w = FuncWorker(windows_dns.restore_snapshot, entry["before"], self.ctx.backup, entry["id"], parent=self)
        w.done.connect(lambda _: (self.ctx.notify("success", "Paramètres restaurés", entry["target"]), self.refresh()))
        w.failed.connect(lambda m: self.ctx.notify("error", "Restauration impossible", m))
        self._keep.append(w)
        w.start()

    def _restore_tweak(self, snapshot, entry_id):
        return tweak_engine.restore(snapshot, WinRegistry(), self.ctx.backup, entry_id)

    def restore_selected(self):
        r = self.t_changes.currentRow()
        if r < 0:
            self.ctx.notify("warning", "Aucune ligne sélectionnée", "")
            return
        self._restore(self._entries[r])

    def undo_last(self):
        e = self.ctx.backup.last_restorable()
        if not e:
            self.ctx.notify("info", "Rien à annuler", "Aucune modification restaurable.")
            return
        self._restore(e)
