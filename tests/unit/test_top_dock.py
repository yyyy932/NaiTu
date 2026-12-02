from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PIL import Image
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from snapfloat.domain.screenshot import Screenshot
from snapfloat.ui.dock.top_dock import TopDock


def test_dock_adds_and_removes_thumbnail_without_deleting_file(qtbot, tmp_path: Path) -> None:
    image_path = tmp_path / "sample.png"
    Image.new("RGB", (10, 10), "blue").save(image_path)
    record = Screenshot(uuid4(), datetime.now(timezone.utc), 10, 10, image_path, image_path.stat().st_size)
    dock = TopDock(QApplication.primaryScreen())
    qtbot.addWidget(dock)
    removed = []
    dock.dismiss_requested.connect(removed.append)
    dock.add_screenshot(record)
    assert record.id in dock._items
    dock._dismiss_item(record.id)
    assert removed == [record.id]
    assert image_path.exists()
    dock.close()


def test_suspend_hide_keeps_dock_expanded(qtbot) -> None:
    dock = TopDock(QApplication.primaryScreen())
    qtbot.addWidget(dock)
    dock.set_hide_suspended(True)
    dock.collapse()
    assert dock.isVisible()
    dock.set_hide_suspended(False)
    dock.close()
