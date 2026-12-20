"""WAV creation, validation, and resampling utilities for VictusFlow."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


class AudioError(Exception):
    """Raised when audio processing or WAV validation fails."""


def to_mono(audio: np.ndarray) -> np.ndarray:
    """Convert 1D or 2D PCM int16 array to 1D mono int16."""
    if audio.ndim == 1:
        return audio.astype(np.int16, copy=False)
    if audio.ndim == 2:
        if audio.shape[1] == 1:
            return audio[:, 0].astype(np.int16, copy=False)
        mono = np.mean(audio.astype(np.float64), axis=1)
        return np.clip(np.round(mono), -32768, 32767).astype(np.int16)
    raise AudioError(f"Unsupported audio array dimensions: {audio.ndim}")


def resample_audio(audio: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Resample 1D int16 audio from src_rate to dst_rate using linear interpolation."""
    if src_rate <= 0 or dst_rate <= 0:
        raise AudioError(f"Invalid sample rates: src={src_rate}, dst={dst_rate}")
    if src_rate == dst_rate or audio.size == 0:
        return audio.astype(np.int16, copy=False)

    mono = to_mono(audio)
    src_len = mono.shape[0]
    dst_len = max(1, int(round(src_len * dst_rate / src_rate)))

    src_x = np.linspace(0.0, 1.0, num=src_len, endpoint=False)
    dst_x = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
    resampled = np.interp(dst_x, src_x, mono.astype(np.float64))
    return np.clip(np.round(resampled), -32768, 32767).astype(np.int16)


def save_wav(
    audio: np.ndarray,
    file_path: Path,
    sample_rate: int = 16000,
    channels: int = 1,
    sample_width: int = 2,
) -> Path:
    """Write 16-bit signed PCM audio to a WAV file."""
    if sample_width != 2:
        raise AudioError(f"Only 16-bit (2-byte) PCM is supported, got {sample_width}")

    data = to_mono(audio) if channels == 1 else audio.astype(np.int16, copy=False)
    if data.size == 0:
        raise AudioError("Cannot save empty audio buffer to WAV.")

    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with wave.open(str(file_path), "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(sample_width)
            wf.setframerate(sample_rate)
            wf.writeframes(data.tobytes())
    except OSError as exc:
        raise AudioError(f"Failed to write WAV file {file_path}: {exc}") from exc

    return file_path


def validate_wav(
    file_path: Path,
    expected_rate: int = 16000,
    expected_channels: int = 1,
    expected_width: int = 2,
) -> float:
    """Validate WAV format and return duration in seconds."""
    file_path = Path(file_path)
    if not file_path.is_file():
        raise AudioError(f"WAV file does not exist: {file_path}")

    try:
        with wave.open(str(file_path), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.getnframes()
    except (wave.Error, OSError) as exc:
        raise AudioError(f"Invalid WAV file {file_path}: {exc}") from exc

    if channels != expected_channels:
        raise AudioError(f"Expected {expected_channels} channel(s), got {channels}")
    if width != expected_width:
        raise AudioError(f"Expected {expected_width}-byte sample width, got {width}")
    if rate != expected_rate:
        raise AudioError(f"Expected {expected_rate} Hz sample rate, got {rate}")
    if frames <= 0:
        raise AudioError("WAV file contains zero audio frames.")

    return frames / float(rate)
