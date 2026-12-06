from __future__ import annotations

from collections import deque

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QParallelAnimationGroup, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QProgressBar,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .theme import C, ICON_FONT


class AnimatedStack(QStackedWidget):
    """Fondu + glissement horizontal léger entre les pages."""

    def __init__(self, animations_enabled, parent=None):
        super().__init__(parent)
        self._enabled = animations_enabled
        self._group = None

    def slide_to(self, index: int):
        if index == self.currentIndex():
            return
        self.setCurrentIndex(index)
        w = self.currentWidget()
        if not self._enabled():
            return
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        fade = QPropertyAnimation(eff, b"opacity", w)
        fade.setDuration(220)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        end = w.pos()
        slide = QPropertyAnimation(w, b"pos", w)
        slide.setDuration(240)
        slide.setStartValue(end + QPoint(24, 0))
        slide.setEndValue(end)
        slide.setEasingCurve(QEasingCurve.OutCubic)
        group = QParallelAnimationGroup(w)
        group.addAnimation(fade)
        group.addAnimation(slide)
        group.finished.connect(lambda: w.setGraphicsEffect(None))
        group.start()
        self._group = group


class AnimatedBar(QProgressBar):
    def __init__(self, animate=lambda: True, parent=None):
        super().__init__(parent)
        self._animate = animate
        self.setRange(0, 1000)
        self.setTextVisible(False)
        self.setFixedHeight(8)
        self._anim = QPropertyAnimation(self, b"value", self)

    def set_percent(self, pct: float):
        target = int(max(0, min(100, pct)) * 10)
        if not self._animate():
            self.setValue(target)
            return
        self._anim.stop()
        self._anim.setDuration(350)
        self._anim.setStartValue(self.value())
        self._anim.setEndValue(target)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()


class Sparkline(QWidget):
    def __init__(self, maxlen=60, color=C["primary"], vmax=100.0, parent=None):
        super().__init__(parent)
        self.values = deque([0.0] * maxlen, maxlen=maxlen)
        self.color, self.vmax = QColor(color), vmax
        self.setMinimumHeight(46)

    def push(self, v: float):
        self.values.append(v)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        vmax = self.vmax if self.vmax else max(max(self.values), 1e-9)
        n = len(self.values)
        pts = [(i * w / (n - 1), h - 3 - (min(v, vmax) / vmax) * (h - 6)) for i, v in enumerate(self.values)]
        path = QPainterPath()
        path.moveTo(*pts[0])
        for x, y in pts[1:]:
            path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo(w, h)
        fill.lineTo(0, h)
        fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        top = QColor(self.color)
        top.setAlpha(90)
        bottom = QColor(self.color)
        bottom.setAlpha(0)
        g.setColorAt(0, top)
        g.setColorAt(1, bottom)
        p.fillPath(fill, g)
        p.setPen(QPen(self.color, 2))
        p.drawPath(path)


class BarCompare(QWidget):
    """Comparaison visuelle : latence médiane (réponse « chaude ») par serveur, le plus court en haut."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[tuple[str, float]] = []
        self.setMinimumHeight(150)

    def set_items(self, items: list[tuple[str, float]]):
        self.items = sorted(items, key=lambda x: x[1])[:8]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.items:
            p.setPen(QColor(C["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, "Aucun résultat à comparer pour l'instant")
            return
        vmax = max(v for _, v in self.items) or 1
        row_h = max(16, self.height() // len(self.items))
        label_w = 210
        for i, (name, v) in enumerate(self.items):
            y = i * row_h
            p.setPen(QColor(C["text"]))
            p.drawText(0, y, label_w - 8, row_h, Qt.AlignVCenter | Qt.AlignRight, name)
            bw = max(2, int((self.width() - label_w - 70) * v / vmax))
            g = QLinearGradient(label_w, 0, label_w + bw, 0)
            g.setColorAt(0, QColor(C["primary"]))
            g.setColorAt(1, QColor(C["secondary"]))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(label_w, y + 4, bw, row_h - 8, 4, 4)
            p.setPen(QColor(C["muted"]))
            p.drawText(label_w + bw + 8, y, 60, row_h, Qt.AlignVCenter, f"{v:.1f} ms")


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")


def icon_label(glyph: str, size=16, color=None) -> QLabel:
    from PySide6.QtGui import QFont
    lbl = QLabel(glyph)
    f = QFont(ICON_FONT)
    f.setPixelSize(size)
    lbl.setFont(f)
    if color:
        lbl.setStyleSheet(f"color:{color};")
    return lbl
