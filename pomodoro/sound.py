from __future__ import annotations

"""Sound playback.

Generates gentle, click-free wind chime WAVs in-memory (no external asset required)
and plays them via QSoundEffect with configurable volume and phase-specific tones.
"""

import io
import math
import os
import struct
import tempfile
import wave
from typing import Iterable, Optional, Tuple

try:
    from PyQt6.QtCore import QUrl
    from PyQt6.QtMultimedia import QSoundEffect
except ImportError:  # Allow pure-Python WAV synthesis tests without PyQt6
    QUrl = None  # type: ignore[assignment]
    QSoundEffect = None  # type: ignore[assignment]

SAMPLE_RATE = 44100


def _render_chime_wav(
    notes: Iterable[Tuple[float, float, float, float]],
    total_duration: float,
    attack_sec: float = 0.015,
) -> bytes:
    """Synthesize a soft polyphonic chime WAV from (start_sec, freq_hz, amp, decay) tuples."""
    frames = max(1, int(SAMPLE_RATE * total_duration))
    samples = [0.0] * frames
    notes_list = list(notes)

    for start_sec, freq_hz, amp, decay_rate in notes_list:
        start_idx = max(0, int(start_sec * SAMPLE_RATE))
        for i in range(start_idx, frames):
            note_t = (i - start_idx) / SAMPLE_RATE
            if note_t < attack_sec:
                attack = math.sin(math.pi * 0.5 * (note_t / attack_sec))
                env = attack * attack
            else:
                env = math.exp(-decay_rate * (note_t - attack_sec))
                if env < 0.0005:
                    break
            fundamental = math.sin(2.0 * math.pi * freq_hz * note_t)
            overtone = 0.16 * math.sin(2.0 * math.pi * (freq_hz * 2.0) * note_t)
            samples[i] += amp * env * (fundamental + overtone)

    pcm = bytearray()
    for val in samples:
        clamped = max(-0.98, min(0.98, val))
        pcm.extend(struct.pack("<h", int(clamped * 32767)))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(pcm))
    return buf.getvalue()


def synthesize_focus_chime() -> bytes:
    """Warm ascending three-note wind chime (C5 -> E5 -> G5) for focus completion."""
    return _render_chime_wav(
        notes=(
            (0.00, 523.25, 0.30, 3.8),
            (0.14, 659.25, 0.32, 3.6),
            (0.28, 783.99, 0.34, 3.0),
        ),
        total_duration=1.15,
    )


def synthesize_break_chime() -> bytes:
    """Soft single-bell resonance (D5) to gently cue the next round."""
    return _render_chime_wav(
        notes=((0.00, 587.33, 0.32, 4.4),),
        total_duration=0.75,
    )


_synthesize_chime = synthesize_focus_chime


class SoundPlayer:
    def __init__(self, settings) -> None:
        if QSoundEffect is None or QUrl is None:
            raise RuntimeError("PyQt6 QtMultimedia is required for SoundPlayer")
        self._settings = settings
        self._focus_effect = QSoundEffect()
        self._break_effect = QSoundEffect()

        tmp_dir = tempfile.gettempdir()
        self._focus_path = os.path.join(tmp_dir, "pomodoro_focus_chime.wav")
        self._break_path = os.path.join(tmp_dir, "pomodoro_break_chime.wav")

        with open(self._focus_path, "wb") as f:
            f.write(synthesize_focus_chime())
        with open(self._break_path, "wb") as f:
            f.write(synthesize_break_chime())

        self._focus_effect.setSource(QUrl.fromLocalFile(self._focus_path))
        self._break_effect.setSource(QUrl.fromLocalFile(self._break_path))

    def play(
        self, kind: str = "focus", volume_override: Optional[int] = None
    ) -> None:
        if volume_override is None and not bool(self._settings.sound_enabled):
            return
        raw_vol = (
            volume_override
            if volume_override is not None
            else getattr(self._settings, "sound_volume", 30)
        )
        try:
            vol = max(0, min(100, int(raw_vol)))
        except (TypeError, ValueError):
            vol = 30
        if vol <= 0:
            return
        effect = self._break_effect if kind == "break" else self._focus_effect
        effect.setVolume(vol / 100.0)
        effect.play()
