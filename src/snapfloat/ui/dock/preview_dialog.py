"""Resizable, aspect-preserving screenshot preview."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QSizePolicy, QVBoxLayout

from snapfloat.ui.studio import STYLE, StudioHeader, button


class PreviewDialog(QDialog):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.setWindowTitle(path.name)
        self.setObjectName("previewPage")
        self.setStyleSheet(STYLE)
        self.resize(900, 650)
        self.setMinimumSize(395, 245)
        self.pixmap = QPixmap(str(path))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = StudioHeader("history", "截图预览", path.name)
        close = button("返回历史记录", "history")
        close.clicked.connect(self.accept)
        header.row.addWidget(close)
        layout.addWidget(header)
        self.image = QLabel("图片无法读取，请返回历史记录检查文件。")
        self.image.setStyleSheet("background: #29312e; color: white;")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        layout.addWidget(self.image, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.pixmap.isNull():
            ratio = self.devicePixelRatioF()
            scaled = self.pixmap.scaled(self.image.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            self.image.setPixmap(scaled)
