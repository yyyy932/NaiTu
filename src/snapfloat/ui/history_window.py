"""Searchable screenshot history window."""

from uuid import UUID

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QAbstractItemView, QSizePolicy, QVBoxLayout, QWidget,
)

from snapfloat.domain.screenshot import Screenshot
from snapfloat.services.clipboard_service import ClipboardError, ClipboardService
from snapfloat.storage.storage_service import StorageError, StorageService
from snapfloat.ui.dock.preview_dialog import PreviewDialog
from snapfloat.ui.studio import STYLE, StudioHeader, button, label, portrait
from snapfloat.ui.visuals import icon


class HistoryRow(QWidget):
    """Let the list handle selection, keyboard navigation and double clicks."""

    def __init__(self, record: Screenshot, preview: QIcon):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 16, 8)
        row.setSpacing(16)
        thumb = QLabel()
        thumb.setFixedSize(102, 62)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setObjectName("thumbnail")
        thumb.setPixmap(preview.pixmap(thumb.size(), self.devicePixelRatioF()))
        row.addWidget(thumb)
        details = QVBoxLayout()
        details.setSpacing(3)
        details.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        when = record.created_at.astimezone().strftime("%Y-%m-%d   %H:%M:%S")
        details.addWidget(label(when, "detail"))
        self.filename = label(record.file_path.name)
        self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.filename.setToolTip(record.file_path.name)
        details.addWidget(self.filename)
        row.addLayout(details, 1)
        size = (f"{record.file_size / 1048576:.2f} MB" if record.file_size >= 1048576
                else f"{record.file_size / 1024:.1f} KB")
        self.dimensions = label(f"{record.width} × {record.height}    ·    {size}")
        row.addWidget(self.dimensions)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < 545
        self.dimensions.setVisible(not narrow)
        name = self.filename.toolTip()
        self.filename.setText(self.dimensions.text() if narrow else self.filename.fontMetrics().elidedText(
            name, Qt.TextElideMode.ElideMiddle, self.width() - 160 - self.dimensions.sizeHint().width()))


