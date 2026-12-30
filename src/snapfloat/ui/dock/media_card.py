"""Shared layout for draggable media. Reserve a separate target for dismissal."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton


class MediaCard(QFrame):
    def __init__(self, width: int, height: int, hint: str, remove_hint: str):
        super().__init__()
        self.setObjectName("media")
        self.setFixedSize(128, 68)
        self.setToolTip(hint)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 3, 3, 3)
        layout.setSpacing(2)
        self.cover = QLabel()
        self.cover.setFixedSize(width, height)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.cover, 1, Qt.AlignmentFlag.AlignCenter)
        self.dismiss = QToolButton()
        self.dismiss.setText("×")
        self.dismiss.setToolTip(remove_hint)
        self.dismiss.setAccessibleName(remove_hint)
        self.dismiss.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dismiss.setFixedSize(22, 26)
        layout.addWidget(self.dismiss, alignment=Qt.AlignmentFlag.AlignTop)
        self.setStyleSheet("""
            #media { background: #39403c; border-radius: 9px; }
            #media:hover { background: #4c5650; }
            #media QLabel { color: #fafaf4; background: transparent; }
            #media QToolButton { background: transparent; color: #e7ebe8;
                font: 18px "Segoe UI"; border: 1px solid transparent; border-radius: 6px; }
            #media QToolButton:hover { background: #6a4741; color: white; }
            #media QToolButton:focus { border-color: #ffda63; }
        """)
