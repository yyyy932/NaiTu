"""Qt recording lifecycle: selection, countdown, visible stop and background finalization."""

import math
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QApplication

from snapfloat.services.recording_service import RecordingWorker
from snapfloat.services.screenshot_service import ScreenshotService
from snapfloat.ui.capture.capture_overlay import CaptureOverlay
from snapfloat.ui.recording_controls import RecordingControls


def physical_bounds(rect, screen, monitor) -> dict[str, int]:
    geometry, ratio = screen.geometry(), screen.devicePixelRatio()
    if not geometry.contains(rect):
        raise ValueError("录制区域必须在一个显示器内。")
    left = math.floor((rect.left() - geometry.left()) * ratio)
    top = math.floor((rect.top() - geometry.top()) * ratio)
    right = min(monitor['width'], math.ceil((rect.right() + 1 - geometry.left()) * ratio))
    bottom = min(monitor['height'], math.ceil((rect.bottom() + 1 - geometry.top()) * ratio))
    if not (0 <= left < right <= monitor['width'] and 0 <= top < bottom <= monitor['height']):
        raise ValueError("录制区域必须在一个显示器内。")
    return dict(left=monitor['left'] + left, top=monitor['top'] + top,
                width=right-left, height=bottom-top)


class RecordingController(QObject):
    saved = Signal(str)
    failed = Signal(str)
    active_changed = Signal(bool)

    def __init__(self, dock, parent=None) -> None:
        super().__init__(parent)
        self.dock = dock
        self.active = False
        self.state = "idle"
        self.controls = None
        self.overlay = None
        self.worker = None
        self.result = None
        self.error = None
        self.restore_windows = []
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.tick)

    def toggle(self, mode: str, directory: Path) -> None:
        if self.active:
            self.stop()
            return
        self.active = True
        self.state = "selecting"
        self.result = None
        self.error = None
        self.directory = directory
        self.active_changed.emit(True)
        self.restore_windows = [widget for widget in QApplication.topLevelWidgets()
                                if widget.isVisible() and widget is not self.dock]
        for widget in self.restore_windows:
            widget.hide()
        self.dock.set_capture_active(True)
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.screen = screen
        self.index = QGuiApplication.screens().index(screen)
        if mode == "region":
            self.overlay = CaptureOverlay(self.index)
            self.overlay.selected.connect(self.selected)
            self.overlay.cancelled.connect(self.cleanup)
            self.overlay.show()
            self.overlay.activateWindow()
            self.overlay.setFocus()
        else:
            self.selected(screen.geometry(), self.index)

    def selected(self, rect, index) -> None:
        if self.overlay is not None:
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay = None
        try:
            self.bounds = physical_bounds(rect, self.screen, ScreenshotService.monitors()[index])
            self.controls = RecordingControls(self.screen.geometry())
            self.controls.stop_requested.connect(self.stop)
            self.controls.show_controls()
            self.state = "countdown"
            self.deadline = monotonic() + 3
            self.timer.start()
            self.tick()
        except Exception as exc:
            self.cleanup()
            self.failed.emit(str(exc))

    def tick(self) -> None:
        if self.state == "countdown":
            remaining = math.ceil(self.deadline - monotonic())
            if remaining > 0:
                self.controls.label.setText(f"{remaining} 秒后录制画面 + 电脑声音")
            else:
                self.state = "starting"
                self.controls.label.setText("正在启动录制与系统声音采集…")
                self.worker = RecordingWorker(self.bounds, self.directory)
                self.worker.started_recording.connect(self.started)
                self.worker.saved.connect(self.on_saved)
                self.worker.failed.connect(self.on_failed)
                self.worker.finished.connect(self.worker_finished)
                self.worker.start()
        elif self.state == "recording":
            elapsed = int(monotonic() - self.started_at)
            self.controls.label.setText(f"● 录制中 {elapsed//60:02}:{elapsed%60:02} · 电脑声音")

    def started(self, device: str) -> None:
        if self.state == "finishing":
            self.worker.request_stop()
            return
        self.state = "recording"
        self.started_at = monotonic()
        self.controls.label.setToolTip(f"声音来源：{device}；不采集麦克风")
        self.controls.stop_button.setText("结束录制")

    def stop(self) -> None:
        if not self.active:
            return
        if self.state == "finishing":
            return
        if self.worker is None:
            self.cleanup()
            return
        self.state = "finishing"
        self.controls.finishing()
        self.worker.request_stop()

    def on_saved(self, path: str) -> None:
        self.result = path

    def on_failed(self, message: str) -> None:
        self.error = message

    def worker_finished(self) -> None:
        worker = self.worker
        self.worker = None
        self.cleanup()
        if worker is not None:
            worker.deleteLater()
        if self.error:
            self.failed.emit(self.error)
        elif self.result:
            self.saved.emit(self.result)

    def cleanup(self) -> None:
        self.timer.stop()
        if self.overlay is not None:
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay = None
        if self.controls is not None:
            self.controls.dismiss()
            self.controls.deleteLater()
            self.controls = None
        self.dock.set_capture_active(False)
        for window in self.restore_windows:
            window.show()
        self.restore_windows.clear()
        self.active = False
        self.state = "idle"
        self.active_changed.emit(False)

    def close(self) -> None:
        self.timer.stop()
        if self.worker is not None:
            self.worker.request_stop()
            self.worker.wait()
