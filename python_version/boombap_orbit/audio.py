"""Synthétiseur audio Boom Bap temps réel (numpy + sounddevice) sans fichiers externes."""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - repli si sounddevice indisponible
    sd = None


SAMPLE_RATE = 44100
BLOCK_SIZE = 256


@dataclass
class _ActiveVoice:
    data: np.ndarray
    pos: int = 0
    delay_samples: int = 0


def _biquad_fft_filter(
    signal: np.ndarray,
    filter_type: str,
    freq: float,
    q: float = 0.707,
    sample_rate: int = SAMPLE_RATE,
) -> np.ndarray:
    """Applique un filtre biquad (Audio EQ Cookbook) dans le domaine fréquentiel."""
    n = len(signal)
    if n == 0:
        return signal
    n_fft = 1 << (n * 2 - 1).bit_length()
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
    omega = 2.0 * math.pi * freqs / sample_rate
    z_inv = np.exp(-1j * omega)
    z_inv2 = z_inv * z_inv

    w0 = 2.0 * math.pi * max(20.0, min(sample_rate * 0.45, freq)) / sample_rate
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * max(0.1, q))

    if filter_type == "lowpass":
        b0 = (1.0 - cos_w0) / 2.0
        b1 = 1.0 - cos_w0
        b2 = (1.0 - cos_w0) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif filter_type == "highpass":
        b0 = (1.0 + cos_w0) / 2.0
        b1 = -(1.0 + cos_w0)
        b2 = (1.0 + cos_w0) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif filter_type == "bandpass":
        b0 = alpha
        b1 = 0.0
        b2 = -alpha
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    else:
        return signal

    h = (b0 + b1 * z_inv + b2 * z_inv2) / (a0 + a1 * z_inv + a2 * z_inv2)
    spec = np.fft.rfft(signal, n=n_fft)
    filtered = np.fft.irfft(spec * h, n=n_fft)[:n]
    return filtered.astype(np.float32)


def _exp_ramp(start: float, end: float, n: int) -> np.ndarray:
    """Rampe exponentielle positive sur n échantillons."""
    if n <= 0:
        return np.empty(0, dtype=np.float32)
    safe_start = max(1e-5, start)
    safe_end = max(1e-5, end)
    t = np.linspace(0.0, 1.0, n, dtype=np.float64)
    return (safe_start * np.power(safe_end / safe_start, t)).astype(np.float32)


def _triangle_from_phase(phase: np.ndarray) -> np.ndarray:
    """Onde triangle normalisée [-1, 1] à partir d'une phase en radians."""
    norm = (phase / (2.0 * math.pi)) % 1.0
    return (1.0 - 4.0 * np.abs(norm - 0.5)).astype(np.float32)


def _saw_from_phase(phase: np.ndarray) -> np.ndarray:
    """Onde en dents de scie normalisée [-1, 1] à partir d'une phase en radians."""
    norm = (phase / (2.0 * math.pi)) % 1.0
    return (2.0 * norm - 1.0).astype(np.float32)


