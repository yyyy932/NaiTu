"""Playback and non-destructive MP4 trimming."""

from pathlib import Path
from tempfile import TemporaryDirectory

from snapfloat.services.video_edits import Edit, render_arguments
from snapfloat.ui.video_region import RegionPicker
from uuid import uuid4

from PySide6.QtCore import QProcess, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QSlider,
)
from PySide6.QtCore import Qt

from snapfloat.services.recording_service import ffmpeg_path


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
        self.resize(820, 560)
        layout = QVBoxLayout(self)
        video = QVideoWidget(self)
        layout.addWidget(video, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(video)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        layout.addWidget(self.seek)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.seek.setValue)
        row = QHBoxLayout()
        layout.addLayout(row)
        play = QPushButton("播放／暂停")
        play.clicked.connect(self.toggle_play)
        row.addWidget(play)
        self.start = QDoubleSpinBox()
        self.end = QDoubleSpinBox()
        for label, control in (("开始", self.start), ("结束", self.end)):
            control.setDecimals(3)
            control.setMaximum(0)
            control.setSuffix(" 秒")
            row.addWidget(QLabel(label))
            row.addWidget(control)
            mark = QPushButton("取播放位置")
            mark.clicked.connect(lambda checked=False, field=control:
                                 field.setValue(self.player.position() / 1000))
            row.addWidget(mark)
        self.export_button = QPushButton("导出新视频")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export)
        row.addWidget(self.export_button)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for title, kind, speed in (("删除选段", "delete", 1), ("2 倍速", "speed", 2),
                                   ("4 倍速", "speed", 4), ("选段静音", "mute", 1),
                                   ("裁剪全片画面", "crop", 1), ("选段打码", "mask", 1)):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, k=kind, v=speed: self.add_edit(k, v))
            actions.addWidget(button)
        undo = QPushButton("撤销上一步")
        undo.clicked.connect(self.undo)
        actions.addWidget(undo)
        preview = QPushButton("预览成片")
        preview.clicked.connect(lambda: self.export(preview=True))
        actions.addWidget(preview)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.status = QLabel("正在加载视频…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.process = QProcess(self)
        self.process.finished.connect(self.export_finished)
        self.process.errorOccurred.connect(self.export_error)
        self.player.durationChanged.connect(self.set_duration)
        self.player.errorOccurred.connect(lambda error, message: self.status.setText(message))
        self.player.setSource(QUrl.fromLocalFile(str(source)))

    def toggle_play(self):
        if self.player.isPlaying():
            self.player.pause()
        else:
            if self.player.position() < self.start.value() * 1000 or self.player.position() >= self.end.value() * 1000:
                self.player.setPosition(round(self.start.value() * 1000))
            self.player.play()

    def set_duration(self, milliseconds):
        self.seek.setMaximum(milliseconds)
        for control in (self.start, self.end):
            control.setMaximum(milliseconds / 1000)
        self.end.setValue(milliseconds / 1000)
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
        self.status.setText("操作按原片时间记录。预览成片可查看合并效果。" if self.edits
                            else "设置要保留的起止时间，再导出 MP4。")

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
        self.export_button.setEnabled(False)
        self.status.setText("正在导出…")
        self.process.start(str(executable), args)

    def export_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.status.setText("无法启动视频编码器。")
            self.export_button.setEnabled(True)

    def export_finished(self, code, exit_status):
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
            dialog.resize(760, 480)
            screen = QVideoWidget(dialog)
            layout = QVBoxLayout(dialog)
            layout.addWidget(screen)
            player = QMediaPlayer(dialog)
            sound = QAudioOutput(dialog)
            player.setAudioOutput(sound)
            player.setVideoOutput(screen)
            play = QPushButton("播放／暂停")
            play.clicked.connect(lambda: player.pause() if player.isPlaying() else player.play())
            layout.addWidget(play)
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
