from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QSpinBox, QToolButton

from snapfloat.storage.storage_service import StorageService
from snapfloat.ui.dock.preview_dialog import PreviewDialog
from snapfloat.ui.history_window import HistoryWindow
from snapfloat.ui.image_editor import ImageEditor
from snapfloat.ui.video_editor import VideoEditor, _timecode


def test_history_filter_preview_copy_and_confirm_delete(qtbot, tmp_path):
    storage = StorageService(tmp_path)
    history = HistoryWindow(storage)
    qtbot.addWidget(history)
    history.show()
    assert history.empty.isVisible()
    a, b = [storage.add_image(Image.new("RGB", (320, 160), color)) for color in ("blue", "green")]
    history.refresh()
    assert history.list_widget.count() == 2
    assert not history.empty.isVisible()
    history.search.setText("does-not-match")
    assert history.empty.isVisible() and not history.copy_button.isEnabled()
    history.search.setText(str(a.id)[:15])
    assert history.list_widget.count() == 1
    history.list_widget.setCurrentRow(0)
    assert history.copy_button.isEnabled()
    with patch.object(PreviewDialog, "exec", return_value=0) as preview:
        history.list_widget.itemDoubleClicked.emit(history.list_widget.currentItem())
        preview.assert_called_once()
    with patch("snapfloat.ui.history_window.ClipboardService.copy_image") as copy, \
            patch.object(QMessageBox, "information"):
        history.copy_button.click()
        copy.assert_called_once_with(a.file_path)
        history.check_button.click()
    history.list_widget.setCurrentRow(0)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        history.delete_button.click()
        assert a.file_path.exists()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        history.delete_button.click()
    assert not a.file_path.exists() and b.file_path.exists()
    history.search.clear()
    assert history.list_widget.count() == 1 and len(history._thumbnails) == 1
    storage.close()


def test_photo_tools_and_header_actions(qtbot, tmp_path):
    storage = StorageService(tmp_path)
    record = storage.add_image(Image.new("RGB", (320, 160), "blue"))
    editor = ImageEditor(record.file_path, storage)
    editor.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
    qtbot.addWidget(editor)
    editor.resize(760, 520)
    editor.show()
    qtbot.wait(50)
    assert not editor.header.mascot.isNull()
    assert editor.tools.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    weight = editor.findChild(QSpinBox, "weight")
    assert weight.isVisible()
    weight.setValue(15)
    assert editor.canvas.stroke_width == 15
    actions = {a.text(): a for a in editor.tools.actions()}
    for title, key in (("移动", "pan"), ("裁剪", "crop"), ("马赛克", "mosaic"), ("画笔", "pen")):
        actions[title].trigger()
        assert editor.canvas.tool == key and actions[title].isChecked()
    actions["旋转 90°"].trigger()
    assert editor.document.image.width() == 160
    buttons = {b.text(): b for b in editor.header.findChildren(QToolButton)}
    buttons["撤销"].click()
    assert editor.document.image.width() == 320
    buttons["重做"].click()
    assert editor.document.image.width() == 160
    with qtbot.waitSignal(editor.saved, timeout=5000) as saved:
        buttons["保存为新图片"].click()
    qtbot.waitUntil(lambda: editor.worker is None)
    assert saved.args[0].width == 160 and saved.args[0].height == 320
    with Image.open(record.file_path) as original:
        assert original.size == (320, 160)
    editor.close()
    storage.close()


def test_video_selection_display_and_undo(qtbot, tmp_path: Path):
    with patch("snapfloat.ui.video_editor.QMediaPlayer.setSource"):
        editor = VideoEditor(tmp_path / "example.mp4")
    qtbot.addWidget(editor)
    editor.show()
    editor.set_duration(8200)
    editor.start.setValue(1.25)
    editor.end.setValue(5.67)
    assert (editor.seek.start_ms, editor.seek.end_ms) == (1250, 5670)
    assert "4.420" in editor.length.text()
    assert _timecode(3661456) == "01:01:01.4"
    editor.add_edit("speed", 4)
    assert editor.undo_button.isEnabled() and "4倍速" in editor.summary.text()
    editor.undo_button.click()
    assert not editor.edits and editor.summary_area.isHidden()
    editor.end.setValue(.25)
    editor.add_edit("mute", 1)
    assert not editor.edits and "有效" in editor.status.text()
    editor.reject()
