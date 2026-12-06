from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout, QWidget

from ...core import power
from ...core.paths import app_data_dir, logs_dir
from ..widgets import Card

REFRESH = [("0,5 s", 500), ("1 s", 1000), ("2 s", 2000), ("5 s", 5000), ("10 s", 10000)]


class SettingsPage(QWidget):
    def __init__(self, ctx, on_refresh_changed):
        super().__init__()
        self.setObjectName("Page")
        c = ctx.config
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        t = QLabel("Paramètres")
        t.setObjectName("H1")
        root.addWidget(t)
        card = Card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(18, 16, 18, 16)
        cl.setSpacing(12)

        self.eco = QCheckBox("Mode économe (recommandé) : pas d'animations, actualisation ≥ 2 s, fenêtre sans ombre")
        self.eco.setChecked(bool(c.get("eco_mode", True)))
        self.eco.toggled.connect(lambda v: (c.set("eco_mode", v), on_refresh_changed()))
        self.low = QCheckBox("Priorité basse : ne jamais gêner un jeu ou une autre application")
        self.low.setChecked(bool(c.get("low_priority", True)))
        self.low.toggled.connect(lambda v: (c.set("low_priority", v), power.set_low_footprint(v)))
        self.anim = QCheckBox("Activer les animations (sans effet en mode économe)")
        self.anim.setChecked(bool(c.get("animations")))
        self.anim.toggled.connect(lambda v: c.set("animations", v))
        self.notif = QCheckBox("Activer les notifications")
        self.notif.setChecked(bool(c.get("notifications")))
        self.notif.toggled.connect(lambda v: c.set("notifications", v))
        dur = QSpinBox()
        dur.setRange(2, 30)
        dur.setSuffix(" s")
        dur.setValue(int(c.get("notification_duration_s", 5)))
        dur.valueChanged.connect(lambda v: c.set("notification_duration_s", v))
        ref = QComboBox()
        for label, v in REFRESH:
            ref.addItem(label, v)
        ref.setCurrentIndex(max(0, ref.findData(int(c.get("refresh_interval_ms", 2000)))))
        ref.currentIndexChanged.connect(lambda _: (c.set("refresh_interval_ms", ref.currentData()), on_refresh_changed()))

        cl.addWidget(self.eco)
        cl.addWidget(self.low)
        cl.addWidget(self.anim)
        cl.addWidget(self.notif)
        for label, w in (("Durée des notifications", dur), ("Actualisation du tableau de bord", ref)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label), 1)
            row.addWidget(w)
            cl.addLayout(row)
        root.addWidget(card)
        info = QLabel(f"L'ombre de fenêtre (hors mode économe) s'applique au prochain lancement.\nLangue : français\nDonnées : {app_data_dir()}\nJournaux : {logs_dir()}")
        info.setObjectName("Muted")
        root.addWidget(info)
        root.addStretch(1)
