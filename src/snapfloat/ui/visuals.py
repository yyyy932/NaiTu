"""Shared native Qt artwork for the main window, editors and docks."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parents[1] / "assets"

# Round caps and a common 24-unit grid keep the glyphs legible at toolbar sizes.
_PATHS = {
    "region": "M3 8V5Q3 3 5 3H8 M16 3H19Q21 3 21 5V8 M3 16V19Q3 21 5 21H8 "
              "M11 11L21 15L17 17L15 21Z",
    "full": "M5 4H19Q22 4 22 7V14Q22 17 19 17H5Q2 17 2 14V7Q2 4 5 4Z M12 17V21 M8 21H16",
    "long": "M9 21H6Q4 21 4 19V5Q4 3 6 3H18Q20 3 20 5V9 M8 8H15 M8 12H11 "
            "M17 13V21 M13 17L17 21L21 17",
    "history": "M3 4V9H8 M3 9A9 9 0 1 1 3.4 16 M12 7V12L15 14",
    "image": "M6 3H18Q21 3 21 6V18Q21 21 18 21H6Q3 21 3 18V6Q3 3 6 3Z "
             "M3 17L9 11L15 17 M13 15L17 11L21 15 M15 7.5A.9 .9 0 1 0 15 7.6",
    "video": "M5 5H13Q16 5 16 8V16Q16 19 13 19H5Q2 19 2 16V8Q2 5 5 5Z M16 10L22 6V18L16 14",
    "folder": "M3 17V6Q3 4 5 4H10L13 7H18Q20 7 20 9 M3 18L6 11H22L19 19Q18.6 20 17 20H5Q3 20 3 18Z",
    "keys": "M4 5H20Q22 5 22 7V17Q22 19 20 19H4Q2 19 2 17V7Q2 5 4 5Z "
            "M6 9h.1 M10 9h.1 M14 9h.1 M18 9h.1 M6 12h.1 M10 12h.1 M14 12h.1 M18 12h.1 M8 15H16",
    "quit": "M12 2V11 M6 5A9 9 0 1 0 18 5",
    "left": "M6 4H18Q21 4 21 7V17Q21 20 18 20H6Q3 20 3 17V7Q3 4 6 4Z M9 4V20",
    "top": "M6 4H18Q21 4 21 7V17Q21 20 18 20H6Q3 20 3 17V7Q3 4 6 4Z M3 10H21",
    "search": "M17 17L22 22 M19 11A8 8 0 1 1 3 11A8 8 0 1 1 19 11",
    "copy": "M9 9H21V21H9Z M5 15H3V3H15V5",
    "trash": "M3 6H21 M9 6V3H15V6 M5 6L6 21H18L19 6 M10 10V17 M14 10V17",
    "check": "M12 2L21 6V11Q21 18 12 22Q3 18 3 11V6Z M8 12L11 15L16 9",
    "save": "M12 3V15 M7 10L12 15L17 10 M3 15V19Q3 21 5 21H19Q21 21 21 19V15",
    "pan": "M12 2V22 M2 12H22 M9 5L12 2L15 5 M9 19L12 22L15 19 M5 9L2 12L5 15 M19 9L22 12L19 15",
    "crop": "M2 6H18V22 M6 2V18H22",
    "pen": "M4 15L16 3Q17 2 18 3L21 6Q22 7 21 8L9 20L3 21Z M13 6L18 11",
    "arrow": "M4 20L20 4 M8 4H20V16",
    "text": "M4 7V4H20V7 M12 4V20 M8 20H16",
    "mosaic": "M3 3H9V9H3Z M9 9H15V15H9Z M15 3H21V9H15Z M3 15H9V21H3Z M15 15H21V21H15Z",
    "ocr": "M3 8V3H8 M16 3H21V8 M3 16V21H8 M16 21H21V16 M8 9H16 M12 9V16",
    "rotate": "M4 3V9H10 M4 9A9 9 0 1 1 4 17",
    "undo": "M4 10H14Q21 10 21 19 M10 4L4 10L10 16",
    "redo": "M20 10H10Q3 10 3 19 M14 4L20 10L14 16",
    "plus": "M5 12H19 M12 5V19",
    "minus": "M5 12H19",
    "fit": "M3 4V20 M21 4V20 M6 12H18 M9 9L6 12L9 15 M15 9L18 12L15 15",
    "play": "M6 3L21 12L6 21Z",
    "pause": "M6 4H9V20H6Z M15 4H18V20H15Z",
    "mute": "M3 9H7L12 5V19L7 15H3Z M16 9L22 15 M16 15L22 9",
    "cut": "M9 8L21 19 M9 16L21 5 M9 6A3 3 0 1 1 3 6A3 3 0 1 1 9 6 M9 18A3 3 0 1 1 3 18A3 3 0 1 1 9 18",
    "speed": "M3 6L11 12L3 18Z M13 6L21 12L13 18Z",
    "down": "M6 9L12 15L18 9",
    "record": "M12 5A7 7 0 1 0 12.01 5Z",
    "stop": "M6 6H18V18H6Z",
}


def icon(name: str, color: str = "#343832") -> QIcon:
    fill = color if name in ("record", "stop", "play", "pause", "mosaic") else "none"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{_PATHS[name]}" stroke="{color}" fill="{fill}" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return QIcon(pixmap)
