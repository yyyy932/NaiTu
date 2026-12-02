"""Stable-frame sampling and downward scrolling screenshot stitching."""

from threading import Event
from pathlib import Path
from time import monotonic

import mss
from PIL import Image, ImageChops, ImageStat
from PySide6.QtCore import QThread, Signal
from snapfloat.storage.storage_service import StorageService
from snapfloat.config import (
    LONG_CAPTURE_SAMPLE_SECONDS, LONG_CAPTURE_MAX_HEIGHT, LONG_CAPTURE_MAX_PIXELS,
    LONG_CAPTURE_STABLE_SAMPLES,
    LONG_CAPTURE_NO_MOVEMENT_TIMEOUT_SECONDS,
)


class ScrollStitcher:
    """Append overlapping downward scrolls; reject ambiguous or unrelated frames."""

    def __init__(self, first: Image.Image) -> None:
        self.limit = min(LONG_CAPTURE_MAX_HEIGHT, LONG_CAPTURE_MAX_PIXELS // first.width)
        if first.height > self.limit:
            raise ValueError("选区过大，请缩小长截图区域。")
        self.frames = [first.copy()]
        self.last = first.copy()
        self.height = first.height
        self.last_signature = self.signature(first)
        self.last_match = first.resize((24, first.height)).convert("L")

    @staticmethod
    def signature(image: Image.Image) -> Image.Image:
        width, height = image.size
        return image.resize((24, min(120, max(16, height // 4)))).convert("L")

    def append(self, frame: Image.Image) -> bool:
        """Return False on missing overlap; unchanged frames are accepted without growth."""
        if frame.size != self.last.size:
            return False
        previous, current = self.last_signature, self.signature(frame)
        if ImageStat.Stat(ImageChops.difference(previous, current)).mean[0] < 1.5:
            return True
        height = previous.height
        scores = []
        for offset in range(1, height * 3 // 4):
            before = previous.crop((0, offset, 24, height))
            after = current.crop((0, 0, 24, height - offset))
            score = ImageStat.Stat(ImageChops.difference(before, after)).mean[0]
            scores.append((score, offset))
        score, offset = min(scores)
        if ImageStat.Stat(previous).stddev[0] < 4:
            return False
        # Reject repeated patterns that offer equally plausible distant alignments.
        if any(other <= score + 0.2 and abs(shift - offset) > 4
               for other, shift in scores):
            return False
        estimate = round(offset * frame.height / height)
        # Refine at native vertical resolution to avoid accumulating seam errors.
        old = self.last_match
        new = frame.resize((24, frame.height)).convert("L")
        radius = max(5, (frame.height + height - 1) // height + 1)
        candidates = range(max(1, estimate - radius), min(frame.height - 1, estimate + radius) + 1)
        shift = min(candidates, key=lambda y: ImageStat.Stat(ImageChops.difference(
            old.crop((0, y, 24, frame.height)),
            new.crop((0, 0, 24, frame.height - y)))).mean[0])
        error = ImageStat.Stat(ImageChops.difference(
            old.crop((0, shift, 24, frame.height)),
            new.crop((0, 0, 24, frame.height - shift)))).mean[0]
        if error > 6:
            return False
        available = min(shift, self.limit - self.height)
        if available <= 0:
            return True
        self.frames.append(frame.crop((0, frame.height - shift, frame.width,
                                       frame.height - shift + available)))
        self.last = frame.copy()
        self.last_signature = current
        self.last_match = new
        self.height += available
        return True

    def result(self) -> Image.Image:
        """Assemble once at completion to avoid repeatedly copying the entire image."""
        output = Image.new("RGB", (self.last.width, self.height))
        top = 0
        for frame in self.frames:
            output.paste(frame, (0, top))
            top += frame.height
        return output


class LongCaptureWorker(QThread):
    """Capture only stable frames, with all pixel matching off the GUI thread."""

    completed = Signal(object, str)
    failed = Signal(str)
    progress = Signal(int, int)
    scroll_status = Signal(str)

    def __init__(self, bounds: dict[str, int], data_directory: Path,
                 image_directory: Path, max_items: int) -> None:
        super().__init__()
        self.bounds = bounds
        self.storage_options = (data_directory, max_items, image_directory)
        self.finish_requested = Event()
        self.scroll_guard = None

    def run(self) -> None:
        stitcher = None
        warning = ""
        try:
            with mss.MSS() as capture:
                def grab() -> Image.Image:
                    shot = capture.grab(self.bounds)
                    return Image.frombytes("RGB", shot.size, shot.rgb)

                previous = grab()
                stitcher = ScrollStitcher(previous)
                self.progress.emit(stitcher.height, stitcher.limit)
                unmatched = 0
                stable_samples = 0
                generation = self.scroll_guard.sample_generation() if self.scroll_guard else 0
                previous_signature = stitcher.signature(previous)
                movement_seen = False
                while not self.isInterruptionRequested():
                    if stitcher.height >= stitcher.limit:
                        warning = f"已达到本次长截图上限 {stitcher.limit:,} 像素，已自动结束。"
                        break
                    finishing = self.finish_requested.wait(LONG_CAPTURE_SAMPLE_SECONDS)
                    sample_generation = self.scroll_guard.sample_generation() if self.scroll_guard else 0
                    if generation != sample_generation:
                        stable_samples = 0
                        movement_seen = False
                        generation = sample_generation
                    frame = grab()
                    current_signature = stitcher.signature(frame)
                    delta = ImageChops.difference(previous_signature, current_signature)
                    difference = ImageStat.Stat(delta).mean[0]
                    stable = difference < 0.8 and delta.getextrema()[1] < 18
                    movement_seen = movement_seen or not stable
                    stable_samples = stable_samples + 1 if stable else 0
                    # A delayed page must not unlock merely because it has not begun moving.
                    may_resume = (not self.scroll_guard or generation == 0 or movement_seen or
                                  monotonic() - self.scroll_guard.last_scroll_time >=
                                  LONG_CAPTURE_NO_MOVEMENT_TIMEOUT_SECONDS)
                    if stable_samples >= LONG_CAPTURE_STABLE_SAMPLES and may_resume:
                        if stitcher.append(frame):
                            unmatched = 0
                            if self.scroll_guard:
                                self.scroll_guard.complete_sample(generation, True, monotonic())
                            self.progress.emit(stitcher.height, stitcher.limit)
                        else:
                            unmatched += 1
                            if self.scroll_guard:
                                self.scroll_guard.complete_sample(generation, False, monotonic())
                    elif self.scroll_guard:
                        self.scroll_guard.loading()
                    previous = frame
                    previous_signature = current_signature
                    if finishing:
                        if stable_samples < LONG_CAPTURE_STABLE_SAMPLES or unmatched:
                            warning = "结束时画面仍在滚动或无法衔接，已保存成功拼接的部分。"
                        break
        except Exception as exc:
            if stitcher is None:
                self.failed.emit(str(exc))
                return
            warning = f"长截图提前结束：{exc}"
        if stitcher is not None and not self.isInterruptionRequested():
            try:
                with StorageService(*self.storage_options) as storage:
                    record = storage.add_image(stitcher.result())
                self.completed.emit(record, warning)
            except Exception as exc:
                self.failed.emit(str(exc))
