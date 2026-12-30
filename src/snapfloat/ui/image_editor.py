"""Built-in screenshot editor. Saves copies and never overwrites the source."""

from pathlib import Path

from PySide6.QtCore import QSize, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QImage, QKeySequence
from PySide6.QtWidgets import (
    QColorDialog, QDockWidget, QFrame, QInputDialog, QMainWindow, QMessageBox, QSpinBox,
    QToolBar, QToolButton,
)

from snapfloat.storage.storage_service import StorageService
from snapfloat.ui.editor_canvas import EditorCanvas
from snapfloat.ui.editor_document import EditorDocument
from snapfloat.ui.editor_save import EditorSaveWorker
from snapfloat.services.ocr_service import OcrWorker
from snapfloat.services.local_ocr import LocalReader
from snapfloat.ui.ocr_panel import OcrPanel
from snapfloat.ui.studio import STYLE, StudioHeader, label, style_spinbox
from snapfloat.ui.visuals import icon


_EDITOR_STYLE = """
QToolBar { background: #fffefa; border: none; padding: 6px 12px; spacing: 4px; }
QToolBar#zoom { padding: 0 4px; spacing: 0; }
QToolBar#zoom QToolButton { padding: 4px 7px; }
QToolBar::separator { width: 1px; margin: 6px 5px; background: #e3e5de; }
QToolBar QToolButton {
    background: transparent; color: #303932; border: 1px solid transparent; border-radius: 7px;
    font: 13px "Microsoft YaHei UI"; padding: 6px 8px;
}
QToolBar QToolButton:hover { background: #f1f3ec; }
QToolBar QToolButton:checked { background: #ffdf79; border-color: #edc54d; color: #372c11; }
QToolBar QToolButton:pressed { background: #ffeab2; }
QToolBar QToolButton:focus { border-color: #167762; }
QStatusBar { background: #fffefa; font: 12px "Microsoft YaHei UI"; color: #515d54; padding-left: 12px; }
QStatusBar::item { border: none; }
QDockWidget { background: #fffefa; color: #2a302d; font: bold 14px "Microsoft YaHei UI"; }
QDockWidget::title { background: #fff2c7; padding: 9px; }
"""


