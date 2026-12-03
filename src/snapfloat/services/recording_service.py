"""Background MP4 recording with default-speaker WASAPI loopback, never microphone."""

from datetime import datetime
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from time import monotonic
from uuid import uuid4
import subprocess
import sys

from PySide6.QtCore import QThread, Signal


class AudioPacketTimeline:
    """Place consecutive WASAPI packets by sample count despite timestamp jitter."""

    def __init__(self, clock: float, rate: int) -> None:
        self.clock = clock
        self.rate = rate
        self.next_frame = 0
        self.previous_packet_end: float | None = None

    def place(self, timestamp: float, frames: int) -> int:
        if self.previous_packet_end is None:
            position = max(0, round((timestamp - self.clock) * self.rate))
        else:
            gap = timestamp - self.previous_packet_end
            # A device timestamp can vary by a few milliseconds between contiguous packets.
            missing_frames = round(gap * self.rate) if gap > 0.012 else 0
            position = self.next_frame + missing_frames
        self.next_frame = position + frames
        self.previous_packet_end = timestamp + frames / self.rate
        return position


def ffmpeg_path() -> Path:
    if getattr(sys, "frozen", False):
        binaries = list((Path(sys._MEIPASS) / "snapfloat/bin").glob("ffmpeg*.exe"))
        if not binaries:
            raise RuntimeError("安装目录缺少 FFmpeg 编码器，请完整解压发布包。")
        return binaries[0]
    import imageio_ffmpeg
    return Path(imageio_ffmpeg.get_ffmpeg_exe())


