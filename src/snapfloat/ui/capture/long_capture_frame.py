"""Visible scrolling capture boundary and an excluded-from-capture finish control."""

import ctypes
from ctypes import wintypes
import sys

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

from snapfloat.ui.capture.control_bar import ControlBar
from snapfloat.ui.studio import button, label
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
        self.border_color = QColor("#ffda63")
        self.controls = ControlBar("long")
        compact = screen_bounds.width() < 610
        self.controls.setFixedSize(min(596, screen_bounds.width() - 12), 110 if compact else 76)
        progress = QVBoxLayout()
        progress.setSpacing(4)
        self.progress_label = label("正在开始长截图…", "detail")
        progress.addWidget(self.progress_label)
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        self.meter.setFixedHeight(5)
        self.meter.setRange(0, 1000)
        self.meter.setValue(0)
        progress.addWidget(self.meter)
        self.controls.row.addLayout(progress, 1)
        self.scroll_label = label("等待画面稳定")
        self.scroll_label.setWordWrap(True)
        if compact:
            progress.addWidget(self.scroll_label)
        else:
            self.scroll_label.setFixedWidth(172)
            self.controls.row.addWidget(self.scroll_label)
        self.finish_button = button("结束并保存", "save", "primary")
        self.finish_button.setFixedWidth(130)
        self.finish_button.clicked.connect(self.finish_requested.emit)
        self.controls.row.addWidget(self.finish_button)
        self._style_progress("#dcae2d", "#40371e")
        width, height = self.controls.width(), self.controls.height()
        x = min(selection.right() - width + 1, screen_bounds.right() - width + 1)
        x = max(screen_bounds.left(), x)
        if selection.bottom() + 8 + height <= screen_bounds.bottom():
            y = selection.bottom() + 8
        elif selection.top() - height - 8 >= screen_bounds.top():
            y = selection.top() - height - 8
        elif selection.right() + 8 + width <= screen_bounds.right():
            x = selection.right() + 8
            y = min(selection.top(), screen_bounds.bottom() - height + 1)
        elif selection.left() - 8 - width >= screen_bounds.left():
            x = selection.left() - 8 - width
            y = min(selection.top(), screen_bounds.bottom() - height + 1)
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
        self.scroll_label.setText("正在保存，请停止滚动")

    def set_scroll_status(self, status: str) -> None:
        if self.finish_button.isEnabled():
            self.scroll_label.setText(status)

    def _style_progress(self, bar: str, text: str) -> None:
        self.progress_label.setStyleSheet(f"font-size: 12px; color: {text};")
        self.meter.setStyleSheet(
            "QProgressBar { background: #e8e7e0; border: none; border-radius: 2px; }"
            f"QProgressBar::chunk {{ background: {bar}; border-radius: 2px; }}"
        )

    def update_progress(self, height: int, limit: int) -> None:
        """Show current height and warn without interrupting scrolling."""
        fraction = height / max(1, limit)
        border, bar, text = "#ffda63", "#dcae2d", "#40371e"
        message = "正在滚动截图"
        if fraction >= LONG_CAPTURE_URGENT_FRACTION:
            border, bar, text = "#ff7463", "#cf493b", "#a53127"
            message = "即将到上限，到限自动保存"
            if fraction >= 1:
                message = "已到上限，自动保存中"
                self.mark_finishing()
        elif fraction >= LONG_CAPTURE_WARN_FRACTION:
            border, bar, text = "#ff9e38", "#e47e1f", "#954408"
            message = "快到上限，可结束保存"
        if not self.finish_button.isEnabled() and fraction < 1:
            message = "正在保存长截图"
        self.progress_label.setText(
            f"{height:,} / {limit:,} 像素 · {fraction:.0%}\n{message}")
        self.meter.setValue(min(1000, int(fraction * 1000)))
        if self.border_color != QColor(border):
            self.border_color = QColor(border)
            self._style_progress(bar, text)
            self.update()

    def paintEvent(self, event: object) -> None:
        with QPainter(self) as painter:
            painter.setPen(QPen(QColor("#40371e"), 4))
            painter.drawRect(self.rect().adjusted(2, 2, -2, -2))
            painter.setPen(QPen(self.border_color, 2))
            painter.drawRect(self.rect().adjusted(2, 2, -2, -2))

    def closeEvent(self, event: object) -> None:
        self.controls.close()
        self.controls.deleteLater()
        super().closeEvent(event)
