"""Limit wheel bursts inside an active scrolling capture rectangle."""

import ctypes
from ctypes import wintypes
from threading import Event, Lock, Thread
from time import monotonic

from snapfloat.config import LONG_CAPTURE_SCROLL_INTERVAL_SECONDS


class ScrollGuard:
    """Own a lightweight Windows mouse hook on the Qt message thread."""

    def __init__(self, bounds: dict[str, int]) -> None:
        self.bounds = bounds
        self.ready = Event()
        self.paused = Event()
        self.next_scroll = 0.0
        self.handle = None
        self.callback = None
        self.lock = Lock()
        self.generation = 0
        self.status = "等待初始画面稳定，滚动已锁定"
        self.target_window = None
        self.last_scroll_time = 0.0

    def allow(self, delta: int, now: float) -> bool:
        """Allow one wheel notch only after matching and the cooldown complete."""
        with self.lock:
            if abs(delta) > 120 or now < self.next_scroll:
                return False
            if not self.ready.is_set() and not self.paused.is_set():
                return False
            self.next_scroll = now + LONG_CAPTURE_SCROLL_INTERVAL_SECONDS
            self.last_scroll_time = now
            self.generation += 1
            self.ready.clear()
            self.paused.clear()
            self.status = "画面加载 / 拼接中，滚动已锁定"
            return True

    def sample_generation(self) -> int:
        with self.lock:
            return self.generation

    def complete_sample(self, generation: int, matched: bool, now: float) -> None:
        """Never unlock using a frame sampled before the most recent wheel event."""
        with self.lock:
            if generation != self.generation or now < self.next_scroll:
                return
            if matched:
                self.paused.clear()
                self.ready.set()
                self.status = "画面已稳定，可以继续滚动"
            else:
                self.paused.set()
                self.ready.clear()
                self.status = "衔接暂停：可上下微调回已截位置，匹配后自动继续"

    def loading(self) -> None:
        with self.lock:
            self.ready.clear()
            self.status = "画面加载 / 拼接中，滚动已锁定"

    def start(self) -> None:
        """Keep the hook message pump independent of GUI work and modal dialogs."""
        self.started = Event()
        self.error = None
        self.thread_id = 0
        self.thread = Thread(target=self._run, daemon=True)
        self.thread.start()
        self.started.wait()
        if self.error:
            raise self.error

    def _run(self) -> None:
        try:
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentThreadId.restype = wintypes.DWORD
            self.thread_id = kernel.GetCurrentThreadId()
            self._install()
            self.user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                                wintypes.UINT, wintypes.UINT)
            self.user32.GetMessageW.restype = ctypes.c_int
            self.started.set()
            message = wintypes.MSG()
            while self.user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                pass
        except Exception as exc:
            self.error = exc
        finally:
            self._unhook()
            self.started.set()

    def _install(self) -> None:
        class MouseData(ctypes.Structure):
            _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("extra", ctypes.c_size_t)]

        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.SetThreadDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
        self.user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        self.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        result_type = ctypes.c_ssize_t
        callback_type = ctypes.WINFUNCTYPE(result_type, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        self.user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        self.user32.CallNextHookEx.restype = result_type
        self.user32.SetWindowsHookExW.argtypes = (ctypes.c_int, callback_type, wintypes.HINSTANCE, wintypes.DWORD)
        self.user32.SetWindowsHookExW.restype = wintypes.HHOOK
        self.user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
        self.user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        self.user32.WindowFromPoint.argtypes = (wintypes.POINT,)
        self.user32.WindowFromPoint.restype = wintypes.HWND
        self.user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
        self.user32.GetAncestor.restype = wintypes.HWND
        center = wintypes.POINT(self.bounds['left'] + self.bounds['width'] // 2,
                               self.bounds['top'] + self.bounds['height'] // 2)
        self.target_window = self.user32.GetAncestor(self.user32.WindowFromPoint(center), 2)

        def on_mouse(code, message, data):
            if code >= 0 and message == 0x020A:  # WM_MOUSEWHEEL
                event = ctypes.cast(data, ctypes.POINTER(MouseData)).contents
                bounds = self.bounds
                pointer_window = self.user32.GetAncestor(self.user32.WindowFromPoint(event.pt), 2)
                in_region = (bounds['left'] <= event.pt.x < bounds['left'] + bounds['width'] and
                             bounds['top'] <= event.pt.y < bounds['top'] + bounds['height'])
                if in_region or (self.target_window and pointer_window == self.target_window):
                    delta = ctypes.c_short(event.mouseData >> 16).value
                    if not self.allow(delta, monotonic()):
                        return 1
            return self.user32.CallNextHookEx(self.handle, code, message, data)

        self.callback = callback_type(on_mouse)
        self.handle = self.user32.SetWindowsHookExW(14, self.callback, None, 0)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())

    def stop(self) -> None:
        if getattr(self, "thread", None) and self.thread.is_alive():
            self.user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT,
                                                       wintypes.WPARAM, wintypes.LPARAM)
            self.user32.PostThreadMessageW.restype = wintypes.BOOL
            if not self.user32.PostThreadMessageW(self.thread_id, 0x12, 0, 0):
                raise ctypes.WinError(ctypes.get_last_error())
            self.thread.join()

    def _unhook(self) -> None:
        """Release the hook before allowing another capture session."""
        if self.handle:
            if not self.user32.UnhookWindowsHookEx(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = None
            self.callback = None
