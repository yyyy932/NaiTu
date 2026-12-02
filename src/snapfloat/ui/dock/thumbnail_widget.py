"""Individual screenshot thumbnail for the top Dock."""

import logging
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QPoint, Qt, Signal, QUrl
from PySide6.QtGui import QDrag, QPixmap, QImage
from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QVBoxLayout, QToolButton, QMenu

from snapfloat.config import THUMBNAIL_HEIGHT, THUMBNAIL_WIDTH
from snapfloat.domain.screenshot import Screenshot

logger = logging.getLogger(__name__)


class ThumbnailWidget(QFrame):
    """Display one screenshot thumbnail with preview and remove controls."""

    preview_requested = Signal(Path)
    remove_requested = Signal(UUID)
    drag_started = Signal()
    drag_finished = Signal()

    def __init__(self, screenshot: Screenshot) -> None:
        super().__init__()
        self.screenshot = screenshot
        self._drag_start: QPoint | None = None
        self.setObjectName("thumbnail")
        self.setFixedWidth(THUMBNAIL_WIDTH + 12)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)
        image = QLabel()
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setFixedSize(THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT)
        image.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        pixmap = QPixmap(str(screenshot.file_path))
        image.setPixmap(pixmap.scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
        image.setToolTip("单击编辑；按住左键拖到其他应用发送图片")
        layout.addWidget(image)
        close = QToolButton()
        close.setText("×")
        close.setToolTip("从 Dock 移除（保留历史图片）")
        close.clicked.connect(lambda: self.remove_requested.emit(screenshot.id))
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.setStyleSheet("QFrame#thumbnail { background: rgba(255,255,255,35); border-radius: 8px; }"
                           "QFrame#thumbnail:hover { background: rgba(255,255,255,70); }")
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def _show_context_menu(self, position: object) -> None:
        menu = QMenu(self)
        preview = menu.addAction("编辑图片")
        copy = menu.addAction("复制图片")
        remove = menu.addAction("从 Dock 收起")
        action = menu.exec(self.mapToGlobal(position))
        if action == preview:
            self.preview_requested.emit(self.screenshot.file_path)
        elif action == copy:
            from snapfloat.services.clipboard_service import ClipboardService
            ClipboardService.copy_image(self.screenshot.file_path)
        elif action == remove:
            self.remove_requested.emit(self.screenshot.id)

    def mousePressEvent(self, event: object) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: object) -> None:
        if self._drag_start is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.position().toPoint() - self._drag_start).manhattanLength() < QApplication.startDragDistance():
            return
        image = QImage(str(self.screenshot.file_path))
        if image.isNull():
            logger.error("Cannot load screenshot for drag: %s", self.screenshot.file_path)
            self._drag_start = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        try:
            mime = self.create_mime_data(self.screenshot.file_path)
        except OSError:
            logger.exception("Cannot create drag data for screenshot %s", self.screenshot.id)
            self._drag_start = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(QPixmap.fromImage(image).scaled(THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT,
                                                       Qt.AspectRatioMode.KeepAspectRatio))
        self._drag_start = None
        self.drag_started.emit()
        try:
            drag.exec(Qt.DropAction.CopyAction)
        finally:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.drag_finished.emit()

    def mouseReleaseEvent(self, event: object) -> None:
        clicked = self._drag_start is not None and event.button() == Qt.MouseButton.LeftButton
        self._drag_start = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if clicked:
            self.preview_requested.emit(self.screenshot.file_path)
        super().mouseReleaseEvent(event)

    @staticmethod
    def create_mime_data(path: Path) -> QMimeData:
        """Build interoperable PNG and local-file URL MIME data."""
        image = QImage(str(path))
        if image.isNull() or not path.is_file():
            raise OSError(f"Cannot drag missing or unreadable image: {path}")
        mime = QMimeData()
        mime.setImageData(image)
        mime.setData("image/png", path.read_bytes())
        mime.setUrls([QUrl.fromLocalFile(str(path.resolve()))])
        return mime
