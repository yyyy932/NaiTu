"""System clipboard operations for screenshot images."""

from pathlib import Path

from PySide6.QtGui import QGuiApplication, QImage


class ClipboardError(RuntimeError):
    """Raised when an image cannot be copied to the system clipboard."""


class ClipboardService:
    """Copy PNG images to the active Qt system clipboard."""

    @staticmethod
    def copy_image(path: Path) -> None:
        """Load an image from disk and place it on the system clipboard."""
        image = QImage(str(path))
        if image.isNull():
            raise ClipboardError(f"无法读取图片：{path}")
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            raise ClipboardError("系统剪贴板当前不可用")
        clipboard.setImage(image)
