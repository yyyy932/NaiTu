import ctypes
from ctypes import wintypes
import sys

import mss
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from snapfloat.ui.capture.long_capture_frame import LongCaptureFrame


@pytest.mark.skipif(sys.platform != "win32", reason="Windows capture exclusion")
def test_frame_and_finish_button_are_excluded_from_real_capture(qtbot):
    background = QWidget(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
    qtbot.addWidget(background)
    background.setStyleSheet("background: #b17853;")
    background.setGeometry(240, 180, 440, 300)
    background.show()
    qtbot.wait(250)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    rect = wintypes.RECT()
    assert user32.GetWindowRect(int(background.winId()), ctypes.byref(rect))
    bounds = dict(left=rect.left + 5, top=rect.top + 5,
                  width=rect.right-rect.left-10, height=rect.bottom-rect.top-10)
    with mss.MSS() as capture:
        before = capture.grab(bounds).rgb
        frame = LongCaptureFrame(background.geometry().adjusted(8, 8, -8, -8),
                                 background.geometry())
        qtbot.addWidget(frame)
        try:
            frame.show_capture_frame()
            frame.update_progress(80, 100)
            assert "快到上限" in frame.progress_label.text()
            qtbot.wait(250)
            assert frame.isVisible() and frame.controls.isVisible()
            assert capture.grab(bounds).rgb == before
            with qtbot.waitSignal(frame.finish_requested):
                qtbot.mouseClick(frame.finish_button, Qt.MouseButton.LeftButton)
            frame.update_progress(95, 100)
            assert "即将到上限" in frame.progress_label.text()
            frame.update_progress(100, 100)
            assert not frame.finish_button.isEnabled()
        finally:
            frame.close()
