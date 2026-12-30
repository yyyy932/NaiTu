"""Local engine behavior independent of the optional 64-bit model bundle."""

from unittest.mock import Mock, patch

import pytest
from PySide6.QtGui import QImage

from snapfloat.services.local_ocr import LocalOcrError, arrange_lines
from snapfloat.services.ocr_service import OcrError, OcrWorker
from snapfloat.ui.ocr_panel import OcrPanel


def test_layout_preserves_code_rows_and_repeated_columns():
    lines = [(8, 150, 16, "305", .98), (10, 20, 16, "Room", .96),
             (9, 220, 16, "305", .93), (32, 20, 16, "return 5;", .99)]
    assert arrange_lines(lines) == "Room 305 305\nreturn 5;"


def test_auto_owns_each_overlap_once_and_reports_low_confidence(qapp):
    reader = Mock()
    reader.read.side_effect = [
        dict(lines=[[38, 10, 18, "top", .93], [1798, 32, 20, "middle", .82]], enhanced=True),
        dict(lines=[[122, 32, 20, "middle", .97], [144, 32, 20, "middle", .97]], enhanced=False),
    ]
    worker = OcrWorker(QImage(100, 2100, QImage.Format.Format_RGB32), reader=reader)
    assert worker.recognize() == ("top\nmiddle\nmiddle", "PP-OCRv6")
    assert worker.enhanced and worker.uncertain
    assert reader.read.call_count == 2
    reader.start.assert_called_once()


@pytest.mark.parametrize("unavailable", [True, False])
def test_fallback_and_explicit_enhancement(qapp, unavailable):
    reader = Mock()
    if unavailable:
        reader.start.side_effect = LocalOcrError("unavailable")
    else:
        reader.read.return_value = dict(lines=[], enhanced=False)
    image = QImage(100, 100, QImage.Format.Format_RGB32)
    with patch.object(OcrWorker, "_windows", return_value=("original", "zh-Hans-CN")) as windows:
        assert OcrWorker(image, reader=reader).recognize()[0] == "original"
        with pytest.raises(OcrError):
            OcrWorker(image, reader=reader, mode="enhance").recognize()
        windows.assert_called_once()


def test_retries_are_explicit_and_disabled_while_running(qtbot):
    panel = OcrPanel()
    qtbot.addWidget(panel)
    retries = []
    panel.retry_requested.connect(retries.append)
    panel.enhance_button.click()
    assert not retries
    panel.set_retry_available(True)
    panel.enhance_button.click()
    panel.system_button.click()
    assert retries == ["enhance", "windows"]
    panel.set_busy(True)
    panel.enhance_button.click()
    assert panel.text.isReadOnly() and panel.cancel_button.isEnabled()
    assert len(retries) == 2
    panel.set_busy(False)
    assert not panel.text.isReadOnly()
