"""Regressions for the branded selection and control surfaces."""

from unittest.mock import patch

import pytest
from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QDialog, QMessageBox

from snapfloat.services.hotkey_service import HotkeyService
from snapfloat.ui.capture.capture_overlay import CaptureOverlay, _size_hint_rect
from snapfloat.ui.capture.long_capture_frame import LongCaptureFrame
from snapfloat.ui.capture.long_capture_guide import LongCaptureGuide
from snapfloat.ui.hotkey_dialog import HotkeyDialog
from snapfloat.ui.recording_controls import RecordingControls


@pytest.mark.parametrize("mode", ["region", "long", "record"])
def test_reverse_selection_preserves_native_coordinates(qtbot, mode):
    overlay = CaptureOverlay(0, mode=mode)
    qtbot.addWidget(overlay)
    overlay.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    overlay.setGeometry(100, 50, 800, 500)
    overlay.show()
    assert overlay.windowTitle() == "奶图截图选区"
    assert not overlay.mascot.isNull()
    start = QPoint(340, 200)
    end = QPoint(13, 11)
    qtbot.mousePress(overlay, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(overlay, end)
    rect = QRect(start, end).normalized()
    overlay.ratio = 1.25
    assert overlay._dimensions(QRect(13, 11, 328, 190)) == "411 × 239 px"
    assert not overlay.grab().isNull()
    with qtbot.waitSignal(overlay.selected) as result:
        qtbot.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=end)
    assert result.args == [rect.translated(100, 50), 0]
    assert not overlay.isVisible()


def test_selection_cancels_and_keeps_hint_outside(qtbot):
    overlay = CaptureOverlay(0)
    qtbot.addWidget(overlay)
    overlay.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    overlay.show()
    with qtbot.waitSignal(overlay.cancelled):
        qtbot.keyClick(overlay, Qt.Key.Key_Escape)
    bounds = QRect(0, 0, 800, 600)
    for box in (QRect(0, 0, 200, 200), QRect(610, 480, 190, 120), QRect(0, 0, 200, 600)):
        hint = _size_hint_rect(bounds, box, 160)
        assert bounds.contains(hint) and not box.intersects(hint)
    assert _size_hint_rect(bounds, bounds, 160).isEmpty()


def test_guide_and_long_capture_warnings(qtbot):
    guide = LongCaptureGuide("Ctrl+Shift+W")
    qtbot.addWidget(guide)
    guide.show()
    qtbot.keyClick(guide, Qt.Key.Key_Escape)
    assert guide.result() == QDialog.DialogCode.Rejected
    area = QRect(-1280, 0, 1280, 720)
    rect = QRect(-1270, 0, 460, 720)
    frame = LongCaptureFrame(rect, area)
    qtbot.addWidget(frame)
    assert area.contains(frame.controls.geometry())
    assert not rect.intersects(frame.controls.geometry())
    frame.update_progress(50_000, 60_000)
    assert frame.meter.value() == 833
    assert "快到上限" in frame.progress_label.text()
    frame.update_progress(60_000, 60_000)
    frame.set_scroll_status("可以继续滚动")
    assert "保存" in frame.scroll_label.text()
    assert not frame.finish_button.isEnabled()
    frame.close()


def test_recording_labels_and_stop(qtbot):
    controls = RecordingControls(QRect(0, 0, 1024, 768))
    qtbot.addWidget(controls)
    controls.countdown(3)
    assert "3 秒" in controls.label.text()
    controls.starting()
    controls.started("test output")
    controls.recording(125)
    assert "02:05" in controls.label.text()
    assert "test output" in controls.label.toolTip()
    with qtbot.waitSignal(controls.stop_requested):
        controls.stop_button.click()
    controls.finishing()
    assert not controls.stop_button.isEnabled()
    controls.dismiss()


def test_shortcut_conflict_cancel_and_save(qtbot, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "hotkeys.ini"), QSettings.Format.IniFormat)
    service = HotkeyService()
    monkeypatch.setattr(service, "start", lambda: None)
    original = service.labels()
    dialog = HotkeyDialog(service, settings, None)
    qtbot.addWidget(dialog)
    dialog.show()
    assert len(dialog.editors) == 5
    dialog.editors[0].setKeySequence(QKeySequence(original[2]))
    with patch.object(QMessageBox, "warning") as warning:
        dialog.save_button.click()
        warning.assert_called_once()
    assert dialog.isVisible() and service.labels() == original
    dialog.cancel_button.click()
    assert not settings.contains("hotkeys")
    dialog = HotkeyDialog(service, settings, None)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.keyClick(dialog.editors[0], Qt.Key.Key_F8)
    dialog.save_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert settings.value("hotkeys") == ["F8", *original[1:]]
