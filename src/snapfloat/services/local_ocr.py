"""Naiwa's offline PP-OCRv6 runtime and cancellable, in-memory tile transport."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from PySide6.QtCore import QBuffer, QIODevice


def engine_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(__file__).resolve().parents[1] / "ocr_engine"
    return Path(os.environ.get("NAITU_OCR_ENGINE", r"D:\灵动岛\奶娃灵动岛-2.9.2\engine"))


class LocalOcrError(RuntimeError):
    pass


class LocalReader:
    """A single-user session. The editor closes it after an idle period."""

    def __init__(self):
        self.process = None

    def start(self):
        if self.process is not None:
            if self.process.poll() is None:
                return
            self.close()
        root = engine_directory()
        python = root / "python.exe"
        if not python.is_file() or not (root / "photo_ocr.py").is_file():
            raise LocalOcrError("未安装本机增强识别引擎。")
        script = Path(__file__).with_name("ocr_bridge.py").resolve()
        try:
            self.process = subprocess.Popen(
                [str(python), "-I", "-B", str(script)], cwd=root,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as exc:
            raise LocalOcrError("本机识别引擎未能启动。") from exc

    def close(self):
        proc, self.process = self.process, None
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()

    def read(self, tile, enhanced, cancelled):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not tile.save(buffer, "PNG"):
            raise LocalOcrError("无法准备本机识别图片。")
        data = bytes(buffer.data())
        proc = self.process

        def exchange():
            proc.stdin.write(f"{len(data)} {int(enhanced)}\n".encode("ascii"))
            proc.stdin.write(data)
            proc.stdin.flush()
            return proc.stdout.readline()

        # Both writing a large tile and waiting for model startup can block on Windows.
        with ThreadPoolExecutor(max_workers=1) as io:
            pending = io.submit(exchange)
            deadline = monotonic() + 45
            while not pending.done():
                if cancelled():
                    self.close()
                    return None
                if monotonic() > deadline:
                    self.close()
                    raise LocalOcrError("本机识别超时。")
                try:
                    pending.result(timeout=0.08)
                except TimeoutError:
                    continue
                except (OSError, ValueError):
                    break
            try:
                reply = json.loads(pending.result())
                if not isinstance(reply.get("lines"), list) or "enhanced" not in reply:
                    raise ValueError("Invalid local OCR response")
                return reply
            except (OSError, ValueError, AttributeError) as exc:
                raise LocalOcrError("本机识别进程未返回有效结果。") from exc


def arrange_lines(lines):
    """Sort by row and column, preserving line breaks in code and repeated text in tables."""
    rows = []
    for y, x, height, text, score in sorted(lines):
        if not rows or y - rows[-1][0][0] > 0.46 * min(height, rows[-1][0][2]):
            rows.append([])
        rows[-1].append((y, x, height, text, score))
    return "\n".join(" ".join(item[3] for item in sorted(row, key=lambda item: item[1]))
                     for row in rows)
