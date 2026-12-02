from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage

from snapfloat.storage.storage_service import StorageService
from snapfloat.ui.editor_document import EditorDocument
from snapfloat.ui.image_editor import ImageEditor
from snapfloat.ui.dock.top_dock import TopDock


def test_crop_rotate_undo_redo_preserve_pixels(qapp):
    image = QImage(120, 80, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    image.setPixelColor(30, 20, QColor("blue"))
    document = EditorDocument(image)
    document.crop(QRect(20, 10, 50, 40))
    assert document.image.size().width() == 50
    assert document.image.pixelColor(10, 10) == QColor("blue")
    cropped = document.image.copy()
    document.rotate()
    assert (document.image.width(), document.image.height()) == (40, 50)
    document.undo()
    assert document.image == cropped
    document.undo()
    assert document.image == image and not document.dirty
    document.redo()
    assert document.image == cropped
    document.commit(document.annotate("pen", [QPointF(1, 1), QPointF(20, 20)], QColor("red"), 3))
    assert not document.redo_images


def test_annotation_and_mosaic_are_local(qapp):
    image = QImage(120, 80, QImage.Format.Format_ARGB32)
    for x in range(120):
        for y in range(80):
            image.setPixelColor(x, y, QColor(x*2, y*3, (x+y) % 255))
    document = EditorDocument(image)
    document.mosaic(QRect(10, 10, 40, 40), 12)
    assert document.image.pixelColor(0, 0) == image.pixelColor(0, 0)
    assert document.image.copy(QRect(10, 10, 40, 40)) != image.copy(QRect(10, 10, 40, 40))
    for tool in ("pen", "arrow", "text"):
        result = document.annotate(tool, [QPointF(10, 10), QPointF(60, 50)], QColor("red"), 3, "测试")
        assert result != document.image


def test_scaled_canvas_crop_and_background_save_copy(qtbot, tmp_path: Path):
    storage = StorageService(tmp_path, max_items=2)
    source = storage.add_image(Image.new("RGB", (200, 160), "white"))
    storage.add_image(Image.new("RGB", (10, 10), "blue"))
    original_bytes = source.file_path.read_bytes()
    editor = ImageEditor(source.file_path, storage)
    qtbot.addWidget(editor)
    editor.show()
    qtbot.wait(80)
    editor.canvas.resetTransform()
    editor.canvas.scale(0.5, 0.5)
    editor.canvas.set_tool("crop")
    start = editor.canvas.mapFromScene(QPointF(20, 20))
    end = editor.canvas.mapFromScene(QPointF(140, 100))
    qtbot.mousePress(editor.canvas.viewport(), Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(editor.canvas.viewport(), end)
    qtbot.mouseRelease(editor.canvas.viewport(), Qt.MouseButton.LeftButton, pos=end)
    assert editor.document.image.width() == 120
    assert editor.document.image.height() == 80
    with qtbot.waitSignal(editor.saved, timeout=5000) as result:
        editor.save_copy()
    qtbot.waitUntil(lambda: editor.worker is None)
    edited = result.args[0]
    assert edited.id != source.id and edited.file_path != source.file_path
    assert source.file_path.read_bytes() == original_bytes
    assert storage.get(source.id) is not None
    assert storage.get(edited.id) is not None
    assert len(storage.list_images()) == 2
    assert storage.check_consistency() == []
    with Image.open(edited.file_path) as saved:
        assert saved.size == (120, 80)
    assert not editor.document.dirty
    editor.close()
    storage.close()


def test_discard_cancel_and_save_failure_keep_work(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from snapfloat.ui import image_editor
    storage = StorageService(tmp_path)
    source = storage.add_image(Image.new("RGB", (100, 80), "white"))
    editor = ImageEditor(source.file_path, storage)
    qtbot.addWidget(editor)
    editor.show()
    editor.document.crop(QRect(0, 0, 50, 50))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Cancel)
    editor.close()
    assert editor.isVisible() and editor.document.dirty
    error_messages = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: error_messages.append(args[-1]))
    # A regular file cannot be used as an image output directory.
    blocked = tmp_path / "not_a_directory"
    blocked.write_text("test", encoding="utf-8")
    storage.image_directory = blocked
    editor.save_copy()
    qtbot.waitUntil(lambda: editor.worker is None, timeout=5000)
    assert error_messages and editor.isEnabled() and editor.document.dirty
    assert source.file_path.exists()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Discard)
    editor.close()
    storage.close()


def test_dock_click_requests_editor(qtbot, tmp_path):
    storage = StorageService(tmp_path)
    source = storage.add_image(Image.new("RGB", (80, 60), "white"))
    dock = TopDock()
    qtbot.addWidget(dock)
    dock.add_screenshot(source)
    dock.expand()
    with qtbot.waitSignal(dock.edit_requested) as result:
        qtbot.mouseClick(dock._items[source.id], Qt.MouseButton.LeftButton)
    assert result.args == [source.file_path]
    dock.close()
    storage.close()
