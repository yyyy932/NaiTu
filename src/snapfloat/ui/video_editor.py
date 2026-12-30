"""Playback and non-destructive MP4 trimming."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from PySide6.QtCore import QProcess, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog, QDoubleSpinBox, QHBoxLayout, QScrollArea, QSlider, QStyle, QStyleOptionSlider,
    QVBoxLayout, QFrame,
)

from snapfloat.services.recording_service import ffmpeg_path
from snapfloat.ui.studio import STYLE, StudioHeader, button, label, style_spinbox
from snapfloat.services.video_edits import Edit, render_arguments
from snapfloat.ui.video_region import RegionPicker
from snapfloat.ui.visuals import icon


def _timecode(ms: int) -> str:
    seconds, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    prefix = f"{hours:02d}:" if hours else ""
    return f"{prefix}{minutes:02d}:{seconds:02d}.{fraction // 100}"


class Timeline(QSlider):
    """Paint the selected interval under the native seek handle."""

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setAccessibleName("播放位置")
        self.setFixedHeight(28)
        self.setRange(0, 0)
        self.start_ms = self.end_ms = 0
        self.setStyleSheet("""
            QSlider::groove:horizontal { height: 6px; background: transparent; }
            QSlider::handle:horizontal { background: #273832; width: 14px;
                border: 2px solid white; border-radius: 9px; margin: -6px 0; }
            QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { background: #167762; }
        """)

    def paintEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                             QStyle.SubControl.SC_SliderHandle, self)
        span = self.width() - handle.width()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#e3e7e1"))
            painter.drawRoundedRect(0, 11, self.width(), 6, 3, 3)
            if self.maximum() and self.end_ms > self.start_ms:
                left, right = (handle.width() // 2 + QStyle.sliderPositionFromValue(
                    0, self.maximum(), value, span) for value in (self.start_ms, self.end_ms))
                painter.setBrush(QColor("#f2c44c"))
                painter.drawRoundedRect(left, 11, max(1, right - left), 6, 3, 3)
                for x in (left, right):
                    painter.drawRoundedRect(x - 2, 6, 4, 16, 2, 2)
        super().paintEvent(event)


def trim_arguments(source: Path, start: float, end: float, output: Path) -> list[str]:
    if not 0 <= start < end:
        raise ValueError("结束时间须晚于开始时间。")
    return ["-nostdin", "-v", "error", "-n", "-ss", f"{start:.3f}", "-i", str(source),
            "-t", f"{end-start:.3f}", "-map", "0:v:0", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
            "-movflags", "+faststart", str(output)]


class VideoEditor(QDialog):
    exported = Signal(Path)

    def __init__(self, source: Path, parent=None):
        super().__init__(parent)
        self.edits = []
        self.preview_directory = TemporaryDirectory()
        self.source = source
        self.setWindowTitle("奶图 — 视频剪辑")
        self.setObjectName("moviePage")
        self.setStyleSheet(STYLE)
        self.resize(968, 694)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header = StudioHeader("video", "视频剪辑", source.name)
        layout.addWidget(self.header)
        self.preview_button = button("预览成片", "play")
        self.preview_button.clicked.connect(lambda: self.export(preview=True))
        self.header.row.addWidget(self.preview_button)
        self.export_button = button("导出新视频", "save", "primary")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export)
        self.header.row.addWidget(self.export_button)
        video = QVideoWidget(self)
        video.setMinimumHeight(100)
        layout.addWidget(video, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(video)
        self.player.playbackStateChanged.connect(self._play_state)

        controls = QVBoxLayout()
        controls.setContentsMargins(20, 12, 20, 13)
        controls.setSpacing(11)
        layout.addLayout(controls)
        playback = QHBoxLayout()
        playback.setSpacing(12)
        self.play_button = button("播放", "play", "dark")
        self.play_button.clicked.connect(self.toggle_play)
        playback.addWidget(self.play_button)
        self.clock = label(_timecode(0), "time")
        playback.addWidget(self.clock)
        self.seek = Timeline()
        playback.addWidget(self.seek, 1)
        self.total = label(_timecode(0), "time")
        playback.addWidget(self.total)
        controls.addLayout(playback)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.seek.setValue)
        self.player.positionChanged.connect(lambda ms: self.clock.setText(_timecode(ms)))

        row = QHBoxLayout()
        row.setSpacing(9)
        self.start = QDoubleSpinBox()
        self.end = QDoubleSpinBox()
        for title, control in (("开始", self.start), ("结束", self.end)):
            style_spinbox(control, "point")
            control.setAccessibleName(f"选段{title}时间")
            control.setDecimals(3)
            control.setMaximum(0)
            control.setSuffix(" 秒")
            control.setMinimumSize(116, 36)
            control.valueChanged.connect(self._selection)
            row.addWidget(label(title, "detail"))
            row.addWidget(control)
            mark = button("取播放位置")
            mark.setAccessibleName(f"用播放位置设置{title}时间")
            mark.setToolTip(mark.accessibleName())
            mark.clicked.connect(lambda checked=False, field=control:
                                 field.setValue(self.player.position() / 1000))
            row.addWidget(mark)
            row.addSpacing(12)
        row.addStretch()
        self.length = label("", "detail")
        row.addWidget(self.length)
        controls.addLayout(row)
        divider = QFrame()
        divider.setObjectName("rule")
        divider.setFixedHeight(1)
        controls.addWidget(divider)

        actions = QHBoxLayout()
        actions.setSpacing(7)
        for title, glyph, kind, speed in (
            ("删除选段", "cut", "delete", 1), ("2 倍速", "speed", "speed", 2),
            ("4 倍速", "speed", "speed", 4), ("选段静音", "mute", "mute", 1),
            ("裁剪全片画面", "crop", "crop", 1), ("选段打码", "mosaic", "mask", 1),
        ):
            action = button(title, glyph, "danger" if kind == "delete" else "normal")
            action.clicked.connect(lambda checked=False, k=kind, v=speed: self.add_edit(k, v))
            actions.addWidget(action)
        actions.addStretch()
        self.undo_button = button("撤销上一步", "undo", "flat")
        self.undo_button.clicked.connect(self.undo)
        self.undo_button.setEnabled(False)
        actions.addWidget(self.undo_button)
        controls.addLayout(actions)

        self.summary = label("", "detail")
        self.summary.setWordWrap(True)
        self.summary_area = QScrollArea()
        self.summary_area.setWidgetResizable(True)
        self.summary_area.setFrameShape(QFrame.Shape.NoFrame)
        self.summary_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.summary_area.setWidget(self.summary)
        self.summary_area.viewport().setAutoFillBackground(False)
        self.summary.setAutoFillBackground(False)
        self.summary_area.hide()
        controls.addWidget(self.summary_area)
        self.status = label("正在加载视频…")
        self.status.setWordWrap(True)
        controls.addWidget(self.status)
        self.process = QProcess(self)
        self.process.finished.connect(self.export_finished)
        self.process.errorOccurred.connect(self.export_error)
        self.player.durationChanged.connect(self.set_duration)
        self.player.errorOccurred.connect(lambda error, message: self.status.setText(message))
        self.player.setSource(QUrl.fromLocalFile(str(source)))

    def _play_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText("暂停" if playing else "播放")
        self.play_button.setIcon(icon("pause" if playing else "play", "#ffffff"))

    def _selection(self):
        self.seek.start_ms = round(1000 * self.start.value())
        self.seek.end_ms = round(1000 * self.end.value())
        self.seek.update()
        span = self.seek.end_ms - self.seek.start_ms
        self.length.setText(f"选段  {span / 1000:.3f} 秒" if span > 0 else "请选择有效时间段")

    def toggle_play(self):
        if self.player.isPlaying():
            self.player.pause()
        else:
            if self.player.position() < self.start.value() * 1000 or self.player.position() >= self.end.value() * 1000:
                self.player.setPosition(round(self.start.value() * 1000))
            self.player.play()

    def set_duration(self, milliseconds):
        self.seek.setMaximum(milliseconds)
        self.total.setText(_timecode(milliseconds))
        for control in (self.start, self.end):
            control.setMaximum(milliseconds / 1000)
        self.end.setValue(milliseconds / 1000)
        self._selection()
        self.export_button.setEnabled(milliseconds > 0)
        self.status.setText("设置要保留的起止时间，再导出 MP4。")

    def add_edit(self, kind, speed):
        duration = self.player.duration() / 1000
        start, end = (0, duration) if kind == "crop" else (self.start.value(), self.end.value())
        if start >= end:
            self.status.setText("请先选择有效的时间段。")
            return
        box = None
        if kind in ("crop", "mask"):
            self.player.pause()
            image = self.player.videoSink().videoFrame().toImage()
            if image.isNull():
                self.status.setText("请先播放到要框选的画面。")
                return
            picker = RegionPicker(image, self)
            if not picker.exec():
                return
            box = picker.box
        self.edits.append(Edit(kind, start, end, speed, box))
        self.show_edits()

    def undo(self):
        if self.edits:
            self.edits.pop()
        self.show_edits()

    def show_edits(self):
        labels = {"delete": "删除", "mute": "静音", "crop": "裁剪", "mask": "打码"}
        self.summary.setText("　".join(
            f"{e.start:g}–{e.end:g}s {labels.get(e.kind, str(e.speed) + '倍速')}"
            for e in self.edits))
        self.undo_button.setEnabled(bool(self.edits))
        self.summary_area.setVisible(bool(self.edits))
        self._fit_summary()
        self.status.setText("操作按原片时间记录。预览成片可查看合并效果。" if self.edits
                            else "设置要保留的起止时间，再导出 MP4。")

    def _fit_summary(self):
        height = self.summary.heightForWidth(max(1, self.width() - 60))
        self.summary.setMinimumHeight(max(20, height))
        self.summary_area.setFixedHeight(min(64, max(22, height + 3)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.edits:
            self._fit_summary()

    def export(self, checked=False, *, preview=False):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return
        self.output = self.source.with_name(f"{self.source.stem}-剪辑-{uuid4().hex[:6]}.mp4")
        self.previewing = preview
        if preview:
            self.output = Path(self.preview_directory.name) / self.output.name
        self.partial = self.output.with_suffix(".partial.mp4")
        try:
            if self.edits:
                args = render_arguments(self.source, self.partial, self.player.duration() / 1000,
                                        self.edits, self.player.hasAudio())
            else:
                args = trim_arguments(self.source, self.start.value(), self.end.value(), self.partial)
            executable = ffmpeg_path()
        except (ValueError, RuntimeError, OSError) as exc:
            self.status.setText(str(exc))
            return
        self.player.pause()
        self.preview_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.status.setText("正在导出…")
        self.process.start(str(executable), args)

    def export_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.status.setText("无法启动视频编码器。")
            self.export_button.setEnabled(True)
            self.preview_button.setEnabled(True)

    def export_finished(self, code, exit_status):
        self.preview_button.setEnabled(True)
        self.export_button.setEnabled(True)
        try:
            if code or exit_status != QProcess.ExitStatus.NormalExit or self.partial.stat().st_size == 0:
                error = bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
                raise OSError(error or "视频导出失败。")
            self.partial.rename(self.output)
        except OSError as exc:
            self.partial.unlink(missing_ok=True)
            self.status.setText(str(exc))
            return
        self.status.setText(f"已导出 {self.output.name}")
        if self.previewing:
            dialog = QDialog(self)
            dialog.setWindowTitle("成片预览")
            dialog.setObjectName("previewPage")
            dialog.resize(760, 480)
            screen = QVideoWidget(dialog)
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(0, 0, 0, 12)
            layout.addWidget(StudioHeader("video", "成片预览", self.source.name))
            layout.addWidget(screen, 1)
            player = QMediaPlayer(dialog)
            sound = QAudioOutput(dialog)
            player.setAudioOutput(sound)
            player.setVideoOutput(screen)
            play = button("播放／暂停", "play", "primary")
            play.clicked.connect(lambda: player.pause() if player.isPlaying() else player.play())
            layout.addWidget(play, alignment=Qt.AlignmentFlag.AlignCenter)
            player.setSource(QUrl.fromLocalFile(str(self.output)))
            player.play()
            dialog.exec()
            player.stop()
            player.setSource(QUrl())
            dialog.deleteLater()
            self.status.setText("预览结束，可继续编辑或导出。")
        else:
            self.exported.emit(self.output)

    def reject(self):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.status.setText("正在导出，请等待完成。")
            return
        self.player.stop()
        self.player.setSource(QUrl())
        super().reject()
