from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPen
from PyQt6.QtWidgets import QWidget


class Timeline(QWidget):
    seekRequested = pyqtSignal(float)
    positionChanged = pyqtSignal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(34)
        self.setStyleSheet("background: #1e1e1e;")
        self._duration: float = 0.0
        self._position: float = 0.0
        self._markers: list = []
        self._hover_pos: Optional[float] = None
        self._dragging = False

    def set_duration(self, duration: float) -> None:
        self._duration = max(duration, 0.0)
        self.update()

    def set_position(self, position: float) -> None:
        if self._dragging:
            return
        self._position = max(0.0, min(position, self._duration))
        self.update()

    def set_markers(self, markers: list) -> None:
        self._markers = markers[:]
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return

        painter.fillRect(0, 0, w, h, QColor("#1e1e1e"))
        pen = QPen(QColor("#555555"))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawLine(0, h // 2, w, h // 2)

        if self._duration > 0:
            x = int((self._position / self._duration) * w)
        else:
            x = 0
        painter.setPen(QColor("#4fc3f7"))
        painter.drawLine(x, 4, x, h - 4)
        painter.setBrush(QColor("#4fc3f7"))
        painter.drawEllipse(x - 5, h // 2 - 5, 10, 10)

        cur_x = 0
        if self._duration > 0:
            for mark in self._markers:
                mx = int((mark / self._duration) * w)
                painter.setPen(QColor("#888888"))
                painter.drawLine(mx, 4, mx, h - 4)
                cur_x = mx

        if self._hover_pos is not None and self._duration > 0:
            hx = int((self._hover_pos / self._duration) * w)
            painter.setPen(QColor("#ffffff"))
            painter.drawLine(hx, 2, hx, h - 2)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._emit_seek(event.pos().x())

    def mouseMoveEvent(self, event) -> None:
        self._hover_pos = self._x_to_time(event.pos().x())
        if self._dragging:
            self._emit_seek(event.pos().x())
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False

    def leaveEvent(self, event) -> None:
        self._hover_pos = None
        self.update()

    def _emit_seek(self, x: int) -> None:
        ts = self._x_to_time(x)
        self.seekRequested.emit(ts)

    def _x_to_time(self, x: int) -> float:
        w = max(self.width(), 1)
        ratio = max(0.0, min(1.0, x / w))
        return ratio * self._duration
