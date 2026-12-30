"""Editor for the five global shortcuts."""

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QKeySequenceEdit,
    QLineEdit, QMessageBox, QVBoxLayout, QWidget,
)

from snapfloat.services.hotkey_service import HotkeyError, HotkeyService
from snapfloat.ui.studio import STYLE, StudioHeader, button, label
from snapfloat.ui.visuals import icon


_ACTIONS = (
    ("区域截图", "region", "#8e631a"),
    ("全屏截图", "full", "#236f68"),
    ("历史记录", "history", "#986031"),
    ("长截图 / 完成", "long", "#3866a2"),
    ("录屏 / 结束", "video", "#b83e34"),
)


class ShortcutEdit(QKeySequenceEdit):
    """QKeySequenceEdit owns focus but delegates drawing to its line edit."""

    def _highlight(self, active: bool):
        entry = self.findChild(QLineEdit)
        if entry:
            entry.setStyleSheet(
                "QLineEdit { background: #fff6d7; border: 2px solid #167762; padding: 5px 9px; }"
                if active else "QLineEdit { background: #f6f6f1; border: 1px solid #dedfd8; padding: 6px 10px; }"
            )

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._highlight(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._highlight(False)


class HotkeyDialog(QDialog):
    """Apply shortcuts only when Windows accepts all five registrations."""

    def __init__(self, service: HotkeyService, settings: QSettings, parent: QWidget) -> None:
        super().__init__(parent)
        self.service = service
        self.settings = settings
        self.setWindowTitle("设置快捷键")
        self.setObjectName("hotkeys")
        self.resize(474, 424)
        self.setStyleSheet(STYLE + """
            #hotkeys { background: #fffefa; }
            QKeySequenceEdit QLineEdit {
                color: #303931; background: #f6f6f1; border: 1px solid #dedfd8;
                border-radius: 8px; padding: 6px 10px; font: bold 14px "Segoe UI";
                selection-background-color: #236e60; selection-color: white;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(StudioHeader("keys", "设置快捷键", "点击输入框，再按下想使用的组合键"))
        fields = QGridLayout()
        fields.setContentsMargins(24, 17, 24, 17)
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(10)
        fields.setColumnStretch(1, 1)
        fields.setColumnStretch(2, 2)
        self.editors = []
        for row, ((title, glyph, color), shortcut) in enumerate(zip(_ACTIONS, service.labels())):
            symbol = QLabel()
            symbol.setPixmap(icon(glyph, color).pixmap(QSize(21, 21), self.devicePixelRatioF()))
            fields.addWidget(symbol, row, 0)
            fields.addWidget(label(title, "detail"), row, 1)
            editor = ShortcutEdit(QKeySequence(shortcut), self)
            editor.setAccessibleName(title)
            editor.setMaximumSequenceLength(1)
            editor.setMinimumSize(195, 38)
            entry = editor.findChild(QLineEdit)
            if entry:
                entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
                entry.setPlaceholderText("按下组合键")
            fields.addWidget(editor, row, 2)
            fields.setRowStretch(row, 1)
            self.editors.append(editor)
        layout.addLayout(fields, 1)
        line = QFrame()
        line.setFixedHeight(1)
        line.setObjectName("rule")
        layout.addWidget(line)
        actions = QHBoxLayout()
        actions.setContentsMargins(24, 13, 24, 15)
        actions.setSpacing(10)
        hint = label("五组快捷键不能重复")
        actions.addWidget(hint)
        actions.addStretch()
        self.cancel_button = button("取消")
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = button("保存设置", "check", "primary")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.save_button)
        layout.addLayout(actions)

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
