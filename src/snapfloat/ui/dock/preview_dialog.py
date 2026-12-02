"""Simple full-size screenshot preview."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout


class PreviewDialog(QDialog):
    """Show a screenshot scaled to fit the available dialog area."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.setWindowTitle(path.name)
        self.resize(900, 650)
        layout = QVBoxLayout(self)
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(str(path))
        label.setPixmap(pixmap.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(label)
