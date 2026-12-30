"""Single-monitor area selection overlay."""

import math

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen, QRegion
from PySide6.QtWidgets import QWidget

from snapfloat.ui.studio import portrait


_MODES = {
    "region": ("history", "区域截图", "拖动框选，松开截图"),
    "long": ("long", "滚动长截图", "框选页面的滚动区域"),
    "record": ("record", "区域录屏", "拖动框选录制范围"),
}


def _size_hint_rect(bounds: QRect, selection: QRect, width: int) -> QRect:
    """Keep the measurement outside the selected pixels, even at screen edges."""
    height, gap = 38, 9
    x = max(0, min(selection.left(), bounds.width() - width))
    y = max(0, min(selection.top(), bounds.height() - height))
    for left, top in ((x, selection.top() - height - gap),
                      (x, selection.bottom() + gap),
                      (selection.right() + gap, y),
                      (selection.left() - width - gap, y)):
        box = QRect(left, top, width, height)
        if bounds.contains(box):
            return box
    return QRect()


class CaptureOverlay(QWidget):
    """Fullscreen overlay that emits a global Qt rectangle, with a physical-pixel readout."""

    selected = Signal(QRect, int)
    cancelled = Signal()

    def __init__(self, screen_index: int, mode: str = "region") -> None:
        super().__init__()
        screens = QGuiApplication.screens()
        if screen_index < 0 or screen_index >= len(screens):
            raise ValueError("Selected monitor does not exist")
        self._screen_index = screen_index
        role, self.title, self.hint = _MODES[mode]
        self.ratio = screens[screen_index].devicePixelRatio()
        self.mascot = portrait(role, 50, self.ratio)
        self._hint_below = False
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

    def _position_hint(self, pos: QPoint) -> None:
        below = pos.y() < 98 and abs(pos.x() - self.width() // 2) < 228
        if below != self._hint_below:
            self._hint_below = below
            self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._position_hint(self.mapFromGlobal(QCursor.pos()))

    def _paint_hint(self, painter: QPainter):
        width = 402
        painter.translate((self.width() - width) // 2, self.height() - 84 if self._hint_below else 24)
        painter.setPen(QColor("#dcb65b"))
        painter.setBrush(QColor("#fff9e6"))
        painter.drawRoundedRect(0, 0, width, 58, 15, 15)
        painter.drawPixmap(10, 7, self.mascot)
        font = self.font()
        font.setPixelSize(15)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#382d10"))
        painter.drawText(QRect(70, 0, 82, 58), Qt.AlignmentFlag.AlignVCenter, self.title)
        font.setBold(False)
        font.setPixelSize(13)
        painter.setFont(font)
        painter.setPen(QColor("#544f40"))
        painter.drawText(QRect(154, 0, 145, 58), Qt.AlignmentFlag.AlignVCenter, self.hint)
        painter.setBrush(QColor("#fffefa"))
        painter.setPen(QColor("#d6c99e"))
        painter.drawRoundedRect(305, 16, 41, 26, 6, 6)
        painter.setPen(QColor("#514424"))
        painter.drawText(QRect(305, 16, 41, 26), Qt.AlignmentFlag.AlignCenter, "Esc")
        painter.drawText(QRect(352, 0, 37, 58), Qt.AlignmentFlag.AlignVCenter, "取消")

    def _dimensions(self, selection: QRect) -> str:
        # Use the same outward rounding as the screenshot and recording services.
        width = math.ceil((selection.right() + 1) * self.ratio) - math.floor(selection.x() * self.ratio)
        height = math.ceil((selection.bottom() + 1) * self.ratio) - math.floor(selection.y() * self.ratio)
        return f"{width} × {height} px"

    def paintEvent(self, _event: object) -> None:
        with QPainter(self) as painter:
            # Nonzero alpha keeps the entire native window hit-testable on Windows.
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self._origin is None:
                self._paint_hint(painter)
                return

            selection = QRect(self._origin, self._current).normalized()
            painter.setClipRegion(QRegion(self.rect()).subtracted(QRegion(selection)))
            painter.fillRect(self.rect(), QColor(16, 24, 21, 80))
            border = selection.adjusted(-1, -1, 0, 0)
            for color, width in (("#332c19", 5), ("#ffda63", 3)):
                painter.setPen(QPen(QColor(color), width))
                painter.drawRect(border)
            length = min(15, selection.width() // 2, selection.height() // 2)
            painter.setPen(QPen(QColor("#ffe792"), 6))
            for x, dx in ((selection.left()-1, length), (selection.right()+1, -length)):
                for y, dy in ((selection.top()-1, length), (selection.bottom()+1, -length)):
                    painter.drawLine(x, y, x+dx, y)
                    painter.drawLine(x, y, x, y+dy)
            text = self._dimensions(selection)
            font = self.font()
            font.setBold(True)
            font.setPixelSize(14)
            painter.setFont(font)
            box = _size_hint_rect(self.rect(), selection, painter.fontMetrics().horizontalAdvance(text) + 60)
            if box.isEmpty():
                return
            painter.setPen(QColor("#ffda63"))
            painter.setBrush(QColor("#27332e"))
            painter.drawRoundedRect(box, 10, 10)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(QRect(box.x()+6, box.y()+3, 34, 33), self.mascot)
            painter.setPen(QColor("#fff9e6"))
            painter.drawText(box.adjusted(46, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter, text)

    def mousePressEvent(self, event: object) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self.update()

    def mouseMoveEvent(self, event: object) -> None:
        if self._origin is not None:
            self._current = event.position().toPoint()
            self.update()
        else:
            self._position_hint(event.position().toPoint())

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
