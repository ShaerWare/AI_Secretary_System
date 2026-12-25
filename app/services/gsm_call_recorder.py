"""Call recording for the SIM7600E-H: two time-aligned tracks → stereo WAV.

The modem gives the remote party's voice over the USB PCM port (downlink) and
plays whatever we write to the same port (uplink). Neither side carries the
other, so the recorder keeps two tracks:

- left  — the client (frames read from the modem),
- right — us (frames written to the modem: the assistant's TTS).

Keeping them apart lets the transcription label who said what without any
speaker diarisation. Both tracks are placed on one wall-clock timeline: each
frame goes at a cursor that advances by the frame length and is pulled forward
to the wall clock after a gap (the UART delivers frames in bursts, so placing
every frame at its arrival time would smear them).

Pure Python + numpy, no hardware — unit-tested in tests/unit/test_gsm_call_recording.py.
"""

from __future__ import annotations

import threading
import time
import wave
from pathlib import Path
from typing import Optional

import numpy as np


SAMPLE_RATE = 8000
SAMPLE_WIDTH = 2  # 16-bit signed little-endian
# A track running this far behind the wall clock jumps forward (silence gap).
RESYNC_LAG_S = 0.5
# Hard cap: 2 h of audio per track (~115 MB) — never grow without bound.
MAX_SECONDS = 2 * 3600
# Peak below this = the track holds no speech (same scale as the call VAD threshold).
SILENT_PEAK = 300

RECORDINGS_DIR = Path("data/gsm_recordings")


class _Track:
    def __init__(self) -> None:
        self.buf = bytearray()
        self.cursor = 0  # byte offset of the next frame

    def place(self, frame: bytes, wall_pos: int) -> None:
        """Write ``frame`` at the cursor, pulled forward to ``wall_pos`` after a gap."""
        lag = int(RESYNC_LAG_S * SAMPLE_RATE) * SAMPLE_WIDTH
        pos = max(self.cursor, wall_pos - lag)
        pos -= pos % SAMPLE_WIDTH
        end = pos + len(frame)
        if end > MAX_SECONDS * SAMPLE_RATE * SAMPLE_WIDTH:
            return
        if end > len(self.buf):
            self.buf.extend(b"\x00" * (end - len(self.buf)))
        self.buf[pos:end] = frame
        self.cursor = end


class CallRecorder:
    """Collects both sides of one call. Thread-safe (frames come from executors)."""

    def __init__(self, call_id: str, clock=time.monotonic) -> None:
        self.call_id = call_id
        self._clock = clock
        self._t0 = clock()
        self._client = _Track()
        self._us = _Track()
        self._lock = threading.Lock()

    def _wall_pos(self) -> int:
        samples = int((self._clock() - self._t0) * SAMPLE_RATE)
        return max(0, samples) * SAMPLE_WIDTH

    def add_client(self, frame: bytes) -> None:
        if frame:
            with self._lock:
                self._client.place(frame, self._wall_pos())

    def add_us(self, frame: bytes) -> None:
        if frame:
            with self._lock:
                self._us.place(frame, self._wall_pos())

    @property
    def duration_s(self) -> float:
        n = max(len(self._client.buf), len(self._us.buf))
        return n / (SAMPLE_RATE * SAMPLE_WIDTH)

    def has_audio(self) -> bool:
        """Anything but digital silence on either track."""
        for track in (self._client, self._us):
            if track.buf and np.any(np.frombuffer(bytes(track.buf), dtype=np.int16)):
                return True
        return False

    def stereo(self) -> np.ndarray:
        """int16 array of shape (n, 2): [client, us]."""
        with self._lock:
            a = np.frombuffer(bytes(self._client.buf), dtype=np.int16)
            b = np.frombuffer(bytes(self._us.buf), dtype=np.int16)
        n = max(len(a), len(b))
        out = np.zeros((n, 2), dtype=np.int16)
        out[: len(a), 0] = a
        out[: len(b), 1] = b
        return out

    def save(self, directory: Optional[Path] = None) -> Optional[Path]:
        """Write the stereo WAV. Blocking — call via ``asyncio.to_thread``.

        Returns None when nothing was heard (no file is written).
        """
        if not self.has_audio():
            return None
        directory = directory or RECORDINGS_DIR
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.call_id}.wav"
        data = self.stereo()
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(SAMPLE_WIDTH)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(data.tobytes())
        return path


def split_channels(path: Path, out_dir: Path) -> dict[str, Path]:
    """Stereo call WAV → ``{"client": mono.wav, "us": mono.wav}`` for tracks with sound.

    A mono WAV (older or foreign file) is returned as the client track.
    """
    with wave.open(str(path), "rb") as wf:
        channels, rate, width = wf.getnchannels(), wf.getframerate(), wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if width != SAMPLE_WIDTH:
        raise ValueError(f"неподдерживаемый формат записи: {width * 8} бит")
    data = np.frombuffer(raw, dtype=np.int16)
    tracks = {"client": data} if channels == 1 else {"client": data[0::2], "us": data[1::2]}
    out: dict[str, Path] = {}
    for name, samples in tracks.items():
        # A silent track (nobody spoke on our side) — Whisper would hallucinate on it.
        if not samples.size or int(np.max(np.abs(samples.astype(np.int32)))) < SILENT_PEAK:
            continue
        dst = out_dir / f"{name}.wav"
        with wave.open(str(dst), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(SAMPLE_WIDTH)
            wf.setframerate(rate)
            wf.writeframes(samples.astype(np.int16).tobytes())
        out[name] = dst
    return out


def speech_regions(
    samples: np.ndarray,
    rate: int = SAMPLE_RATE,
    threshold: int = SILENT_PEAK,
    max_gap_s: float = 0.8,
    pad_s: float = 0.2,
    min_len_s: float = 0.3,
) -> list[tuple[float, float]]:
    """Where someone speaks on one track: ``[(start_s, end_s)]``.

    20 ms frames above ``threshold`` RMS are voiced; voiced frames closer than
    ``max_gap_s`` form one region (this also bridges the empty frames the
    SIM7600 UART interleaves with audio). Each region is transcribed on its own,
    so a replica's time comes from the recording, not from the recogniser.
    """
    frame = int(rate * 0.02)
    n = len(samples) // frame
    if n == 0:
        return []
    frames = samples[: n * frame].astype(np.float32).reshape(n, frame)
    voiced = np.sqrt(np.mean(frames**2, axis=1)) > threshold
    regions: list[tuple[float, float]] = []
    start = last = None
    gap = int(max_gap_s / 0.02)
    for i in np.nonzero(voiced)[0]:
        if start is None:
            start = last = i
        elif i - last <= gap:
            last = i
        else:
            regions.append((start, last))
            start = last = i
    if start is not None:
        regions.append((start, last))
    total = n * 0.02
    out = []
    for a, b in regions:
        s, e = a * 0.02, (b + 1) * 0.02
        if e - s < min_len_s:
            continue
        out.append((round(max(0.0, s - pad_s), 2), round(min(total, e + pad_s), 2)))
    return out


def read_mono(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return data, rate


def write_mono(path: Path, samples: np.ndarray, rate: int) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(rate)
        wf.writeframes(samples.astype(np.int16).tobytes())