def _tool_button(action: QAction, primary=False):
    tool = QToolButton()
    tool.setDefaultAction(action)
    tool.setObjectName("primary" if primary else "normal")
    tool.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    tool.setFixedHeight(36)
    tool.setIconSize(QSize(17, 17))
    tool.setCursor(Qt.CursorShape.PointingHandCursor)
    return tool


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
        self.ocr_reader = LocalReader()
        self.ocr_idle = QTimer(self, singleShot=True, interval=60000)
        self.ocr_idle.timeout.connect(self.ocr_reader.close)
        self.ocr_input: QImage | None = None
        self.ocr_cancelled = False
        self.canvas = EditorCanvas(self.document)
        self.setObjectName("photoPage")
        self.setStyleSheet(STYLE + _EDITOR_STYLE)
        self.canvas.setFrameShape(QFrame.Shape.NoFrame)
        self.canvas.setBackgroundBrush(QColor("#29312e"))
        self.setCentralWidget(self.canvas)
        self.header = StudioHeader("image", "图片编辑")
        self.setMenuWidget(self.header)
        self.setMinimumWidth(580)
        self.resize(1100, 760)
        self.setWindowTitle("奶图 — 图片编辑")
        self.tools = QToolBar("编辑工具", self)
        self.tools.setMovable(False)
        self.tools.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.tools.setIconSize(QSize(18, 18))
        self.addToolBar(self.tools)
        group = QActionGroup(self)
        for key, title in (("pan", "移动"), ("crop", "裁剪"), ("pen", "画笔"),
                           ("arrow", "箭头"), ("text", "文字"), ("mosaic", "马赛克"),
                           ("ocr", "框选识别")):
            action = self.tools.addAction(icon(key), title)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda checked, tool=key: self.canvas.set_tool(tool))
            if key == "pen":
                action.setChecked(True)
            if key == "ocr":
                self.ocr_region_action = action
                action.triggered.connect(self.prepare_ocr_selection)
        self.tools.addSeparator()
        self.color_action = self.tools.addAction(icon("record", self.canvas.color.name()), "颜色", self.choose_color)
        self.tools.addWidget(label("粗细"))
        width = QSpinBox()
        style_spinbox(width, "weight")
        width.setAccessibleName("画笔粗细")
        width.setMinimumWidth(58)
        width.setRange(1, 40)
        width.setValue(4)
        width.valueChanged.connect(lambda value: setattr(self.canvas, "stroke_width", value))
        self.tools.addWidget(width)
        self.tools.addSeparator()
        self.tools.addAction(icon("rotate"), "旋转 90°", self.document.rotate)
        self.undo_action = QAction(icon("undo"), "撤销", self)
        self.undo_action.triggered.connect(self.document.undo)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = QAction(icon("redo"), "重做", self)
        self.redo_action.triggered.connect(self.document.redo)
        self.redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        self.save_action = QAction(icon("save"), "保存为新图片", self)
        self.save_action.triggered.connect(self.save_copy)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        for action in (self.undo_action, self.redo_action, self.save_action):
            self.addAction(action)
            self.header.row.addWidget(_tool_button(action, action is self.save_action))

        view = QToolBar("缩放", self)
        view.setObjectName("zoom")
        view.setMovable(False)
        view.setIconSize(QSize(16, 16))
        view.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        view.addAction(icon("minus"), "缩小", lambda: self.canvas.zoom(0.8))
        view.addAction(icon("plus"), "放大", lambda: self.canvas.zoom(1.25))
        view.addAction(icon("fit"), "适合宽度", self.canvas.fit_width)
        view.addAction("原始比例", self.canvas.resetTransform)
        self.statusBar().addPermanentWidget(view)
        self.ocr_action = self.tools.addAction(icon("text", "#236e60"), "识别文字", self.recognize_whole)
        for bar in (self.tools, view):
            for tool in bar.findChildren(QToolButton):
                tool.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ocr_panel = OcrPanel()
        self.ocr_dock = QDockWidget("文字识别", self)
        self.ocr_dock.setMinimumWidth(300)
        self.ocr_dock.setWidget(self.ocr_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ocr_dock)
        self.ocr_dock.hide()
        self.ocr_panel.whole_requested.connect(self.recognize_whole)
        self.ocr_panel.region_requested.connect(self.ocr_region_action.trigger)
        self.ocr_panel.cancel_requested.connect(self.cancel_ocr)
        self.ocr_panel.retry_requested.connect(self.retry_ocr)
        self.canvas.ocr_requested.connect(self.recognize_region)
        self.document.changed.connect(self.update_state)
        self.document.changed.connect(self.ocr_image_changed)
        self.canvas.text_requested.connect(self.add_text)
        self.update_state()
        QTimer.singleShot(0, self.canvas.fit_width)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.tools.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly if self.width() < 1050 else
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )

    def prepare_ocr_selection(self) -> None:
        self.ocr_dock.show()
        self.ocr_panel.status.setText("在图片上拖动框选要识别的区域，不会裁剪或修改图片。")

    def recognize_whole(self) -> None:
        self.start_ocr(self.document.image)

    def recognize_region(self, rect) -> None:
        self.start_ocr(self.document.image.copy(rect))

    def retry_ocr(self, mode: str) -> None:
        if self.ocr_input is not None:
            self.start_ocr(self.ocr_input, mode=mode)

    def start_ocr(self, image: QImage, *, mode: str = "auto") -> None:
        self.ocr_dock.show()
        if self.ocr_worker is not None:
            return
        if self.ocr_panel.text.document().isModified():
            answer = QMessageBox.question(self, "保留修改", "识别成功后会替换手动修改的文字。继续吗？",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                          QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.ocr_idle.stop()
        self.ocr_snapshot = self.document.image
        self.ocr_input = image
        self.ocr_cancelled = False
        self.ocr_worker = OcrWorker(image, mode=mode, reader=self.ocr_reader)
        self.ocr_panel.set_busy(True)
        self.ocr_action.setEnabled(False)
        self.ocr_region_action.setEnabled(False)
        self.ocr_panel.status.setText("正在调用 Windows 识别…" if mode == "windows" else "正在加载本机识别模型…")
        self.ocr_worker.progress.connect(self.ocr_progress)
        self.ocr_worker.recognized.connect(self.on_recognized)
        self.ocr_worker.failed.connect(self.ocr_failed)
        self.ocr_worker.finished.connect(self.ocr_finished)
        self.ocr_worker.start()

    def ocr_progress(self, message: str) -> None:
        if not self.ocr_cancelled:
            self.ocr_panel.status.setText(message)

    def ocr_failed(self, message: str) -> None:
        if not self.ocr_cancelled:
            suffix = " 已保留原有文字。" if self.ocr_panel.text.toPlainText() else ""
            self.ocr_panel.status.setText(message + suffix)

    def on_recognized(self, text: str, language: str) -> None:
        worker = self.ocr_worker
        if self.ocr_cancelled or worker is None:
            return
        if not text.strip():
            self.ocr_failed("没有读到文字，可试试增强重识或重新框选。")
            return
        if worker.engine == "Windows":
            engine = "Windows 备用识别" if worker.mode == "auto" else "Windows 识别"
            source = f"{engine} · {language}"
        else:
            source = "PP-OCRv6 · 已增强" if worker.enhanced else "PP-OCRv6 · 本机识别"
        self.ocr_panel.show_result(text, source)
        self.ocr_panel.text.document().setModified(False)
        note = "部分文字置信度较低，请核对原图。" if worker.uncertain else "请核对数字和专有名词。"
        if worker.corrected_characters:
            note = f"已合并 {worker.corrected_characters} 处单人旁拆字，请核对。"
        if self.document.image != self.ocr_snapshot:
            note = "图片已修改，结果来自识别开始时的画面。"
        self.ocr_panel.status.setText(f"{source}\n{note}")

    def ocr_image_changed(self) -> None:
        self.ocr_input = None
        self.ocr_panel.set_retry_available(False)
        if self.ocr_panel.text.toPlainText():
            self.ocr_panel.status.setText("图片已修改，右侧保留上次结果，可重新识别。")

    def ocr_finished(self) -> None:
        worker = self.ocr_worker
        self.ocr_worker = None
        if worker is not None:
            worker.deleteLater()
        self.ocr_snapshot = None
        if self.ocr_cancelled:
            self.ocr_panel.status.setText("已取消识别，原有文字未变。")
        self.ocr_panel.set_busy(False)
        self.ocr_panel.set_retry_available(self.ocr_input is not None)
        self.ocr_action.setEnabled(True)
        self.ocr_region_action.setEnabled(True)
        self.ocr_idle.start()

    def cancel_ocr(self) -> None:
        if self.ocr_worker is not None:
            self.ocr_cancelled = True
            self.ocr_worker.requestInterruption()
            self.ocr_panel.status.setText("正在取消识别…")

    def stop_ocr(self) -> None:
        self.ocr_idle.stop()
        if self.ocr_worker is not None:
            self.cancel_ocr()
            self.ocr_worker.wait()
        self.ocr_reader.close()

    def update_state(self) -> None:
        document = self.document
        self.undo_action.setEnabled(bool(document.undo_images))
        self.redo_action.setEnabled(bool(document.redo_images))
        self.setWindowTitle("奶图 — 图片编辑" + (" *" if document.dirty else ""))
        dimensions = f"{document.image.width()} × {document.image.height()} 像素"
        self.header.set_context(dimensions + ("    ·    有未保存的修改" if document.dirty else "    ·    保存时生成副本"))
        self.statusBar().showMessage("拖动裁剪或标注，滚轮浏览长图")

    def choose_color(self) -> None:
        color = QColorDialog.getColor(self.canvas.color, self, "选择标注颜色")
        if color.isValid():
            self.canvas.color = color
            self.color_action.setIcon(icon("record", color.name()))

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
        self.statusBar().showMessage(f"新图片已加入贴图栏：{record.file_path}")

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
