"""Visible scrolling capture boundary and an excluded-from-capture finish control."""

import ctypes
from ctypes import wintypes
import sys

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget
from snapfloat.config import LONG_CAPTURE_WARN_FRACTION, LONG_CAPTURE_URGENT_FRACTION


def exclude_from_capture(widget: QWidget) -> None:
    """Exclude only this application's control window from Windows screen captures."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 19041:
        raise RuntimeError("显示长截图边框需要 Windows 10 2004 或更新版本。")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetWindowDisplayAffinity.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    if not user32.SetWindowDisplayAffinity(int(widget.winId()), 0x11):
        raise ctypes.WinError(ctypes.get_last_error())


class LongCaptureFrame(QWidget):
    """Click-through border with a separate clickable finish button."""

    finish_requested = Signal()

    def __init__(self, selection: QRect, screen_bounds: QRect) -> None:
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                 Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(selection)
        self.border_color = QColor("#20a0ff")
        self.controls = QWidget(None, flags)
        self.controls.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.controls.setStyleSheet("background: #263546; color: white;")
        layout = QHBoxLayout(self.controls)
        layout.setContentsMargins(6, 6, 6, 6)
        self.progress_label = QLabel("正在开始长截图…")
        self.progress_label.setFixedWidth(230)
        self.progress_label.setWordWrap(True)
        layout.addWidget(self.progress_label)
        self.scroll_label = QLabel("限速中：等待画面稳定")
        self.scroll_label.setFixedWidth(200)
        self.scroll_label.setWordWrap(True)
        layout.addWidget(self.scroll_label)
        self.finish_button = QPushButton("结束并保存")
        self.finish_button.setMinimumSize(110, 32)
        self.finish_button.clicked.connect(self.finish_requested.emit)
        layout.addWidget(self.finish_button)
        self.controls.adjustSize()
        width, height = self.controls.width(), self.controls.height()
        x = min(selection.right() - width + 1, screen_bounds.right() - width + 1)
        x = max(screen_bounds.left(), x)
        if selection.bottom() + 8 + height <= screen_bounds.bottom():
            y = selection.bottom() + 8
        elif selection.top() - height - 8 >= screen_bounds.top():
            y = selection.top() - height - 8
        else:
            y = max(screen_bounds.top(), min(selection.top() + 8,
                                            screen_bounds.bottom() - height + 1))
        self.controls.move(x, y)

    def show_capture_frame(self) -> None:
        """Enable capture exclusion before showing either control window."""
        exclude_from_capture(self)
        exclude_from_capture(self.controls)
        self.show()
        self.controls.show()

    def mark_finishing(self) -> None:
        self.finish_button.setText("正在保存…")
        self.finish_button.setEnabled(False)

    def update_progress(self, height: int, limit: int) -> None:
        """Show current height and warn without interrupting scrolling."""
        fraction = height / max(1, limit)
        color = "#20a0ff"
        message = "正在滚动截图"
        if fraction >= 1:
            message, color = "已到上限，自动保存中", "#ff7474"
            self.mark_finishing()
        elif fraction >= LONG_CAPTURE_URGENT_FRACTION:
            message, color = "即将到上限，到限自动保存", "#ff7474"
        elif fraction >= LONG_CAPTURE_WARN_FRACTION:
            message, color = "快到上限，可结束保存", "#ffca64"
        self.progress_label.setText(
            f"{height:,} / {limit:,} 像素（{fraction:.0%}）\n{message}")
        self.progress_label.setStyleSheet(f"color: {color};")
        self.border_color = QColor(color)
        self.update()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setPen(QPen(self.border_color, 3))
        painter.drawRect(self.rect().adjusted(2, 2, -2, -2))

    def closeEvent(self, event: object) -> None:
        self.controls.close()
        self.controls.deleteLater()
        super().closeEvent(event)
