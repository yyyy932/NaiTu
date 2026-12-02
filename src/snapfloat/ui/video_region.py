"""Select a pixel-aligned rectangle on the current full video frame."""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QRubberBand, QVBoxLayout


class RegionPicker(QDialog):
    def __init__(self, image, parent):
        super().__init__(parent)
        self.setWindowTitle("拖动框选范围 · Esc 取消")
        self.box = None
        self.image = image
        bounds = QApplication.screenAt(parent.mapToGlobal(parent.rect().center())) or QApplication.primaryScreen()
        size = bounds.availableGeometry().size() * 0.75
        self.canvas = QLabel(self)
        pixmap = QPixmap.fromImage(image).scaled(size, Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation)
        self.canvas.setPixmap(pixmap)
        self.canvas.setFixedSize(pixmap.size())
        self.canvas.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        QVBoxLayout(self).addWidget(self.canvas)
        self.band = QRubberBand(QRubberBand.Shape.Rectangle, self)
        self.origin = None

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton and self.canvas.geometry().contains(pos):
            self.origin = pos
            self.band.setGeometry(QRect(pos, pos))
            self.band.show()

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            rect = QRect(self.origin, event.position().toPoint()).normalized()
            self.band.setGeometry(rect.intersected(self.canvas.geometry()))

    def mouseReleaseEvent(self, event):
        if self.origin is None:
            return
        self.mouseMoveEvent(event)
        rect = self.band.geometry().translated(-self.canvas.pos())
        self.origin = None
        self.band.hide()
        sx = self.image.width() / self.canvas.width()
        sy = self.image.height() / self.canvas.height()
        x, y = int(rect.x()*sx)//2*2, int(rect.y()*sy)//2*2
        w = min(self.image.width()-x, round(rect.width()*sx))//2*2
        h = min(self.image.height()-y, round(rect.height()*sy))//2*2
        if min(w, h) >= 2:
            self.box = (x, y, w, h)
            self.accept()
