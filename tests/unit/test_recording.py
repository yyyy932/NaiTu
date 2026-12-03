import ctypes
from ctypes import wintypes
import math
from pathlib import Path
import re
import subprocess
import sys
import wave
from array import array

import pytest
from PySide6.QtCore import QRect, QTimer, Qt
from PySide6.QtWidgets import QLabel

from snapfloat.services.recording_controller import RecordingController, physical_bounds
from snapfloat.services.recording_service import AudioPacketTimeline, RecordingWorker, ffmpeg_path, recording_command


def test_audio_packet_timeline_preserves_samples_through_timestamp_jitter():
    timeline = AudioPacketTimeline(clock=10.0, rate=48000)
    assert timeline.place(10.100, 960) == 4800
    assert timeline.place(10.121, 960) == 5760
    assert timeline.place(10.139, 960) == 6720
    assert timeline.place(10.259, 960) == 12480
    assert timeline.place(10.280, 960) == 13440


def test_recording_command_keeps_audio_and_video_and_negative_coordinates(tmp_path):
    args = recording_command(dict(left=-1920, top=50, width=801, height=601), 48000, 2, tmp_path/'video.mp4')
    assert args[args.index('-offset_x') + 1] == '-1920'
    assert 'gdigrab' in args and 's16le' in args and 'aac' in args and 'libx264' in args
    assert 'dshow' not in args
    assert args.count('-i') == 2
    assert 'pad=ceil(iw/2)*2:ceil(ih/2)*2' in args


def test_recording_dpi_bounds():
    class Screen:
        def geometry(self): return QRect(-1000, 0, 1000, 800)
        def devicePixelRatio(self): return 1.5
    monitor = dict(left=-1500, top=0, width=1500, height=1200)
    assert physical_bounds(QRect(-900,100,400,300), Screen(), monitor) == dict(
        left=-1350, top=150, width=600, height=450)
    with pytest.raises(ValueError):
        physical_bounds(QRect(-1100,100,400,300), Screen(), monitor)


def test_fractional_dpi_full_screen_rounding():
    class Screen:
        def geometry(self): return QRect(0,0,1707,960)
        def devicePixelRatio(self): return 1.5
    assert physical_bounds(Screen().geometry(), Screen(), dict(left=0,top=0,width=2560,height=1440)) == dict(
        left=0,top=0,width=2560,height=1440)


def test_old_four_shortcuts_keep_values_and_append_ctrl_k(monkeypatch):
    from snapfloat.services.hotkey_service import HotkeyService
    service = HotkeyService()
    monkeypatch.setattr(service, 'start', lambda: None)
    service.configure(['Alt+X','Alt+F','Alt+H','Alt+W'])
    assert service.labels() == ['Alt+X','Alt+F','Alt+H','Alt+W','Ctrl+K']
    assert service._modifiers[5] == 2


def test_idle_stop_does_not_interrupt_another_capture(qapp):
    class Dock:
        def set_capture_active(self, active): raise AssertionError('must not change idle Dock')
    controller = RecordingController(Dock())
    controller.stop()
    assert not controller.active


