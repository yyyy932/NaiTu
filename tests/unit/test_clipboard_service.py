from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtGui import QGuiApplication

from snapfloat.services.clipboard_service import ClipboardError, ClipboardService


def test_copy_image_places_pixels_on_clipboard(qtbot, tmp_path: Path) -> None:
    path = tmp_path / "clipboard.png"
    Image.new("RGB", (5, 4), (30, 80, 120)).save(path)
    ClipboardService.copy_image(path)
    copied = QGuiApplication.clipboard().image()
    assert copied.size().width() == 5
    assert copied.size().height() == 4
    assert copied.pixelColor(0, 0).red() == 30


def test_copy_image_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ClipboardError):
        ClipboardService.copy_image(tmp_path / "absent.png")
