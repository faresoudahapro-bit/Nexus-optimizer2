"""Fenêtre principale : barre de titre personnalisée, navigation latérale repliable, pages animées."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QSizeGrip, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core.paths import resource_path
from .notifications import ToastManager
from .pages.dashboard import DashboardPage
from .pages.dns_page import DnsPage
from .pages.history_page import HistoryPage
from .pages.personalization_page import PersonalizationPage
from .pages.settings_page import SettingsPage
from .theme import C, ICON_FONT
from .widgets import AnimatedStack, icon_label

SIDEBAR_W, SIDEBAR_COMPACT_W = 210, 62


class TitleBar(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.win = window
        self.setObjectName("TitleBar")
        self.setFixedHeight(40)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 0, 0)
        lay.setSpacing(0)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{C['primary']};font-size:12px;")
        name = QLabel(APP_NAME)
        name.setObjectName("TitleLabel")
        lay.addWidget(dot)
        lay.addSpacing(8)
        lay.addWidget(name)
        lay.addStretch(1)
        self.btn_min = self._btn("\uE921", "WinBtn", window.showMinimized)
        self.btn_max = self._btn("\uE922", "WinBtn", window.toggle_maximize)
        self.btn_close = self._btn("\uE8BB", "CloseBtn", window.close)
        for b in (self.btn_min, self.btn_max, self.btn_close):
            lay.addWidget(b)

    def _btn(self, glyph, name, slot):
        b = QPushButton(glyph)
        b.setObjectName(name)
        b.setFixedSize(46, 40)
        b.setStyleSheet(f"font-family:'{ICON_FONT}';font-size:10px;")
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(slot)
        return b

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()  # déplacement natif fluide (Aero Snap compatible)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.win.toggle_maximize()


class NavButton(QPushButton):
    def __init__(self, glyph: str, text: str):
        super().__init__()
        self.setObjectName("Nav")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(42)
        self.setToolTip(text)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.icon = icon_label(glyph, 17)
        self.icon.setFixedWidth(40)
        self.icon.setAlignment(Qt.AlignCenter)
        self.text_lbl = QLabel(text)
        for w in (self.icon, self.text_lbl):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addSpacing(4)
        lay.addWidget(self.icon)
        lay.addWidget(self.text_lbl, 1)

    def set_compact(self, compact: bool):
        self.text_lbl.setVisible(not compact)


class MainWindow(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(APP_NAME)
        icon = resource_path("resources/icons/nexus.png")
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(1240, 800)
        self.setMinimumSize(980, 640)

        # L'ombre portée force un rendu hors écran de toute la fenêtre à chaque rafraîchissement : coûteux.
        # Elle n'est donc utilisée qu'en dehors du mode économe (prise en compte au prochain lancement).
        self.shadow = None
        self._margin = 0 if ctx.config.get("eco_mode", True) else 12
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(self._margin, self._margin, self._margin, self._margin)
        self.root = QFrame()
        self.root.setObjectName("Root")
        self.root.setProperty("maximized", False)
        if self._margin:
            self.shadow = QGraphicsDropShadowEffect(self)
            self.shadow.setBlurRadius(28)
            self.shadow.setOffset(0, 4)
            self.shadow.setColor(Qt.black)
            self.root.setGraphicsEffect(self.shadow)
        self.outer.addWidget(self.root)

        rl = QVBoxLayout(self.root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        self.titlebar = TitleBar(self)
        rl.addWidget(self.titlebar)
        body = QHBoxLayout()
        body.setSpacing(0)
        rl.addLayout(body, 1)

        # --- barre latérale ---
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(SIDEBAR_W)
        sl = QVBoxLayout(self.sidebar)
        sl.setContentsMargins(10, 12, 10, 12)
        sl.setSpacing(4)
        self.nav: list[NavButton] = []
        for glyph, text in (("\uE80F", "Tableau de bord"), ("\uE774", "Laboratoire DNS"),
                            ("\uE81C", "Historique"), ("\uE771", "Personnalisation"),
                            ("\uE713", "Paramètres")):
            b = NavButton(glyph, text)
            b.clicked.connect(lambda _=False, i=len(self.nav): self.go(i))
            self.nav.append(b)
            sl.addWidget(b)
        sl.addStretch(1)
        self.help_btn = NavButton("\uE897", "Aide (F1)")
        self.help_btn.setCheckable(False)
        self.help_btn.clicked.connect(self.show_help)
        self.collapse_btn = NavButton("\uE700", "Réduire le menu (Ctrl+B)")
        self.collapse_btn.setCheckable(False)
        self.collapse_btn.clicked.connect(self.toggle_sidebar)
        sl.addWidget(self.help_btn)
        sl.addWidget(self.collapse_btn)
        body.addWidget(self.sidebar)
        self.compact = False

        # --- pages ---
        anim = ctx.config.animations_on
        self.stack = AnimatedStack(anim)
        self.dashboard = DashboardPage(ctx)
        self.stack.addWidget(self.dashboard)
        self.stack.addWidget(DnsPage(ctx))
        self.history = HistoryPage(ctx)
        self.stack.addWidget(self.history)
        self.stack.addWidget(PersonalizationPage(ctx))
        self.stack.addWidget(SettingsPage(ctx, self.dashboard.apply_refresh_interval))
        body.addWidget(self.stack, 1)

        grip = QSizeGrip(self.root)
        grip.setFixedSize(16, 16)
        self._grip = grip

        ctx.toasts = ToastManager(self.root, ctx.config)
        self.nav[0].setChecked(True)

        for i in range(5):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.go(i))
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self.toggle_sidebar)
        QShortcut(QKeySequence("F1"), self, activated=self.show_help)

    # ---------- comportement ----------
    def go(self, index: int):
        for i, b in enumerate(self.nav):
            b.setChecked(i == index)
        if index == 2:
            self.history.refresh()
        self.stack.slide_to(index)

    def toggle_sidebar(self):
        self.compact = not self.compact
        target = SIDEBAR_COMPACT_W if self.compact else SIDEBAR_W
        for b in self.nav + [self.help_btn, self.collapse_btn]:
            b.set_compact(self.compact)
        if not self.ctx.config.animations_on():
            self.sidebar.setFixedWidth(target)
            return
        self.sidebar.setMinimumWidth(0)
        self.sidebar.setMaximumWidth(16777215)
        a = QPropertyAnimation(self.sidebar, b"minimumWidth", self)
        b = QPropertyAnimation(self.sidebar, b"maximumWidth", self)
        for anim in (a, b):
            anim.setDuration(220)
            anim.setStartValue(self.sidebar.width())
            anim.setEndValue(target)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.start()
        self._side_anims = (a, b)

    def toggle_maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type().name == "WindowStateChange":
            m = self.isMaximized()
            margin = 0 if m else self._margin
            self.outer.setContentsMargins(margin, margin, margin, margin)
            if self.shadow is not None:
                self.shadow.setEnabled(not m)
            self.dashboard.set_paused(self.isMinimized())  # aucune actualisation pendant que la fenêtre est réduite
            self.root.setProperty("maximized", m)
            self.root.style().unpolish(self.root)
            self.root.style().polish(self.root)
            self.titlebar.btn_max.setText("\uE923" if m else "\uE922")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._grip.move(self.root.width() - 18, self.root.height() - 18)
        if self.ctx.toasts:
            self.ctx.toasts.reposition()

    def show_help(self):
        QMessageBox.information(
            self, f"Aide — {APP_NAME} {__version__}",
            "Raccourcis :\n  Ctrl+1…5  changer de page\n  Ctrl+B    réduire / agrandir le menu\n  F1        cette aide\n\n"
            "Laboratoire DNS : lancez le benchmark, choisissez une stratégie, puis « Appliquer ce DNS ».\n"
            "Personnalisation Windows : mode sombre et autres réglages, activables/désactivables à tout moment.\n"
            "Chaque modification est sauvegardée et restaurable (page Historique ou bouton « Restaurer »).\n"
            "Les diagnostics fonctionnent sans droits administrateur ; seule la modification du DNS les exige.")
