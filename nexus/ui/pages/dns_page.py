"""Laboratoire DNS : benchmark réel, choix, application sécurisée et restauration."""
from __future__ import annotations

import json
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QMessageBox, QProgressBar, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ...core.admin import is_admin, relaunch_as_admin
from ...dns import benchmark, windows_dns
from ...dns.history import results_to_csv
from ..widgets import BarCompare, Card
from ..workers import BenchmarkWorker, FuncWorker

COLS = ["Fournisseur", "Variante", "Adresse DNS", "Filtrage", "Résolution froide (méd.)", "Chaud : moyenne",
        "Chaud : médiane", "Min / Max (chaud)", "Réussite", "Ping ICMP", "Statut"]
STRATEGIES = ["Le plus rapide", "Le plus stable", "Le plus fiable", "Choix manuel (ligne sélectionnée)",
              "Conserver la configuration actuelle"]


class NumItem(QTableWidgetItem):
    def __init__(self, text, key=None):
        super().__init__(text)
        self.key = float("inf") if key is None else key
        self.setTextAlignment(Qt.AlignVCenter | Qt.AlignRight)

    def __lt__(self, other):
        return self.key < getattr(other, "key", float("inf"))


def ms(x):
    return "—" if x is None else f"{x:.1f} ms"


class DnsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.adapters: list[windows_dns.AdapterDns] = []
        self.results: list[benchmark.ServerResult] = []
        self.rows: dict[tuple[str, str], QTableWidgetItem] = {}
        self.worker = None
        self._keep = []
        self._build()
        self._fill_table()
        self.refresh_adapters()

    # ---------- interface ----------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(10)
        t = QLabel("Laboratoire DNS")
        t.setObjectName("H1")
        s = QLabel("Vraies requêtes DNS (UDP, repli TCP). Ce n'est pas un ping : la résolution et l'ICMP sont deux mesures distinctes.")
        s.setObjectName("Muted")
        root.addWidget(t)
        root.addWidget(s)

        row = QHBoxLayout()
        self.iface = QComboBox()
        self.iface.setMinimumWidth(260)
        self.iface.currentIndexChanged.connect(self._iface_changed)
        reload_btn = QPushButton("Actualiser")
        reload_btn.clicked.connect(self.refresh_adapters)
        self.current = QLabel("Configuration actuelle : …")
        self.current.setObjectName("Muted")
        row.addWidget(QLabel("Interface :"))
        row.addWidget(self.iface)
        row.addWidget(reload_btn)
        row.addWidget(self.current, 1)
        root.addLayout(row)

        ctl = QHBoxLayout()
        self.start_btn = QPushButton("LANCER LE DNS BENCHMARK")
        self.start_btn.setObjectName("Primary")
        self.start_btn.clicked.connect(self.start_benchmark)
        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(lambda: self.worker and self.worker.cancel())
        self.chk_icmp = QCheckBox("Mesurer aussi le ping ICMP")
        self.chk_icmp.setChecked(bool(self.ctx.config.get("dns.icmp")))
        self.chk_v6 = QCheckBox("Inclure IPv6")
        self.chk_v6.setChecked(bool(self.ctx.config.get("dns.include_ipv6")))
        self.chk_v6.setToolTip("À activer seulement si votre connexion dispose d'IPv6.")
        self.spin = QSpinBox()
        self.spin.setRange(1, benchmark.MAX_PARALLEL)
        self.spin.setValue(int(self.ctx.config.get("dns.parallel", 1)))
        self.spin.setToolTip("1 = séquentiel (recommandé). Plus = mode parallèle limité.")
        ctl.addWidget(self.start_btn)
        ctl.addWidget(self.cancel_btn)
        ctl.addWidget(self.chk_icmp)
        ctl.addWidget(self.chk_v6)
        ctl.addWidget(QLabel("Parallélisme :"))
        ctl.addWidget(self.spin)
        ctl.addStretch(1)
        root.addLayout(ctl)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFixedHeight(8)
        self.status = QLabel("Prêt.")
        self.status.setObjectName("Muted")
        root.addWidget(self.progress)
        root.addWidget(self.status)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setSortingEnabled(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setStretchLastSection(True)
        root.addWidget(self.table, 1)

        sums = QHBoxLayout()
        self.lbl_fast, self.lbl_stable, self.lbl_rel = (QLabel("—") for _ in range(3))
        for title, lbl in (("Le plus rapide", self.lbl_fast), ("Le plus stable", self.lbl_stable),
                           ("Le plus fiable", self.lbl_rel)):
            c = Card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 10, 14, 10)
            a = QLabel(title)
            a.setObjectName("Accent")
            lbl.setWordWrap(True)
            cl.addWidget(a)
            cl.addWidget(lbl)
            sums.addWidget(c)
        root.addLayout(sums)
        self.bars = BarCompare()
        root.addWidget(self.bars)

        act = QHBoxLayout()
        self.strategy = QComboBox()
        self.strategy.addItems(STRATEGIES)
        self.apply_btn = QPushButton("APPLIQUER CE DNS")
        self.apply_btn.setObjectName("Primary")
        self.apply_btn.clicked.connect(self.apply_selected)
        self.restore_btn = QPushButton("RESTAURER MON ANCIEN DNS")
        self.restore_btn.clicked.connect(self.restore_last)
        self.remove_btn = QPushButton("Retirer ce fournisseur")
        self.remove_btn.clicked.connect(self.remove_provider)
        self.csv_btn = QPushButton("Exporter CSV")
        self.csv_btn.clicked.connect(lambda: self.export("csv"))
        self.json_btn = QPushButton("Exporter JSON")
        self.json_btn.clicked.connect(lambda: self.export("json"))
        act.addWidget(self.strategy)
        for b in (self.apply_btn, self.restore_btn, self.remove_btn, self.csv_btn, self.json_btn):
            act.addWidget(b)
        root.addLayout(act)

    # ---------- interfaces réseau ----------
    def refresh_adapters(self):
        w = FuncWorker(windows_dns.list_adapters, parent=self)
        w.done.connect(self._adapters_loaded)
        w.failed.connect(lambda m: self.ctx.notify("warning", "Interfaces réseau indisponibles", m))
        self._keep.append(w)
        w.start()

    def _adapters_loaded(self, adapters):
        self.adapters = adapters
        self.iface.blockSignals(True)
        self.iface.clear()
        for a in adapters:
            self.iface.addItem(f"{a.name}  ({a.kind})", a.index)
        self.iface.blockSignals(False)
        self._iface_changed()

    def current_adapter(self):
        idx = self.iface.currentData()
        return next((a for a in self.adapters if a.index == idx), None)

    def _iface_changed(self):
        a = self.current_adapter()
        self.current.setText("Configuration actuelle — " + a.describe() if a else "Aucune interface active détectée.")

    # ---------- tableau ----------
    def _fill_table(self):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.rows.clear()
        for prov, addr in self.ctx.catalog.servers(self.chk_v6.isChecked()):
            r = self.table.rowCount()
            self.table.insertRow(r)
            first = QTableWidgetItem(prov.name)
            first.setData(Qt.UserRole, (prov.id, addr))
            if prov.notes:
                first.setToolTip(prov.notes)
            self.rows[(prov.id, addr)] = first
            self.table.setItem(r, 0, first)
            self.table.setItem(r, 1, QTableWidgetItem(prov.variant))
            self.table.setItem(r, 2, QTableWidgetItem(addr))
            self.table.setItem(r, 3, QTableWidgetItem(prov.filtering_label))
            for c in range(4, 10):
                self.table.setItem(r, c, NumItem("—"))
            self.table.setItem(r, 10, QTableWidgetItem("En attente"))
        self.table.setSortingEnabled(True)

    def _update_row(self, res: benchmark.ServerResult):
        item = self.rows.get((res.provider_id, res.address))
        if not item:
            return
        self.table.setSortingEnabled(False)
        r = item.row()
        w, c = res.warm, res.cold
        vals = [NumItem(ms(c.median), c.median), NumItem(ms(w.mean), w.mean), NumItem(ms(w.median), w.median),
                NumItem("—" if w.minimum is None else f"{w.minimum:.0f} / {w.maximum:.0f} ms", w.minimum),
                NumItem(f"{res.success_rate * 100:.0f} %  ({res.total - res.failed}/{res.total})", -res.success_rate),
                NumItem(ms(res.icmp_ms) if self.chk_icmp.isChecked() else "—", res.icmp_ms)]
        for i, it in enumerate(vals):
            self.table.setItem(r, 4 + i, it)
        st = QTableWidgetItem(res.status)
        color = {"OK": "#34C98B", "Instable": "#F5A524", "Indisponible": "#F0525F"}[res.status]
        st.setForeground(QColor(color))
        if res.last_error:
            st.setToolTip(f"Dernière erreur : {res.last_error}")
        self.table.setItem(r, 10, st)
        self.table.setSortingEnabled(True)

    # ---------- benchmark ----------
    def start_benchmark(self):
        cfgd = self.ctx.config
        cfgd.set("dns.icmp", self.chk_icmp.isChecked(), save=False)
        cfgd.set("dns.include_ipv6", self.chk_v6.isChecked(), save=False)
        cfgd.set("dns.parallel", self.spin.value())
        self._fill_table()
        servers = self.ctx.catalog.servers(self.chk_v6.isChecked())
        if not servers:
            self.ctx.notify("warning", "Aucun serveur à tester", "La liste des fournisseurs est vide.")
            return
        cfg = benchmark.BenchmarkConfig(
            domains=cfgd.get("dns.domains"), warm_repetitions=int(cfgd.get("dns.warm_repetitions", 3)),
            cold_per_domain=int(cfgd.get("dns.cold_per_domain", 1)), timeout=float(cfgd.get("dns.timeout_s", 2.0)),
            parallel=self.spin.value(), icmp=self.chk_icmp.isChecked())
        self.results = []
        self.worker = BenchmarkWorker(servers, cfg, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_all.connect(self._on_done)
        self.worker.failed.connect(self._on_fail)
        self._busy(True)
        self.progress.setValue(0)
        self.status.setText(f"Test de {len(servers)} serveurs…")
        self.worker.start()

    def _busy(self, busy: bool):
        for b in (self.start_btn, self.apply_btn, self.restore_btn, self.remove_btn, self.csv_btn, self.json_btn):
            b.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)

    def _on_progress(self, res, done, total):
        self.results.append(res)
        self._update_row(res)
        self.progress.setValue(int(done * 100 / total))
        self.status.setText(f"{done}/{total} — {res.provider} {res.address} : {res.status}")

    def _on_fail(self, msg):
        self._busy(False)
        self.ctx.notify("error", "Échec du benchmark", msg)

    def _on_done(self, results):
        self._busy(False)
        self.results = results
        if not results:
            self.status.setText("Benchmark annulé.")
            return
        best = benchmark.rank(results)

        def fmt(r, field):
            return "Aucun résultat fiable" if r is None else f"{r.provider} — {r.variant}\n{r.address} · {field(r)}"

        self.lbl_fast.setText(fmt(best["fastest"], lambda r: ms(r.warm.median)))
        self.lbl_stable.setText(fmt(best["stable"], lambda r: f"écart-type {r.warm.stdev:.1f} ms"))
        self.lbl_rel.setText(fmt(best["reliable"], lambda r: f"{r.success_rate * 100:.0f} % de réussite"))
        self.bars.set_items([(f"{r.provider} {r.address}", r.warm.median) for r in results
                             if r.status == "OK" and r.warm.median is not None])
        self.ctx.history.add(benchmark.new_run_record(
            results, self.current_adapter().name if self.current_adapter() else ""))
        down = sum(1 for r in results if r.status == "Indisponible")
        self.status.setText(f"Terminé : {len(results)} serveurs testés, {down} indisponible(s).")
        self.ctx.notify("success", "Analyse terminée", f"{len(results)} serveurs testés.")

    # ---------- choix / application ----------
    def _selected_result(self):
        items = self.table.selectedItems()
        if not items:
            return None
        key = self.table.item(items[0].row(), 0).data(Qt.UserRole)
        return next((r for r in self.results if (r.provider_id, r.address) == key), key)

    def _target_provider(self):
        mode = self.strategy.currentIndex()
        if mode == 4:
            self.ctx.notify("info", "Configuration conservée", "Aucune modification effectuée.")
            return None
        if mode in (0, 1, 2):
            if not self.results:
                self.ctx.notify("warning", "Lancez d'abord le benchmark", "Aucun résultat disponible.")
                return None
            r = benchmark.rank(self.results)[("fastest", "stable", "reliable")[mode]]
            if r is None:
                self.ctx.notify("warning", "Aucun serveur fiable", "Aucun résultat ne permet ce choix.")
                return None
            return self.ctx.catalog.get(r.provider_id)
        sel = self._selected_result()
        if sel is None:
            self.ctx.notify("warning", "Aucune ligne sélectionnée", "Sélectionnez un fournisseur dans le tableau.")
            return None
        pid = sel.provider_id if hasattr(sel, "provider_id") else sel[0]
        return self.ctx.catalog.get(pid)

    def _ensure_admin(self) -> bool:
        if is_admin():
            return True
        ans = QMessageBox.question(
            self, "Droits administrateur requis",
            "Modifier le DNS nécessite les droits administrateur.\n\nRelancer NEXUS OPTIMIZER en administrateur maintenant ?")
        if ans == QMessageBox.Yes and relaunch_as_admin():
            from PySide6.QtWidgets import QApplication
            QApplication.quit()
        return False

    def apply_selected(self):
        adapter = self.current_adapter()
        if not adapter:
            self.ctx.notify("warning", "Aucune interface", "Aucune interface réseau active.")
            return
        prov = self._target_provider()
        if not prov:
            return
        v4 = list(prov.ipv4)
        v6 = list(prov.ipv6) if self.chk_v6.isChecked() else []
        bad = [r for r in self.results if r.provider_id == prov.id and r.status == "Indisponible"]
        warn = "\n\n⚠ Au moins un serveur de ce fournisseur a été mesuré INDISPONIBLE." if bad else ""
        msg = (f"Interface : {adapter.name} ({adapter.kind})\n\nDNS actuel :\n{adapter.describe()}\n\n"
               f"Nouveau DNS : {prov.name} — {prov.variant}\nIPv4 : {', '.join(v4)}"
               + (f"\nIPv6 : {', '.join(v6)}" if v6 else "")
               + f"\nFiltrage : {prov.filtering_label}{warn}\n\n"
               "La configuration actuelle sera sauvegardée avant modification. Continuer ?")
        if QMessageBox.question(self, "Confirmer l'application du DNS", msg) != QMessageBox.Yes:
            return
        if not self._ensure_admin():
            return
        self._busy(True)
        w = FuncWorker(windows_dns.apply_dns, adapter.index, v4, v6, self.ctx.backup,
                       f"{prov.name} ({prov.variant})", parent=self)
        w.done.connect(lambda r, p=prov: self._applied(r, p))
        w.failed.connect(self._apply_failed)
        self._keep.append(w)
        w.start()

    def _applied(self, result, prov):
        self._busy(False)
        if result["success"]:
            self.ctx.notify("success", "DNS appliqué avec succès", f"{prov.name} — vérification réussie.")
        else:
            self.ctx.notify("warning", "DNS appliqué, vérification incomplète",
                            "Le DNS ne répond pas comme prévu. Vous pouvez restaurer l'ancien DNS.")
        self.refresh_adapters()

    def _apply_failed(self, msg):
        self._busy(False)
        self.ctx.notify("error", "Échec de l'application du DNS", msg)

    def restore_last(self):
        adapter = self.current_adapter()
        entry = self.ctx.backup.last_restorable("dns", adapter.name if adapter else None)
        if not entry:
            self.ctx.notify("info", "Rien à restaurer", "Aucune modification DNS sauvegardée pour cette interface.")
            return
        before = windows_dns.AdapterDns.from_dict(entry["before"])
        if QMessageBox.question(self, "Restaurer l'ancien DNS",
                                f"Restaurer la configuration du {entry['timestamp']} ?\n\n{before.describe()}") != QMessageBox.Yes:
            return
        if not self._ensure_admin():
            return
        self._busy(True)
        w = FuncWorker(windows_dns.restore_snapshot, entry["before"], self.ctx.backup, entry["id"], parent=self)
        w.done.connect(self._restored)
        w.failed.connect(self._apply_failed)
        self._keep.append(w)
        w.start()

    def _restored(self, _):
        self._busy(False)
        self.ctx.notify("success", "Paramètres restaurés", "L'ancienne configuration DNS a été remise en place.")
        self.refresh_adapters()

    def remove_provider(self):
        sel = self._selected_result()
        if sel is None:
            self.ctx.notify("warning", "Aucune ligne sélectionnée", "Sélectionnez un fournisseur à retirer.")
            return
        pid = sel.provider_id if hasattr(sel, "provider_id") else sel[0]
        prov = self.ctx.catalog.get(pid)
        if QMessageBox.question(self, "Retirer de la liste",
                                f"Retirer « {prov.name} — {prov.variant} » de la liste ?") != QMessageBox.Yes:
            return
        self.ctx.catalog.disabled.add(pid)
        self.ctx.config.set("dns.disabled_providers", sorted(self.ctx.catalog.disabled))
        self._fill_table()

    def export(self, fmt: str):
        if not self.results:
            self.ctx.notify("warning", "Aucun résultat", "Lancez d'abord un benchmark.")
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", f"dns_benchmark_{stamp}.{fmt}", f"*.{fmt}")
        if not path:
            return
        data = [r.to_dict() for r in self.results]
        try:
            with open(path, "w", encoding="utf-8-sig" if fmt == "csv" else "utf-8", newline="") as f:
                f.write(results_to_csv(data) if fmt == "csv" else json.dumps(data, indent=2, ensure_ascii=False))
            self.ctx.notify("success", "Export terminé", path)
        except OSError as exc:
            self.ctx.notify("error", "Export impossible", str(exc))