def test_closing_recording_controls_requests_stop(qtbot):
    from snapfloat.ui.recording_controls import RecordingControls
    controls = RecordingControls(QRect(0,0,1920,1080))
    qtbot.addWidget(controls)
    controls.show()
    with qtbot.waitSignal(controls.stop_requested):
        controls.close()
    assert controls.isVisible()
    controls.dismiss()
    assert not controls.isVisible()


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows global shortcut')
def test_ctrl_k_starts_and_cancels_same_countdown(qtbot, tmp_path):
    from snapfloat.services.hotkey_service import HotkeyService
    class Dock:
        def set_capture_active(self, active): pass
    controller = RecordingController(Dock())
    hotkeys = HotkeyService()
    errors = []
    controller.failed.connect(errors.append)
    hotkeys._hotkeys = {5: hotkeys._HOTKEYS[5]}
    hotkeys._modifiers = {5: 2}
    hotkeys.recording_requested.connect(lambda: controller.toggle('full', tmp_path))
    user32 = ctypes.WinDLL('user32')
    user32.keybd_event.argtypes = (wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t)
    def press():
        user32.keybd_event(0x11, 0, 0, 0)
        user32.keybd_event(ord('K'), 0, 0, 0)
        user32.keybd_event(ord('K'), 0, 2, 0)
        user32.keybd_event(0x11, 0, 2, 0)
    try:
        hotkeys.start()
        press()
        qtbot.waitUntil(lambda: controller.state == 'countdown' or bool(errors))
        assert not errors, errors
        press()
        qtbot.waitUntil(lambda: not controller.active)
        assert controller.worker is None
    finally:
        hotkeys.stop()
        controller.close()
        if controller.active:
            controller.cleanup()


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows desktop and speaker loopback')
def test_real_recording_contains_desktop_and_system_sound(qtbot, tmp_path):
    import winsound
    import pyaudiowpatch as pa
    endpoint = pa.PyAudio()
    try:
        endpoint.get_default_wasapi_loopback()
    except (OSError, LookupError):
        pytest.skip('No default speaker loopback available')
    finally:
        endpoint.terminate()
    tone = tmp_path/'tone.wav'
    samples = array('h', (int(1200*math.sin(2*math.pi*660*i/48000)) for i in range(48000)))
    with wave.open(str(tone), 'wb') as output:
        output.setnchannels(1); output.setsampwidth(2); output.setframerate(48000)
        output.writeframes(samples.tobytes())
    window = QLabel('奶图录屏测试\n画面 + 系统声音')
    qtbot.addWidget(window)
    window.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
    window.setStyleSheet('background: #205c91; color: white; font-size: 20px;')
    window.setGeometry(150,150,400,220)
    window.show()
    qtbot.wait(150)
    api = ctypes.WinDLL('user32')
    api.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    rect = wintypes.RECT()
    assert api.GetWindowRect(int(window.winId()), ctypes.byref(rect))
    worker = RecordingWorker(dict(left=rect.left, top=rect.top,
                                 width=rect.right-rect.left, height=rect.bottom-rect.top), tmp_path)
    failures, saved = [], []
    worker.failed.connect(failures.append)
    worker.saved.connect(saved.append)
    timer = QTimer(window)
    tick = [0]
    def update():
        tick[0] += 1
        window.setText(f'奶图动态画面测试 {tick[0]}')
    timer.timeout.connect(update)
    timer.start(100)
    def started(device):
        QTimer.singleShot(200, lambda: winsound.PlaySound(str(tone), winsound.SND_FILENAME | winsound.SND_ASYNC))
        QTimer.singleShot(2200, worker.request_stop)
    worker.started_recording.connect(started)
    try:
        worker.start()
        qtbot.waitUntil(lambda: worker.isFinished(), timeout=35000)
        assert not failures, failures
        assert len(saved) == 1
        path = Path(saved[0])
        decode = subprocess.run([str(ffmpeg_path()), '-hide_banner','-i',str(path),'-f','null','-'],
                                capture_output=True, timeout=15)
        assert decode.returncode == 0
        details = decode.stderr.decode('utf-8', errors='replace')
        assert 'Video: h264' in details and 'Audio: aac' in details
        duration = re.search(r'Duration: (\d+):(\d+):([\d.]+)', details)
        seconds = int(duration[1])*3600 + int(duration[2])*60 + float(duration[3])
        assert 1.8 < seconds < 3.0, details
        sound = subprocess.run([str(ffmpeg_path()),'-v','error','-i',str(path),'-vn','-ac','1',
                                '-ar','8000','-f','s16le','pipe:1'],capture_output=True, timeout=15)
        pcm = array('h'); pcm.frombytes(sound.stdout)
        # Detect our 660Hz tone in short windows rather than merely checking an audio track exists.
        amplitude = 0.0
        for start in range(0, len(pcm)-2000, 1000):
            block = pcm[start:start+2000]
            sin_sum = sum(sample*math.sin(2*math.pi*660*i/8000) for i,sample in enumerate(block))
            cos_sum = sum(sample*math.cos(2*math.pi*660*i/8000) for i,sample in enumerate(block))
            amplitude = max(amplitude, 2*math.hypot(sin_sum, cos_sum)/len(block))
        assert amplitude > 20, f'System sound test tone was not captured: amplitude={amplitude}'
    finally:
        timer.stop()
        worker.request_stop()
        worker.wait(30000)
        winsound.PlaySound(None, 0)
