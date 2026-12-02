"""Editor for the three global screenshot shortcuts."""

from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QKeySequenceEdit,
    QMessageBox, QWidget,
)

from snapfloat.services.hotkey_service import HotkeyError, HotkeyService


class HotkeyDialog(QDialog):
    """Apply shortcuts only when Windows accepts all three registrations."""

    def __init__(self, service: HotkeyService, settings: QSettings, parent: QWidget) -> None:
        super().__init__(parent)
        self.service = service
        self.settings = settings
        self.setWindowTitle("设置快捷键")
        layout = QFormLayout(self)
        layout.addRow(QLabel("点击输入框，按下你想使用的快捷键。"))
        self.editors = []
        for title, label in zip(("区域截图", "全屏截图", "历史记录", "长截图 / 完成", "录屏 / 结束"), service.labels()):
            editor = QKeySequenceEdit(QKeySequence(label), self)
            editor.setMaximumSequenceLength(1)
            layout.addRow(title, editor)
            self.editors.append(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save(self) -> None:
        """Report conflicts and retain the dialog for correction."""
        labels = [editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
                  for editor in self.editors]
        try:
            self.service.configure(labels)
        except HotkeyError as exc:
            QMessageBox.warning(self, "快捷键无法使用", str(exc))
            return
        self.settings.setValue("hotkeys", self.service.labels())
        self.settings.sync()
        self.accept()