class BoomBapAudio:
    """Synthétiseur Boom Bap (MPC / SP-1200) + métronome + nappe Lo-Fi."""

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self.sample_rate = sample_rate
        self.kit_enabled = True
        self.metronome_enabled = True
        self.backing_enabled = True

        self._lock = threading.Lock()
        self._voices: List[_ActiveVoice] = []
        self._stream = None
        self.available = False
        self.error_message: Optional[str] = None

        self._rng = np.random.default_rng(1994)
        self._drum_cache: Dict[str, np.ndarray] = {}
        self._backing_cache: Dict[Tuple[bool, int, int], np.ndarray] = {}

        self._build_drum_cache()

    def ensure_started(self) -> bool:
        """Démarre le flux audio sounddevice si disponible."""
        if self._stream is not None:
            return self.available
        if sd is None:
            self.available = False
            self.error_message = "Module sounddevice indisponible."
            return False
        try:
            self._stream = sd.OutputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=BLOCK_SIZE,
                latency="low",
                callback=self._audio_callback,
            )
            self._stream.start()
            self.available = True
            self.error_message = None
        except Exception as exc:
            self._stream = None
            self.available = False
            self.error_message = str(exc)
        return self.available

    def close(self) -> None:
        """Arrête proprement le flux audio."""
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        with self._lock:
            self._voices.clear()

    def _audio_callback(self, outdata: np.ndarray, frames: int, _time_info, _status) -> None:
        mix = np.zeros(frames, dtype=np.float32)

        with self._lock:
            remaining: List[_ActiveVoice] = []
            for voice in self._voices:
                if voice.delay_samples >= frames:
                    voice.delay_samples -= frames
                    remaining.append(voice)
                    continue

                out_start = voice.delay_samples
                voice.delay_samples = 0
                avail_out = frames - out_start
                avail_data = len(voice.data) - voice.pos
                take = min(avail_out, avail_data)
                if take > 0:
                    mix[out_start : out_start + take] += voice.data[voice.pos : voice.pos + take]
                    voice.pos += take
                if voice.pos < len(voice.data):
                    remaining.append(voice)
            self._voices = remaining

        # Compression / saturation douce style bus SP-1200 / MPC
        mix *= 0.85
        np.tanh(mix * 1.15, out=mix)
        mix *= 0.92
        outdata[:, 0] = mix

    def _enqueue(self, buffer: np.ndarray, gain: float = 1.0, delay_sec: float = 0.0) -> None:
        if not self.ensure_started():
            return
        scaled = (buffer * gain).astype(np.float32, copy=True)
        delay_samples = max(0, int(round(max(0.0, delay_sec) * self.sample_rate)))
        with self._lock:
            # Éviter l'accumulation excessive en cas de rafale
            if len(self._voices) > 48:
                self._voices = self._voices[-32:]
            self._voices.append(_ActiveVoice(data=scaled, pos=0, delay_samples=delay_samples))

    def _build_drum_cache(self) -> None:
        self._drum_cache = {
            "kick": self._synth_kick(),
            "snare": self._synth_snare(),
            "hihat": self._synth_hihat(is_open=False),
            "openhh": self._synth_hihat(is_open=True),
            "metro_down": self._synth_metronome(is_downbeat=True),
            "metro_up": self._synth_metronome(is_downbeat=False),
        }

    def _soft_clip_curve(self, x: np.ndarray, amount: float = 24.0) -> np.ndarray:
        deg = math.pi / 180.0
        return ((3.0 + amount) * x * 20.0 * deg) / (math.pi + amount * np.abs(x))

    def _synth_kick(self) -> np.ndarray:
        sr = self.sample_rate
        n_body = int(0.32 * sr)
        n1 = int(0.055 * sr)
        n2 = int(0.185 * sr)
        n_tail = n_body - n1 - n2

        freqs = np.concatenate(
            [
                _exp_ramp(145.0, 52.0, n1),
                _exp_ramp(52.0, 38.0, n2),
                np.full(max(0, n_tail), 38.0, dtype=np.float32),
            ]
        )[:n_body]
        phase = np.cumsum(2.0 * math.pi * freqs / sr)
        body = np.sin(phase).astype(np.float32)
        body = self._soft_clip_curve(body, 24.0).astype(np.float32)

        n_att = int(0.005 * sr)
        env = np.concatenate(
            [
                np.linspace(0.001, 0.95, n_att, dtype=np.float32),
                _exp_ramp(0.95, 0.001, n_body - n_att),
            ]
        )
        body *= env

        # Sub click d'attaque
        n_click = int(0.025 * sr)
        n_c_ramp = int(0.018 * sr)
        c_freqs = np.concatenate(
            [
                _exp_ramp(900.0, 120.0, n_c_ramp),
                np.full(n_click - n_c_ramp, 120.0, dtype=np.float32),
            ]
        )
        c_phase = np.cumsum(2.0 * math.pi * c_freqs / sr)
        click = _triangle_from_phase(c_phase) * _exp_ramp(0.32, 0.001, n_click)

        out = body.copy()
        out[:n_click] += click
        return np.clip(out, -1.0, 1.0).astype(np.float32)

    def _synth_snare(self) -> np.ndarray:
        sr = self.sample_rate
        n_total = int(0.21 * sr)

        # Corps tonal
        n_osc = int(0.15 * sr)
        n_f_ramp = int(0.09 * sr)
        freqs = np.concatenate(
            [
                _exp_ramp(205.0, 118.0, n_f_ramp),
                np.full(n_osc - n_f_ramp, 118.0, dtype=np.float32),
            ]
        )
        phase = np.cumsum(2.0 * math.pi * freqs / sr)
        osc = _triangle_from_phase(phase) * _exp_ramp(0.55, 0.001, n_osc)

        # Timbre bruité sec (snappy boom bap)
        noise = self._rng.uniform(-1.0, 1.0, n_total).astype(np.float32)
        noise = _biquad_fft_filter(noise, "bandpass", 2200.0, q=0.85, sample_rate=sr)
        noise = _biquad_fft_filter(noise, "highpass", 900.0, q=0.707, sample_rate=sr)
        noise_env = np.concatenate(
            [
                _exp_ramp(0.75, 0.001, int(0.19 * sr)),
                np.zeros(n_total - int(0.19 * sr), dtype=np.float32),
            ]
        )
        noise *= noise_env

        out = noise.copy()
        out[:n_osc] += osc
        return np.clip(out, -1.0, 1.0).astype(np.float32)

    def _synth_hihat(self, is_open: bool) -> np.ndarray:
        sr = self.sample_rate
        dur = 0.32 if is_open else 0.065
        n_total = int((dur + 0.02) * sr)

        noise = self._rng.uniform(-1.0, 1.0, n_total).astype(np.float32)
        noise = _biquad_fft_filter(
            noise, "highpass", 5200.0 if is_open else 6800.0, q=0.707, sample_rate=sr
        )
        noise = _biquad_fft_filter(
            noise, "bandpass", 8600.0 if is_open else 10200.0, q=1.1, sample_rate=sr
        )

        n_env = int(dur * sr)
        env = np.concatenate(
            [
                _exp_ramp(0.42 if is_open else 0.36, 0.001, n_env),
                np.zeros(n_total - n_env, dtype=np.float32),
            ]
        )
        return np.clip(noise * env, -1.0, 1.0).astype(np.float32)

    def _synth_metronome(self, is_downbeat: bool) -> np.ndarray:
        sr = self.sample_rate
        n_total = int(0.05 * sr)
        n_ramp = int(0.03 * sr)
        freqs = np.concatenate(
            [
                _exp_ramp(1320.0 if is_downbeat else 880.0, 820.0 if is_downbeat else 560.0, n_ramp),
                np.full(n_total - n_ramp, 820.0 if is_downbeat else 560.0, dtype=np.float32),
            ]
        )
        phase = np.cumsum(2.0 * math.pi * freqs / sr)
        env = _exp_ramp(0.28 if is_downbeat else 0.17, 0.001, n_total)
        return (np.sin(phase) * env).astype(np.float32)

    def _synth_bass_note(self, freq: float, duration_sec: float) -> np.ndarray:
        sr = self.sample_rate
        n_total = int((duration_sec + 0.03) * sr)
        t = np.arange(n_total, dtype=np.float64) / sr
        phase = 2.0 * math.pi * freq * t
        saw = _saw_from_phase(phase)

        bright = _biquad_fft_filter(saw, "lowpass", 340.0, q=0.707, sample_rate=sr)
        dark = _biquad_fft_filter(saw, "lowpass", 130.0, q=0.707, sample_rate=sr)
        sweep = np.linspace(0.0, 1.0, n_total, dtype=np.float32)
        filtered = bright * (1.0 - sweep) + dark * sweep

        n_att = min(n_total, int(0.02 * sr))
        env = np.concatenate(
            [
                np.linspace(0.001, 0.18, n_att, dtype=np.float32),
                _exp_ramp(0.18, 0.001, n_total - n_att),
            ]
        )
        return (filtered * env).astype(np.float32)

    def _synth_rhodes_chord(self, chord_freqs: List[float], beat_sec: float) -> np.ndarray:
        sr = self.sample_rate
        dur = beat_sec * 2.2
        n_total = int((beat_sec * 2.3) * sr)
        t = np.arange(n_total, dtype=np.float64) / sr

        summed = np.zeros(n_total, dtype=np.float32)
        for f in chord_freqs:
            summed += _triangle_from_phase(2.0 * math.pi * f * t)

        bright = _biquad_fft_filter(summed, "lowpass", 1100.0, q=0.707, sample_rate=sr)
        dark = _biquad_fft_filter(summed, "lowpass", 420.0, q=0.707, sample_rate=sr)
        sweep = np.clip(np.linspace(0.0, 1.0, n_total, dtype=np.float32) * 1.1, 0.0, 1.0)
        filtered = bright * (1.0 - sweep) + dark * sweep

        n_att = min(n_total, int(0.03 * sr))
        n_dec = max(1, int(dur * sr) - n_att)
        n_tail = max(0, n_total - n_att - n_dec)
        env = np.concatenate(
            [
                np.linspace(0.001, 0.045, n_att, dtype=np.float32),
                _exp_ramp(0.045, 0.001, n_dec),
                np.zeros(n_tail, dtype=np.float32),
            ]
        )[:n_total]
        return (filtered * env).astype(np.float32)

    def play_drum(
        self,
        lane_id: str,
        velocity: float = 1.0,
        force: bool = False,
        delay_sec: float = 0.0,
    ) -> None:
        """Joue un élément de batterie synthétisé."""
        if not self.kit_enabled and not force:
            return
        buf = self._drum_cache.get(lane_id)
        if buf is None:
            return
        vel = max(0.2, min(1.15, float(velocity)))
        self._enqueue(buf, gain=vel, delay_sec=delay_sec)

    def play_metronome_click(self, is_downbeat: bool = False) -> None:
        """Joue le clic du métronome."""
        if not self.metronome_enabled:
            return
        key = "metro_down" if is_downbeat else "metro_up"
        self._enqueue(self._drum_cache[key], gain=1.0)

    def play_backing_step(self, bar_index: int, beat_index: int, bpm: int) -> None:
        """Joue la progression Lo-Fi Cm9 -> Fm9 (accords Rhodes + basse sub)."""
        if not self.backing_enabled:
            return
        if beat_index not in (0, 2):
            return

        is_second_bar = (bar_index % 2) == 1
        cache_key = (is_second_bar, beat_index, int(bpm))
        buf = self._backing_cache.get(cache_key)
        if buf is None:
            beat_sec = 60.0 / max(40, bpm)
            root_freq = 87.31 if is_second_bar else 65.41  # F2 / C2
            if beat_index == 0:
                chord_freqs = (
                    [261.63, 311.13, 392.0, 440.0]
                    if is_second_bar
                    else [233.08, 293.66, 349.23, 466.16]
                )
                chord = self._synth_rhodes_chord(chord_freqs, beat_sec)
                bass = self._synth_bass_note(root_freq, beat_sec * 1.4)
                n = max(len(chord), len(bass))
                buf = np.zeros(n, dtype=np.float32)
                buf[: len(chord)] += chord
                buf[: len(bass)] += bass
            else:
                freq = root_freq * (0.89 if is_second_bar else 1.189)
                buf = self._synth_bass_note(freq, beat_sec * 0.9)

            if len(self._backing_cache) > 64:
                self._backing_cache.clear()
            self._backing_cache[cache_key] = buf

        self._enqueue(buf, gain=1.0)
