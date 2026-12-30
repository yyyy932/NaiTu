"""Desktop capture controls. The application owns settings and service lifetimes."""

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from snapfloat.ui.visuals import ASSETS, icon


class Banner(QWidget):
    """Keep the status line independent of the mascot, even with long filenames."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(104)
        self.mascot = QPixmap(str(ASSETS / "naiwa.png"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 17, 224, 18)
        layout.setSpacing(3)
        title = QLabel('奶图 <span style="font: bold 14px Segoe UI; color:#786535;">NAITU</span>')
        title.setStyleSheet("font-size: 28px; font-weight: bold; color: #302c20;")
        layout.addWidget(title)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.status)
        self.message = ""

    def set_message(self, message: str, warning: bool = False) -> None:
        self.message = message
        self.status.setToolTip(message)
        self.status.setAccessibleName(message)
        self.status.setStyleSheet("color: #9c3217;" if warning else "color: #675935;")
        self._fit_message()

    def _fit_message(self) -> None:
        self.status.setText(self.status.fontMetrics().elidedText(
            self.message, Qt.TextElideMode.ElideMiddle, self.status.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_message()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHints(QPainter.RenderHint.Antialiasing |
                                   QPainter.RenderHint.SmoothPixmapTransform)
            bg = QLinearGradient(0, 0, self.width(), 0)
            bg.setColorAt(0, QColor("#fff9e6"))
            bg.setColorAt(1, QColor("#ffe492"))
            painter.fillRect(self.rect(), bg)
            painter.translate(self.width() - 103, 0)
            grid = QLinearGradient(-210, 0, -70, 0)
            grid.setColorAt(0, QColor(255, 255, 255, 0))
            grid.setColorAt(1, QColor(255, 255, 255, 110))
            painter.setPen(QPen(grid, 1))
            for x in range(-210, 110, 22):
                painter.drawLine(x, 0, x, 104)
            for y in range(10, 104, 22):
                painter.drawLine(-210, y, 104, y)
            painter.setPen(QPen(QColor("#af7826"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for x, dx in [(-65, 1), (65, -1)]:
                for y, dy in [(16, 1), (89, -1)]:
                    painter.drawLine(x, y, x + dx * 12, y)
                    painter.drawLine(x, y, x, y + dy * 12)
            painter.drawPixmap(QRect(-69, 8, 138, 122), self.mascot)
            painter.translate(-113, 45)
            painter.rotate(-9)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#fffefa"))
            painter.drawRoundedRect(-31, -15, 62, 30, 15, 15)
            painter.drawPolygon([QPoint(18, 6), QPoint(34, 16), QPoint(27, 4)])
            painter.setPen(QColor("#604419"))
            font = self.font()
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRect(-26, -15, 60, 30), Qt.AlignmentFlag.AlignCenter, "咔嚓！")


class ActionButton(QPushButton):
    """One tab stop for the icon, caption and current global shortcut."""

    def __init__(self, title: str, glyph: str, color: str):
        super().__init__()
        self.setAccessibleName(title)
        self.setObjectName("primary" if glyph == "region" else "action")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(110)
        stack = QVBoxLayout(self)
        stack.setContentsMargins(4, 13, 4, 12)
        stack.setSpacing(2)
        symbol = QLabel()
        symbol.setPixmap(icon(glyph, color).pixmap(QSize(28, 28), self.devicePixelRatioF()))
        caption = QLabel(title)
        caption.setStyleSheet("font-size: 15px; font-weight: bold;")
        self.key = QLabel()
        self.key.setObjectName("key")
        self.key.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        for label in (symbol, caption, self.key):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stack.addWidget(label)

    def set_key(self, shortcut: str):
        self.setAccessibleDescription(shortcut)
        self.setToolTip(f"{self.accessibleName()}  {shortcut}")
        self._fit_key()

    def _fit_key(self):
        self.key.setText(self.key.fontMetrics().elidedText(
            self.accessibleDescription(), Qt.TextElideMode.ElideMiddle, self.width() - 12))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_key()


class RecordingMode(QComboBox):
    def __init__(self):
        super().__init__()
        self.arrow = icon("down")

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            self.arrow.paint(painter, self.width() - 27, (self.height() - 16) // 2, 16, 16)


def _button(title: str, glyph: str, description: str = "") -> QPushButton:
    button = QPushButton(icon(glyph, "#535955"), title)
    button.setIconSize(QSize(18, 18))
    button.setFixedHeight(34)
    if description:
        button.setToolTip(description)
        button.setAccessibleName(description)
    return button


def _divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background: #e9e9e4;")
    return line


class HomePage(QWidget):
    def __init__(self, images: Path, videos: Path):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("home")
        self.setStyleSheet(_STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.banner = Banner()
        layout.addWidget(self.banner)
        body = QVBoxLayout()
        body.setContentsMargins(24, 20, 24, 12)
        body.setSpacing(17)
        layout.addLayout(body)
        actions = QHBoxLayout()
        actions.setSpacing(12)
        self.region = ActionButton("区域截图", "region", "#493911")
        self.full = ActionButton("全屏截图", "full", "#236f68")
        self.long = ActionButton("滚动长截图", "long", "#3866a2")
        self.history = ActionButton("历史记录", "history", "#986031")
        for action in (self.region, self.full, self.long, self.history):
            actions.addWidget(action, 1)
        body.addLayout(actions)
        body.addWidget(_divider())
        record_row = QHBoxLayout()
        record_row.setSpacing(12)
        description = QVBoxLayout()
        description.setSpacing(2)
        description.addWidget(QLabel("<b>屏幕录制</b>"))
        note = QLabel("同时录制电脑声音")
        note.setObjectName("hint")
        description.addWidget(note)
        record_row.addLayout(description, 1)
        self.mode = RecordingMode()
        self.mode.setAccessibleName("录屏范围")
        self.mode.addItem("全屏录制（鼠标所在显示器）", "full")
        self.mode.addItem("框选区域录制", "region")
        self.mode.setFixedHeight(42)
        self.mode.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        record_row.addWidget(self.mode)
        self.record = QPushButton()
        self.record.setObjectName("record")
        self.record.setFixedHeight(42)
        self.record_key = ""
        self.active = False
        self.set_recording(False)
        record_row.addWidget(self.record)
        body.addLayout(record_row)
        body.addWidget(_divider())
        body.addWidget(QLabel("<b>保存位置</b>"))
        paths = QVBoxLayout()
        paths.setSpacing(8)
        self.image_path, self.change_image, self.open_image = self._add_path(paths, "图片", "image", images)
        self.video_path, self.change_video, self.open_video = self._add_path(paths, "视频", "video", videos)
        body.addLayout(paths)
        layout.addStretch()
        layout.addWidget(_divider())
        footer = QHBoxLayout()
        footer.setContentsMargins(15, 8, 15, 8)
        self.hotkeys = _button("设置快捷键", "keys")
        self.quit = _button("退出程序", "quit")
        self.quit.setObjectName("quit")
        footer.addWidget(self.hotkeys)
        footer.addStretch()
        footer.addWidget(self.quit)
        layout.addLayout(footer)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode.setCursor(Qt.CursorShape.PointingHandCursor)

    def _add_path(self, layout, title, glyph, path):
        row = QHBoxLayout()
        row.setSpacing(8)
        symbol = QLabel()
        symbol.setPixmap(icon(glyph, "#5c6762").pixmap(QSize(18, 18), self.devicePixelRatioF()))
        row.addWidget(symbol)
        row.addWidget(QLabel(title))
        field = QLineEdit()
        field.setReadOnly(True)
        field.setAccessibleName(f"{title}保存位置")
        field.textChanged.connect(field.setToolTip)
        field.setText(str(path))
        row.addWidget(field, 1)
        change = _button("更改", "folder", f"更改{title}保存位置")
        show = QPushButton("打开")
        show.setFixedHeight(34)
        show.setAccessibleName(f"打开{title}文件夹")
        show.setToolTip(show.accessibleName())
        row.addWidget(change)
        row.addWidget(show)
        layout.addLayout(row)
        return field, change, show

    def set_shortcuts(self, labels: list[str]):
        for action, key in zip((self.region, self.full, self.history, self.long), labels):
            action.set_key(key)
        self.record_key = labels[4]
        self.set_recording(self.active)

    def set_recording(self, active: bool):
        self.active = active
        self.record.setIcon(icon("stop" if active else "record", "#ff7867"))
        label = "结束录制 / 取消倒计时" if active else "开始录屏"
        caption = f"{label}   {self.record_key}".rstrip()
        self.record.setToolTip(caption)
        self.record.setAccessibleName(caption)
        self.record.setText(label if active or len(self.record_key) > 13 else caption)


_STYLE = """
#home { background: #fffefa; }
#home QWidget { font-family: "Microsoft YaHei UI"; font-size: 14px; color: #272d29; }
#home QLabel { background: transparent; }
#home QPushButton, #home QComboBox, #home QLineEdit {
    border: 1px solid transparent; border-radius: 8px; padding: 0 10px;
    color: #474e4b; background: transparent; font-size: 13px;
}
#home QPushButton:hover { background: #f4f1e8; }
#home QPushButton:pressed { background: #ebe6d9; }
#home #quit:hover { color: #a63023; background: #ffebe7; }
#home #action, #home #primary {
    background: white; border: 1px solid #e1e3de; border-radius: 14px; padding: 0;
}
#home #action:hover { border-color: #b1bcb4; background: #f5f8f5; }
#home #action:pressed { background: #e8eee9; }
#home #primary { background: #ffda63; border-color: #f3c747; }
#home #primary:hover { background: #ffdf78; }
#home #primary:pressed { background: #f4c549; }
#home #hint, #home #key { font-size: 12px; color: #636b68; }
#home #primary #key { color: #654909; }
#home #record { background: #29332e; color: white; font-weight: bold; padding: 0 16px; }
#home #record:hover { background: #3a4b43; }
#home #record:pressed { background: #17221c; }
#home QLineEdit { background: #f5f5f1; min-height: 32px; selection-background-color: #286e60; }
#home QComboBox { border-color: #dadfd9; background: white; padding-right: 27px; }
#home QComboBox::drop-down { border: none; width: 24px; }
#home QComboBox QAbstractItemView { background: white; selection-color: #242820;
    selection-background-color: #ffecb2; }
#home QPushButton:focus, #home QComboBox:focus, #home QLineEdit:focus,
#home #record:focus, #home #action:focus, #home #primary:focus { border: 2px solid #167762; }
"""
