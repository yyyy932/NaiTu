"""Visible timer/stop panel, excluded from the recording itself."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout

from snapfloat.ui.capture.control_bar import ControlBar
from snapfloat.ui.capture.long_capture_frame import exclude_from_capture
from snapfloat.ui.studio import button, label
from snapfloat.ui.visuals import icon


class RecordingControls(ControlBar):
    stop_requested = Signal()

    def __init__(self, screen_geometry) -> None:
        super().__init__("record")
        self.disposing = False
        self.setFixedSize(376, 68)
        text = QVBoxLayout()
        text.setSpacing(1)
        self.label = label("准备录屏", "detail")
        self.label.setStyleSheet("font: bold 16px 'Microsoft YaHei UI';")
        self.audio_label = label("录制画面和电脑声音")
        text.addWidget(self.label)
        text.addWidget(self.audio_label)
        self.row.addLayout(text, 1)
        self.stop_button = button("取消", kind="normal")
        self.stop_button.setFixedWidth(108)
        self.stop_button.clicked.connect(self.stop_requested.emit)
        self.row.addWidget(self.stop_button)
        self.move(screen_geometry.center().x() - self.width() // 2, screen_geometry.top() + 12)

    def countdown(self, remaining: int) -> None:
        self.label.setText(f"{remaining} 秒后开始录制")

    def starting(self) -> None:
        self.label.setText("正在启动录制…")

    def recording(self, elapsed: int) -> None:
        self.label.setText(f"录制中    {elapsed // 60:02}:{elapsed % 60:02}")

    def started(self, device: str) -> None:
        self.recording(0)
        self.label.setToolTip(f"声音来源：{device}，不采集麦克风")
        self.audio_label.setText("电脑声音  ·  不录麦克风")
        self.stop_button.setText("结束录制")
        self.stop_button.setIcon(icon("stop", "#ffffff"))
        self.stop_button.setStyleSheet("""
            QPushButton#normal { background: #b73d32; color: white; border-color: #a4352e; font-weight: bold; }
            QPushButton#normal:hover { background: #a33128; }
            QPushButton#normal:disabled { background: #eeeae3; color: #635e55; border-color: #dedad2; }
        """)

    def show_controls(self) -> None:
        exclude_from_capture(self)
        self.show()

    def finishing(self) -> None:
        self.label.setText("正在保存视频…")
        self.audio_label.setText("保存完成后自动收起")
        self.stop_button.setText("保存中")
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
