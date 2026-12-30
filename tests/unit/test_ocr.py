import sys
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QTextCursor
from PySide6.QtWidgets import QApplication

from snapfloat.services.ocr_service import OcrWorker, tile_regions
from snapfloat.storage.storage_service import StorageService
from snapfloat.ui.image_editor import ImageEditor
from snapfloat.ui.ocr_panel import OcrPanel


def test_long_image_tiles_cover_each_line_once():
    regions = tile_regions(2000, 6000)
    assert len(regions) == 4
    for rect, first, last in regions:
        assert rect.height() <= 2040
        assert rect.width() == 2000
        assert rect.top() <= first < last <= rect.bottom() + 1
    for line_center in range(6000):
        assert sum(first <= line_center < last for _, first, last in regions) == 1


def test_selected_text_copy_is_exact_and_all_copy_is_separate(qtbot):
    panel = OcrPanel()
    qtbot.addWidget(panel)
    panel.show_result("第一段文字\n第二段内容", "zh-Hans-CN")
    cursor = panel.text.textCursor()
    cursor.setPosition(6)
    cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
    panel.text.setTextCursor(cursor)
    assert panel.copy_selected.isEnabled()
    panel.copy_selected.click()
    assert QApplication.clipboard().text() == "第二段内容"
    qtbot.wait(200)
    panel.copy_all.click()
    assert QApplication.clipboard().text() == "第一段文字\n第二段内容"


def test_ocr_selection_maps_to_pixels_without_editing(qtbot, tmp_path, monkeypatch):
    storage = StorageService(tmp_path)
    record = storage.add_image(Image.new("RGB", (400, 300), "white"))
    editor = ImageEditor(record.file_path, storage)
    editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
    qtbot.addWidget(editor)
    editor.show()
    qtbot.wait(80)
    selected = []
    monkeypatch.setattr(editor, "start_ocr", lambda image: selected.append(image.size()))
    editor.canvas.resetTransform()
    editor.canvas.scale(0.5, 0.5)
    editor.canvas.set_tool("ocr")
    start = editor.canvas.mapFromScene(QPointF(40, 40))
    end = editor.canvas.mapFromScene(QPointF(240, 180))
    qtbot.mousePress(editor.canvas.viewport(), Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(editor.canvas.viewport(), end)
    qtbot.mouseRelease(editor.canvas.viewport(), Qt.MouseButton.LeftButton, pos=end)
    assert (selected[0].width(), selected[0].height()) == (200, 140)
    assert not editor.document.dirty and not editor.document.undo_images
    editor.close()
    storage.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows OCR")
def test_real_system_ocr_reads_text_and_long_image(qapp):
    image = QImage(1000, 4200, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    font = QFont("Microsoft YaHei")
    font.setPixelSize(42)
    painter.setFont(font)
    painter.setPen(QColor("black"))
    for y in (100, 1810, 3700):
        painter.drawText(40, y, "奶图文字测试 12345")
    painter.end()
    text, language = OcrWorker(image, mode="windows").recognize()
    assert language == "zh-Hans-CN"
    assert text.count("12345") == 3
    assert "奶图" in text


def test_missing_powershell_is_reported(qapp, monkeypatch):
    monkeypatch.setattr(Path, "is_file", lambda self: False)
    worker = OcrWorker(QImage(10, 10, QImage.Format.Format_RGB32))
    with pytest.raises(RuntimeError, match="PowerShell"):
        worker.recognize()


def test_cancel_before_start_does_not_publish(qtbot):
    worker = OcrWorker(QImage(10, 10, QImage.Format.Format_RGB32))
    # A live worker can be interrupted even while a bridge process is running.
    results = []
    worker.recognized.connect(lambda *args: results.append(args))
    worker.start()
    worker.requestInterruption()
    qtbot.waitUntil(lambda: worker.isFinished(), timeout=10000)
    assert results == []


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows OCR")
def test_real_small_chinese_radicals_are_recombined(qapp):
    image = QImage(900, 140, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    font = QFont("Microsoft YaHei")
    font.setPixelSize(24)
    painter.setFont(font)
    painter.setPen(QColor("black"))
    painter.drawText(15, 70, "你他他们什么你好 但住作做体件休位低")
    painter.end()
    worker = OcrWorker(image, mode="windows")
    text, language = worker.recognize()
    assert text == "你他他们什么你好但住作做体件休位低"
    assert worker.corrected_characters >= 1
