"""Auto-hiding screen-edge Dock for saved screenshots."""

from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QEvent, QRect, QSettings, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QIcon
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from snapfloat.config import (
    COLLAPSE_DELAY_MS, DOCK_EXPANDED_HEIGHT, DOCK_EXPANDED_WIDTH,
    DOCK_TRIGGER_DEPTH, DOCK_TRIGGER_LENGTH, EXPAND_DELAY_MS, THUMBNAIL_SPACING,
)
from snapfloat.domain.screenshot import Screenshot
from snapfloat.ui.dock.thumbnail_widget import ThumbnailWidget
from snapfloat.ui.dock.video_card import VideoCard
from snapfloat.ui.visuals import ASSETS, icon


class TopDock(QWidget):
    """Manage the Dock and its screenshot thumbnails."""

    dismiss_requested = Signal(UUID)
    home_requested = Signal()
    region_requested = Signal()
    edit_requested = Signal(Path)
    video_requested = Signal(Path)

    def __init__(self, screen: object | None = None, *, settings: QSettings | None = None) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.screen = screen or QGuiApplication.primaryScreen()
        self._settings = settings
        self._on_left = settings is not None and settings.value("dock/edge") == "left"
        self._items: dict[UUID, ThumbnailWidget] = {}
        self._suspend_hide = 0
        self._expanded = False
        self._capture_active = False
        self._expand_timer = QTimer(self, singleShot=True, timeout=self.expand)
        self._collapse_timer = QTimer(self, singleShot=True, timeout=self.collapse)
        self._pointer_timer = QTimer(self, timeout=self._check_pointer)
        self._pointer_timer.setInterval(50)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self._build_ui()
        self._update_layout()
        self._place_dock()
        self._pointer_timer.start()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 6)
        panel = QFrame()
        panel.setObjectName("shelf")
        panel.setStyleSheet(_STYLE)
        self.panel_layout = QHBoxLayout(panel)
        self.panel_layout.setContentsMargins(8, 8, 8, 8)
        self.panel_layout.setSpacing(8)
        outer.addWidget(panel)
        self.home_button = QPushButton(QIcon(str(ASSETS / "naitu.ico")), "首页", panel)
        self.home_button.setIconSize(QSize(39, 39))
        self.home_button.setToolTip("打开奶图首页")
        self.home_button.clicked.connect(self.home_requested.emit)
        self.region_button = QPushButton(icon("region"), "区域截图", panel)
        self.region_button.setObjectName("capture")
        self.region_button.setToolTip("框选截图区域")
        self.region_button.clicked.connect(self.region_requested.emit)
        self.edge_button = QPushButton(panel)
        self.edge_button.clicked.connect(self._toggle_edge)
        for button in (self.home_button, self.region_button, self.edge_button):
            if button is not self.home_button:
                button.setIconSize(QSize(21, 21))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.panel_layout.addWidget(button)
        self.divider = QFrame()
        self.divider.setObjectName("divider")
        self.panel_layout.addWidget(self.divider)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidgetResizable(True)
        self.row = QWidget()
        self.row.setObjectName("strip")
        self.row_layout = QHBoxLayout(self.row)
        self.row_layout.setContentsMargins(0, 0, 0, 0)
        self.row_layout.setSpacing(THUMBNAIL_SPACING)
        self.empty = QWidget()
        self.empty_layout = QHBoxLayout(self.empty)
        self.empty_layout.setContentsMargins(8, 8, 8, 8)
        self.empty_layout.setSpacing(12)
        portrait = QLabel()
        portrait.setPixmap(QIcon(str(ASSETS / "naiwa.png")).pixmap(QSize(66, 58), self.devicePixelRatioF()))
        self.empty_layout.addWidget(portrait, alignment=Qt.AlignmentFlag.AlignCenter)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        self.empty_layout.addWidget(self.hint)
        self.row_layout.addWidget(self.empty)
        self.scroll.setWidget(self.row)
        self.row.setAutoFillBackground(False)
        self.panel_layout.addWidget(self.scroll, 1)
        self.hide()

    def _toggle_edge(self) -> None:
        self._on_left = not self._on_left
        if self._settings is not None:
            self._settings.setValue("dock/edge", "left" if self._on_left else "top")
        self._expand_timer.stop()
        self._collapse_timer.stop()
        self._update_layout()
        self._place_dock()

    def _update_layout(self) -> None:
        direction = QBoxLayout.Direction.TopToBottom if self._on_left else QBoxLayout.Direction.LeftToRight
        self.panel_layout.setDirection(direction)
        self.row_layout.setDirection(direction)
        align = Qt.AlignmentFlag
        self.row_layout.setAlignment((align.AlignTop | align.AlignHCenter) if self._on_left else align.AlignLeft)
        self.divider.setFixedSize(QSize(110, 1) if self._on_left else QSize(1, 46))
        self.panel_layout.setAlignment(self.divider, align.AlignCenter)
        for button in (self.home_button, self.region_button, self.edge_button):
            button.setFixedSize(QSize(134, 48) if self._on_left else QSize(112, 64))
            self.panel_layout.setAlignment(button, align.AlignCenter)
        self.edge_button.setIcon(icon("top" if self._on_left else "left", "#e0e4dd"))
        self.empty_layout.setDirection(direction)
        self.hint.setAlignment(align.AlignCenter if self._on_left else align.AlignVCenter | align.AlignLeft)
        self.hint.setText(
            "截图和录屏<br>会出现在这里" if self._on_left else
            "<b>截图和录屏会出现在这里</b><br>单击编辑，拖到其他应用分享"
        )
        self.row_layout.setAlignment(self.empty, align.AlignHCenter if self._on_left else align.AlignVCenter)
        self.edge_button.setText("移到顶部" if self._on_left else "移到左侧")
        as_needed = Qt.ScrollBarPolicy.ScrollBarAsNeeded
        always_off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        self.scroll.setHorizontalScrollBarPolicy(always_off if self._on_left else as_needed)
        self.scroll.setVerticalScrollBarPolicy(as_needed if self._on_left else always_off)

    def _screen_geometry(self) -> QRect:
        return self.screen.geometry()

    def _check_pointer(self) -> None:
        """Poll cursor position so transparent-window hit testing cannot block hover."""
        if self._capture_active:
            return
        point = QCursor.pos()
        geometry = self._screen_geometry()
        trigger = QRect(geometry.left(), geometry.top(), DOCK_TRIGGER_LENGTH, DOCK_TRIGGER_DEPTH)
        if self._on_left:
            trigger.setSize(trigger.size().transposed())
        if trigger.contains(point):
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

    def _place_dock(self) -> None:
        geometry = self._screen_geometry()
        if self._on_left:
            self.setFixedSize(DOCK_EXPANDED_WIDTH, geometry.height())
        else:
            self.setFixedSize(geometry.width(), DOCK_EXPANDED_HEIGHT)
        self.move(geometry.topLeft())

    def expand(self) -> None:
        """Reveal the Dock at the selected screen edge."""
        if self._capture_active or self._expanded:
            return
        self._expanded = True
        self._place_dock()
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
        """Add a saved screenshot thumbnail to the Dock."""
        if screenshot.id in self._items:
            return
        item = ThumbnailWidget(screenshot)
        item.preview_requested.connect(self._preview)
        item.remove_requested.connect(self._dismiss_item)
        item.drag_started.connect(lambda: self.set_hide_suspended(True))
        item.drag_finished.connect(lambda: self.set_hide_suspended(False))
        item.installEventFilter(self)
        self._items[screenshot.id] = item
        self.empty.hide()
        self.row_layout.insertWidget(0, item, alignment=Qt.AlignmentFlag.AlignCenter)

    def add_video(self, path: Path) -> None:
        item = VideoCard(path)
        item.opened.connect(self.video_requested.emit)
        item.removed.connect(lambda: self._remove_card(item))
        item.drag_started.connect(lambda: self.set_hide_suspended(True))
        item.drag_finished.connect(lambda: self.set_hide_suspended(False))
        self.empty.hide()
        self.row_layout.insertWidget(0, item, alignment=Qt.AlignmentFlag.AlignCenter)

    def _remove_card(self, item: QWidget) -> None:
        self.row_layout.removeWidget(item)
        item.deleteLater()
        self.empty.setVisible(self.row_layout.count() == 1)

    def _preview(self, path: Path) -> None:
        self.edit_requested.emit(path)

    def _dismiss_item(self, image_id: UUID) -> None:
        """Remove a thumbnail from the current Dock session, keeping its file and record."""
        item = self._items.pop(image_id, None)
        if item:
            self._remove_card(item)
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


