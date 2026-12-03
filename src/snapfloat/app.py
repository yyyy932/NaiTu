"""Application entry point with initial screenshot controls."""

import sys
import logging
import ctypes
import math
from ctypes import wintypes

from pathlib import Path

from PySide6.QtCore import QRect, Qt, QTimer, QSettings, QUrl
from PySide6.QtGui import QGuiApplication, QIcon, QDesktopServices
from PySide6.QtWidgets import QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QVBoxLayout, QWidget

from snapfloat.services.hotkey_service import HotkeyError, HotkeyService
from snapfloat.config import CAPTURE_HIDE_DELAY_MS
from snapfloat.services.screenshot_service import ScreenshotService
from snapfloat.services.long_capture_service import LongCaptureWorker
from snapfloat.services.scroll_guard import ScrollGuard
from snapfloat.services.recording_controller import RecordingController
from snapfloat.storage.storage_service import StorageError, StorageService
from snapfloat.ui.capture.capture_overlay import CaptureOverlay
from snapfloat.ui.capture.long_capture_frame import LongCaptureFrame
from snapfloat.ui.dock.top_dock import TopDock
from snapfloat.ui.history_window import HistoryWindow
from snapfloat.ui.image_editor import ImageEditor
from snapfloat.ui.video_editor import VideoEditor
from snapfloat.ui.hotkey_dialog import HotkeyDialog
from snapfloat.services.tray_service import TrayService

logger = logging.getLogger(__name__)
_INSTANCE_MUTEX: int | None = None


def _acquire_single_instance() -> bool:
    """Prevent multiple Windows instances from competing for global hotkeys."""
    global _INSTANCE_MUTEX
    if sys.platform != "win32":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, True, "Local\\SnapFloat.SingleInstance")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    _INSTANCE_MUTEX = handle
    return True


