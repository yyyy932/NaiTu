"""Single-monitor area selection overlay."""

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget


class CaptureOverlay(QWidget):
    """Fullscreen overlay that emits a selected physical-pixel rectangle."""

    selected = Signal(QRect, int)
    cancelled = Signal()

    def __init__(self, screen_index: int) -> None:
        super().__init__()
        screens = QGuiApplication.screens()
        if screen_index < 0 or screen_index >= len(screens):
            raise ValueError("Selected monitor does not exist")
        self._screen_index = screen_index
        self._origin: QPoint | None = None
        self._current = QPoint()
        self.setGeometry(screens[screen_index].geometry())
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        # NaiwaIsland uses this title to distinguish the selection overlay from fullscreen apps.
        self.setWindowTitle("奶图截图选区")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        # A nearly transparent pixel keeps the native overlay hit-testable on Windows.
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
        if self._origin is not None:
            selection = QRect(self._origin, self._current).normalized()
            painter.setPen(QPen(QColor(40, 160, 255), 2))
            painter.drawRect(selection)

    def mousePressEvent(self, event: object) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self.update()

    def mouseMoveEvent(self, event: object) -> None:
        if self._origin is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: object) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._origin is not None:
            local_rect = QRect(self._origin, event.position().toPoint()).normalized()
            if local_rect.width() >= 2 and local_rect.height() >= 2:
                global_rect = local_rect.translated(self.geometry().topLeft())
                self.selected.emit(global_rect, self._screen_index)
            else:
                self.cancelled.emit()
            self.close()

    def keyPressEvent(self, event: object) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            self.close()
        else:
            super().keyPressEvent(event)