_STYLE = """
#shelf { background: rgba(34, 39, 37, 248); border: 1px solid #4b514c; border-radius: 16px; }
#shelf > QPushButton {
    font: bold 14px "Microsoft YaHei UI"; color: #f6f6ee;
    border: 2px solid transparent; background: #383f3b; border-radius: 11px;
}
#shelf > QPushButton:hover { background: #4c5650; }
#shelf > QPushButton:pressed { background: #242925; }
#shelf #capture { background: #ffda63; color: #302b1f; }
#shelf #capture:hover { background: #ffe58b; }
#shelf #capture:pressed { background: #f2c54a; }
#shelf > QPushButton:focus, #shelf #capture:focus { border-color: #70c9ae; }
#divider { background: #535c55; }
#shelf QScrollArea, #strip { background: transparent; border: none; }
#hint { color: #d1d7d2; font: 13px "Microsoft YaHei UI"; }
#shelf QScrollBar { background: transparent; }
#shelf QScrollBar:horizontal { height: 7px; }
#shelf QScrollBar:vertical { width: 7px; }
#shelf QScrollBar::handle { background: #78857e; border-radius: 3px; min-width: 24px; min-height: 24px; }
#shelf QScrollBar::handle:hover { background: #ffda63; }
#shelf QScrollBar::add-line, #shelf QScrollBar::sub-line { width: 0; height: 0; }
#shelf QScrollBar::add-page, #shelf QScrollBar::sub-page { background: transparent; }
"""
