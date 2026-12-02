from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QRect

from snapfloat.services.screenshot_service import ScreenshotService
from snapfloat.storage.storage_service import StorageService


def test_capture_rejects_region_outside_monitor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = ScreenshotService(StorageService(tmp_path))
    monkeypatch.setattr("snapfloat.services.screenshot_service.mss.MSS", lambda: FakeMSS())
    with pytest.raises(ValueError, match="one monitor"):
        service.capture_region(QRect(90, 90, 20, 20), 0)
    service._storage.close()


def test_capture_region_saves_selected_pixels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = ScreenshotService(StorageService(tmp_path))
    monkeypatch.setattr("snapfloat.services.screenshot_service.mss.MSS", lambda: FakeMSS())
    saved = service.capture_region(QRect(10, 15, 20, 25), 0)
    assert (saved.width, saved.height) == (20, 25)
    service._storage.close()


class FakeShot:
    size = (20, 25)
    rgb = bytes([10, 20, 30]) * (20 * 25)


class FakeMSS:
    monitors = [
        {"left": 0, "top": 0, "width": 100, "height": 100},
        {"left": 0, "top": 0, "width": 100, "height": 100},
    ]

    def __enter__(self) -> FakeMSS:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def grab(self, _rect: object) -> FakeShot:
        return FakeShot()
