"""Background persistence for edited screenshots using a private DB connection."""

from pathlib import Path
from uuid import UUID

from PIL import Image
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from snapfloat.storage.storage_service import StorageService


class EditorSaveWorker(QThread):
    saved = Signal(object)
    failed = Signal(str)

    def __init__(self, image: QImage, directory: Path, images: Path,
                 max_items: int, source_id: UUID | None) -> None:
        super().__init__()
        self.image = image
        self.options = directory, max_items, images
        self.source_id = source_id

    def run(self) -> None:
        try:
            rgba = self.image.convertToFormat(QImage.Format.Format_RGBA8888)
            image = Image.frombytes("RGBA", (rgba.width(), rgba.height()), bytes(rgba.constBits()))
            with StorageService(*self.options) as storage:
                record = storage.add_image(image, preserve_id=self.source_id)
            self.saved.emit(record)
        except Exception as exc:
            self.failed.emit(str(exc))
