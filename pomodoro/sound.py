"""Sound playback.

Generates a short chime WAV in-memory (no external asset required) and plays
it via QSoundEffect. sound_enabled is controlled from Settings.
"""

import io
import math
import struct
import wave

from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QSoundEffect


SAMPLE_RATE = 44100


def _synthesize_chime():
    """Generate a pleasant two-note chime as a WAV byte buffer."""
    duration = 0.6
    frames = int(SAMPLE_RATE * duration)
    # 两个音符：880Hz（A5）接 660Hz（E5）
    freq1, freq2 = 880.0, 660.0
    half = frames // 2

    pcm = []
    for i in range(frames):
        t = i / SAMPLE_RATE
        freq = freq1 if i < half else freq2
        # 衰减包络，避免爆音
        env = 1.0 - (i / frames)
        value = 0.4 * env * math.sin(2 * math.pi * freq * t)
        pcm.append(struct.pack("<h", int(value * 32767)))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(b"".join(pcm))
    return buf.getvalue()


class SoundPlayer:
    def __init__(self, settings):
        self._settings = settings
        self._effect = QSoundEffect()
        self._wav = _synthesize_chime()
        # 写入临时文件供 QSoundEffect 加载（它需要 file/URL 源）
        import tempfile, os
        self._tmp_path = os.path.join(tempfile.gettempdir(), "pomodoro_chime.wav")
        with open(self._tmp_path, "wb") as f:
            f.write(self._wav)
        self._effect.setSource(QUrl.fromLocalFile(self._tmp_path))
        self._effect.setVolume(0.8)

    def play(self):
        if self._settings.sound_enabled:
            self._effect.play()
