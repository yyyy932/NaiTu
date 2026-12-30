"""Shared visual controls for the history browser and media editors."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStyleFactory, QVBoxLayout, QWidget,
)

from snapfloat.ui.visuals import ASSETS, icon


def portrait(role: str, size: int, ratio: float) -> QPixmap:
    """Pick one pose from the three-column transparent sprite."""
    capture_roles = ("long", "record", "keys")
    capture = role in capture_roles
    sheet = QPixmap(str(ASSETS / ("naiwa-capture.png" if capture else "naiwa-studio.png")))
    if sheet.isNull():
        pose = QPixmap(str(ASSETS / "naiwa.png"))
    else:
        column = (capture_roles if capture else ("history", "image", "video")).index(role)
        width = sheet.width() // 3
        pose = sheet.copy(column * width, 0, width, int(sheet.height() * .96))
    result = pose.scaledToWidth(round(size * ratio), Qt.TransformationMode.SmoothTransformation)
    result.setDevicePixelRatio(ratio)
    return result


class StudioHeader(QWidget):
    """Compact banner with a single line of context and space for primary actions."""

    def __init__(self, role: str, title: str, context: str = ""):
        super().__init__()
        self.setFixedHeight(78)
        self.mascot = portrait(role, 80, self.devicePixelRatioF())
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(117, 0, 20, 0)
        self.row.setSpacing(10)
        labels = QVBoxLayout()
        labels.setSpacing(2)
        labels.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        heading = QLabel(title)
        heading.setStyleSheet("font: bold 20px 'Microsoft YaHei UI'; color: #302c20;")
        labels.addWidget(heading)
        self.subtitle = QLabel()
        self.subtitle.setStyleSheet("font: 12px 'Microsoft YaHei UI'; color: #685634;")
        self.subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self.subtitle.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        labels.addWidget(self.subtitle)
        self.row.addLayout(labels, 1)
        self.set_context(context)

    def set_context(self, text: str):
        self.subtitle.setToolTip(text)
        self.subtitle.setAccessibleName(text)
        self._fit()

    def _fit(self):
        self.subtitle.setText(self.subtitle.fontMetrics().elidedText(
            self.subtitle.toolTip(), Qt.TextElideMode.ElideMiddle, self.subtitle.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            bg = QLinearGradient(0, 0, self.width(), 0)
            bg.setColorAt(0, QColor("#ffe597"))
            bg.setColorAt(.53, QColor("#fff4cc"))
            bg.setColorAt(1, QColor("#fff9e7"))
            painter.fillRect(self.rect(), bg)
            grid = QLinearGradient(0, 0, 154, 0)
            grid.setColorAt(0, QColor(255, 255, 255, 165))
            grid.setColorAt(1, QColor(255, 255, 255, 0))
            painter.setPen(QPen(grid, 1))
            for x in range(8, 154, 18):
                painter.drawLine(x, 0, x, 78)
            for y in range(6, 78, 18):
                painter.drawLine(0, y, 154, y)
            painter.setPen(QPen(QColor("#ae792b"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for x, dx in ((16, 8), (102, -8)):
                for y, dy in ((12, 8), (66, -8)):
                    painter.drawLine(x, y, x + dx, y)
                    painter.drawLine(x, y, x, y + dy)
            painter.drawPixmap(19, 5, self.mascot)


def button(title: str, glyph: str = "", kind: str = "normal") -> QPushButton:
    result = QPushButton(title)
    result.setObjectName(kind)
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    if glyph:
        tint = {"danger": "#a6382d", "dark": "#ffffff"}.get(kind, "#33382e")
        result.setIcon(icon(glyph, tint))
        result.setIconSize(QSize(17, 17))
    result.setFixedHeight(36)
    return result


# Scope by object names to avoid restyling native dialogs or the video surface.
STYLE = """
#historyPage, #photoPage, #moviePage, #ocrPage, #previewPage {
    background: #fffefa; color: #2b302c;
}
QLabel#detail, QLabel#note, QLabel#time {
    color: #59625c; font: 13px "Microsoft YaHei UI"; background: transparent;
}
QLabel#detail { color: #282e28; font-weight: bold; }
QLabel#time { color: #303b35; font: bold 14px "Consolas"; }
QPushButton#normal, QPushButton#primary, QPushButton#danger, QPushButton#dark,
QPushButton#flat, QToolButton#primary, QToolButton#normal {
    font: 13px "Microsoft YaHei UI"; color: #303731; border-radius: 8px;
    background: white; padding: 0 11px; border: 1px solid #dedfd8;
}
QPushButton#flat { background: transparent; border-color: transparent; padding: 0 7px; }
QPushButton#normal:hover, QPushButton#flat:hover, QToolButton#normal:hover {
    background: #f0f5ef; border-color: #aab9af;
}
QPushButton#normal:pressed, QPushButton#flat:pressed, QToolButton#normal:pressed { background: #dce8df; }
QPushButton#primary, QToolButton#primary {
    font-weight: bold; color: #382d10; background: #ffda63; border-color: #e7bd3f; padding: 0 16px;
}
QPushButton#primary:hover, QToolButton#primary:hover { background: #ffe589; }
QPushButton#primary:pressed, QToolButton#primary:pressed { background: #f3c84b; }
QPushButton#danger { color: #a6382d; border-color: #f0d8d2; }
QPushButton#danger:hover { background: #ffebe6; border-color: #d18b79; }
QPushButton#dark { background: #29332e; color: white; border-color: #29332e; }
QPushButton#dark:hover { background: #42584b; }
QPushButton#primary:disabled, QToolButton#primary:disabled, QPushButton#normal:disabled,
QPushButton#danger:disabled, QToolButton#normal:disabled, QPushButton#flat:disabled {
    background: #f3f3ef; color: #82877e; border-color: #e6e7df;
}
QPushButton#primary:focus, QPushButton#normal:focus, QPushButton#danger:focus,
QPushButton#flat:focus, QPushButton#dark:focus, QToolButton#primary:focus,
QToolButton#normal:focus { border: 2px solid #167762; }
QLineEdit#search, QPlainTextEdit#ocrText {
    font: 13px "Microsoft YaHei UI"; color: #2b302c; background: white;
    border: 1px solid #d9ddd6; border-radius: 8px; padding: 5px 8px;
    selection-color: white; selection-background-color: #236e60;
}
QLineEdit#search:focus,
QPlainTextEdit#ocrText:focus { border: 1px solid #167762; }
QFrame#rule { background: #e6e7df; border: none; }
"""


def style_spinbox(control, name: str):
    # Native Windows spin arrows clip when the control uses rounded QSS borders.
    style = QStyleFactory.create("Fusion")
    if style:
        style.setParent(control)
        control.setStyle(style)
    control.setObjectName(name)
    control.setMinimumHeight(31)
    font = control.font()
    font.setPixelSize(13)
    control.setFont(font)


def label(text: str, name: str = "note") -> QLabel:
    result = QLabel(text)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setObjectName(name)
    return result
