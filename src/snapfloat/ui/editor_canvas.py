"""Scrollable image editor canvas with native pixel coordinate mapping."""

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView

from snapfloat.ui.editor_document import EditorDocument


class EditorCanvas(QGraphicsView):
    text_requested = Signal(QPointF)
    ocr_requested = Signal(QRect)

    def __init__(self, document: EditorDocument) -> None:
        super().__init__()
        self.document = document
        self.tool = "pen"
        self.color = QColor("#e83232")
        self.stroke_width = 4
        self.points: list[QPointF] = []
        scene = QGraphicsScene(self)
        self.setScene(scene)
        self.item = scene.addPixmap(QPixmap.fromImage(document.image))
        self.selection = scene.addRect(QRectF(), QPen(QColor("#20a0ff"), 1, Qt.PenStyle.DashLine))
        self.selection.setZValue(2)
        self.setBackgroundBrush(QColor("#34363c"))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        document.changed.connect(self.refresh)

    def refresh(self) -> None:
        self.cancel_gesture()
        self.item.setPixmap(QPixmap.fromImage(self.document.image))
        self.scene().setSceneRect(QRectF(self.document.image.rect()))

    def cancel_gesture(self) -> None:
        self.points.clear()
        self.selection.hide()
        self.item.setPixmap(QPixmap.fromImage(self.document.image))

    def set_tool(self, tool: str) -> None:
        self.cancel_gesture()
        self.tool = tool
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag if tool == "pan"
                         else QGraphicsView.DragMode.NoDrag)
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor if tool == "pan"
                                  else Qt.CursorShape.CrossCursor)

    def zoom(self, factor: float) -> None:
        if 0.02 <= self.transform().m11() * factor <= 8:
            self.scale(factor, factor)

    def fit_width(self) -> None:
        self.resetTransform()
        factor = min(1.0, max(0.02, (self.viewport().width() - 24) / self.document.image.width()))
        self.scale(factor, factor)

    def mousePressEvent(self, event) -> None:
        if self.tool == "pan" or event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        point = self.mapToScene(event.position().toPoint())
        if not QRectF(self.document.image.rect()).contains(point):
            return
        if self.tool == "text":
            self.text_requested.emit(point)
        else:
            self.points = [point]

    def mouseMoveEvent(self, event) -> None:
        if not self.points:
            super().mouseMoveEvent(event)
            return
        point = self.mapToScene(event.position().toPoint())
        self.points.append(point)
        if self.tool in ("crop", "mosaic", "ocr"):
            self.selection.setRect(QRectF(self.points[0], point).normalized())
            self.selection.show()
        else:
            self.item.setPixmap(QPixmap.fromImage(self.document.annotate(
                self.tool, self.points, self.color, self.stroke_width)))

    def mouseReleaseEvent(self, event) -> None:
        if not self.points or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        self.points.append(self.mapToScene(event.position().toPoint()))
        points = list(self.points)
        self.cancel_gesture()
        if self.tool == "ocr":
            rect = QRectF(points[0], points[-1]).normalized().toAlignedRect().intersected(self.document.image.rect())
            if rect.width() >= 2 and rect.height() >= 2:
                self.ocr_requested.emit(rect)
        elif self.tool == "crop":
            self.document.crop(QRectF(points[0], points[-1]).normalized().toAlignedRect())
        elif self.tool == "mosaic":
            self.document.mosaic(QRectF(points[0], points[-1]).normalized().toAlignedRect(),
                                 max(8, self.stroke_width * 3))
        else:
            self.document.commit(self.document.annotate(self.tool, points, self.color, self.stroke_width))
