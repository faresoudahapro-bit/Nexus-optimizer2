"""Tableau de bord : surveillance en temps réel (psutil) + informations matérielles réelles."""
from __future__ import annotations

import os
import sys
import time

import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...core import sysinfo
from ...dns import windows_dns
from ..theme import C
from ..widgets import AnimatedBar, Card, Sparkline
from ..workers import FuncWorker


class StatCard(Card):
    def __init__(self, title: str, color: str, animate, vmax=100.0):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        t = QLabel(title)
        t.setObjectName("Muted")
        self.value = QLabel("—")
        self.value.setStyleSheet("font-size:26px;font-weight:700;")
        self.detail = QLabel("")
        self.detail.setObjectName("Muted")
        self.bar = AnimatedBar(animate)
        self.spark = Sparkline(color=color, vmax=vmax)
        for w in (t, self.value, self.detail, self.bar, self.spark):
            lay.addWidget(w)


def _row(label: str):
    box = QHBoxLayout()
    a = QLabel(label)
    a.setObjectName("Muted")
    b = QLabel("—")
    b.setWordWrap(True)
    box.addWidget(a, 0)
    box.addWidget(b, 1)
    return box, b


class DashboardPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        animate = ctx.config.animations_on
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)
        title = QLabel("Tableau de bord")
        title.setObjectName("H1")
        sub = QLabel("Données lues en direct sur votre machine. « N/D » = information non disponible.")
        sub.setObjectName("Muted")
        root.addWidget(title)
        root.addWidget(sub)

        grid = QGridLayout()
        grid.setSpacing(14)
        self.cpu = StatCard("PROCESSEUR", C["primary"], animate)
        self.ram = StatCard("MÉMOIRE RAM", C["secondary"], animate)
        self.disk = StatCard("DISQUE SYSTÈME", C["primary"], animate)
        self.net = StatCard("RÉSEAU ↓ / ↑", C["secondary"], animate, vmax=None)
        for i, c in enumerate((self.cpu, self.ram, self.disk, self.net)):
            grid.addWidget(c, 0, i)
        root.addLayout(grid)

        info = Card()
        il = QVBoxLayout(info)
        il.setContentsMargins(16, 14, 16, 14)
        h = QLabel("Machine et réseau")
        h.setObjectName("H2")
        il.addWidget(h)
        self.fields = {}
        for key, label in (("cpu", "Processeur"), ("gpu", "Carte graphique"), ("ram", "RAM installée"),
                           ("ip", "Adresse IP locale"), ("iface", "Interface active"),
                           ("kind", "Type de connexion"), ("dns", "DNS utilisé"), ("pub", "IP publique")):
            box, lbl = _row(label)
            self.fields[key] = lbl
            il.addLayout(box)
        self.pub_btn = QPushButton("Tester mon IP publique")
        self.pub_btn.setToolTip("Interroge api.ipify.org uniquement lorsque vous cliquez.")
        self.pub_btn.clicked.connect(self._public_ip)
        il.addWidget(self.pub_btn)
        root.addWidget(info)
        root.addStretch(1)

        self._last_net = (psutil.net_io_counters(), time.perf_counter())
        psutil.cpu_percent(None)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.VeryCoarseTimer)  # moins de réveils du processeur
        self.timer.timeout.connect(self._tick)
        self._paused = False
        # Lecteur système fixé une fois : disk_partitions() énumère tous les volumes (lent, surtout avec des lecteurs réseau).
        self._disk_mount = (os.environ.get("SystemDrive", "C:") + "\\") if sys.platform == "win32" else "/"
        self.apply_refresh_interval()
        self._worker = FuncWorker(self._load_static, parent=self)
        self._worker.done.connect(self._static_loaded)
        self._worker.failed.connect(lambda m: ctx.notify("warning", "Informations matérielles partielles", m))
        self._worker.start()

    # --- le minuteur ne tourne que si la page est visible et la fenêtre non réduite : 0 % CPU sinon ---
    def apply_refresh_interval(self):
        self._sync_timer()

    def set_paused(self, paused: bool):
        self._paused = paused
        self._sync_timer()

    def _sync_timer(self):
        if self.isVisible() and not self._paused:
            if not self.timer.isActive():
                self._last_net = (psutil.net_io_counters(), time.perf_counter())  # évite un pic après une pause
                psutil.cpu_percent(None)
            self.timer.start(self.ctx.config.refresh_ms())
        else:
            self.timer.stop()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_timer()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._sync_timer()

    @staticmethod
    def _load_static():
        info = sysinfo.static_info()
        try:
            info["adapters"] = [a.to_dict() for a in windows_dns.list_adapters()]
        except Exception:  # hors Windows ou PowerShell indisponible
            info["adapters"] = []
        return info

    def _static_loaded(self, info):
        f = self.fields
        f["cpu"].setText(f"{info.get('cpu_name') or 'N/D'}  ({info.get('cores') or '?'} cœurs / {info.get('threads') or '?'} threads)")
        f["gpu"].setText(", ".join(info.get("gpu_names") or []) or "N/D")
        f["ram"].setText(sysinfo.human_bytes(info["ram_total"]))
        f["ip"].setText(info.get("local_ip") or "N/D")
        f["iface"].setText(info.get("interface") or "N/D")
        match = next((a for a in info.get("adapters", []) if a["name"] == info.get("interface")), None)
        if match:
            ad = windows_dns.AdapterDns.from_dict(match)
            f["kind"].setText(ad.kind)
            f["dns"].setText(ad.describe())
        else:
            f["kind"].setText("N/D")
            f["dns"].setText("N/D")

    def _public_ip(self):
        self.pub_btn.setEnabled(False)
        self._pw = FuncWorker(sysinfo.public_ip, parent=self)
        self._pw.done.connect(self._public_ok)
        self._pw.failed.connect(self._public_fail)
        self._pw.start()

    def _public_ok(self, ip):
        self.fields["pub"].setText(ip)
        self.pub_btn.setEnabled(True)

    def _public_fail(self, msg):
        self.pub_btn.setEnabled(True)
        self.ctx.notify("error", "IP publique indisponible", msg)

    def _tick(self):
        if not self.isVisible():
            return
        cpu = psutil.cpu_percent(None)
        self.cpu.value.setText(f"{cpu:.0f} %")
        self.cpu.detail.setText(f"{psutil.cpu_count(logical=True)} threads")
        self.cpu.bar.set_percent(cpu)
        self.cpu.spark.push(cpu)
        vm = psutil.virtual_memory()
        self.ram.value.setText(f"{vm.percent:.0f} %")
        self.ram.detail.setText(f"{sysinfo.human_bytes(vm.used)} / {sysinfo.human_bytes(vm.total)}")
        self.ram.bar.set_percent(vm.percent)
        self.ram.spark.push(vm.percent)
        try:
            du = psutil.disk_usage(self._disk_mount)
            self.disk.value.setText(f"{du.percent:.0f} %")
            self.disk.detail.setText(f"{sysinfo.human_bytes(du.free)} libres sur {sysinfo.human_bytes(du.total)}")
            self.disk.bar.set_percent(du.percent)
            self.disk.spark.push(du.percent)
        except Exception:
            self.disk.value.setText("N/D")
        now = time.perf_counter()
        io = psutil.net_io_counters()
        prev, t0 = self._last_net
        dt = max(now - t0, 1e-3)
        down, up = (io.bytes_recv - prev.bytes_recv) / dt, (io.bytes_sent - prev.bytes_sent) / dt
        self._last_net = (io, now)
        self.net.value.setText(f"{down * 8 / 1e6:.1f} Mb/s")
        self.net.detail.setText(f"↓ {sysinfo.human_bytes(down)}/s   ↑ {sysinfo.human_bytes(up)}/s")
        self.net.bar.set_percent(0)
        self.net.bar.hide()
        self.net.spark.push(down * 8 / 1e6)
