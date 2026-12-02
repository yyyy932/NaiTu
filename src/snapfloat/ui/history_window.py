"""Searchable screenshot history window."""

from uuid import UUID

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QVBoxLayout, QWidget,
)

from snapfloat.domain.screenshot import Screenshot
from snapfloat.services.clipboard_service import ClipboardError, ClipboardService
from snapfloat.storage.storage_service import StorageError, StorageService
from snapfloat.ui.dock.preview_dialog import PreviewDialog


class HistoryWindow(QWidget):
    """Browse, search, preview, and delete persisted screenshots."""

    deleted = Signal(UUID)

    def __init__(self, storage: StorageService) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.storage = storage
        self._records: dict[str, Screenshot] = {}
        self.setWindowTitle("奶图 — 历史记录")
        self.resize(700, 520)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索截图 UUID 或文件名…")
        self.list_widget = QListWidget()
        self.list_widget.setIconSize(QSize(96, 72))
        self.list_widget.itemDoubleClicked.connect(self._preview_selected)
        self.search.textChanged.connect(self.refresh)
        self.delete_button = QPushButton("删除选中项")
        self.copy_button = QPushButton("复制图片")
        self.check_button = QPushButton("检查文件一致性")
        self.delete_button.clicked.connect(self._delete_selected)
        self.copy_button.clicked.connect(self._copy_selected)
        self.check_button.clicked.connect(self._check_consistency)
        controls = QHBoxLayout()
        controls.addWidget(self.copy_button)
        controls.addWidget(self.delete_button)
        controls.addWidget(self.check_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.list_widget)
        layout.addLayout(controls)
        self.refresh()

    def refresh(self, _text: str = "") -> None:
        """Reload the list from storage using the current search query."""
        self.list_widget.clear()
        self._records.clear()
        for record in self.storage.list_images(self.search.text().strip()):
            if not record.file_path.is_file():
                continue
            item = QListWidgetItem(
                f"{record.created_at.astimezone():%Y-%m-%d %H:%M:%S}  ·  "
                f"{record.width}×{record.height}  ·  {record.file_size:,} bytes  ·  {record.id}"
            )
            pixmap = QPixmap(str(record.file_path))
            item.setIcon(pixmap.scaled(96, 72, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
            item.setData(Qt.ItemDataRole.UserRole, str(record.id))
            self._records[str(record.id)] = record
            self.list_widget.addItem(item)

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
