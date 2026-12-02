"""Built-in screenshot editor. Saves copies and never overwrites the source."""

from pathlib import Path

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QActionGroup, QImage, QKeySequence
from PySide6.QtWidgets import (
    QColorDialog, QDockWidget, QInputDialog, QLabel, QMainWindow, QMessageBox, QSpinBox, QToolBar,
)

from snapfloat.storage.storage_service import StorageService
from snapfloat.ui.editor_canvas import EditorCanvas
from snapfloat.ui.editor_document import EditorDocument
from snapfloat.ui.editor_save import EditorSaveWorker
from snapfloat.services.ocr_service import OcrWorker
from snapfloat.ui.ocr_panel import OcrPanel


class ImageEditor(QMainWindow):
    saved = Signal(object)

    def __init__(self, path: Path, storage: StorageService) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.document = EditorDocument(QImage(str(path)))
        self.storage = storage
        self.source_id = next((record.id for record in storage.list_images()
                               if record.file_path == path), None)
        self.worker: EditorSaveWorker | None = None
        self.ocr_worker: OcrWorker | None = None
        self.canvas = EditorCanvas(self.document)
        self.setCentralWidget(self.canvas)
        self.resize(1100, 760)
        self.setWindowTitle("奶图 — 图片编辑")
        self.tools = QToolBar("编辑工具", self)
        self.tools.setMovable(False)
        self.addToolBar(self.tools)
        group = QActionGroup(self)
        for key, title in (("pan", "移动"), ("crop", "裁剪"), ("pen", "画笔"),
                           ("arrow", "箭头"), ("text", "文字"), ("mosaic", "马赛克"),
                           ("ocr", "框选识别")):
            action = self.tools.addAction(title)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda checked, tool=key: self.canvas.set_tool(tool))
            if key == "pen":
                action.setChecked(True)
            if key == "ocr":
                self.ocr_region_action = action
                action.triggered.connect(self.prepare_ocr_selection)
        self.tools.addSeparator()
        self.tools.addAction("颜色", self.choose_color)
        self.tools.addWidget(QLabel(" 粗细 "))
        width = QSpinBox()
        width.setRange(1, 40)
        width.setValue(4)
        width.valueChanged.connect(lambda value: setattr(self.canvas, "stroke_width", value))
        self.tools.addWidget(width)
        self.tools.addAction("旋转 90°", self.document.rotate)
        self.undo_action = self.tools.addAction("撤销", self.document.undo)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = self.tools.addAction("重做", self.document.redo)
        self.redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        view = QToolBar("缩放与保存", self)
        view.setMovable(False)
        self.addToolBarBreak()
        self.addToolBar(view)
        view.addAction("缩小", lambda: self.canvas.zoom(0.8))
        view.addAction("放大", lambda: self.canvas.zoom(1.25))
        view.addAction("适合宽度", self.canvas.fit_width)
        view.addAction("原始比例", self.canvas.resetTransform)
        self.save_action = view.addAction("保存为新图片", self.save_copy)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.ocr_action = view.addAction("识别文字", self.recognize_whole)
        self.ocr_panel = OcrPanel()
        self.ocr_dock = QDockWidget("文字识别", self)
        self.ocr_dock.setMinimumWidth(300)
        self.ocr_dock.setWidget(self.ocr_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ocr_dock)
        self.ocr_dock.hide()
        self.ocr_panel.whole_requested.connect(self.recognize_whole)
        self.ocr_panel.region_requested.connect(self.ocr_region_action.trigger)
        self.ocr_panel.cancel_requested.connect(self.cancel_ocr)
        self.canvas.ocr_requested.connect(self.recognize_region)
        self.document.changed.connect(self.update_state)
        self.document.changed.connect(self.ocr_image_changed)
        self.canvas.text_requested.connect(self.add_text)
        self.update_state()
        QTimer.singleShot(0, self.canvas.fit_width)

    def prepare_ocr_selection(self) -> None:
        self.ocr_dock.show()
        self.ocr_panel.status.setText("在图片上拖动框选要识别的区域，不会裁剪或修改图片。")

    def recognize_whole(self) -> None:
        self.start_ocr(self.document.image)

    def recognize_region(self, rect) -> None:
        self.start_ocr(self.document.image.copy(rect))

    def start_ocr(self, image: QImage) -> None:
        self.ocr_dock.show()
        if self.ocr_worker is not None:
            return
        self.ocr_snapshot = self.document.image
        self.ocr_worker = OcrWorker(image)
        self.ocr_panel.set_busy(True)
        self.ocr_action.setEnabled(False)
        self.ocr_region_action.setEnabled(False)
        self.ocr_panel.status.setText("正在本机识别文字，长图可能需要更多时间…")
        self.ocr_worker.recognized.connect(self.on_recognized)
        self.ocr_worker.failed.connect(lambda message: self.ocr_panel.status.setText(message))
        self.ocr_worker.finished.connect(self.ocr_finished)
        self.ocr_worker.start()

    def on_recognized(self, text: str, language: str) -> None:
        self.ocr_panel.show_result(text, language)
        if self.ocr_worker is not None and self.ocr_worker.corrected_characters:
            self.ocr_panel.status.setText(self.ocr_panel.status.text() +
                f" 已合并 {self.ocr_worker.corrected_characters} 处单人旁拆字，请核对。")
        if self.document.image != self.ocr_snapshot:
            self.ocr_panel.status.setText("结果来自识别开始时的画面；图片已修改，可重新识别。")

    def ocr_image_changed(self) -> None:
        if self.ocr_panel.text.toPlainText():
            self.ocr_panel.status.setText("图片已修改，右侧保留上次结果，可重新识别。")

    def ocr_finished(self) -> None:
        worker = self.ocr_worker
        self.ocr_worker = None
        if worker is not None:
            worker.deleteLater()
        self.ocr_panel.set_busy(False)
        self.ocr_action.setEnabled(True)
        self.ocr_region_action.setEnabled(True)

    def cancel_ocr(self) -> None:
        if self.ocr_worker is not None:
            self.ocr_worker.requestInterruption()
            self.ocr_panel.status.setText("正在取消识别，上次结果保留。")

    def stop_ocr(self) -> None:
        if self.ocr_worker is not None:
            self.ocr_worker.requestInterruption()
            self.ocr_worker.wait()

    def update_state(self) -> None:
        document = self.document
        self.undo_action.setEnabled(bool(document.undo_images))
        self.redo_action.setEnabled(bool(document.redo_images))
        self.setWindowTitle("奶图 — 图片编辑" + (" *" if document.dirty else ""))
        self.statusBar().showMessage(
            f"{document.image.width()} × {document.image.height()} 像素 · 拖动裁剪/标注，滚轮浏览长图 · 保存生成副本")

    def choose_color(self) -> None:
        color = QColorDialog.getColor(self.canvas.color, self, "选择标注颜色")
        if color.isValid():
            self.canvas.color = color

    def add_text(self, position) -> None:
        text, accepted = QInputDialog.getMultiLineText(self, "添加文字", "输入文字：")
        if accepted and text.strip():
            self.document.commit(self.document.annotate(
                "text", [position], self.canvas.color, self.canvas.stroke_width, text))

    def save_copy(self) -> None:
        if self.worker is not None:
            return
        self.canvas.cancel_gesture()
        self.worker = EditorSaveWorker(self.document.image, self.storage.data_directory,
                                       self.storage.image_directory, self.storage.max_items,
                                       self.source_id)
        self.setEnabled(False)
        self.statusBar().showMessage("正在保存新图片…")
        self.worker.saved.connect(self.on_saved)
        self.worker.failed.connect(self.on_failed)
        self.worker.finished.connect(self.save_finished)
        self.worker.start()

    def on_saved(self, record) -> None:
        self.document.saved_image = self.document.image
        self.saved.emit(record)
        self.update_state()
        self.statusBar().showMessage(f"已保存新图片并加入顶栏：{record.file_path}")

    def on_failed(self, message: str) -> None:
        self.setEnabled(True)
        QMessageBox.critical(self, "保存失败，编辑内容已保留", message)

    def save_finished(self) -> None:
        worker = self.worker
        self.worker = None
        if worker is not None:
            worker.deleteLater()
        self.setEnabled(True)

    def closeEvent(self, event) -> None:
        if self.worker is not None:
            event.ignore()
            return
        if self.document.dirty:
            answer = QMessageBox.question(self, "尚未保存", "放弃未保存的编辑并关闭？",
                                          QMessageBox.StandardButton.Discard |
                                          QMessageBox.StandardButton.Cancel,
                                          QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Discard:
                event.ignore()
                return
        self.stop_ocr()
        event.accept()
