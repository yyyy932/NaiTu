"""Windows global hotkeys received on a dedicated message thread."""

import ctypes
import logging
import sys
from collections.abc import Callable
from threading import Event

from PySide6.QtCore import QObject, QThread, Signal, Qt
from PySide6.QtGui import QKeySequence

logger = logging.getLogger(__name__)

MOD_CONTROL = 0x0002
MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012


class HotkeyError(RuntimeError):
    """Raised when a global shortcut cannot be registered."""


class _HotkeyThread(QThread):
    """Own the Win32 message queue used by RegisterHotKey."""

    hotkey_pressed = Signal(int)

    def __init__(self, hotkeys: dict[int, tuple[int, str, str]], modifiers: dict[int, int]) -> None:
        super().__init__()
        self.hotkeys = hotkeys
        self.modifiers = modifiers
        self.ready = Event()
        self.thread_id = 0
        self.error: str | None = None

    def run(self) -> None:
        """Register shortcuts and forward WM_HOTKEY messages until stopped."""
        if sys.platform != "win32":
            self.error = "Global hotkeys are currently supported on Windows only"
            self.ready.set()
            return

        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                       wintypes.UINT, wintypes.UINT)
        user32.GetMessageW.restype = ctypes.c_int
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD
        self.thread_id = int(kernel32.GetCurrentThreadId())

        registered: list[int] = []
        try:
            for hotkey_id, (key, label, _signal_name) in self.hotkeys.items():
                if not user32.RegisterHotKey(None, hotkey_id,
                                             self.modifiers[hotkey_id] | MOD_NOREPEAT, key):
                    error_code = ctypes.get_last_error()
                    self.error = f"Shortcut {label} is unavailable or already in use (Windows error {error_code})"
                    return
                registered.append(hotkey_id)

            self.ready.set()
            message = wintypes.MSG()
            while True:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    if result < 0:
                        logger.error("GetMessageW failed with Windows error %d", ctypes.get_last_error())
                    break
                if message.message == WM_HOTKEY:
                    self.hotkey_pressed.emit(int(message.wParam))
        finally:
            for hotkey_id in registered:
                if not user32.UnregisterHotKey(None, hotkey_id):
                    logger.warning("Failed to unregister global hotkey id %d", hotkey_id)
            self.ready.set()


class HotkeyService(QObject):
    """Register and release global Windows shortcuts."""

    region_requested = Signal()
    fullscreen_requested = Signal()
    history_requested = Signal()
    long_requested = Signal()
    recording_requested = Signal()

    _HOTKEYS = {
        1: (ord("X"), "Ctrl+Alt+X", "region_requested"),
        2: (ord("F"), "Ctrl+Alt+F", "fullscreen_requested"),
        3: (ord("H"), "Ctrl+Alt+H", "history_requested"),
        4: (ord("W"), "Ctrl+Alt+W", "long_requested"),
        5: (ord("K"), "Ctrl+K", "recording_requested"),
    }

    def __init__(self) -> None:
        super().__init__()
        self._callbacks: dict[int, Callable[[], None]] = {
            hotkey_id: getattr(self, signal_name).emit
            for hotkey_id, (_key, _label, signal_name) in self._HOTKEYS.items()
        }
        self._thread: _HotkeyThread | None = None
        self._hotkeys = dict(self._HOTKEYS)
        self._modifiers = {key: MOD_CONTROL | MOD_ALT for key in self._HOTKEYS}
        self._modifiers[5] = MOD_CONTROL

    def labels(self) -> list[str]:
        """Return the active shortcuts in action order."""
        return [entry[1] for entry in self._hotkeys.values()]

    def configure(self, labels: list[str]) -> None:
        """Validate and replace shortcuts, restoring registrations on failure."""
        if len(labels) == 3:
            labels = [*labels, "Ctrl+Alt+W"]
        if len(labels) == 4:
            labels = [*labels, "Ctrl+K"]
        if len(labels) != 5:
            raise HotkeyError("请设置五个快捷键。")
        definitions = {}
        modifiers = {}
        seen = set()
        for index, label in enumerate(labels, 1):
            sequence = QKeySequence(label, QKeySequence.SequenceFormat.PortableText)
            if sequence.count() != 1:
                raise HotkeyError("每项需要一个快捷键组合。")
            combination = sequence[0]
            key = int(combination.key())
            mods = combination.keyboardModifiers()
            mask = sum(value for flag, value in (
                (Qt.KeyboardModifier.ControlModifier, 2),
                (Qt.KeyboardModifier.AltModifier, 1),
                (Qt.KeyboardModifier.ShiftModifier, 4),
                (Qt.KeyboardModifier.MetaModifier, 8),
            ) if mods & flag)
            if ord('A') <= key <= ord('Z') or ord('0') <= key <= ord('9'):
                if not mask & (1 | 2 | 8):
                    raise HotkeyError("字母或数字须搭配 Ctrl、Alt 或 Win 键。")
                vk = key
            elif int(Qt.Key.Key_F1) <= key <= int(Qt.Key.Key_F11):
                vk = 0x70 + key - int(Qt.Key.Key_F1)
            else:
                raise HotkeyError("请选择字母、数字或 F1–F11，可搭配 Ctrl、Alt、Shift、Win。")
            if (mask, vk) in seen:
                raise HotkeyError("快捷键不能重复。")
            seen.add((mask, vk))
            definitions[index] = (vk, sequence.toString(QKeySequence.SequenceFormat.PortableText),
                                  self._HOTKEYS[index][2])
            modifiers[index] = mask
        previous = self._hotkeys, self._modifiers
        was_running = self._thread is not None and self._thread.isRunning()
        self.stop()
        self._hotkeys, self._modifiers = definitions, modifiers
        try:
            self.start()
        except HotkeyError as exc:
            self._hotkeys, self._modifiers = previous
            if was_running:
                try:
                    self.start()
                except HotkeyError as rollback_error:
                    raise HotkeyError(f"{exc}\n恢复原快捷键也失败：{rollback_error}") from exc
            raise

    def start(self) -> None:
        """Register configured shortcuts and fail visibly on conflicts."""
        if self._thread is not None and self._thread.isRunning():
            return
        self._thread = _HotkeyThread(self._hotkeys, self._modifiers)
        self._thread.hotkey_pressed.connect(self._dispatch)
        self._thread.start()
        if not self._thread.ready.wait(3):
            self.stop()
            raise HotkeyError("Timed out while registering global shortcuts")
        if self._thread.error:
            error = self._thread.error
            self._thread.wait()
            self._thread = None
            raise HotkeyError(error)

    def _dispatch(self, hotkey_id: int) -> None:
        """Emit the action associated with a global hotkey on the UI thread."""
        callback = self._callbacks.get(hotkey_id)
        if callback:
            callback()

    def stop(self) -> None:
        """Stop the message loop and release all registered shortcuts."""
        thread = self._thread
        if thread is None:
            return
        if thread.isRunning() and thread.thread_id:
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT,
                                                 wintypes.WPARAM, wintypes.LPARAM)
            user32.PostThreadMessageW.restype = wintypes.BOOL
            if not user32.PostThreadMessageW(thread.thread_id, WM_QUIT, 0, 0):
                logger.warning("Failed to stop hotkey message thread (Windows error %d)",
                               ctypes.get_last_error())
        thread.wait(3000)
        self._thread = None
