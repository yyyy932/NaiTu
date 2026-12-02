import ctypes
from ctypes import wintypes
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QWidget

from snapfloat.services.scroll_guard import ScrollGuard


def test_real_windows_wheel_is_blocked_then_resumes(qtbot):
    window = QScrollArea()
    qtbot.addWidget(window)
    content = QWidget()
    content.setMinimumSize(300, 6000)
    window.setWidget(content)
    window.setGeometry(250, 200, 500, 400)
    window.show()
    window.activateWindow()
    qtbot.wait(250)
    api = ctypes.WinDLL('user32', use_last_error=True)
    api.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    rect = wintypes.RECT()
    api.GetWindowRect(int(window.winId()), ctypes.byref(rect))
    old = wintypes.POINT()
    api.GetCursorPos(ctypes.byref(old))
    # Pointer deliberately outside the selected subrectangle, but inside the page.
    api.SetCursorPos(rect.left + 70, rect.top + 100)
    guard = ScrollGuard(dict(left=rect.left+150, top=rect.top+140, width=150, height=150))
    try:
        guard.start()
        def wheel():
            api.mouse_event(0x0800, 0, 0, ctypes.c_ulong(-120 & 0xffffffff), 0)
            qtbot.wait(60)
        for _ in range(5):
            wheel()
        assert window.verticalScrollBar().value() == 0
        guard.complete_sample(0, True, monotonic())
        wheel()
        first = window.verticalScrollBar().value()
        assert first > 0
        for _ in range(5):
            wheel()
        assert window.verticalScrollBar().value() == first
        qtbot.wait(400)
        guard.complete_sample(1, True, monotonic())
        wheel()
        assert window.verticalScrollBar().value() > first
    finally:
        guard.stop()
        api.SetCursorPos(old.x, old.y)
