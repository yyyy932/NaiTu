"""Auto-hiding top Dock for saved screenshots."""

from pathlib import Path
from snapfloat.ui.dock.video_card import VideoCard
from uuid import UUID

from PySide6.QtCore import QEvent, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from snapfloat.config import (
    COLLAPSE_DELAY_MS, DOCK_EXPANDED_HEIGHT, EXPAND_ANIMATION_MS,
    EXPAND_DELAY_MS, THUMBNAIL_SPACING, TOP_TRIGGER_HEIGHT,
)
from snapfloat.domain.screenshot import Screenshot
from snapfloat.ui.dock.thumbnail_widget import ThumbnailWidget


class TopDock(QWidget):
    """Manage one top-edge Dock and its screenshot thumbnails."""

    dismiss_requested = Signal(UUID)
    home_requested = Signal()
    region_requested = Signal()
    edit_requested = Signal(Path)
    video_requested = Signal(Path)

    def __init__(self, screen: object | None = None) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.screen = screen or QGuiApplication.primaryScreen()
        self._items: dict[UUID, ThumbnailWidget] = {}
        self._suspend_hide = 0
        self._expanded = False
        self._capture_active = False
        self._expand_timer = QTimer(self, singleShot=True, timeout=self.expand)
        self._collapse_timer = QTimer(self, singleShot=True, timeout=self.collapse)
        self._pointer_timer = QTimer(self, timeout=self._check_pointer)
        self._pointer_timer.setInterval(50)
        self._animation_timer = QTimer(self, singleShot=True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self._build_ui()
        self._place_collapsed()
        self._pointer_timer.start()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 4, 8, 8)
        panel = QFrame()
        panel.setStyleSheet("QFrame { background: rgba(35, 38, 44, 225); border-radius: 12px; }")
        panel_layout = QHBoxLayout(panel)
        panel_layout.setContentsMargins(8, 8, 8, 8)
        self.home_button = QPushButton("首页", panel)
        self.home_button.setFixedWidth(64)
        self.home_button.setMinimumHeight(60)
        self.home_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_button.setToolTip("打开奶图首页")
        self.home_button.setStyleSheet(
            "QPushButton { color: white; background: #353b46; border: none; "
            "border-radius: 8px; } QPushButton:hover { background: #4b5565; }"
        )
        self.home_button.clicked.connect(self.home_requested.emit)
        panel_layout.addWidget(self.home_button)
        self.region_button = QPushButton("区域截图", panel)
        self.region_button.setFixedWidth(80)
        self.region_button.setMinimumHeight(60)
        self.region_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.region_button.setToolTip("框选截图区域")
        self.region_button.setStyleSheet(self.home_button.styleSheet())
        self.region_button.clicked.connect(self.region_requested.emit)
        panel_layout.addWidget(self.region_button)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.row = QWidget()
        self.row_layout = QHBoxLayout(self.row)
        self.row_layout.setContentsMargins(0, 0, 0, 0)
        self.row_layout.setSpacing(THUMBNAIL_SPACING)
        self.scroll.setWidget(self.row)
        panel_layout.addWidget(self.scroll, 1)
        outer.addWidget(panel)
        self.setFixedHeight(DOCK_EXPANDED_HEIGHT)
        self.hide()

    def _screen_geometry(self) -> QRect:
        return self.screen.geometry()

    def _check_pointer(self) -> None:
        """Poll cursor position so transparent-window hit testing cannot block hover."""
        if self._capture_active:
            return
        point = QCursor.pos()
        geometry = self._screen_geometry()
        in_trigger = (geometry.left() <= point.x() < geometry.right()
                      and geometry.top() <= point.y() < geometry.top() + TOP_TRIGGER_HEIGHT)
        if in_trigger:
            self._collapse_timer.stop()
            if not self._expanded and not self._expand_timer.isActive():
                self._expand_timer.start(EXPAND_DELAY_MS)
            return
        self._expand_timer.stop()
        if self._expanded and self._suspend_hide == 0 and not self.geometry().contains(point):
            if not self._collapse_timer.isActive():
                self._collapse_timer.start(COLLAPSE_DELAY_MS)
        elif self.geometry().contains(point):
            self._collapse_timer.stop()

    def _place_collapsed(self) -> None:
        geometry = self._screen_geometry()
        self.setGeometry(geometry.left(), geometry.top(), geometry.width(), 1)

    def expand(self) -> None:
        """Reveal the Dock with a short height animation."""
        if self._capture_active or self._expanded:
            return
        self._expanded = True
        geometry = self._screen_geometry()
        self.setGeometry(geometry.left(), geometry.top(), geometry.width(), DOCK_EXPANDED_HEIGHT)
        self.show()
        self.raise_()

    def collapse(self) -> None:
        """Hide the Dock unless a capture or drag operation holds it open."""
        if self._suspend_hide:
            return
        if self.underMouse() or self.geometry().contains(QCursor.pos()):
            self._collapse_timer.start(COLLAPSE_DELAY_MS)
            return
        self._expanded = False
        self.hide()

    def add_screenshot(self, screenshot: Screenshot) -> None:
        """Add a saved screenshot thumbnail to the horizontal list."""
        if screenshot.id in self._items:
            return
        item = ThumbnailWidget(screenshot)
        item.preview_requested.connect(self._preview)
        item.remove_requested.connect(self._dismiss_item)
        item.drag_started.connect(lambda: self.set_hide_suspended(True))
        item.drag_finished.connect(lambda: self.set_hide_suspended(False))
        item.installEventFilter(self)
        self._items[screenshot.id] = item
        self.row_layout.insertWidget(0, item)
        self.row.adjustSize()

    def add_video(self, path: Path) -> None:
        item = VideoCard(path)
        item.opened.connect(self.video_requested.emit)
        item.removed.connect(item.deleteLater)
        item.drag_started.connect(lambda: self.set_hide_suspended(True))
        item.drag_finished.connect(lambda: self.set_hide_suspended(False))
        self.row_layout.insertWidget(0, item)

    def _preview(self, path: Path) -> None:
        self.edit_requested.emit(path)

    def _dismiss_item(self, image_id: UUID) -> None:
        """Remove a thumbnail from the current Dock session, keeping its file and record."""
        item = self._items.pop(image_id, None)
        if item:
            self.row_layout.removeWidget(item)
            item.deleteLater()
            self.dismiss_requested.emit(image_id)

    def set_hide_suspended(self, suspended: bool) -> None:
        """Pause or resume auto-hide around screenshot selection and drag."""
        self._suspend_hide = max(0, self._suspend_hide + (1 if suspended else -1))
        if suspended:
            self._collapse_timer.stop()
            self.expand()
        elif not self._screen_geometry().contains(QCursor.pos()):
            self._collapse_timer.start(COLLAPSE_DELAY_MS)

    def set_capture_active(self, active: bool) -> None:
        """Keep the Dock hidden throughout selection and screen capture."""
        self._capture_active = active
        self._expand_timer.stop()
        self._collapse_timer.stop()
        if active:
            self._expanded = False
            self.hide()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.DragEnter:
            self.set_hide_suspended(True)
        elif event.type() == QEvent.Type.DragLeave or event.type() == QEvent.Type.Drop:
            if self._suspend_hide:
                self.set_hide_suspended(False)
        return super().event(event)

    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched in self._items.values():
            if event.type() == QEvent.Type.DragEnter:
                self._collapse_timer.stop()
                self._suspend_hide += 1
            elif event.type() in (QEvent.Type.DragLeave, QEvent.Type.Drop):
                self._suspend_hide = max(0, self._suspend_hide - 1)
                if self._suspend_hide == 0 and not self._screen_geometry().contains(QCursor.pos()):
                    self._collapse_timer.start(COLLAPSE_DELAY_MS)
        return super().eventFilter(watched, event)

    def closeEvent(self, event: object) -> None:
        self._pointer_timer.stop()
        super().closeEvent(event)