class HistoryWindow(QWidget):
    """Browse, search, preview, and delete persisted screenshots."""

    deleted = Signal(UUID)

    def __init__(self, storage: StorageService) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.storage = storage
        self._records: dict[str, Screenshot] = {}
        self._thumbnails: dict[UUID, tuple[int, QIcon]] = {}
        self.setWindowTitle("奶图 — 历史记录")
        self.setObjectName("historyPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(STYLE + """
            QListWidget#records { background: transparent; border: none; outline: none; }
            #records::item { background: white; border: 1px solid #e9e9e3; border-radius: 10px; }
            #records::item:hover { background: #f3f7f3; }
            #records::item:selected { background: #fff4ce; border-color: #edc64e; }
            #records::item:focus { border-color: #167762; }
            #records #thumbnail { background: #eeefe9; border-radius: 6px; }
            #records QScrollBar:vertical { width: 10px; background: transparent; }
            #records QScrollBar::handle:vertical { background: #bec6bd; min-height: 28px; border-radius: 5px; }
            #records QScrollBar::add-line, #records QScrollBar::sub-line { height: 0; }
        """)
        self.resize(780, 566)
        self.header = StudioHeader("history", "历史记录")
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setFixedHeight(38)
        self.search.setMinimumWidth(185)
        self.search.setMaximumWidth(310)
        self.search.setAccessibleName("搜索历史截图")
        self.search.setPlaceholderText("搜索截图 UUID 或文件名")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", "#68746b"), QLineEdit.ActionPosition.LeadingPosition)
        self.header.row.addWidget(self.search, 1)
        self.list_widget = QListWidget()
        self.list_widget.setObjectName("records")
        self.list_widget.setMouseTracking(True)
        self.list_widget.setUniformItemSizes(True)
        self.list_widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list_widget.setSpacing(2)
        self.list_widget.itemDoubleClicked.connect(self._preview_selected)
        self.list_widget.itemSelectionChanged.connect(self._update_buttons)
        self.search.textChanged.connect(self.refresh)
        self.delete_button = button("删除选中项", "trash", "danger")
        self.copy_button = button("复制图片", "copy", "primary")
        self.check_button = button("检查文件一致性", "check", "flat")
        self.delete_button.clicked.connect(self._delete_selected)
        self.copy_button.clicked.connect(self._copy_selected)
        self.check_button.clicked.connect(self._check_consistency)
        controls = QHBoxLayout()
        controls.setContentsMargins(16, 0, 20, 16)
        controls.setSpacing(10)
        controls.addWidget(self.check_button)
        controls.addStretch()
        controls.addWidget(self.delete_button)
        controls.addWidget(self.copy_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.header)
        body = QVBoxLayout()
        body.setContentsMargins(18, 0, 18, 0)
        body.addWidget(self.list_widget)
        self.empty = QWidget()
        message = QVBoxLayout(self.empty)
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mascot = QLabel()
        mascot.setPixmap(portrait("history", 134, self.devicePixelRatioF()))
        self.empty_title = label("", "detail")
        self.empty_hint = label("")
        for widget in (mascot, self.empty_title, self.empty_hint):
            message.addWidget(widget, alignment=Qt.AlignmentFlag.AlignHCenter)
        body.addWidget(self.empty)
        layout.addLayout(body, 1)
        layout.addLayout(controls)
        self.refresh()

    def _update_buttons(self):
        selected = bool(self.list_widget.selectedItems())
        self.copy_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def refresh(self, _text: str = "") -> None:
        """Reload the list from storage using the current search query."""
        self.list_widget.clear()
        self._records.clear()
        for record in self.storage.list_images(self.search.text().strip()):
            try:
                modified = record.file_path.stat().st_mtime_ns
            except OSError:
                continue
            if not record.file_path.is_file():
                continue
            metadata = (
                f"{record.created_at.astimezone():%Y-%m-%d %H:%M:%S}  ·  "
                f"{record.width}×{record.height}  ·  {record.file_size:,} bytes  ·  {record.id}"
            )
            cached = self._thumbnails.get(record.id)
            if cached is None or cached[0] != modified:
                reader = QImageReader(str(record.file_path))
                if reader.size().isValid():
                    reader.setScaledSize(reader.size().scaled(204, 124, Qt.AspectRatioMode.KeepAspectRatio))
                pixmap = QPixmap.fromImage(reader.read())
                preview = QIcon(pixmap) if not pixmap.isNull() else icon("image")
                self._thumbnails[record.id] = (modified, preview)
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 80))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, metadata)
            item.setToolTip(f"{record.file_path}\n{metadata}")
            item.setData(Qt.ItemDataRole.UserRole, str(record.id))
            self._records[str(record.id)] = record
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, HistoryRow(record, self._thumbnails[record.id][1]))
        count = len(self._records)
        filtering = bool(self.search.text().strip())
        if not filtering:
            for key in list(self._thumbnails):
                if str(key) not in self._records:
                    del self._thumbnails[key]
        self.header.set_context(f"{'匹配' if filtering else '共'} {count} 张截图" +
                                ("    ·    双击预览" if count else ""))
        self.empty_title.setText("没有匹配的截图" if filtering else "还没有截图")
        self.empty_hint.setText("换个关键词，或清空搜索框查看全部。" if filtering else
                                "在首页截一张图，奶娃会把它收在这里。")
        self.empty.setVisible(not count)
        self.list_widget.setVisible(bool(count))
        self._update_buttons()

    def _selected_record(self) -> Screenshot | None:
        item = self.list_widget.currentItem()
        return self._records.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _preview_selected(self, _item: QListWidgetItem) -> None:
        record = self._selected_record()
        if record:
            PreviewDialog(record.file_path).exec()

    def _delete_selected(self) -> None:
        record = self._selected_record()
        if not record:
            return
        answer = QMessageBox.question(
            self, "删除截图", "将从历史记录和磁盘永久删除这张图片。继续吗？"
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.storage.delete(record.id)
        except StorageError as exc:
            QMessageBox.critical(self, "删除失败", str(exc))
            return
        self._thumbnails.pop(record.id, None)
        self.deleted.emit(record.id)
        self.refresh()

    def _copy_selected(self) -> None:
        record = self._selected_record()
        if not record:
            return
        try:
            ClipboardService.copy_image(record.file_path)
        except ClipboardError as exc:
            QMessageBox.critical(self, "复制失败", str(exc))
        else:
            QMessageBox.information(self, "复制图片", "图片已复制到系统剪贴板。")

    def _check_consistency(self) -> None:
        invalid = self.storage.check_consistency()
        if invalid:
            QMessageBox.warning(self, "文件检查", f"发现 {len(invalid)} 条记录的图片缺失或大小不匹配。")
        else:
            QMessageBox.information(self, "文件检查", "所有历史记录文件均一致。")
        self.refresh()
