"""Visible timer/stop panel, excluded from the recording itself."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from snapfloat.ui.capture.long_capture_frame import exclude_from_capture


class RecordingControls(QWidget):
    stop_requested = Signal()

    def __init__(self, screen_geometry) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.disposing = False
        self.setStyleSheet("background: #263546; color: white;")
        row = QHBoxLayout(self)
        self.label = QLabel("准备录屏…")
        self.label.setMinimumWidth(230)
        row.addWidget(self.label)
        self.stop_button = QPushButton("取消")
        self.stop_button.clicked.connect(self.stop_requested.emit)
        row.addWidget(self.stop_button)
        self.adjustSize()
        self.move(screen_geometry.center().x() - self.width() // 2, screen_geometry.top() + 12)

    def show_controls(self) -> None:
        exclude_from_capture(self)
        self.show()

    def finishing(self) -> None:
        self.label.setText("正在结束并保存视频，请稍候…")
        self.stop_button.setEnabled(False)

    def dismiss(self) -> None:
        self.disposing = True
        self.close()

    def closeEvent(self, event) -> None:
        if self.disposing:
            event.accept()
        else:
            event.ignore()
            self.stop_requested.emit()
