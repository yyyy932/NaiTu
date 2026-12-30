"""Instructions shown before a scrolling capture starts."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from snapfloat.ui.studio import STYLE, StudioHeader, button, label


class LongCaptureGuide(QDialog):
    def __init__(self, shortcut: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("滚动长截图")
        self.setObjectName("guide")
        self.setStyleSheet(STYLE + """
            #guide { background: #fffefa; }
            #step { color: #654812; font: bold 14px "Segoe UI";
                    background: #ffecad; border-radius: 14px; }
        """)
        self.resize(476, 365)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(StudioHeader("long", "滚动长截图", "框选时按 Esc 可取消"))
        steps = QVBoxLayout()
        steps.setContentsMargins(24, 18, 24, 20)
        steps.setSpacing(15)
        for number, (title, detail) in enumerate((
            ("框选滚动区域", "避开固定标题栏和侧边栏，框选后等待一秒。"),
            ("向下慢慢滚动", "每次不超过半屏，停顿约一秒，等提示可以继续。"),
            ("结束并保存", f"滚完停顿一秒，点击「结束并保存」或按 {shortcut}。"),
        ), 1):
            row = QHBoxLayout()
            row.setSpacing(12)
            badge = QLabel(str(number))
            badge.setObjectName("step")
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row.addWidget(badge, alignment=Qt.AlignmentFlag.AlignTop)
            text = QVBoxLayout()
            text.setSpacing(3)
            text.addWidget(label(title, "detail"))
            note = label(detail)
            note.setWordWrap(True)
            text.addWidget(note)
            row.addLayout(text, 1)
            steps.addLayout(row)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("取消")
        cancel.clicked.connect(self.reject)
        start = button("开始框选", "region", "primary")
        start.setDefault(True)
        start.setFocus()
        start.clicked.connect(self.accept)
        actions.addWidget(cancel)
        actions.addWidget(start)
        steps.addLayout(actions)
        layout.addLayout(steps, 1)
