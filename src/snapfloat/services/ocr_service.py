"""Local RapidOCR with an isolated Windows OCR fallback."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic

from PySide6.QtCore import QRect, QThread, Signal, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from snapfloat.services.ocr_text import prepare_text
from snapfloat.services.local_ocr import LocalOcrError, LocalReader, arrange_lines


class OcrError(RuntimeError):
    """Recognition is unavailable or failed."""


def tile_regions(width: int, height: int) -> list[tuple[QRect, int, int]]:
    """Partition a long image into overlapping tiles with disjoint line ownership."""
    result = []
    for core_top in range(0, height, 1800):
        core_bottom = min(height, core_top + 1800)
        top = max(0, core_top - 120)
        bottom = min(height, core_bottom + 120)
        result.append((QRect(0, top, width, bottom - top), core_top, core_bottom))
    return result


class OcrWorker(QThread):
    recognized = Signal(str, str)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, image: QImage, *, mode: str = "auto", reader: LocalReader | None = None) -> None:
        super().__init__()
        if mode not in ("auto", "enhance", "windows"):
            raise ValueError(mode)
        self.image = image
        self.mode = mode
        self.reader = reader
        self.engine = ""
        self.uncertain = False
        self.enhanced = False
        self.corrected_characters = 0

    def run(self) -> None:
        try:
            text, language = self.recognize()
            if not self.isInterruptionRequested():
                self.recognized.emit(text, language)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(str(exc))

    def recognize(self) -> tuple[str, str]:
        if sys.platform != "win32":
            raise OcrError("文字识别需要 Windows 10/11 及已安装的 OCR 语言组件。")
        if self.image.isNull():
            raise OcrError("所选区域没有可读取的图片。")
        if self.isInterruptionRequested():
            return "", ""
        if self.mode != "windows":
            try:
                text = self._local()
                if self.isInterruptionRequested():
                    return "", ""
                if text.strip():
                    self.engine = "PP-OCRv6"
                    return text, self.engine
                if self.mode == "enhance":
                    raise OcrError("增强识别未读到文字。")
            except LocalOcrError as exc:
                if self.mode == "enhance":
                    raise OcrError(str(exc)) from exc
            if self.isInterruptionRequested():
                return "", ""
            self.progress.emit("本机模型未返回文字，正在使用 Windows 识别…")
        self.engine = "Windows"
        self.enhanced = self.uncertain = False
        return self._windows()

    def _local(self) -> str:
        image = self.image
        if image.width() > 2400:
            image = image.scaledToWidth(2400, Qt.TransformationMode.SmoothTransformation)
        regions = tile_regions(image.width(), image.height())
        lines = []
        reader = self.reader or LocalReader()
        try:
            reader.start()
            for i, (rect, start, end) in enumerate(regions):
                if self.isInterruptionRequested():
                    return ""
                action = "增强识别" if self.mode == "enhance" else "本机识别"
                self.progress.emit(f"{action}中    {i+1} / {len(regions)}")
                tile = QImage(rect.size(), QImage.Format.Format_RGB32)
                tile.fill(QColor("white"))
                with QPainter(tile) as painter:
                    painter.drawImage(tile.rect(), image, rect)
                result = reader.read(tile, self.mode == "enhance", self.isInterruptionRequested)
                if result is None:
                    return ""
                self.enhanced |= result["enhanced"]
                for y, x, height, text, score in result["lines"]:
                    y += rect.top()
                    if not start <= y < end:
                        continue
                    # A box close to an overlap boundary can shift by a few pixels.
                    if i and y < start + 60 and any(
                        old_y < start and abs(old_y-y) < 0.55 * height and abs(old_x-x) < height
                        and old_text == text for old_y, old_x, _, old_text, _ in lines[-12:]
                    ):
                        continue
                    self.uncertain |= score < .85
                    lines.append((y, x, height, text, score))
            return arrange_lines(lines)
        except LocalOcrError:
            reader.close()
            raise
        finally:
            if self.reader is None:
                reader.close()

    def _windows(self) -> tuple[str, str]:
        powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        if not powershell.is_file():
            raise OcrError("找不到 Windows PowerShell，无法调用系统文字识别。")
        image = self.image
        if image.width() > 2400:
            image = image.scaledToWidth(2400, Qt.TransformationMode.SmoothTransformation)
        with tempfile.TemporaryDirectory(prefix="naitu-ocr-") as folder:
            directory = Path(folder)
            tiles = []
            for index, (rect, keep_top, keep_bottom) in enumerate(tile_regions(image.width(), image.height())):
                if self.isInterruptionRequested():
                    return "", ""
                tile = QImage(rect.size(), QImage.Format.Format_RGB32)
                tile.fill(QColor("white"))
                painter = QPainter(tile)
                painter.drawImage(0, 0, image.copy(rect))
                painter.end()
                path = directory / f"tile-{index}.png"
                if not tile.save(str(path), "PNG"):
                    raise OcrError("无法准备识别图片，请检查临时目录空间。")
                tiles.append(dict(path=str(path), top=rect.top(), keep_top=keep_top, keep_bottom=keep_bottom))
            manifest, result = directory / "input.json", directory / "result.json"
            manifest.write_text(json.dumps(tiles, ensure_ascii=True), encoding="utf-8")
            command = [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                       "-File", str(Path(__file__).with_name("windows_ocr.ps1")),
                       "-ManifestPath", str(manifest), "-ResultPath", str(result)]
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                deadline = monotonic() + max(60, len(tiles) * 15)
                while process.poll() is None:
                    if self.isInterruptionRequested():
                        process.kill()
                        process.wait()
                        return "", ""
                    if monotonic() > deadline:
                        raise OcrError("文字识别超时，请框选较小区域后重试。")
                    self.msleep(80)
                if not result.is_file():
                    raise OcrError("系统未返回识别结果。请检查 Windows OCR 语言组件或脚本运行策略。")
                payload = json.loads(result.read_text(encoding="utf-8-sig"))
                if payload.get("error") or process.returncode:
                    raise OcrError("系统文字识别失败。请检查 Windows 语言设置中的 OCR 组件。\n" +
                                   str(payload.get("error", "未知错误")))
                text, self.corrected_characters = prepare_text(payload)
                return text, str(payload.get("language", ""))
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
