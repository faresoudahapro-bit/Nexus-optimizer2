"""Notifications visuelles propres à NEXUS OPTIMIZER (n'altèrent pas les notifications système Windows)."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, QTimer, Qt, Signal
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from .theme import C

LEVELS = {"success": C["success"], "warning": C["warning"], "error": C["error"], "info": C["info"]}
TOAST_W, GAP, MARGIN = 340, 10, 24


class Toast(QFrame):
    closed = Signal(object)

    def __init__(self, host: QWidget, level: str, title: str, message: str, duration_ms: int, animate: bool):
        super().__init__(host)
        self.setObjectName("Toast")
        self.animate, self._dying = animate, False
        color = LEVELS.get(level, C["info"])
        self.setFixedWidth(TOAST_W)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)
        bar = QFrame()
        bar.setFixedWidth(5)
        bar.setStyleSheet(f"background:{color}; border-top-left-radius:12px; border-bottom-left-radius:12px;")
        lay.addWidget(bar)
        col = QVBoxLayout()
        col.setContentsMargins(0, 10, 0, 10)
        col.setSpacing(2)
        t = QLabel(title)
        t.setStyleSheet("font-weight:700;")
        col.addWidget(t)
        if message:
            m = QLabel(message)
            m.setWordWrap(True)
            m.setObjectName("Muted")
            col.addWidget(m)
        lay.addLayout(col, 1)
        x = QPushButton("✕")
        x.setFixedSize(24, 24)
        x.setCursor(Qt.PointingHandCursor)
        x.setStyleSheet("QPushButton{border:none;background:transparent;color:#8991A8;}"
                        "QPushButton:hover{color:white;}")
        x.clicked.connect(self.dismiss)
        lay.addWidget(x, 0, Qt.AlignTop)
        self.adjustSize()
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.effect.setOpacity(1.0 if not animate else 0.0)
        QTimer.singleShot(duration_ms, self.dismiss)

    def slide_in(self, target: QPoint):
        if not self.animate:
            self.move(target)
            return
        self.move(target + QPoint(60, 0))
        a = QPropertyAnimation(self, b"pos", self)
        a.setDuration(260)
        a.setStartValue(target + QPoint(60, 0))
        a.setEndValue(target)
        a.setEasingCurve(QEasingCurve.OutCubic)
        f = QPropertyAnimation(self.effect, b"opacity", self)
        f.setDuration(260)
        f.setStartValue(0.0)
        f.setEndValue(1.0)
        a.start()
        f.start()
        self._anims = (a, f)

    def move_to(self, target: QPoint):
        if not self.animate:
            self.move(target)
            return
        a = QPropertyAnimation(self, b"pos", self)
        a.setDuration(180)
        a.setEndValue(target)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.start()
        self._move_anim = a

    def dismiss(self):
        if self._dying:
            return
        self._dying = True
        if not self.animate:
            self.closed.emit(self)
            return
        f = QPropertyAnimation(self.effect, b"opacity", self)
        f.setDuration(300)
        f.setStartValue(self.effect.opacity())
        f.setEndValue(0.0)
        f.finished.connect(lambda: self.closed.emit(self))
        f.start()
        self._fade = f


class ToastManager(QObject):
    def __init__(self, host: QWidget, config):
        super().__init__(host)
        self.host, self.config = host, config
        self.toasts: list[Toast] = []
        self.history: list[dict] = []

    def notify(self, level: str, title: str, message: str = "") -> None:
        self.history.append({"time": datetime.now().strftime("%H:%M:%S"), "level": level,
                             "title": title, "message": message})
        self.history = self.history[-200:]
        if not self.config.get("notifications", True):
            return
        duration = int(self.config.get("notification_duration_s", 5)) * 1000
        toast = Toast(self.host, level, title, message, duration, self.config.animations_on())
        toast.closed.connect(self._remove)
        self.toasts.append(toast)
        toast.show()
        toast.raise_()
        toast.slide_in(self._target(len(self.toasts) - 1, toast))

    def _target(self, index: int, toast: Toast) -> QPoint:
        y = self.host.height() - MARGIN
        for t in self.toasts[: index + 1]:
            y -= t.height() + (GAP if t is not toast or index > 0 else 0)
        return QPoint(self.host.width() - TOAST_W - MARGIN, max(y, 0))

    def reposition(self):
        for i, t in enumerate(self.toasts):
            t.move(self._target(i, t))

    def _remove(self, toast: Toast):
        if toast in self.toasts:
            self.toasts.remove(toast)
        toast.hide()
        toast.deleteLater()
        for i, t in enumerate(self.toasts):
            t.move_to(self._target(i, t))
