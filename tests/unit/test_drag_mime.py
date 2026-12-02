from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PIL import Image
from PySide6.QtCore import QUrl

from snapfloat.domain.screenshot import Screenshot
from snapfloat.ui.dock.thumbnail_widget import ThumbnailWidget


def test_drag_mime_contains_png_and_local_file_url(qtbot, tmp_path: Path) -> None:
    path = tmp_path / "drag.png"
    Image.new("RGBA", (4, 3), "green").save(path)
    record = Screenshot(uuid4(), datetime.now(timezone.utc), 4, 3, path, path.stat().st_size)
    widget = ThumbnailWidget(record)
    qtbot.addWidget(widget)
    mime = widget.create_mime_data(path)
    assert mime.hasFormat("image/png")
    assert bytes(mime.data("image/png")) == path.read_bytes()
    assert mime.hasUrls()
    assert mime.urls() == [QUrl.fromLocalFile(str(path.resolve()))]