def recording_command(bounds: dict[str, int], rate: int, channels: int, target: Path) -> list[str]:
    """Use real-time desktop timestamps and PCM input, then encode H264/AAC."""
    return [str(ffmpeg_path()), "-hide_banner", "-y", "-loglevel", "warning",
            "-thread_queue_size", "512", "-f", "gdigrab", "-framerate", "30",
            "-draw_mouse", "1", "-offset_x", str(bounds['left']), "-offset_y", str(bounds['top']),
            "-video_size", f"{bounds['width']}x{bounds['height']}", "-i", "desktop",
            "-thread_queue_size", "512", "-probesize", "32", "-analyzeduration", "0",
            "-f", "s16le", "-ar", str(rate), "-ac", str(channels), "-i", "pipe:0",
            "-map", "0:v:0", "-map", "1:a:0", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
            "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-shortest", "-shortest_buf_duration", "0.5",
            "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(target)]


class RecordingWorker(QThread):
    """Stream loopback packets to FFmpeg, filling silence on the same elapsed timeline."""

    started_recording = Signal(str)
    saved = Signal(str)
    failed = Signal(str)

    def __init__(self, bounds: dict[str, int], directory: Path) -> None:
        super().__init__()
        self.bounds = dict(bounds)
        self.directory = directory
        self.stop_requested = Event()
        self.output: Path | None = None
        self.stop_time: float | None = None
        self.recording_start = 0.0

    def request_stop(self) -> None:
        if self.stop_time is None:
            self.stop_time = monotonic()
        self.stop_requested.set()

    def run(self) -> None:
        audio = stream = process = None
        partial = log = None
        try:
            import pyaudiowpatch as pa
            if sys.platform != "win32":
                raise RuntimeError("录屏目前仅支持 Windows。")
            if self.bounds['width'] < 2 or self.bounds['height'] < 2:
                raise ValueError("录屏区域过小。")
            self.directory.mkdir(parents=True, exist_ok=True)
            name = datetime.now().strftime("奶图录屏-%Y%m%d-%H%M%S-") + uuid4().hex[:6]
            self.output = self.directory / f"{name}.mp4"
            partial = self.directory / f"{name}.recording.mp4"
            log = self.directory / f"{name}.log"
            audio = pa.PyAudio()
            device = audio.get_default_wasapi_loopback()
            if not device.get("isLoopbackDevice"):
                raise RuntimeError("找不到电脑声音回环设备，不会改用麦克风。")
            rate, channels = int(device['defaultSampleRate']), int(device['maxInputChannels'])
            if rate <= 0 or channels < 1:
                raise RuntimeError("系统扬声器的采集格式不可用。")
            queue: Queue = Queue(maxsize=256)
            overflow = Event()

            def callback(data, frame_count, timing, status):
                try:
                    queue.put_nowait((data, timing['input_buffer_adc_time']))
                    if status & pa.paInputOverflow:
                        overflow.set()
                except Full:
                    overflow.set()
                return None, pa.paContinue

            stream = audio.open(format=pa.paInt16, channels=channels, rate=rate,
                                input=True, input_device_index=device['index'],
                                frames_per_buffer=max(128, rate // 50), start=False,
                                stream_callback=callback)
            with log.open("wb") as errors:
                process = subprocess.Popen(recording_command(self.bounds, rate, channels, partial),
                                           stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                           stderr=errors, creationflags=subprocess.CREATE_NO_WINDOW)
                clock = stream.get_time()
                timeline = AudioPacketTimeline(clock, rate)
                start = monotonic()
                self.recording_start = start
                stream.start_stream()
                self.started_recording.emit(device['name'])
                written = 0
                frame_bytes = channels * 2

                def write_silence(frames: int) -> None:
                    nonlocal written
                    while frames > 0:
                        count = min(frames, rate // 10)
                        process.stdin.write(bytes(count * frame_bytes))
                        frames -= count
                        written += count

                while not self.stop_requested.is_set():
                    if process.poll() is not None:
                        raise RuntimeError("视频编码器提前退出。")
                    if not stream.is_active():
                        raise RuntimeError("系统声音采集已断开，请检查扬声器设备后重新录制。")
                    if overflow.is_set():
                        raise RuntimeError("声音采集缓冲区溢出，已停止以避免继续丢失声音。")
                    try:
                        data, timestamp = queue.get(timeout=0.03)
                        if abs(timestamp - clock - (monotonic() - start)) > 3:
                            raise RuntimeError("系统声音时钟发生跳变，请结束其他音频设备操作后重试。")
                        position = timeline.place(timestamp, len(data) // frame_bytes)
                        if position > written:
                            write_silence(position - written)
                        skip = max(0, written - position)
                        data = data[skip * frame_bytes:]
                        if data:
                            process.stdin.write(data)
                            written += len(data) // frame_bytes
                    except Empty:
                        # Silent WASAPI endpoints need not deliver packets; still keep MP4 moving.
                        due = int(max(0, monotonic() - start - 0.12) * rate)
                        if due > written:
                            write_silence(due - written)
                stop_time = self.stop_time or monotonic()
                stream.stop_stream()
                final_samples = int(max(0.2, stop_time - start) * rate)
                while True:
                    try:
                        data, timestamp = queue.get_nowait()
                    except Empty:
                        break
                    position = timeline.place(timestamp, len(data) // frame_bytes)
                    if position > written:
                        write_silence(max(0, min(position, final_samples) - written))
                    data = data[max(0, written - position) * frame_bytes:]
                    data = data[:max(0, final_samples - written) * frame_bytes]
                    if data:
                        process.stdin.write(data)
                        written += len(data) // frame_bytes
                if written < final_samples:
                    write_silence(final_samples - written)
                process.stdin.close()
                if process.wait(timeout=25) != 0:
                    raise RuntimeError("视频编码或文件写入失败。")
            if not partial.is_file() or partial.stat().st_size < 1024:
                raise RuntimeError("录制文件为空，请重试。")
            partial.replace(self.output)
            log.unlink(missing_ok=True)
            self.saved.emit(str(self.output))
        except Exception as exc:
            hint = f"\n诊断日志：{log}" if log and log.exists() else ""
            recovery = f"\n未完成视频已保留：{partial}" if partial and partial.exists() else ""
            self.failed.emit(f"录屏失败：{exc}{hint}{recovery}")
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
            if audio is not None:
                audio.terminate()
