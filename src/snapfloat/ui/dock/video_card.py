"""Video card with a file drag and asynchronous thumbnail loading."""

from pathlib import Path
import re

from PySide6.QtCore import QMimeData, QPoint, QProcess, Qt, QUrl, Signal
from PySide6.QtGui import QDrag, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from snapfloat.services.recording_service import ffmpeg_path


class VideoCard(QWidget):
    opened = Signal(Path)
    removed = Signal()
    drag_started = Signal()
    drag_finished = Signal()

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.press: QPoint | None = None
        self.setFixedWidth(104)
        self.setToolTip("单击剪辑，拖到支持文件拖放的窗口发送")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        self.cover = QLabel("▶ 视频")
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.setFixedHeight(55)
        layout.addWidget(self.cover)
        row = QPushButton("× 收起")
        row.clicked.connect(self.removed.emit)
        layout.addWidget(row)
        self.duration = QLabel("MP4", self.cover)
        self.duration.setStyleSheet("color: white; background: #222; padding: 2px;")
        self.duration.move(2, 32)
        for label in (self.cover, self.duration):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.probe = QProcess(self)
        self.probe.finished.connect(self.load_cover)
        try:
            self.probe.start(str(ffmpeg_path()), ["-nostdin", "-hide_banner", "-i", str(path),
                             "-frames:v", "1", "-vf", "scale=96:55:force_original_aspect_ratio=decrease",
                             "-c:v", "png", "-f", "image2pipe", "pipe:1"])
        except (RuntimeError, OSError):
            pass

    def load_cover(self):
        pixmap = QPixmap()
        if pixmap.loadFromData(bytes(self.probe.readAllStandardOutput()), "PNG"):
            self.cover.setPixmap(pixmap)
        details = bytes(self.probe.readAllStandardError()).decode(errors="replace")
        match = re.search(r"Duration: (\d+:\d+:\d+)", details)
        if match:
            self.duration.setText(match[1].removeprefix("00:"))
            self.duration.adjustSize()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.press is None or (event.position().toPoint() - self.press).manhattanLength() < QApplication.startDragDistance():
            return
        self.press = None
        if not self.path.is_file():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.path))])
        drag.setMimeData(mime)
        self.drag_started.emit()
        try:
            drag.exec(Qt.DropAction.CopyAction)
        finally:
            self.drag_finished.emit()

    def mouseReleaseEvent(self, event):
        if self.press is not None and event.button() == Qt.MouseButton.LeftButton:
            self.press = None
            self.opened.emit(self.path)
