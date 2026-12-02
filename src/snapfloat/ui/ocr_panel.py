"""Selectable, correctable OCR text and explicit clipboard actions."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)


class OcrPanel(QWidget):
    whole_requested = Signal()
    region_requested = Signal()
    cancel_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.status = QLabel("识别当前图片，或框选其中一段。结果可选中复制，也可修正。")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        self.whole_button = QPushButton("识别整图")
        self.region_button = QPushButton("框选识别")
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.whole_button.clicked.connect(self.whole_requested.emit)
        self.region_button.clicked.connect(self.region_requested.emit)
        self.cancel_button.clicked.connect(self.cancel_requested.emit)
        for button in (self.whole_button, self.region_button, self.cancel_button):
            row.addWidget(button)
        layout.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("识别结果显示在这里。拖动选择文字后按 Ctrl+C。")
        layout.addWidget(self.text, 1)
        self.copy_selected = QPushButton("复制选中内容")
        self.copy_all = QPushButton("复制全部")
        self.copy_selected.setEnabled(False)
        self.copy_all.setEnabled(False)
        self.text.copyAvailable.connect(self.copy_selected.setEnabled)
        self.text.textChanged.connect(lambda: self.copy_all.setEnabled(bool(self.text.toPlainText())))
        self.copy_selected.clicked.connect(self.text.copy)
        self.copy_all.clicked.connect(lambda: QApplication.clipboard().setText(self.text.toPlainText()))
        layout.addWidget(self.copy_selected)
        layout.addWidget(self.copy_all)

    def set_busy(self, busy: bool) -> None:
        self.whole_button.setEnabled(not busy)
        self.region_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def show_result(self, text: str, language: str) -> None:
        self.text.setPlainText(text)
        self.status.setText(f"识别完成 · {language} · 可选择一段复制，识别错误可直接修正。"
                            if text.strip() else "未识别到文字，可框选更清晰的区域重试。")
