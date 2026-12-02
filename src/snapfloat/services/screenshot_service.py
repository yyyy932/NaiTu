"""Screen capture operations backed by MSS and persistent storage."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import mss
from PIL import Image
from PySide6.QtCore import QRect
from PySide6.QtGui import QScreen

from snapfloat.domain.screenshot import Screenshot
from snapfloat.storage.storage_service import StorageService

logger = logging.getLogger(__name__)


class ScreenshotService:
    """Capture the full screen or an area on one display and persist it."""

    def __init__(self, storage: StorageService) -> None:
        self._storage = storage

    @staticmethod
    def monitors() -> list[dict[str, int]]:
        """Return physical pixel bounds for individual monitors."""
        with mss.MSS() as capture:
            return [dict(monitor) for monitor in capture.monitors[1:]]

    def capture_full_screen(self) -> Screenshot:
        """Capture the virtual desktop across all monitors."""
        with mss.MSS() as capture:
            shot = capture.grab(capture.monitors[0])
            image = Image.frombytes("RGB", shot.size, shot.rgb)
        return self._storage.add_image(image)

    def capture_region(
        self, rect: QRect, monitor_index: int, screen: QScreen | None = None
    ) -> Screenshot:
        """Capture a Qt logical rectangle, converting it to monitor pixels when given a screen."""
        with mss.MSS() as capture:
            monitors = capture.monitors[1:]
            if monitor_index < 0 or monitor_index >= len(monitors):
                raise ValueError("Selected monitor no longer exists")
            monitor = monitors[monitor_index]
            if screen is None:
                left, top = rect.left(), rect.top()
                right, bottom = rect.right() + 1, rect.bottom() + 1
            else:
                logical_bounds = screen.geometry()
                ratio = screen.devicePixelRatio()
                left = monitor["left"] + math.floor((rect.left() - logical_bounds.left()) * ratio)
                top = monitor["top"] + math.floor((rect.top() - logical_bounds.top()) * ratio)
                right = monitor["left"] + math.ceil((rect.right() + 1 - logical_bounds.left()) * ratio)
                bottom = monitor["top"] + math.ceil((rect.bottom() + 1 - logical_bounds.top()) * ratio)
            bounds = (monitor["left"], monitor["top"],
                      monitor["left"] + monitor["width"], monitor["top"] + monitor["height"])
            if rect.isEmpty() or left < bounds[0] or top < bounds[1] or right > bounds[2] or bottom > bounds[3]:
                raise ValueError("Selection must be a non-empty area on one monitor")
            shot = capture.grab({"left": left, "top": top, "width": right-left, "height": bottom-top})
            image = Image.frombytes("RGB", shot.size, shot.rgb)
        logger.info("Captured region %s on monitor %d", rect, monitor_index)
        return self._storage.add_image(image)
