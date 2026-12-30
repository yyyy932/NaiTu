"""Shared shell for the floating capture controls, with no extra native windows."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QHBoxLayout, QWidget

from snapfloat.ui.studio import STYLE, portrait


class ControlBar(QWidget):
    def __init__(self, role: str):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.mascot = portrait(role, 56, self.devicePixelRatioF())
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(76, 10, 13, 10)
        self.row.setSpacing(12)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            bg = QLinearGradient(0, 0, 115, 0)
            bg.setColorAt(0, QColor("#ffe8a4"))
            bg.setColorAt(1, QColor("#fffefa"))
            painter.setPen(QColor("#bda970"))
            painter.setBrush(bg)
            painter.drawRoundedRect(box, 15, 15)
            painter.drawPixmap(10, (self.height() - 54) // 2, self.mascot)