def main() -> int:
    """Start the app with full-screen and region capture actions."""
    if not _acquire_single_instance():
        logger.info("SnapFloat is already running; ignoring duplicate launch")
        return 0
    app = QApplication(sys.argv)
    app.setApplicationName("奶图")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "naitu.ico")))
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Naitu.Desktop")
    settings = QSettings("SnapFloat", "SnapFloat")
    configured_directory = settings.value("image_directory", "", type=str)
    try:
        storage = StorageService(image_directory=Path(configured_directory) if configured_directory else None)
    except OSError as exc:
        logger.warning("Configured image directory unavailable: %s", exc)
        storage = StorageService()
    screenshots = ScreenshotService(storage)
    window = QMainWindow()
    window.setWindowTitle("奶图")
    window.setMinimumSize(360, 180)
    window.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
    status = QLabel("Choose a display area or capture the full desktop.")
    status.setWordWrap(True)
    path_label = QLabel(str(storage.image_directory))
    path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    path_label.setToolTip(str(storage.image_directory))
    path_button = QPushButton("更改保存位置…")
    region_button = QPushButton("区域截图")
    full_button = QPushButton("全屏截图")
    long_button = QPushButton("滚动长截图")
    quit_button = QPushButton("退出程序")
    hotkey_button = QPushButton("设置快捷键…")
    layout = QVBoxLayout()
    layout.addWidget(status)
    path_row = QHBoxLayout()
    path_row.addWidget(QLabel("图片保存位置"))
    path_row.addWidget(path_label, 1)
    path_row.addWidget(path_button)
    layout.addLayout(path_row)
    layout.addWidget(region_button)
    layout.addWidget(full_button)
    layout.addWidget(long_button)
    record_mode = QComboBox()
    record_mode.addItem("全屏录制（鼠标所在显示器）", "full")
    record_mode.addItem("框选区域录制", "region")
    record_button = QPushButton("开始录屏（电脑声音 + 画面）")
    record_row = QHBoxLayout()
    record_row.addWidget(record_mode)
    record_row.addWidget(record_button)
    layout.addLayout(record_row)
    default_videos = Path("D:/奶图/录屏") if Path("D:/奶图").is_dir() else Path.home() / "Videos" / "奶图"
    video_directory = Path(settings.value("video_directory", str(default_videos), type=str))
    video_label = QLabel(str(video_directory))
    video_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    video_change = QPushButton("更改视频保存位置…")
    video_open = QPushButton("打开视频文件夹")
    video_row = QHBoxLayout()
    video_row.addWidget(video_label, 1)
    video_row.addWidget(video_change)
    video_row.addWidget(video_open)
    layout.addLayout(video_row)
    layout.addWidget(quit_button)
    layout.addWidget(hotkey_button)
    central = QWidget()
    central.setLayout(layout)
    window.setCentralWidget(central)
    overlays: list[CaptureOverlay] = []
    hotkeys = HotkeyService()
    dock = TopDock(settings=settings)
    history = HistoryWindow(storage)
    history.deleted.connect(dock._dismiss_item)
    tray = TrayService(app, window, history)
    dock.home_requested.connect(tray.show_main)
    recorder = RecordingController(dock, app)

    def toggle_recording() -> None:
        if not recorder.active and capture_active:
            return
        recorder.toggle(record_mode.currentData(), video_directory)

    def change_video_directory() -> None:
        nonlocal video_directory
        selected = QFileDialog.getExistingDirectory(window, "选择视频保存文件夹", str(video_directory))
        if selected:
            video_directory = Path(selected)
            settings.setValue("video_directory", selected)
            video_label.setText(selected)

    def open_videos() -> None:
        try:
            video_directory.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(video_directory)))
        except OSError as exc:
            QMessageBox.warning(window, "无法打开文件夹", str(exc))

    record_button.clicked.connect(toggle_recording)
    video_change.clicked.connect(change_video_directory)
    video_open.clicked.connect(open_videos)
    recorder.active_changed.connect(lambda active: record_button.setText(
        "结束录制 / 取消倒计时" if active else "开始录屏（电脑声音 + 画面）"))
    recorder.saved.connect(lambda path: status.setText(f"录屏已保存：{path}"))
    recorder.saved.connect(lambda path: dock.add_video(Path(path)))

    def edit_video(path: Path) -> None:
        editor = VideoEditor(path, window)
        editor.exported.connect(dock.add_video)
        editor.exec()
        editor.deleteLater()

    dock.video_requested.connect(edit_video)
    recorder.failed.connect(lambda message: QMessageBox.warning(window, "录屏失败", message))
    hotkeys.recording_requested.connect(toggle_recording)
    tray.menu.addAction("结束录屏 / 取消", recorder.stop)
    app.aboutToQuit.connect(recorder.close)
    editors: list[ImageEditor] = []

    def open_editor(path: Path) -> None:
        try:
            editor = ImageEditor(path, storage)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(window, "无法编辑图片", str(exc))
            return
        editors.append(editor)
        editor.saved.connect(dock.add_screenshot)
        editor.saved.connect(lambda record: history.refresh())
        editor.destroyed.connect(lambda: editors.remove(editor) if editor in editors else None)
        editor.show()
        editor.raise_()
        editor.activateWindow()

    dock.edit_requested.connect(open_editor)

    def finish_editor_saves() -> None:
        for editor in editors:
            editor.stop_ocr()
            if editor.worker is not None:
                editor.worker.wait()

    app.aboutToQuit.connect(finish_editor_saves)
    capture_active = False
    restore_windows: list[QWidget] = []
    long_worker = None
    long_frame = None
    scroll_guard = None

    def prepare_capture() -> bool:
        nonlocal capture_active, restore_windows
        if capture_active or recorder.active:
            return False
        capture_active = True
        restore_windows = [widget for widget in app.topLevelWidgets()
                           if widget.isVisible() and widget is not dock]
        for widget in restore_windows:
            widget.hide()
        dock.set_capture_active(True)
        return True

    def restore_capture_ui() -> None:
        nonlocal capture_active, long_frame, scroll_guard
        if scroll_guard is not None:
            scroll_guard.stop()
            scroll_guard = None
        if long_frame is not None:
            long_frame.close()
            long_frame.deleteLater()
            long_frame = None
        dock.set_capture_active(False)
        for widget in restore_windows:
            widget.show()
        restore_windows.clear()
        capture_active = False

    def show_capture_error(exc: Exception) -> None:
        logger.exception("Screenshot capture failed", exc_info=exc)
        QMessageBox.critical(window, "截图失败", str(exc))

    def capture_full() -> None:
        if prepare_capture():
            QTimer.singleShot(CAPTURE_HIDE_DELAY_MS, finish_full_capture)

    def finish_full_capture() -> None:
        try:
            record = screenshots.capture_full_screen()
            status.setText(f"已保存 {record.width}×{record.height}：{record.file_path}")
            dock.add_screenshot(record)
        except (OSError, StorageError, RuntimeError) as exc:
            show_capture_error(exc)
        finally:
            restore_capture_ui()

    def choose_image_directory() -> None:
        """Choose and persist the directory for new screenshots."""
        selected = QFileDialog.getExistingDirectory(window, "选择图片保存文件夹", str(storage.image_directory))
        if not selected:
            return
        try:
            storage.set_image_directory(Path(selected))
            settings.setValue("image_directory", str(storage.image_directory))
            path_label.setText(str(storage.image_directory))
            status.setText("保存位置已更新；已有截图和历史记录保留原位。")
        except OSError as exc:
            QMessageBox.critical(window, "无法更改保存位置", str(exc))

    def begin_region() -> None:
        if not prepare_capture():
            return
        QTimer.singleShot(CAPTURE_HIDE_DELAY_MS, show_region_overlay)

    def show_region_overlay(long_mode: bool = False) -> None:
        screens = QGuiApplication.screens()
        screen = QGuiApplication.screenAt(QGuiApplication.primaryScreen().geometry().center())
        screen_index = screens.index(screen) if screen in screens else 0
        overlay = CaptureOverlay(screen_index)
        overlays.append(overlay)

        def selected(rect: QRect, index: int) -> None:
            # The overlay must be fully off screen before MSS captures pixels.
            # Delay one frame so Windows/Qt can repaint the desktop underneath it.
            overlay.hide()
            if long_mode:
                overlays.remove(overlay)
                overlay.deleteLater()
                QTimer.singleShot(CAPTURE_HIDE_DELAY_MS, lambda: start_long_worker(rect, index))
            else:
                QTimer.singleShot(CAPTURE_HIDE_DELAY_MS, lambda: finish_region_capture(rect, index, overlay))

        def finish_region_capture(rect: QRect, index: int, overlay: CaptureOverlay) -> None:
            try:
                record = screenshots.capture_region(rect, index, QGuiApplication.screens()[index])
                status.setText(f"已保存 {record.width}×{record.height}：{record.file_path}")
                dock.add_screenshot(record)
            except (OSError, StorageError, RuntimeError, ValueError) as exc:
                show_capture_error(exc)
            finally:
                restore_capture_ui()
                overlays.remove(overlay)
                overlay.deleteLater()

        overlay.selected.connect(selected)
        overlay.cancelled.connect(lambda: (restore_capture_ui(), overlays.remove(overlay), overlay.deleteLater())
                                  if overlay in overlays else None)
        window.hide()
        overlay.show()
        overlay.activateWindow()
        overlay.setFocus()

    def begin_long() -> None:
        if long_worker is not None and long_worker.isRunning():
            finish_long()
            return
        if capture_active or recorder.active:
            return
        shortcut = hotkeys.labels()[3]
        QMessageBox.information(window, "滚动长截图",
            f"框选页面中会滚动的内容，避开固定标题栏。\n"
            f"选好后等待一秒，再向下慢慢滚动；每次滚动不超过半屏，并停顿约一秒。\n"
            f"滚完后停顿一秒，点击框旁的“结束并保存”，或按 {shortcut} 保存。\n"
            "选区时按 Esc 取消。")
        if prepare_capture():
            QTimer.singleShot(CAPTURE_HIDE_DELAY_MS, lambda: show_region_overlay(True))

    def start_long_worker(rect: QRect, index: int) -> None:
        nonlocal long_worker, long_frame, scroll_guard
        try:
            screen = QGuiApplication.screens()[index]
            monitor = screenshots.monitors()[index]
            geometry, ratio = screen.geometry(), screen.devicePixelRatio()
            left = math.floor((rect.left() - geometry.left()) * ratio)
            top = math.floor((rect.top() - geometry.top()) * ratio)
            right = math.ceil((rect.right() + 1 - geometry.left()) * ratio)
            bottom = math.ceil((rect.bottom() + 1 - geometry.top()) * ratio)
            if right - left < 64 or bottom - top < 64:
                raise ValueError("长截图区域至少需要 64×64 像素。")
            bounds = dict(left=monitor['left'] + left, top=monitor['top'] + top,
                          width=right-left, height=bottom-top)
            long_worker = LongCaptureWorker(bounds, storage.data_directory,
                                            storage.image_directory, storage.max_items)
            long_worker.completed.connect(long_completed)
            long_worker.failed.connect(long_failed)
            long_frame = LongCaptureFrame(rect, geometry)
            long_worker.progress.connect(long_frame.update_progress)
            long_frame.finish_requested.connect(finish_long)
            scroll_guard = ScrollGuard(bounds)
            scroll_guard.start()
            long_frame.show_capture_frame()
            long_worker.scroll_guard = scroll_guard
            guard_status_timer = QTimer(long_frame)
            guard_status_timer.setInterval(100)
            guard = scroll_guard
            label = long_frame.scroll_label
            guard_status_timer.timeout.connect(lambda: label.setText(guard.status))
            guard_status_timer.start()
            long_worker.start()
        except Exception as exc:
            restore_capture_ui()
            show_capture_error(exc)

    def long_completed(record, warning: str) -> None:
        dock.add_screenshot(record)
        status.setText(f"长截图已保存 {record.width}×{record.height}：{record.file_path}")
        restore_capture_ui()
        if warning:
            QMessageBox.warning(window, "长截图已保存部分内容", warning)

    def long_failed(message: str) -> None:
        restore_capture_ui()
        QMessageBox.critical(window, "长截图失败", message)

    def finish_long() -> None:
        if long_worker is not None and long_worker.isRunning():
            if long_frame is not None:
                long_frame.mark_finishing()
            long_worker.finish_requested.set()

    def stop_long_worker() -> None:
        if scroll_guard is not None:
            scroll_guard.stop()
        if long_worker is not None and long_worker.isRunning():
            long_worker.requestInterruption()
            long_worker.finish_requested.set()
            long_worker.wait()

    tray.menu.addAction("完成长截图并保存", finish_long)
    app.aboutToQuit.connect(stop_long_worker)

    region_button.clicked.connect(begin_region)
    dock.region_requested.connect(begin_region)
    full_button.clicked.connect(capture_full)
    long_button.clicked.connect(begin_long)
    quit_button.clicked.connect(app.quit)
    path_button.clicked.connect(choose_image_directory)
    def shortcut_status() -> str:
        labels = hotkeys.labels()
        return f"快捷键：{labels[0]} 区域 · {labels[1]} 全屏 · {labels[2]} 历史 · {labels[3]} 长截图 · {labels[4]} 录屏/结束"

    def edit_hotkeys() -> None:
        if HotkeyDialog(hotkeys, settings, window).exec():
            status.setText(shortcut_status())

    hotkey_button.clicked.connect(edit_hotkeys)
    hotkeys.region_requested.connect(begin_region)
    hotkeys.fullscreen_requested.connect(capture_full)
    hotkeys.history_requested.connect(tray.show_history)
    hotkeys.long_requested.connect(begin_long)
    try:
        saved_hotkeys = settings.value("hotkeys")
        if isinstance(saved_hotkeys, list):
            hotkeys.configure(saved_hotkeys)
        else:
            hotkeys.start()
        status.setText(shortcut_status())
    except HotkeyError as exc:
        logger.warning("Global shortcuts unavailable: %s", exc)
        status.setText(f"全局快捷键不可用：{exc}")
    app.aboutToQuit.connect(hotkeys.stop)
    app.aboutToQuit.connect(storage.close)
    app.aboutToQuit.connect(dock.close)
    app.aboutToQuit.connect(tray.close)
    app.setQuitOnLastWindowClosed(False)
    window.show()
    return app.exec()
