from datetime import datetime, timezone
from uuid import uuid4

from PIL import Image
from PySide6.QtCore import QRect, Qt

from snapfloat.services.hotkey_service import HotkeyService
from snapfloat.domain.screenshot import Screenshot
from snapfloat.ui.dock.top_dock import TopDock
from snapfloat.ui.home import HomePage


def test_home_shortcuts_paths_and_recording_state(qtbot, tmp_path):
    home = HomePage(tmp_path, tmp_path / "视频")
    qtbot.addWidget(home)
    home.resize(660, 524)
    home.show()
    home.set_shortcuts(HotkeyService().labels())
    assert not home.banner.mascot.isNull()
    assert home.region.key.text() == "Ctrl+Alt+X"
    assert home.full.key.text() == "Ctrl+Alt+F"
    assert home.long.key.text() == "Ctrl+Alt+W"
    assert home.history.key.text() == "Ctrl+Alt+H"
    assert "Ctrl+K" in home.record.text()
    assert home.mode.currentData() == "full"
    home.mode.setCurrentIndex(1)
    home.set_recording(True)
    assert "结束录制" in home.record.text()
    home.set_shortcuts(["Alt+X", "Alt+F", "Alt+H", "Alt+W", "Alt+K"])
    assert "结束录制" in home.record.text()
    home.set_recording(False)
    assert "Alt+K" in home.record.text()
    assert home.mode.currentData() == "region"
    assert home.history.key.text() == "Alt+H"
    assert home.long.key.text() == "Alt+W"
    for control in (home.region, home.full, home.long, home.history, home.record,
                    home.change_image, home.change_video, home.open_image,
                    home.open_video, home.hotkeys, home.quit):
        with qtbot.waitSignal(control.clicked):
            qtbot.mouseClick(control, Qt.MouseButton.LeftButton)
    old_size = home.minimumSizeHint()
    path = str(tmp_path / ("长文件夹" * 50) / "test.png")
    home.banner.set_message(path)
    assert home.banner.status.toolTip() == path
    assert home.banner.status.text().endswith("test.png")
    for field in (home.image_path, home.video_path):
        field.setText(path)
        assert field.isReadOnly() and field.toolTip() == path
    assert home.minimumSizeHint().width() <= old_size.width()


def test_dock_overflow_actions_and_empty_hint(qtbot, tmp_path):
    class Screen:
        def geometry(self):
            return QRect(0, 0, 900, 600)

    dock = TopDock(Screen())
    qtbot.addWidget(dock)
    dock._pointer_timer.stop()
    dock.expand()
    assert dock.empty.isVisible()
    assert not dock.home_button.icon().isNull()
    with qtbot.waitSignal(dock.home_requested):
        dock.home_button.click()
    with qtbot.waitSignal(dock.region_requested):
        dock.region_button.click()

    path = tmp_path / "sample.png"
    Image.new("RGB", (80, 60), "yellow").save(path)
    for _ in range(12):
        dock.add_screenshot(Screenshot(uuid4(), datetime.now(timezone.utc), 80, 60,
                                       path, path.stat().st_size))
    qtbot.waitUntil(lambda: dock.scroll.horizontalScrollBar().maximum() > 0)
    assert not dock.empty.isVisible()
    dock.edge_button.click()
    qtbot.waitUntil(lambda: dock.scroll.verticalScrollBar().maximum() > 0)
    assert dock.row.width() <= dock.scroll.viewport().width()
    item = dock.row_layout.itemAt(0).widget()
    assert item.rect().contains(item.dismiss.geometry())
    assert not item.cover.geometry().intersects(item.dismiss.geometry())
    with qtbot.waitSignal(dock.edit_requested) as request:
        qtbot.mouseClick(item, Qt.MouseButton.LeftButton)
    assert request.args == [path]
    for item in list(dock._items.values()):
        item.dismiss.click()
    assert dock.empty.isVisible()
    assert path.is_file()
    dock.set_capture_active(True)
    assert not dock.isVisible()



def test_last_video_dismissal_restores_hint_and_keeps_file(qtbot, tmp_path):
    dock = TopDock()
    qtbot.addWidget(dock)
    dock._pointer_timer.stop()
    dock.expand()
    path = tmp_path / "no-preview.mp4"
    path.write_bytes(b"no thumbnail")
    dock.add_video(path)
    assert not dock.empty.isVisible()
    video = dock.row_layout.itemAt(0).widget()
    video.probe.waitForFinished(5000)
    with qtbot.waitSignal(dock.video_requested) as request:
        qtbot.mouseClick(video, Qt.MouseButton.LeftButton)
    assert request.args == [path]
    video.dismiss.click()
    assert dock.empty.isVisible()
    assert path.read_bytes() == b"no thumbnail"
