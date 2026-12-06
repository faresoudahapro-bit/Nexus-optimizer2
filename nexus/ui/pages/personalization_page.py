"""Personnalisation Windows : mode sombre et autres réglages du registre utilisateur (HKCU).

* Aucun droit administrateur requis.
* Chaque changement est sauvegardé AVANT application, relu APRÈS, et restaurable depuis l'Historique.
* L'état affiché est toujours relu depuis Windows : si Windows ou une autre application a changé le
  réglage entre-temps, la page le montre tel qu'il est réellement.
"""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ...tweaks import engine
from ...tweaks.catalog import TWEAKS, Tweak
from ...tweaks.registry import IS_WINDOWS, RegistryError, WinRegistry
from ...tweaks.system import is_windows11, restart_explorer
from ..widgets import Card
from ..workers import FuncWorker

STATE_TEXT = {"on": "Activé", "off": "Désactivé", "mixed": "État partiel (les réglages ne sont pas tous identiques)"}


class TweakRow(Card):
    def __init__(self, tweak: Tweak, on_toggle):
        super().__init__()
        self.tweak = tweak
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(14)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel(tweak.title)
        title.setObjectName("H2")
        desc = QLabel(tweak.description)
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        col.addWidget(title)
        col.addWidget(desc)
        col.addWidget(self.status)
        lay.addLayout(col, 1)
        self.check = QCheckBox("Activé")
        self.check.clicked.connect(lambda checked: on_toggle(self, checked))  # clic utilisateur uniquement
        lay.addWidget(self.check, 0)

    def show_state(self, state: str | None, note: str = ""):
        self.check.blockSignals(True)
        self.check.setChecked(state == "on")
        self.check.blockSignals(False)
        self.status.setText(note or (STATE_TEXT.get(state or "", "—")))


class PersonalizationPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self._keep: list = []
        self._busy = False
        self.reg = None
        if IS_WINDOWS:
            try:
                self.reg = WinRegistry()
            except RegistryError:
                self.reg = None
        self.win11 = is_windows11()

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        title = QLabel("Personnalisation Windows")
        title.setObjectName("H1")
        sub = QLabel("Réglages de votre compte Windows. Chaque changement est sauvegardé et restaurable "
                     "depuis l'Historique. Certains réglages peuvent être ignorés ou limités selon votre "
                     "version de Windows ; l'état affiché est relu directement depuis Windows.")
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(sub)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 8, 0)
        il.setSpacing(10)
        self.rows: list[TweakRow] = []
        for t in TWEAKS:
            row = TweakRow(t, self._toggled)
            self.rows.append(row)
            il.addWidget(row)
        il.addStretch(1)
        area.setWidget(inner)
        root.addWidget(area, 1)

        bar = QHBoxLayout()
        self.btn_explorer = QPushButton("Redémarrer l'Explorateur Windows")
        self.btn_explorer.setToolTip("Nécessaire pour afficher immédiatement certains changements (extensions, "
                                     "alignement de la barre des tâches…). La barre des tâches disparaît quelques secondes.")
        self.btn_explorer.clicked.connect(self._restart_explorer)
        self.btn_reload = QPushButton("Relire l'état")
        self.btn_reload.clicked.connect(self.refresh_states)
        bar.addWidget(self.btn_explorer)
        bar.addWidget(self.btn_reload)
        bar.addStretch(1)
        root.addLayout(bar)
        self.refresh_states()

    # ---------- état ----------
    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_states()  # lecture du registre : quelques microsecondes, aucun minuteur

    def refresh_states(self):
        for row in self.rows:
            if self.reg is None:
                row.show_state(None, "Disponible uniquement sous Windows")
                row.check.setEnabled(False)
                continue
            if row.tweak.needs_win11 and not self.win11:
                row.show_state(None, "Windows 11 uniquement")
                row.check.setEnabled(False)
                continue
            try:
                st = engine.read_state(row.tweak, self.reg)
                row.show_state(st.state)
                row.check.setEnabled(not self._busy)
            except RegistryError as exc:
                row.show_state(None, f"Lecture impossible : {exc}")
                row.check.setEnabled(False)
        self.btn_explorer.setEnabled(self.reg is not None and not self._busy)

    def _set_busy(self, busy: bool):
        self._busy = busy
        for row in self.rows:
            row.check.setEnabled(not busy and self.reg is not None and not (row.tweak.needs_win11 and not self.win11))
        self.btn_explorer.setEnabled(not busy and self.reg is not None)

    # ---------- actions ----------
    def _toggled(self, row: TweakRow, enable: bool):
        if self.reg is None or self._busy:
            row.check.setChecked(not enable)
            return
        self._set_busy(True)
        w = FuncWorker(engine.apply, row.tweak, enable, self.reg, self.ctx.backup, parent=self)
        w.done.connect(lambda _res, r=row, en=enable: self._applied(r, en))
        w.failed.connect(lambda msg, r=row: self._failed(r, msg))
        self._keep.append(w)
        w.start()

    def _applied(self, row: TweakRow, enable: bool):
        self._set_busy(False)
        self.refresh_states()
        self.ctx.notify("success", f"{row.tweak.title} : {'activé' if enable else 'désactivé'}",
                        "Redémarrez l'Explorateur (bouton ci-dessous) si le changement n'apparaît pas."
                        if row.tweak.explorer_refresh else "Annulable depuis l'Historique.")

    def _failed(self, row: TweakRow, msg: str):
        self._set_busy(False)
        self.refresh_states()  # remet la case dans l'état réel
        self.ctx.notify("error", f"{row.tweak.title} : échec", msg)

    def _restart_explorer(self):
        if QMessageBox.question(self, "Redémarrer l'Explorateur",
                                "La barre des tâches et les fenêtres de l'Explorateur vont disparaître quelques "
                                "secondes, puis revenir. Vos autres applications ne sont pas fermées.\n\nContinuer ?"
                                ) != QMessageBox.Yes:
            return
        self._set_busy(True)
        w = FuncWorker(restart_explorer, parent=self)
        w.done.connect(lambda _: (self._set_busy(False), self.ctx.notify("success", "Explorateur redémarré", "")))
        w.failed.connect(lambda m: (self._set_busy(False), self.ctx.notify("error", "Redémarrage impossible", m)))
        self._keep.append(w)
        w.start()
