"""Pixel-based editing, independent of view scaling and screenshot storage."""

import math

from PySide6.QtCore import QObject, QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF, QTransform


class EditorDocument(QObject):
    """Own immutable image snapshots and bounded undo/redo history."""

    changed = Signal()
    HISTORY_BYTES = 128 * 1024 * 1024

    def __init__(self, image: QImage) -> None:
        super().__init__()
        if image.isNull():
            raise ValueError("图片无法读取。")
        self.image = image.convertToFormat(QImage.Format.Format_ARGB32)
        self.undo_images: list[QImage] = []
        self.redo_images: list[QImage] = []
        self.saved_image = self.image

    @property
    def dirty(self) -> bool:
        return self.image != self.saved_image

    def commit(self, image: QImage) -> None:
        if image.isNull() or image == self.image:
            return
        self.undo_images.append(self.image)
        self.redo_images.clear()
        self.image = image
        total = sum(frame.sizeInBytes() for frame in self.undo_images)
        while len(self.undo_images) > 1 and total > self.HISTORY_BYTES:
            total -= self.undo_images.pop(0).sizeInBytes()
        self.changed.emit()

    def undo(self) -> None:
        if self.undo_images:
            self.redo_images.append(self.image)
            self.image = self.undo_images.pop()
            self.changed.emit()

    def redo(self) -> None:
        if self.redo_images:
            self.undo_images.append(self.image)
            self.image = self.redo_images.pop()
            self.changed.emit()

    def crop(self, rect: QRect) -> None:
        rect = rect.normalized().intersected(self.image.rect())
        if rect.width() >= 2 and rect.height() >= 2:
            self.commit(self.image.copy(rect))

    def rotate(self) -> None:
        self.commit(self.image.transformed(QTransform().rotate(90)))

    def mosaic(self, rect: QRect, block: int) -> None:
        rect = rect.normalized().intersected(self.image.rect())
        if rect.isEmpty():
            return
        region = self.image.copy(rect)
        region = region.scaled(max(1, rect.width() // block), max(1, rect.height() // block),
                               Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        region = region.scaled(rect.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.FastTransformation)
        result = self.image.copy()
        painter = QPainter(result)
        painter.drawImage(rect.topLeft(), region)
        painter.end()
        self.commit(result)

    def annotate(self, tool: str, points: list[QPointF], color: QColor,
                 width: int, text: str = "") -> QImage:
        """Render a gesture on a detached image, also used for live previews."""
        result = self.image.copy()
        painter = QPainter(result)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if tool == "pen":
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            if len(points) == 1:
                painter.drawPoint(points[0])
            else:
                painter.drawPath(path)
        elif tool == "arrow":
            start, end = points[0], points[-1]
            painter.drawLine(start, end)
            angle = math.atan2(end.y() - start.y(), end.x() - start.x())
            size = max(12, width * 4)
            vertices = [end, *[QPointF(end.x() - size * math.cos(angle + sign * 0.5),
                                     end.y() - size * math.sin(angle + sign * 0.5))
                              for sign in (-1, 1)]]
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF(vertices))
        elif tool == "text":
            font = QFont("Microsoft YaHei")
            font.setPixelSize(max(12, width * 5))
            painter.setFont(font)
            position = points[0] + QPointF(0, painter.fontMetrics().ascent())
            for line in text.splitlines():
                painter.drawText(position, line)
                position += QPointF(0, painter.fontMetrics().lineSpacing())
        painter.end()
        return result
