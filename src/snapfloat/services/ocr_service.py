"""Offline Windows OCR in an isolated cancellable process; no third-party engine."""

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

    def __init__(self, image: QImage) -> None:
        super().__init__()
        self.image = image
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
