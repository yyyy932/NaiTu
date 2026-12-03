from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from PIL import Image
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtWidgets import QApplication, QBoxLayout

from snapfloat.domain.screenshot import Screenshot
from snapfloat.ui.dock import top_dock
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


def test_switch_dock_edge_updates_layout_hover_and_saved_setting(qtbot, tmp_path, monkeypatch) -> None:
    settings = QSettings(str(tmp_path / "dock.ini"), QSettings.Format.IniFormat)
    screen = QApplication.primaryScreen()
    origin = screen.geometry().topLeft()
    cursor = Mock()
    cursor.pos.return_value = origin
    monkeypatch.setattr(top_dock, "QCursor", cursor)
    dock = TopDock(screen, settings=settings)
    qtbot.addWidget(dock)
    cursor.pos.return_value = QPoint(screen.geometry().center().x(), origin.y())
    dock._check_pointer()
    assert not dock._expand_timer.isActive()
    assert not dock.scroll.isVisible()
    cursor.pos.return_value = origin
    dock._check_pointer()
    qtbot.waitUntil(dock.isVisible)
    assert dock.scroll.isVisible()
    assert dock.edge_button.isVisible()
    qtbot.mouseClick(dock.edge_button, Qt.MouseButton.LeftButton)
    assert dock.isVisible()
    assert dock.height() == screen.geometry().height()
    assert dock.row_layout.direction() == QBoxLayout.Direction.TopToBottom
    assert dock.scroll.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded

    dock.set_capture_active(True)
    dock.set_capture_active(False)
    cursor.pos.return_value = QPoint(origin.x(), screen.geometry().center().y())
    dock._check_pointer()
    assert not dock._expand_timer.isActive()
    assert not dock.scroll.isVisible()
    cursor.pos.return_value = origin
    dock._check_pointer()
    qtbot.waitUntil(dock.isVisible)
    cursor.pos.return_value = dock.mapToGlobal(dock.scroll.geometry().center())
    dock._check_pointer()
    assert not dock._collapse_timer.isActive()
    assert dock.scroll.isVisible()
    assert dock.edge_button.isVisible()
    dock.close()

    restored = TopDock(screen, settings=settings)
    qtbot.addWidget(restored)
    restored.expand()
    assert restored.edge_button.text() == "移到顶部"
    qtbot.mouseClick(restored.edge_button, Qt.MouseButton.LeftButton)
    assert restored.width() == screen.geometry().width()
    assert restored.row_layout.direction() == QBoxLayout.Direction.LeftToRight
    assert settings.value("dock/edge") == "top"
    restored.close()


def test_suspend_hide_keeps_dock_expanded(qtbot) -> None:
    dock = TopDock(QApplication.primaryScreen())
    qtbot.addWidget(dock)
    dock.set_hide_suspended(True)
    dock.collapse()
    assert dock.isVisible()
    dock.set_hide_suspended(False)
    dock.close()
